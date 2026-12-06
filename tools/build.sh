
#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)

BOARD=adafruit_feather_esp32s3/esp32s3/procpu
EXPECTED_SHA=684c9e8f32e4373a21098559f748f06915f950c9

profile=${1:-v1}

# Validate build profile
case "$profile" in
  v1|v2|rollback)
    ;;
  *)
    echo "Usage: $0 [v1|v2|rollback]" >&2
    exit 2
    ;;
esac

# Validate build environment
command -v west >/dev/null || {
  echo "ERROR: Install west and Zephyr SDK first." >&2
  exit 1
}

TOP=$(west topdir)

ACTUAL_SHA=$(git -C "$TOP/zephyr" rev-parse HEAD)

if [[ "$ACTUAL_SHA" != "$EXPECTED_SHA" ]]; then
  echo "ERROR: Incorrect Zephyr revision" >&2
  echo "Expected: $EXPECTED_SHA" >&2
  echo "Actual:   $ACTUAL_SHA" >&2
  exit 1
fi

# Validate signing key
if [[ -z "${OTA_SIGNING_KEY:-}" ]]; then
  echo "ERROR: OTA_SIGNING_KEY is not configured." >&2
  echo "Configure OTA_SIGNING_KEY_PEM in GitHub Actions Secrets." >&2
  exit 1
fi

KEY="$OTA_SIGNING_KEY"

if [[ ! -f "$KEY" || ! -s "$KEY" || ! -r "$KEY" ]]; then
  echo "ERROR: Signing key is missing, empty or unreadable." >&2
  exit 1
fi

KEY=$(realpath "$KEY")

# Validate ECDSA P-256 private key
python - "$KEY" <<'PY'
import sys
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

try:
    key = serialization.load_pem_private_key(
        Path(sys.argv[1]).read_bytes(),
        password=None,
    )
except Exception:
    sys.exit("ERROR: Invalid or encrypted PEM private key.")

if not isinstance(key, ec.EllipticCurvePrivateKey):
    sys.exit("ERROR: Expected an ECDSA private key.")

if not isinstance(key.curve, ec.SECP256R1):
    sys.exit("ERROR: Expected ECDSA P-256 curve.")

print("Signing key validation: OK")
PY

# Configure firmware profile
args=()

if [[ "$profile" != v1 ]]; then
  args+=("-DEXTRA_CONF_FILE=$ROOT/app/$profile.conf")
fi

# Build information
echo "========================================"
echo "Board:    $BOARD"
echo "Profile:  $profile"
echo "Zephyr:   $ACTUAL_SHA"
echo "Sysbuild: enabled"
echo "Signing:  ECDSA P-256"
echo "========================================"

# Build MCUboot and signed application
west build \
  -p always \
  --sysbuild \
  -b "$BOARD" \
  -d "$ROOT/build-$profile" \
  "$ROOT/app" \
  -- \
  "-DSB_CONFIG_BOOT_SIGNATURE_KEY_FILE=\"$KEY\"" \
  "${args[@]}"

# Validate generated firmware
python "$ROOT/tools/check_build.py" \
  "$ROOT/build-$profile" \
  "$profile"

echo "========================================"
echo "Build completed: $profile"
echo "Output: $ROOT/build-$profile"
echo "========================================"

echo "To provision the board once:"
echo "west flash -d \"$ROOT/build-v1\""
