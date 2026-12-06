#!/usr/bin/env python3
"""Verify the MCUboot embedded public key and signed application use the trusted key."""
from __future__ import annotations
import argparse
import re
import subprocess
import sys
from pathlib import Path

def fail(message: str) -> int:
    print(f"ERROR: {message}", file=sys.stderr)
    return 1

def config_value(config: Path, name: str) -> str | None:
    if not config.is_file():
        raise FileNotFoundError(config)
    prefix = name + "="
    for line in config.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith(prefix):
            value = line[len(prefix):].strip()
            if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
                value = value[1:-1]
            return value.replace(r'\"', '"')
    return None

def normalized_c(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    return re.sub(r"\s+", "", text)

def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private-key", required=True, type=Path)
    p.add_argument("--mcuboot-build-dir", required=True, type=Path)
    p.add_argument("--app-build-dir", required=True, type=Path)
    p.add_argument("--imgtool", required=True, type=Path)
    p.add_argument("--signed-image", required=True, type=Path)
    args = p.parse_args()
    private_key = args.private_key.resolve()
    mcuboot_config = args.mcuboot_build_dir / "zephyr" / ".config"
    app_config = args.app_build_dir / "zephyr" / ".config"
    generated_source = args.mcuboot_build_dir / "zephyr" / "autogen-pubkey.c"
    try:
        boot_key = config_value(mcuboot_config, "CONFIG_BOOT_SIGNATURE_KEY_FILE")
        app_key = config_value(app_config, "CONFIG_MCUBOOT_SIGNATURE_KEY_FILE")
    except FileNotFoundError as exc:
        return fail(f"Missing build configuration: {exc}")
    if not boot_key:
        return fail("MCUboot .config does not set CONFIG_BOOT_SIGNATURE_KEY_FILE.")
    if not app_key:
        return fail("Application .config does not set CONFIG_MCUBOOT_SIGNATURE_KEY_FILE.")
    if Path(boot_key).resolve() != private_key:
        return fail("MCUboot CONFIG_BOOT_SIGNATURE_KEY_FILE does not point to the validated signing key.")
    if Path(app_key).resolve() != private_key:
        return fail("Application CONFIG_MCUBOOT_SIGNATURE_KEY_FILE does not point to the validated signing key.")
    boot_cfg_text = mcuboot_config.read_text(encoding="utf-8", errors="replace")
    if "CONFIG_BOOT_SIGNATURE_TYPE_ECDSA_P256=y" not in boot_cfg_text.splitlines():
        return fail("MCUboot is not configured for ECDSA P-256.")
    if not generated_source.is_file():
        return fail(f"MCUboot generated public-key source is missing: {generated_source}. Expected autogen-pubkey.c from the pinned MCUboot CMake build.")
    generated = subprocess.run(
        [sys.executable, str(args.imgtool), "getpub", "-k", str(private_key), "-e", "lang-c"],
        check=True, capture_output=True, text=True,
    ).stdout
    embedded_source = generated_source.read_text(encoding="utf-8", errors="replace")
    if normalized_c(generated) != normalized_c(embedded_source):
        return fail("MCUboot autogen-pubkey.c does not match the public key derived from OTA_SIGNING_KEY_PEM.")
    subprocess.run(
        [sys.executable, str(args.imgtool), "verify", "-k", str(private_key), str(args.signed_image)],
        check=True, capture_output=True, text=True,
    )
    print("MCUboot key configuration: MATCH.")
    print("MCUboot generated public-key source: MATCH.")
    print("Signed application signature: VALID.")
    return 0

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as exc:
        print("ERROR: MCUboot imgtool verification failed.", file=sys.stderr)
        if exc.stderr:
            print(exc.stderr.strip(), file=sys.stderr)
        raise SystemExit(exc.returncode or 1)
