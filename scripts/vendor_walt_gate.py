#!/usr/bin/env python3
"""Require the PJZ110 WALT module set and preserve the actual build outcome."""
import argparse
import json
from pathlib import Path

REQUIRED = ("sched-walt.ko", "sched-penalty.ko", "oplus_bsp_close_loop.ko")


def inspect(exit_code, directory):
    """Return inventory evidence; this is not a module signature or ABI check."""
    modules = {}
    for name in REQUIRED:
        path = directory / name
        try:
            modules[name] = (
                path.is_file() and not path.is_symlink() and path.stat().st_size > 0
            )
        except OSError:
            modules[name] = False
    return {
        "build_exit_code": exit_code,
        "modules": modules,
        "pass": exit_code == 0 and all(modules.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exit_code", type=int)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    report = inspect(args.exit_code, args.directory)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
