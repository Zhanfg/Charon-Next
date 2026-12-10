#!/usr/bin/env python3
"""Select the measured .202 PM8008 driver in an explicit temporary module layer."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

PMIC="qcom_pm8008-regulator.ko"
ALT="qcom-pm8008-regulator.ko"
DEBUG="debug-regulator.ko"

def query(*argv):
    return subprocess.check_output(argv,text=True,timeout=10)

def sha(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp,"sha256").hexdigest()

def select(layer,run=query):
    if layer.is_symlink() or not layer.is_dir():
        raise ValueError("expected a temporary regular module layer")
    def item(name, required=True):
        p=layer/name
        if p.is_symlink() or (required and not p.is_file()) or (p.exists() and not p.is_file()):
            raise ValueError(f"unexpected module entry: {name}")
        return p
    def field(p,k):
        return run("modinfo","-F",k,str(p)).strip()
    winner,debug,alt=item(PMIC),item(DEBUG),item(ALT,False)
    names={field(winner,"name"),field(debug,"name")}
    if names!={"qcom_pm8008_regulator","debug_regulator"}:
        raise ValueError("unexpected PM8008 or debug-regulator internal module name")
    requirements=field(winner,"depends").replace("-","_").split(",")
    release=field(winner,"vermagic")
    if "debug_regulator" not in requirements or not release or release!=field(debug,"vermagic"):
        raise ValueError("PM8008 candidate missing expected dependency or matching build metadata")
    result={"stock_profile":"PJZ110_17.0.1.202(CN01)","retained":PMIC,
            "retained_sha256":sha(winner),"debug_regulator_sha256":sha(debug),
            "removed_from_temporary_layer":None,"flashable":False}
    if alt.exists():
        if (field(alt,"name")!="qcom_pm8008_regulator"
                or "platform:pm8008-regulator" not in field(alt,"alias").splitlines()
                or field(alt,"vermagic")!=release or sha(alt)==result["retained_sha256"]):
            raise ValueError("unexpected competing PM8008 implementation; no selection made")
        result["removed_from_temporary_layer"]={"filename":ALT,"sha256":sha(alt)}
        alt.unlink()
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("temporary_module_layer",type=Path)
    a=p.parse_args()
    try:
        print(json.dumps(select(a.temporary_module_layer),indent=2))
    except (OSError,ValueError,subprocess.SubprocessError) as e:
        p.exit(1,f"PJZ110 .202 PM8008 selection rejected: {e}\n")

if __name__=="__main__":
    main()
