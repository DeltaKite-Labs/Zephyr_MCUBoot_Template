#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
BOARD=adafruit_feather_esp32s3/esp32s3/procpu
EXPECTED_SHA=684c9e8f32e4373a21098559f748f06915f950c9
profile=${1:-v1}

case "$profile" in
  v1|v2|rollback) ;;
  *) echo "Usage: $0 [v1|v2|rollback]" >&2; exit 2 ;;
esac

: "${OTA_SIGNING_KEY_FILE:?OTA_SIGNING_KEY_FILE is required; refusing to generate a fallback key}"
: "${OTA_SIGNING_PUBLIC_KEY_FILE:?OTA_SIGNING_PUBLIC_KEY_FILE is required}"
: "${OTA_SIGNING_PUBLIC_KEY_SHA256:?OTA_SIGNING_PUBLIC_KEY_SHA256 is required}"
: "${RUNNER_TEMP:?RUNNER_TEMP is required}"
: "${OTA_SIGNING_KEY_DIR:?OTA_SIGNING_KEY_DIR is required}"

command -v west >/dev/null || { echo 'west is unavailable in the worker environment.' >&2; exit 1; }
TOP=$(west topdir)
ACTUAL_SHA=$(git -C "$TOP/zephyr" rev-parse HEAD)
[[ "$ACTUAL_SHA" == "$EXPECTED_SHA" ]] || {
  echo "Expected Zephyr v4.4.0 ($EXPECTED_SHA), found $ACTUAL_SHA" >&2
  exit 1
}

KEY=$(realpath "$OTA_SIGNING_KEY_FILE")
PUBLIC_KEY=$(realpath "$OTA_SIGNING_PUBLIC_KEY_FILE")
[[ -s "$KEY" ]] || { echo 'Signing key file is missing or empty.' >&2; exit 1; }
[[ -s "$PUBLIC_KEY" ]] || { echo 'Derived public key file is missing or empty.' >&2; exit 1; }

python "$ROOT/tools/validate_signing_key.py" "$KEY" \
  --trusted-public-key "$ROOT/keys/ota-signing-public.pem" \
  --public-output "$PUBLIC_KEY" \
  --fingerprint-output "$OTA_SIGNING_KEY_DIR/public-key.sha256"

args=()
if [[ "$profile" != v1 ]]; then
  args+=("-DEXTRA_CONF_FILE=$ROOT/app/$profile.conf")
fi

BUILD_DIR="$ROOT/build-$profile"
west build -p always --sysbuild -b "$BOARD" -d "$BUILD_DIR" "$ROOT/app" -- \
  "-DSB_CONFIG_BOOT_SIGNATURE_KEY_FILE=\"$KEY\"" \
  "${args[@]}"

IMGTOOL="$TOP/bootloader/mcuboot/scripts/imgtool.py"
python "$ROOT/tools/verify_bootloader_key.py" \
  --private-key "$KEY" \
  --mcuboot-build-dir "$BUILD_DIR/mcuboot" \
  --app-build-dir "$BUILD_DIR/app" \
  --imgtool "$IMGTOOL" \
  --signed-image "$BUILD_DIR/app/zephyr/zephyr.signed.bin"

python "$ROOT/tools/check_build.py" "$BUILD_DIR" "$profile"

echo "Profile $profile built and signing identity verified."
