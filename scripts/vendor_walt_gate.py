#!/usr/bin/env python3
"""Require the PJZ110 WALT module set and preserve the actual build outcome."""
import argparse
import json
import struct
from pathlib import Path

REQUIRED = ("sched-walt.ko", "sched-penalty.ko", "oplus_bsp_close_loop.ko")


def arm64_relocatable(path):
    """Check the basic AArch64 ELF envelope, not kmod ABI or authenticity."""
    if path.is_symlink() or not path.is_file():
        return False
    with path.open("rb") as stream:
        header = stream.read(64)
        if len(header) != 64 or header[:7] != b"\x7fELF\x02\x01\x01":
            return False
        (kind, machine, version, _entry, _phoff, shoff, _flags, ehsize,
         _phentsize, phnum, shentsize, shnum, shstrndx) = struct.unpack_from(
            "<HHIQQQIHHHHHH", header, 16
        )
        if (kind, machine, version, ehsize, phnum, shentsize) != (1, 183, 1, 64, 0, 64):
            return False
        if shoff < ehsize or not (0 < shstrndx < shnum):
            return False
        stream.seek(0, 2)
        return shoff + shnum * shentsize <= stream.tell()


def inspect(exit_code, directory):
    """Return inventory evidence; this is not a module signature or ABI check."""
    modules = {}
    for name in REQUIRED:
        path = directory / name
        try:
            modules[name] = arm64_relocatable(path)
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
