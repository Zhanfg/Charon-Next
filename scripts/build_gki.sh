#!/bin/bash
# build_gki.sh: ACK 6.18 with the port's edits and config -> out/gki (Image, in-tree modules), and
# the in-tree modules installed (stripped) under out/gki-staging.
set -e
. "$(dirname "$0")/env.sh"
bash "$ROOT/tools/prep_common.sh"
bash "$ROOT/tools/config_gki.sh" "$C" "$O"
E="$ROOT/out/preflight"
mkdir -p "$E"
python3 "$ROOT/preflight/runner.py" --report "$E/environment.json" environment --path "$ROOT" --min-gib 8 --require clang ld.lld rustc bindgen pahole make
for c in MODVERSIONS GENDWARFKSYMS RUST MODULE_SIG MODULE_SIG_ALL SECURITY_SELINUX; do
 grep -qx "CONFIG_$c=y" "$O/.config"
done
cp "$O/.config" "$E/final.config"
"${KMAKE[@]}" savedefconfig > "$E/savedefconfig.log" 2>&1
cp "$O/defconfig" "$E/canonical.defconfig"
cp "$O/defconfig" "$E/roundtrip.config"
"${KMAKE[@]}" KCONFIG_CONFIG="$E/roundtrip.config" olddefconfig > "$E/roundtrip.log" 2>&1
cmp "$E/final.config" "$O/.config"
python3 "$ROOT/preflight/runner.py" --report "$E/config.json" config --final "$E/final.config" --roundtrip "$E/roundtrip.config"
if [ "${CHARON_TARGETED_PREFLIGHT:-0}" = 1 ]; then
 python3 "$ROOT/preflight/impact.py" --source "$C" --out "$O" --config "$E/final.config" --plan "$ROOT/preflight/targets.json" --report "$E/targeted.json" -- "${KMAKE[@]}"
fi
if [ "${CHARON_PREFLIGHT_ONLY:-0}" = 1 ]; then
 echo "GKI preflight complete; no Image or vendor modules built"
 exit 0
fi
start=$(date +%s)
# KernelSU (scripts/build_ksu_lkm.sh, against this tree) includes SELinux's generated headers
# (flask.h, av_permissions.h) from the object tree: made first, so they are there for it
{ "${KMAKE[@]}" -j"$J" security/selinux/ && "${KMAKE[@]}" -j"$J" Image modules; } > "$ROOT/out/gki-build.log" 2>&1 || {
	grep -E ': (fatal )?error: |\*\*\* ' "$ROOT/out/gki-build.log" | head -30
	echo "build_gki: FAILED after $(( $(date +%s) - start )) s"
	exit 1
}
rm -rf "$ROOT/out/gki-staging"
"${KMAKE[@]}" INSTALL_MOD_PATH="$ROOT/out/gki-staging" INSTALL_MOD_STRIP=1 modules_install > /dev/null
# the build/ and source/ links lead back into the tree (the artifact upload would follow them)
rm -f "$ROOT"/out/gki-staging/lib/modules/*/build "$ROOT"/out/gki-staging/lib/modules/*/source
grep -qE '^6\.18\.[0-9]+-Charon-Next$' "$O/include/config/kernel.release" \
	|| { echo "build_gki: kernel release is $(cat "$O/include/config/kernel.release")"; exit 1; }
echo "build_gki: built in $(( $(date +%s) - start )) s: $(cat "$O/include/config/kernel.release"), \
$(find "$ROOT/out/gki-staging" -name '*.ko' | wc -l) modules, $(grep -c ' warning: ' "$ROOT/out/gki-build.log") warnings"
