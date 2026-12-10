#!/usr/bin/env python3
"""Keep the PJZ110 vendor Tuna provider on its pinned SM8750 clock IDs."""
import argparse
import hashlib
from pathlib import Path

# OnePlusOSS SM8750 at 6028f47faddaa27700f8dd3a1d83906ea8f27170.
BINDING_SHA256 = "2fdd244974c0730b54f42fea6137b43528fb0329e5b26d6c326e4a8ce7446d60"
OLD = b"#include <dt-bindings/clock/qcom,tcsrcc-sun.h>"
LOCAL = "charon-op13-tcsrcc-sun.h"
NEW = f'#include "{LOCAL}"'.encode()


def prepare(driver, binding):
    source = driver.read_bytes()
    donor = binding.read_bytes()
    if hashlib.sha256(donor).hexdigest() != BINDING_SHA256:
        raise ValueError("unexpected pinned SM8750 TCSR binding")
    local = driver.with_name(LOCAL)
    if local.is_symlink() or driver.is_symlink():
        raise ValueError("refusing symlink in copied vendor tree")
    if source.count(OLD) == 1 and NEW not in source:
        local.write_bytes(donor)
        driver.write_bytes(source.replace(OLD, NEW, 1))
    elif source.count(NEW) == 1 and OLD not in source and local.read_bytes() == donor:
        return
    else:
        raise ValueError("unexpected Tuna binding include")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("driver", type=Path)
    parser.add_argument("binding", type=Path)
    args = parser.parse_args()
    try:
        prepare(args.driver, args.binding)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Tuna binding: {error}\n")
