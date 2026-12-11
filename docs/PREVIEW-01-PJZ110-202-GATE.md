# PJZ110 ColorOS 17.0.1.202 Preview 01 acceptance gate

This is an offline, necessary-but-not-sufficient check of the normal-boot module layer. It reads extracted candidate files with kmod and never loads or modifies a module:

    python3 scripts/audit-pjz110-202-boot.py /path/to/extracted/lib/modules

Observed on exact PJZ110 17.0.1.202(CN01): normal first-stage loads TMS and Oplus NFC, and contains debug-regulator. Normal vendor_dlkm requests the exact qcom_pm8008-regulator.ko filename (underscore after qcom); the corresponding stock ramdisk dependency points to debug-regulator.ko. Stock TMS imports get_nfc_id from Oplus NFC with matching CRC. The 6.18 candidate must match its *own* import/export CRC, not copy the 6.6 stock CRC.

The ordinary [48452201732](https://github.com/Zhanfg/Charon-Next/actions/runs/48452201732) module lists hold TMS/Oplus NFC, so they cannot satisfy this target profile. The full variant also contains two different PM8008 implementations whose names normalize identically; its underscore root lacks an exact depmod row. Do not select a different provider by normalized name, rewrite CRC values, or move the stock early modules to a later stage merely to pass the gate. The target evidence sets a necessary packaging identity, not live PM8008 DT binding. Fix the packaging in a separate staged candidate, rebuild, and inspect actual produced lists and symbols.

Host fixture covers exact selection and rejection for missing first-stage roots, the wrong PMIC spelling, missing dependency rows, another PMIC package, and CRC mismatch. The script does not verify full closure, activated DT/DTBO, module signing trust, AVB/device trust, recovery paths or a device boot. It never reports flashable.

## Offline experimental profile

The workflow input `pjz110_202_experiment=true` is deliberately default-off. It verifies the staged PM8008 metadata against the measured provider identity and removes the competing provider only from that temporary layer before depmod. It restores the stock early routing of TMS, Oplus NFC and debug-regulator, ensures the validated PM8008 stays on the intended late path, refuses remaining active naming collisions, and runs the normal-boot checks against both final staged layers before relinking. Existing Module.symvers checks and module-signing behavior are not disabled. Archives are labelled NOT-FLASHABLE. This is not confirmation that the runtime loads everything, that DT selects PM8008, or that the OEM/device trusts the images.

## Built result: 48647520532, offline only

Candidate source/control `2db18ec4de43093b94648233163533040e51915e` and
ACK `c22205f6c5bc5c483d45ffd8d39340a505976a2a`.
[Full OEM run](https://github.com/Zhanfg/Charon-Next/actions/runs/48647520532)
and [actual NOT-FLASHABLE ZIP](https://github.com/Zhanfg/Charon-Next/actions/runs/48647520532/artifacts/16460340294).
The independent ZIP hash is
`2594cfb23599fa06e912eac12cf07801d233827486c7ec92caa746f2dd0f1c37`.
Measured image hashes:

- `boot.img`: `9cd7f315f4660262e891b60a7ad72ca6f74a2d45592d3d3038317f3904f864a1`.
- `boot-full.img`: `c3240b2b82c41b742144e127328525852299f9f07ebdffdae8f1e1701d37a2ed`.

Both actual embedded initramfs layers match the full CI manifest at all 718
module hashes, and both contain the same byte-identical module set. All 718
unique module signatures passed independent detached CMS verification against
the certificate embedded in the matching candidate kernel. The verifier
disallowed embedded CMS certificates and did not use a system trust bundle.
Independent TMS and KGSL bit-flip controls failed verification as expected.
Certificate DER SHA-256:
`03a6c14d901b02388976e09a56b632fb1da3846a54088d1e9419202ab49fdf62`.
This proves candidate-local signing consistency, not OnePlus provenance,
device acceptance, AVB trust or an unchanged stock vendor signature.

CI inspected 40,950 staged versioned imports with zero reported mismatches or
missing providers. Both profiles report no missing staged roots or dependency
rows and no packaged identity collisions. Actual TMS/Oplus NFC and
debug-regulator are early roots; exact `qcom_pm8008-regulator.ko` is late,
with its debug-regulator dependency. The competing hyphenated PM8008 is
absent. TMS and Oplus NFC agree on candidate `get_nfc_id` CRC `0x7851be11`;
it is intentionally not the stock 6.6 CRC. The full image also names WALT
and Tuna clocks as direct late roots; ordinary does not. The two profiles
are not interchangeable.

### GPU filename disposition

Stock .202 lists `governor_msm_adreno_tz.ko` and `governor_gpubw_mon.ko` as
separate modules; stock `msm_kgsl.ko` depends on the former. The candidate's
[exact MSM8850 graphics Kbuild](https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8850/blob/5ab2a689ff87d7d28c511f1762cf41c1b90d965a/vendor/qcom/opensource/graphics-kernel/Kbuild#L164-L171)
links both governor objects into `msm_kgsl.ko`. The signed binary in both
images contains both governor identities and TZ init symbols, and the active
late list names that binary exactly. This is a measured packaging difference,
not two missing governor implementations. The candidate also has a built-in
`drm_display_helper` provider. Do not add aliases or load stock .ko files to
hide a filename difference.

The GPU source still selects host-side devfreq or the passive path based on
GPU features, and bus monitoring also needs a configured bus table. Do not
equate containing the code with stock-equivalent behavior: actual selection,
frequency and bandwidth control under load, temperature and suspend/resume
remain device gates.

### Recovery prerequisites (no flash authorization)

Before a separately authorized trial, verify the phone's exact build and
current slot, bootloader/recovery access, and stock restore images. For
PJZ110 .202 CN01, the verified offline stock evidence records:
`boot.img` SHA-256 `18ee822edec1d76ee40cec8c54906c40c64f5925a14a426a3fb4b1dc26abe8f9`;
`vendor_boot.img` `a677f0df854f3dcff37c1930659ed663dd08d67cce6a379955de6ef6d0bea87a`;
`init_boot.img` `1cd6f8309f71937c33b16df2f1918bf486ce33f0737dae7aed9fbe592db07043`.
These are restore identities, not claims the user's exact slot was read or
that a restore package is already present on the user's workstation. Keep
same-version stock material available, preserve verified boot, change no
unrelated partition, and do not initiate a trial while device trust or the
recovery path remains unverified.

For the byte check, use the Linux-host verifier against a real local folder
containing the three **unmodified stock images** from the exact full OTA:

```sh
python3 scripts/verify-pjz110-202-stock-recovery.py /path/to/extracted-stock
```

It compares all three exact filenames, lengths, Android header kinds and
SHA-256 against the measured stock data. It does not run adb, fastboot or
any recovery command. Passing means the local files are exact; it never
checks the connected phone, signs an image or writes a partition. Do not
rename a development boot image or substitute a different firmware build.
A host fixture verifies that modified, missing, truncated, symlinked and
non-regular inputs cannot pass. Stock bytes need not be fetched again to
verify the persistent manifest.

### Exact stock .202 device-tree inventory (offline)

A bounded replay of the previously verified OTA reconstructed only `vendor_boot`
and `dtbo`. Both independently pinned partition hashes matched. All 13 base
DTB and 6 DTBO hashes also matched the first full-OTA review. The four raw
`qcom,sun` roots are candidate SoC base trees, not a device-specific selection.
The raw base and overlay inventory has no exact legacy OEM
`qcom,pm8008-chip`, `qcom,pm8008-regulator`, or `qcom,pm8010-regulator`
compatible. Each overlay has the previously observed Oplus NFC and ST54
compatibles, but stored overlays are not a runtime probe.

Keep the measured stock-compatible underscore module selection and sequencing.
These static results neither justify dropping that driver nor replacing it with
the hyphenated provider. A device-selected merged tree and proof of runtime
binding remain outstanding. This does not alter the NOT-FLASHABLE status.
