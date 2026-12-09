#!/usr/bin/env python3
"""Require the PJZ110 WALT module set and preserve the actual build outcome."""
import argparse
import hashlib
import json
import re
import subprocess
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


def module_identity(path, release):
    """Inspect the file without loading a module."""
    meta = {}
    for field in ("name", "vermagic", "depends"):
        result = subprocess.run(
            ["modinfo", "-F", field, "--", str(path.absolute())],
            check=True, capture_output=True, timeout=5,
        )
        value = result.stdout.decode("ascii").removesuffix("\n")
        if any(not 32 <= ord(ch) <= 126 for ch in value):
            raise ValueError("invalid characters in " + field)
        meta[field] = value
    normalized = meta["name"].replace("-", "_")
    meta["name_matches"] = normalized == path.stem.replace("-", "_")
    words = meta["vermagic"].split()
    meta["release_matches"] = bool(words) and words[0] == release
    deps = meta["depends"].split(",") if meta["depends"] else []
    if any(not re.fullmatch(r"[A-Za-z0-9_-]+", dep) for dep in deps):
        raise ValueError("malformed dependency")
    meta["depends"] = deps
    with path.open("rb") as stream:
        meta["sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    return meta


def inspect(exit_code, directory, expected_release=None):
    """Record identity evidence, not a signature or ABI check."""
    modules, identities, errors = {}, {}, {}
    for name in REQUIRED:
        path = directory / name
        try:
            if not arm64_relocatable(path):
                raise ValueError("missing or invalid AArch64 module")
            if expected_release is not None:
                info = module_identity(path, expected_release)
                identities[name] = info
                if not info["name_matches"] or not info["release_matches"]:
                    raise ValueError("module name or GKI release mismatch")
            modules[name] = True
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            modules[name] = False
            errors[name] = str(exc)
    return {
        "build_exit_code": exit_code,
        "modules": modules,
        "expected_kernel_release": expected_release,
        "identities": identities,
        "errors": errors,
        "pass": exit_code == 0 and all(modules.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exit_code", type=int)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--kernel-release-file", type=Path, required=True)
    args = parser.parse_args()
    try:
        release = args.kernel_release_file.read_text(encoding="ascii").strip()
        if not re.fullmatch(r"[A-Za-z0-9_.+-]{1,128}", release):
            raise ValueError("invalid GKI release")
    except (OSError, ValueError) as exc:
        print(json.dumps({"pass": False, "build_exit_code": args.exit_code,
                          "release_error": str(exc)}, sort_keys=True))
        return 1
    report = inspect(args.exit_code, args.directory, release)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
