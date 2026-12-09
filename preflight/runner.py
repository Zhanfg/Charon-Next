#!/usr/bin/env python3
"""Read-only build preflight. No source edits, no ABI waiver, no automatic promotion."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for data in iter(lambda: f.read(1024 * 1024), b""):
            h.update(data)
    return h.hexdigest()

def read_config(path):
    result = {}
    for line in Path(path).read_text().splitlines():
        m = re.fullmatch(r"(CONFIG_[A-Za-z0-9_]+)=(.*)", line)
        n = re.fullmatch(r"# (CONFIG_[A-Za-z0-9_]+) is not set", line)
        if not (m or n):
            continue
        key, value = m.groups() if m else (n.group(1), "n")
        if key in result:
            raise ValueError(f"duplicate Kconfig assignment: {key}")
        result[key] = value
    if not result:
        raise ValueError(f"empty Kconfig: {path}")
    return result

def diff(a, b):
    return {k: [a.get(k), b.get(k)] for k in sorted(a.keys() | b.keys()) if a.get(k) != b.get(k)}

def config_gate(final, roundtrip, source=None, canonical=None):
    actual = read_config(final)
    recreated = read_config(roundtrip)
    result = {"roundtrip_delta": diff(actual, recreated), "source_state": "not_requested"}
    if source is not None:
        result["source_delta"] = diff(read_config(source), read_config(canonical))
        result["source_state"] = ("semantic_change" if result["source_delta"] else
                                  "canonical" if Path(source).read_bytes() == Path(canonical).read_bytes()
                                  else "ordering_or_format_only")
    result["pass"] = not result["roundtrip_delta"] and result["source_state"] in ("canonical", "not_requested")
    return result

def static(root):
    import yaml
    root = Path(root).resolve()
    tracked = subprocess.check_output(["git", "-C", str(root), "ls-files", "-z"]).decode().split("\0")
    errors, hashes = [], {}
    for name in tracked:
        if not name or not name.startswith(("scripts/", "tools/", "preflight/", "tests/", ".github/workflows/", "sources/")):
            continue
        p = root / name
        if not p.is_file() or p.is_symlink():
            continue
        try:
            if p.suffix == ".py":
                compile(p.read_bytes(), name, "exec")
            elif p.suffix == ".sh":
                subprocess.run(["bash", "-n", str(p)], check=True, capture_output=True)
            elif p.suffix in (".yml", ".yaml") and name.startswith(".github/workflows/"):
                data = yaml.safe_load(p.read_text())
                if not isinstance(data, dict) or not isinstance(data.get("jobs"), dict):
                    raise ValueError("workflow lacks jobs")
                for job in data["jobs"].values():
                    for step in job.get("steps", []):
                        if "run" in step and step.get("shell", "bash").split()[0] in ("bash", "sh"):
                            script = re.sub(r"\$\{\{.*?\}\}", "EXPR", step["run"], flags=re.S)
                            subprocess.run(["bash", "-n"], input=script, text=True, check=True, capture_output=True)
            elif p.suffix == ".json" and name.startswith("sources/"):
                d = json.loads(p.read_text())
                if p.name.startswith("common-118") and isinstance(d.get("source"), dict):
                    for key in ("commit", "tree"):
                        if not re.fullmatch("[0-9a-f]{40}", d["source"][key]):
                            raise ValueError("invalid source pin: " + key)
                    for blob in d["source"].get("critical_blobs", {}).values():
                        if not re.fullmatch("[0-9a-f]{40}", blob):
                            raise ValueError("invalid Git blob pin")
            else:
                continue
            hashes[name] = digest(p)
        except Exception as exc:
            errors.append({"path": name, "error": str(exc), "stderr": str(getattr(exc, "stderr", ""))[:1500]})
    return {"pass": not errors and bool(hashes), "checked": len(hashes), "files_sha256": hashes, "errors": errors}

def environment(path, min_gib, tools, clang_path=None, major=None):
    free = shutil.disk_usage(path).free
    missing = [t for t in tools if shutil.which(t) is None]
    result = {"free_bytes": free, "minimum_bytes": int(min_gib * 1024**3),
              "cpu_count": os.cpu_count(), "missing": missing}
    if clang_path:
        p = Path(clang_path).resolve()
        version = subprocess.check_output([str(p), "--version"], text=True)
        result["clang"] = {"path": str(p), "sha256": digest(p), "version": version.strip()}
        result["compiler_major_matches"] = bool(re.search(r"clang version " + str(major) + r"\.", version))
    result["pass"] = not missing and free >= result["minimum_bytes"] and result.get("compiler_major_matches", True)
    return result

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True)
    sub = parser.add_subparsers(dest="mode", required=True)
    p = sub.add_parser("static"); p.add_argument("--root", default=".")
    p = sub.add_parser("environment"); p.add_argument("--path", default="."); p.add_argument("--min-gib", type=float, required=True)
    p.add_argument("--require", nargs="*", default=[]); p.add_argument("--clang-path"); p.add_argument("--major", type=int)
    p = sub.add_parser("config"); p.add_argument("--final", required=True); p.add_argument("--roundtrip", required=True)
    p.add_argument("--source"); p.add_argument("--canonical")
    args = parser.parse_args()
    try:
        if args.mode == "static":
            result = static(args.root)
        elif args.mode == "environment":
            if args.clang_path and args.major is None:
                raise ValueError("--major required with --clang-path")
            result = environment(args.path, args.min_gib, args.require, args.clang_path, args.major)
        else:
            if bool(args.source) != bool(args.canonical):
                raise ValueError("--source and --canonical must be paired")
            result = config_gate(args.final, args.roundtrip, args.source, args.canonical)
    except Exception as exc:
        result = {"pass": False, "error": str(exc)}
    report = Path(args.report)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k:v for k,v in result.items() if k != "files_sha256"}, indent=2))
    return 0 if result["pass"] else 1

if __name__ == "__main__":
    sys.exit(main())
