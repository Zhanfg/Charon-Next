#!/usr/bin/env python3
"""Summarize the actual boot ramdisk module inventory without loading it."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

NAME = re.compile(r"[A-Za-z0-9_.+-]+\.ko")
MAX_ROWS = 20000
MAX_TEXT = 2 * 1024 * 1024
LIMIT = 64


def modname(token):
    parts = token.split("/")
    if ".." in parts or not NAME.fullmatch(parts[-1]):
        raise ValueError("invalid module path")
    return parts[-1].replace("-", "_")


def rows(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_TEXT:
        raise ValueError("missing or oversized " + path.name)
    entries = path.read_text(encoding="utf-8").splitlines()
    if len(entries) > MAX_ROWS:
        raise ValueError("too many rows in " + path.name)
    return [line for raw in entries if (line := raw.split("#", 1)[0].strip())]


def sample(values):
    names = sorted(set(values))
    return {"count": len(names), "sample": names[:LIMIT]}


def inspect(layer):
    inventory = Counter(modname(p.name) for p in layer.iterdir()
                        if p.name.endswith(".ko") and p.is_file() and not p.is_symlink())
    if not inventory:
        raise ValueError("no packaged modules")
    graph = {}
    duplicates = set()
    for line in rows(layer / "modules.dep"):
        source, sep, dependencies = line.partition(":")
        if not sep:
            raise ValueError("missing modules.dep delimiter")
        module = modname(source.strip())
        if module in graph:
            duplicates.add(module)
        graph.setdefault(module, set()).update(modname(d) for d in dependencies.split())
    first = [modname(s) for s in rows(layer / "modules.load")]
    late = [modname(s) for s in rows(layer / "k618_batch.load")]
    if not first:
        raise ValueError("empty first-stage load list")
    roots = first + late
    reached = set()
    seen = set()
    unlisted_dependencies = set()
    missing = set()
    pending = roots[:]
    while pending:
        module = pending.pop()
        if module in seen:
            continue
        seen.add(module)
        if module not in inventory:
            missing.add(module)
            continue
        reached.add(module)
        for dep in graph.get(module, ()):
            if dep not in graph:
                unlisted_dependencies.add(dep)
            if dep not in seen:
                pending.append(dep)
    return {
        "packaged_modules": len(inventory),
        "first_stage_entries": len(first),
        "second_stage_entries": len(late),
        "reachable_packaged_modules": len(reached),
        "duplicate_packaged_names": sample(k for k, v in inventory.items() if v > 1),
        "duplicate_dep_rows": sample(duplicates),
        "duplicate_load_entries": sample(k for k, v in Counter(roots).items() if v > 1),
        "packaged_without_dep_row": sample(inventory.keys() - graph.keys()),
        "dep_rows_without_file": sample(graph.keys() - inventory.keys()),
        "missing_from_load_closure": sample(missing),
        "closure_dependencies_without_dep_row": sample(unlisted_dependencies),
        "scope": "static packaged hard dependencies only; not CRC, signature or boot validation",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("layer", type=Path)
    args = parser.parse_args()
    try:
        report = inspect(args.layer)
    except (OSError, ValueError) as exc:
        print(json.dumps({"evidence_error": str(exc)}, sort_keys=True))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
