#!/usr/bin/env python3
"""Offline, fail-closed boot-module checks for PJZ110 ColorOS 17.0.1.202."""

import argparse
import json
from pathlib import Path
import re
import subprocess

TMS = "tms_device_modules.ko"
NFC = "oplus_nfc.ko"
PMIC = "qcom_pm8008-regulator.ko"
ALTERNATE = "qcom-pm8008-regulator.ko"
DEBUG = "debug-regulator.ko"
HOOK = "get_nfc_id"
KO = re.compile(r"[a-zA-Z0-9_.-]+\.ko")
VERSION = re.compile(r"(0x[0-9A-Fa-f]{8})\s+([a-zA-Z0-9_]+)")

def names(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"missing regular {path.name}")
    for raw in path.read_text().splitlines():
        raw = raw.strip()
        if raw and not raw.startswith("#"):
            name = Path(raw).name
            if not KO.fullmatch(name):
                raise ValueError(f"invalid module filename in {path.name}")
            yield name

def dependencies(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("missing exact modules.dep")
    result = {}
    for raw in path.read_text().splitlines():
        lhs, sep, rhs = raw.partition(":")
        lhs = Path(lhs).name
        deps = tuple(Path(p).name for p in rhs.split())
        if not sep or not KO.fullmatch(lhs) or lhs in result or not all(map(KO.fullmatch, deps)):
            raise ValueError("invalid or duplicate exact dependency row")
        result[lhs] = deps
    return result

def inspect(*args):
    return subprocess.check_output(args, text=True, timeout=20)

def symbol(cmd, module, run=inspect):
    records = []
    for row in run("modprobe", cmd, str(module)).splitlines():
        if (value := VERSION.fullmatch(row.strip())) and value[2] == HOOK:
            records.append(value[1].lower())
    if len(records) == 1 and records[0] != "0x00000000":
        return records[0]
    return None

def evaluate(root, run=inspect):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("expected extracted module directory")
    errors = []
    early = tuple(names(root/"modules.load"))
    late = tuple(names(root/"k618_batch.load"))
    dep = dependencies(root/"modules.dep")
    for label, seq in (("first",early),("second",late)):
        if len(seq) != len(set(seq)):
            errors.append(f"duplicate exact filename in {label} stage")
    present = {}
    for name in (TMS, NFC, DEBUG, PMIC):
        path = root/name
        present[name] = path.is_file() and not path.is_symlink()
        if not present[name]:
            errors.append(f"missing required regular module {name}")
        elif path.stat().st_size > 64*1024*1024 or path.stat().st_size < 64:
            errors.append(f"invalid module size {name}")
            present[name] = False
        else:
            with path.open("rb") as f:
                data = f.read(64)
            if data[:6]!=b"\x7fELF\x02\x01" or data[16:20]!=b"\x01\x00\xb7\x00":
                errors.append(f"not a little-endian AArch64 relocatable module: {name}")
                present[name] = False
    for name in (TMS, NFC, DEBUG):
        if name not in early or name in late:
            errors.append(f"expected stock first-stage root {name}")
    if PMIC not in late or PMIC in early:
        errors.append(f"expected exact stock late-stage root {PMIC}")
    alt = root/ALTERNATE
    if alt.exists() or alt.is_symlink() or ALTERNATE in early or ALTERNATE in late:
        errors.append(f"unresolved competing PM8008 package {ALTERNATE}")
    if DEBUG not in dep.get(PMIC, ()):
        errors.append(f"missing exact dependency {PMIC} -> {DEBUG}")
    if NFC not in dep.get(TMS, ()):
        errors.append(f"missing exact dependency {TMS} -> {NFC}")
    nfc_crc = tms_crc = None
    if present[TMS] and present[NFC]:
        tms_crc = symbol("--show-modversions", root/TMS, run)
        nfc_crc = symbol("--show-exports", root/NFC, run)
        if not tms_crc or tms_crc != nfc_crc:
            errors.append("candidate TMS get_nfc_id import must match its own NFC export CRC")
    return {"boot_profile":"PJZ110_17.0.1.202(CN01) normal",
            "readiness_checks_passed":not errors,
            "candidate_tms_get_nfc_id":tms_crc,"candidate_nfc_get_nfc_id":nfc_crc,
            "errors":errors,"flashable":False,
            "not_verified":["full closure","active DT","module signatures and device trust","device boot"]}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("modules_dir",type=Path)
    a=p.parse_args()
    try:
        result=evaluate(a.modules_dir)
    except (OSError,ValueError,subprocess.SubprocessError) as e:
        result={"readiness_checks_passed":False,"errors":[str(e)],"flashable":False}
    print(json.dumps(result,indent=2))
    return 0 if result["readiness_checks_passed"] else 1

if __name__=="__main__":
    raise SystemExit(main())
