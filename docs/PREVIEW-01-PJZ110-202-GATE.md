# PJZ110 ColorOS 17.0.1.202 Preview 01 acceptance gate

This is an offline, necessary-but-not-sufficient check of the normal-boot module layer. It reads extracted candidate files with kmod and never loads or modifies a module:

    python3 scripts/audit-pjz110-202-boot.py /path/to/extracted/lib/modules

Observed on exact PJZ110 17.0.1.202(CN01): normal first-stage loads TMS and Oplus NFC, and contains debug-regulator. Normal vendor_dlkm requests the exact qcom_pm8008-regulator.ko filename (underscore after qcom); the corresponding stock ramdisk dependency points to debug-regulator.ko. Stock TMS imports get_nfc_id from Oplus NFC with matching CRC. The 6.18 candidate must match its *own* import/export CRC, not copy the 6.6 stock CRC.

The ordinary [48452201732](https://github.com/Zhanfg/Charon-Next/actions/runs/48452201732) module lists hold TMS/Oplus NFC, so they cannot satisfy this target profile. The full variant also contains two different PM8008 implementations whose names normalize identically; its underscore root lacks an exact depmod row. Do not select a different provider by normalized name, rewrite CRC values, or move the stock early modules to a later stage merely to pass the gate. The target evidence sets a necessary packaging identity, not live PM8008 DT binding. Fix the packaging in a separate staged candidate, rebuild, and inspect actual produced lists and symbols.

Host fixture covers exact selection and rejection for missing first-stage roots, the wrong PMIC spelling, missing dependency rows, another PMIC package, and CRC mismatch. The script does not verify full closure, activated DT/DTBO, module signing trust, AVB/device trust, recovery paths or a device boot. It never reports flashable.

## Offline experimental profile

The workflow input `pjz110_202_experiment=true` is deliberately default-off. It verifies the staged PM8008 metadata against the measured provider identity and removes the competing provider only from that temporary layer before depmod. It restores the stock early routing of TMS, Oplus NFC and debug-regulator, ensures the validated PM8008 stays on the intended late path, refuses remaining active naming collisions, and runs the normal-boot checks against both final staged layers before relinking. Existing Module.symvers checks and module-signing behavior are not disabled. Archives are labelled NOT-FLASHABLE. This is not confirmation that the runtime loads everything, that DT selects PM8008, or that the OEM/device trusts the images.
