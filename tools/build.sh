#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
BOARD=esp32s3_devkitc/esp32s3/procpu
profile=${1:-v1}
case "$profile" in v1|v2|rollback) ;; *) echo "Usage: $0 [v1|v2|rollback]" >&2; exit 2;; esac
command -v west >/dev/null || { echo 'Install west and Zephyr SDK first.' >&2; exit 1; }
TOP=$(west topdir)
[[ $(git -C "$TOP/zephyr" describe --tags --exact-match HEAD 2>/dev/null || true) == v4.4.0 ]] || { echo 'Expected upstream Zephyr v4.4.0 (see west.yml).' >&2; exit 1; }
KEY=${OTA_SIGNING_KEY:-$ROOT/keys/lab-ecdsa.pem}
if [[ ! -f "$KEY" ]]; then
  if [[ -n ${OTA_SIGNING_KEY:-} ]]; then echo 'Provided key does not exist' >&2; exit 1; fi
  mkdir -p "$(dirname "$KEY")"
  umask 077
  python "$TOP/bootloader/mcuboot/scripts/imgtool.py" keygen -k "$KEY" -t ecdsa-p256
fi
KEY=$(realpath "$KEY")
args=()
if [[ "$profile" != v1 ]]; then args+=("-DEXTRA_CONF_FILE=$ROOT/app/$profile.conf"); fi
west build -p always --sysbuild -b "$BOARD" -d "$ROOT/build-$profile" "$ROOT/app" -- "-DSB_CONFIG_BOOT_SIGNATURE_KEY_FILE=\"$KEY\"" "${args[@]}"
python "$ROOT/tools/check_build.py" "$ROOT/build-$profile" "$profile"
echo "To provision the board once: west flash -d $ROOT/build-v1"
