#!/usr/bin/env python3
"""Summarize the actual boot ramdisk module inventory without loading it."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

NAME = re.compile(r"[A-Za-z0-9_.+-]+\.ko")
MAX_ROWS = 20000
MAX_TEXT = 2 * 1024 * 1024
LIMIT = 64
COLLISION_HASH_BUDGET = 32 * 1024 * 1024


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


def collision_details(inventory, first, late, dep_rows, dep_uses):
    budget = COLLISION_HASH_BUDGET
    result = {}
    for normal in sorted(n for n, paths in inventory.items() if len(paths) > 1)[:LIMIT]:
        paths = sorted(inventory[normal])
        candidates = []
        for path in paths[:LIMIT]:
            size = path.stat().st_size
            digest = None
            if size <= budget:
                h = hashlib.sha256()
                with path.open("rb") as fp:
                    remaining = size
                    for data in iter(lambda: fp.read(min(remaining, 1024 * 1024)), b""):
                        h.update(data)
                        remaining -= len(data)
                    if remaining or fp.read(1):
                        raise ValueError("packaged module changed while hashing")
                budget -= size
                digest = h.hexdigest()
            candidates.append({
                "file": path.name, "bytes": size, "sha256": digest,
                "first_stage_entries": first[path.name],
                "second_stage_entries": late[path.name],
                "dependency_rows": dep_rows[path.name],
                "dependency_references": dep_uses[path.name],
            })
        result[normal] = {"file_count": len(paths), "candidates": candidates}
    return result


def exact_closure(roots, inventory, builtins, graph, normal_inventory):
    """Inventory the staged spelling, without guessing which alias can load."""
    reached, seen, missing, alias_only = set(), set(), set(), set()
    without_row, ambiguous, builtin_providers = set(), set(), set()
    pending = list(roots)
    while pending:
        filename = pending.pop()
        if filename in seen:
            continue
        seen.add(filename)
        if filename not in inventory:
            if filename in builtins:
                builtin_providers.add(filename)
            elif modname(filename) in normal_inventory:
                alias_only.add(filename)
            else:
                missing.add(filename)
            continue
        reached.add(filename)
        matches = graph.get(filename, ())
        if not matches:
            without_row.add(filename)
        elif len(matches) != 1:
            ambiguous.add(filename)
        else:
            pending.extend(matches[0])
    return reached, {
        "packaged": sample(reached),
        "builtin_providers": sample(builtin_providers),
        "normalized_spelling_only": sample(alias_only),
        "missing_exact_file": sample(missing),
        "without_exact_dependency_row": sample(without_row),
        "ambiguous_exact_dependency_rows": sample(ambiguous),
    }


def basename(token):
    modname(token)
    return token.rsplit("/", 1)[-1]


def inspect(layer, omissions=None, tracked=()):
    if len(tracked) > LIMIT:
        raise ValueError("too many tracked modules")
    locations = defaultdict(list)
    for p in layer.iterdir():
        if p.name.endswith(".ko") and p.is_file() and not p.is_symlink():
            locations[modname(p.name)].append(p)
    inventory = {name: len(paths) for name, paths in locations.items()}
    if not inventory:
        raise ValueError("no packaged modules")
    builtin_files = {basename(row) for row in rows(layer / "modules.builtin")}
    builtins = {modname(row) for row in builtin_files}
    exact_files = {p.name for paths in locations.values() for p in paths}
    exact_graph = defaultdict(list)
    graph = {}
    duplicates = set()
    dep_rows = Counter()
    dep_uses = Counter()
    for line in rows(layer / "modules.dep"):
        source, sep, dependencies = line.partition(":")
        if not sep:
            raise ValueError("missing modules.dep delimiter")
        module = modname(source.strip())
        source_file = basename(source.strip())
        edge_files = tuple(basename(d) for d in dependencies.split())
        dep_rows[source_file] += 1
        dep_uses.update(edge_files)
        exact_graph[source_file].append(edge_files)
        if module in graph:
            duplicates.add(module)
        graph.setdefault(module, set()).update(modname(d) for d in dependencies.split())
    first_rows = rows(layer / "modules.load")
    late_rows = rows(layer / "k618_batch.load")
    first = [modname(s) for s in first_rows]
    late = [modname(s) for s in late_rows]
    first_exact = Counter(s.rsplit("/", 1)[-1] for s in first_rows)
    late_exact = Counter(s.rsplit("/", 1)[-1] for s in late_rows)
    first_reached, first_exact_closure = exact_closure(
        first_exact, exact_files, builtin_files, exact_graph, inventory.keys() | builtins)
    _, late_exact_closure = exact_closure(late_exact, exact_files, builtin_files,
                                          exact_graph, inventory)
    if not first:
        raise ValueError("empty first-stage load list")
    roots = first + late
    reached = set()
    seen = set()
    unlisted_dependencies = set()
    missing = set()
    reached_builtins = set()
    pending = roots[:]
    while pending:
        module = pending.pop()
        if module in seen:
            continue
        seen.add(module)
        if module in builtins:
            reached_builtins.add(module)
            continue
        if module not in inventory:
            missing.add(module)
            continue
        reached.add(module)
        for dep in graph.get(module, ()):
            if dep not in graph and dep not in builtins:
                unlisted_dependencies.add(dep)
            if dep not in seen:
                pending.append(dep)
    omitted = {}
    if omissions is not None:
        for label in ("first", "second"):
            names = {modname(row) for row in rows(omissions / f"{label}-stage-missing.txt")}
            omitted[label] = {
                "provided_by_kernel": sample(names & builtins),
                "packaged": sample(names & inventory.keys()),
                "not_in_layer_or_builtin": sample(names - builtins - inventory.keys()),
            }
    tracked_details = {}
    for name in sorted({modname(n) for n in tracked}):
        tracked_details[name] = {
            "files": sample(p.name for p in locations.get(name, ())),
            "first_stage_entries": first.count(name),
            "second_stage_entries": late.count(name),
            "reachable_in_static_load_closure": name in reached or name in reached_builtins,
            "dependencies_per_depmod": sample(graph.get(name, ())),
        }
    return {
        "tracked_modules": tracked_details,
        "exact_filename_closure": {
            "first_stage": first_exact_closure,
            "second_stage": late_exact_closure,
            "second_stage_roots_reached_from_first": sample(first_reached & late_exact.keys()),
            "scope": "staged filenames and depmod rows only; no runtime alias resolution",
        },
        "stock_omissions": omitted,
        "builtin_providers_in_load_closure": sample(reached_builtins),
        "packaged_modules": len(inventory),
        "packaged_module_files": sum(inventory.values()),
        "first_stage_entries": len(first),
        "second_stage_entries": len(late),
        "reachable_packaged_modules": len(reached),
        "duplicate_packaged_names": sample(k for k, v in inventory.items() if v > 1),
        "duplicate_packaged_details": collision_details(locations, first_exact, late_exact,
                                                        dep_rows, dep_uses),
        "duplicate_dep_rows": sample(duplicates),
        "duplicate_load_entries": sample(k for k, v in Counter(roots).items() if v > 1),
        "packaged_without_dep_row": sample(inventory.keys() - graph.keys()),
        "dep_rows_without_file": sample(graph.keys() - inventory.keys()),
        "missing_from_load_closure": sample(missing),
        "closure_dependencies_without_dep_row": sample(unlisted_dependencies),
        "scope": "normalized static dependencies; duplicate evidence names exact files, does not resolve binding; not CRC, signature or boot validation",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("layer", type=Path)
    parser.add_argument("--stock-omissions", type=Path)
    parser.add_argument("--track", action="append", default=[], metavar="MODULE.ko")
    args = parser.parse_args()
    try:
        report = inspect(args.layer, args.stock_omissions, args.track)
    except (OSError, ValueError) as exc:
        print(json.dumps({"evidence_error": str(exc)}, sort_keys=True))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
