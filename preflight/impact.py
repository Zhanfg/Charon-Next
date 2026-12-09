#!/usr/bin/env python3
"""Targeted Kbuild preflight. Partial evidence, never a full ABI certificate."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import time
from runner import read_config, digest

def relative(name, suffix):
    p = PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts or not name.endswith(suffix) or not re.fullmatch(r"[A-Za-z0-9_./-]+", name):
        raise ValueError("invalid target path: " + name)
    return p

def plan_targets(source, config, plan):
    selected, disabled = [], []
    for item in plan:
        obj = relative(item["object"], ".o")
        src = relative(item.get("source", str(obj)[:-2] + ".c"), ".c")
        value = config.get(item["config"], "n")
        if value not in ("y", "m"):
            if item.get("required", False):
                raise ValueError("required configuration disabled: " + item["config"])
            disabled.append({"object": str(obj), "config": item["config"], "value": value})
            continue
        f = source / src
        if not f.is_file() or not f.resolve().is_relative_to(source.resolve()):
            raise ValueError("missing or escaping source: " + str(src))
        text = f.read_text(errors="replace")
        exports = sorted(set(re.findall(r"\bEXPORT_SYMBOL(?:_GPL|_NS|_NS_GPL)?\s*\(\s*([A-Za-z_]\w*)", text)))
        expected = item.get("required_definitions", [])
        if not set(expected).issubset(exports):
            raise ValueError("expected export declaration absent: " + str(src))
        selected.append({"object": str(obj), "source": str(src), "config": item["config"],
                         "config_value": value, "source_sha256": digest(f),
                         "export_declarations": exports, "required_definitions": expected})
    if not selected or len({x["object"] for x in selected}) != len(selected):
        raise ValueError("empty or duplicate target selection")
    return selected, disabled

def check_patch(source, patch):
    p = Path(patch).resolve(strict=True)
    # No patch application or index modification; report exact applicability.
    result = subprocess.run(["git", "apply", "--check", str(p)], cwd=source,
                            capture_output=True, text=True)
    return {"patch": p.name, "sha256": digest(p), "pass": result.returncode == 0,
            "diagnostic": result.stderr[-4000:]}

def run(args):
    source, out, evidence = Path(args.source).resolve(), Path(args.out).resolve(), Path(args.report).resolve().parent
    evidence.mkdir(parents=True, exist_ok=True)
    plan = json.loads(Path(args.plan).read_text())
    cfg = read_config(args.config)
    report = {"scope": "selected Kbuild objects; declarations and definitions only; full link, module signing, CRC and layout checks still required",
              "plan_sha256": digest(args.plan), "config_sha256": digest(args.config),
              "patch_checks": [], "targets": [], "pass": False}
    start = time.monotonic()
    try:
        report["patch_checks"] = [check_patch(source, p) for p in args.patch]
        if any(not p["pass"] for p in report["patch_checks"]):
            raise ValueError("patch applicability failed")
        targets, skipped = plan_targets(source, cfg, plan["targets"])
        report["targets"], report["disabled_optional"] = targets, skipped
        cmd = args.command
        if cmd and cmd[0] == "--":
            cmd = cmd[1:]
        if not cmd or Path(cmd[0]).name != "make":
            raise ValueError("Kbuild make command is required")
        with (evidence / "targeted-build.log").open("w") as log:
            result = subprocess.run(cmd + ["-j2"] + [t["object"] for t in targets],
                                    cwd=source, stdout=log, stderr=subprocess.STDOUT, timeout=600)
        report["build_exit_code"] = result.returncode
        if result.returncode:
            raise ValueError("targeted Kbuild failed; see targeted-build.log")
        for t in targets:
            obj = out / t["object"]
            if not obj.is_file() or not obj.stat().st_size:
                raise ValueError("missing object: " + t["object"])
            nm = subprocess.check_output(["llvm-nm", "--defined-only", "--extern-only", "--format=posix", str(obj)], text=True)
            defined = {line.split()[0] for line in nm.splitlines() if len(line.split()) >= 2}
            t["object_sha256"] = digest(obj)
            t["defined_export_names"] = sorted(defined.intersection(t["export_declarations"]))
            t["missing_required_definitions"] = sorted(set(t["required_definitions"]) - defined)
            if t["missing_required_definitions"]:
                raise ValueError("required global definitions missing: " + t["object"])
        report["pass"] = True
    except Exception as exc:
        report["error"] = str(exc)
    report["elapsed_seconds"] = round(time.monotonic()-start, 2)
    Path(args.report).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"pass":report["pass"],"targets":len(report["targets"]),"elapsed_seconds":report["elapsed_seconds"],"error":report.get("error")}))
    return 0 if report["pass"] else 1

def main():
    p=argparse.ArgumentParser()
    for name in ("source","out","config","plan","report"):
        p.add_argument("--"+name,required=True)
    p.add_argument("--patch",action="append",default=[])
    p.add_argument("command",nargs=argparse.REMAINDER)
    return run(p.parse_args())

if __name__=="__main__":
    sys.exit(main())
