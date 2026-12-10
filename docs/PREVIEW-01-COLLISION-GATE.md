# Preview 01 active module collision gate

2026-12-10 UTC; offline supplement to the [original acceptance report](https://github.com/Zhanfg/Charon-Next/blob/d477c2a336c45e63622c210be5fd7fd49faa482f/docs/PREVIEW-01-ACCEPTANCE.md). Nothing here verifies a ColorOS 17 boot.

The pinned candidate's ColorOS 16 stock reference lists the underscore `qcom_pm8008-regulator.ko` at vendor_dlkm line 82 and recovery line 234; `debug-regulator.ko` is at first-stage line 103. This supports the older reference's file identity, not a target DT match or confirmed live insertion order. TMS and Oplus NFC are at source first-stage lines 110–111; parallel init order cannot be inferred from those line positions.

The old generator retained the last directory entry after normalizing hyphens and underscores. Compact evidence [16358727479](https://github.com/Zhanfg/Charon-Next/actions/runs/48452201732/artifacts/16358727479) was independently SHA-256 checked again (`6142d656a26d48626511d4d4cc1497ab7a10bdc15085560f6e1799872abf37e5`). It shows one active late root for the underscore variant and none for the hyphen variant in the full profile; the ordinary profile did not activate either.

The new preflight *refuses* an active collision reached by first stage, late stage, or their declared dependency walks, before writing lists. It does not rewrite depmod, pick a driver by filename or discard either implementation. Packaged-but-held modules remain held. Three host tests cover early/late/transitive ambiguity, preservation of a unique exact filename, and packages held intentionally. Run 48452201732 has not been rebuilt, and no existing artifacts are flashable. Resolution still requires exact target DT, the expected provider, and vendor ABI/signing evidence.
