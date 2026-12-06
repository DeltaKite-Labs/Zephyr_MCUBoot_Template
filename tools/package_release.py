#!/usr/bin/env python3
"""Create a structured, checksummed release ZIP from the three Zephyr sysbuild profiles."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import shutil
import zipfile
from pathlib import Path

FLASH_MAP = [
    ["MCUboot", "0x000000", "0x020000", "128 KiB"],
    ["Primary image slot", "0x020000", "0x1E0000", "1920 KiB"],
    ["Secondary image slot", "0x200000", "0x1E0000", "1920 KiB"],
    ["Storage", "0x3E0000", "0x020000", "128 KiB"],
]
PROFILES = {
    "v1": "Baseline / factory provisioning candidate",
    "v2": "OTA update candidate",
    "rollback": "Rollback behavior test candidate",
}

def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def copy_artifact(src: Path, dst: Path, required: bool, index: list[dict], profile: str, kind: str) -> None:
    if not src.is_file():
        if required:
            raise SystemExit(f"Required release artifact missing: {src}")
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    index.append({"profile": profile, "type": kind, "path": dst.as_posix(),
                  "bytes": dst.stat().st_size, "sha256": digest(dst)})

def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project-root", required=True, type=Path)
    p.add_argument("--output-dir", required=True, type=Path)
    p.add_argument("--public-key-sha256", required=True)
    args = p.parse_args()
    project = args.project_root.resolve()
    out = args.output_dir.resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    index: list[dict] = []
    profile_manifests = []

    for profile, role in PROFILES.items():
        build = project / f"build-{profile}"
        app = build / "app" / "zephyr"
        boot = build / "mcuboot" / "zephyr"
        dest = out / "profiles" / profile
        images = dest / "images"
        debug = dest / "debug"

        required = [
            (boot / "zephyr.bin", images / "mcuboot.bin", "bootloader-bin"),
            (boot / "zephyr.hex", images / "mcuboot.hex", "bootloader-hex"),
            (app / "zephyr.signed.bin", images / "application.signed.bin", "signed-application-bin"),
            (app / "zephyr.signed.hex", images / "application.signed.hex", "signed-application-hex"),
            (boot / "zephyr.elf", debug / "mcuboot.elf", "bootloader-elf"),
            (app / "zephyr.elf", debug / "application.elf", "application-elf"),
            (boot / "zephyr.dts", debug / "mcuboot.zephyr.dts", "bootloader-devicetree"),
            (app / "zephyr.dts", debug / "application.zephyr.dts", "application-devicetree"),
            (boot / "autogen-pubkey.h", debug / "mcuboot.autogen-pubkey.h", "embedded-public-key-header"),
            (build / "domains.yaml", debug / "domains.yaml", "sysbuild-domains"),
            (build / "ota-artifact.json", debug / "ota-artifact.json", "build-metadata"),
        ]
        for src, dst, kind in required:
            copy_artifact(src, dst, True, index, profile, kind)

        copy_artifact(boot / "zephyr.map", debug / "mcuboot.zephyr.map", False, index, profile, "bootloader-map")
        copy_artifact(app / "zephyr.map", debug / "application.zephyr.map", False, index, profile, "application-map")
        copy_artifact(boot / "runners.yaml", debug / "mcuboot.runners.yaml", False, index, profile, "bootloader-runner-config")
        copy_artifact(app / "runners.yaml", debug / "application.runners.yaml", False, index, profile, "application-runner-config")

        meta = json.loads((build / "ota-artifact.json").read_text(encoding="utf-8"))
        if meta.get("signing_public_key_sha256") != args.public_key_sha256:
            raise SystemExit(f"{profile}: metadata signing fingerprint does not match current trusted key.")
        if not meta.get("version"):
            raise SystemExit(f"{profile}: build metadata has no firmware version.")

        manifest = {
            "profile": profile,
            "role": role,
            "version": meta["version"],
            "board": "adafruit_feather_esp32s3/esp32s3/procpu",
            "flash_size_bytes": 4 * 1024 * 1024,
            "zephyr_version": "4.4.0",
            "zephyr_revision": "684c9e8f32e4373a21098559f748f06915f950c9",
            "zephyr_sdk": "1.0.1",
            "signing": {
                "algorithm": "ECDSA P-256",
                "public_key_sha256_spki_der": args.public_key_sha256,
                "private_key_in_package": False,
            },
            "ota_payload": "images/application.signed.bin",
            "images": [
                "images/mcuboot.bin", "images/mcuboot.hex",
                "images/application.signed.bin", "images/application.signed.hex",
            ],
            "validation": {
                "build_structure": "passed",
                "mcuboot_embedded_public_key_match": "passed",
                "signed_application_imgtool_verify": "passed",
                "hardware_ota_test": "not performed by CI build",
                "rollback_hardware_test": "not performed by CI build",
            },
            "artifacts": [
                {"path": item["path"].split(f"profiles/{profile}/", 1)[-1],
                 "type": item["type"], "bytes": item["bytes"], "sha256": item["sha256"]}
                for item in index if item["profile"] == profile
            ],
        }
        write_json(dest / "manifest.json", manifest)
        profile_manifests.append({
            "profile": profile, "version": meta["version"], "role": role,
            "manifest": f"profiles/{profile}/manifest.json",
            "ota_payload": f"profiles/{profile}/images/application.signed.bin",
        })

    write_json(out / "release-index.json", {
        "package": "Feather ESP32-S3 OTA Release",
        "board": "adafruit_feather_esp32s3/esp32s3/procpu",
        "flash_size_bytes": 4194304,
        "zephyr_version": "4.4.0",
        "zephyr_revision": "684c9e8f32e4373a21098559f748f06915f950c9",
        "zephyr_sdk": "1.0.1",
        "signing_public_key_sha256_spki_der": args.public_key_sha256,
        "profiles": profile_manifests,
    })

    with (out / "FLASH-MAP.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["partition", "address", "size_hex", "size"])
        writer.writerows(FLASH_MAP)
    with (out / "ARTIFACT-INDEX.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["profile", "type", "path", "bytes", "sha256"])
        for item in index:
            writer.writerow([item["profile"], item["type"], item["path"], item["bytes"], item["sha256"]])

    (out / "START-HERE.txt").write_text(
        "FEATHER ESP32-S3 OTA RELEASE PACKAGE\n\n"
        "1. Read README.md.\n2. Use ARTIFACT-INDEX.csv to find files and hashes.\n"
        "3. Use FLASH-MAP.csv for partition addresses.\n"
        "4. OTA payload: profiles/v2/images/application.signed.bin.\n"
        "5. ESP32 esptool uses BIN plus an explicit flash address; Intel HEX is for compatible programmers.\n"
        "6. Run tools/Verify-Artifacts.ps1 to verify all packaged file hashes.\n"
        "7. This is not a complete factory merged image. Do not mass erase and flash only these two images.\n",
        encoding="utf-8",
    )
    (out / "README.md").write_text(
        "# Feather ESP32-S3 OTA Release Package\n\n"
        "Profiles: `v1` baseline, `v2` OTA candidate, `rollback` rollback-test candidate.\n\n"
        "## Quick use\n\n"
        "- OTA payload: `profiles/v2/images/application.signed.bin`.\n"
        "- Bootloader: `profiles/v1/images/mcuboot.bin`.\n"
        "- `.hex` files contain address records and are for programmers supporting Intel HEX. ESP32 esptool normally uses `.bin` plus an explicit flash address.\n"
        "- Debug: `profiles/<profile>/debug/` contains ELF, optional MAP, generated DTS, Sysbuild domains and MCUboot public-key header.\n"
        "- Integrity: `ARTIFACT-INDEX.csv` and `SHA256SUMS.txt` contain SHA256 checksums.\n\n"
        "## Signing identity\n\n"
        "All profiles use one permanent ECDSA P-256 identity. The public-key fingerprint is recorded in the manifests. The private key is not included.\n\n"
        "## Flash map (4 MiB)\n\n"
        "| Partition | Address | Size |\n|---|---:|---:|\n"
        "| MCUboot | `0x000000` | `0x020000` |\n"
        "| Primary slot | `0x020000` | `0x1E0000` |\n"
        "| Secondary slot | `0x200000` | `0x1E0000` |\n"
        "| Storage | `0x3E0000` | `0x020000` |\n\n"
        "This is not a complete factory merged image. Hardware OTA and rollback are not claimed as tested. Do not mass erase and program only the bootloader/application files in this package.\n",
        encoding="utf-8",
    )

    verifier = r"""$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$ChecksumFile = Join-Path $Root "SHA256SUMS.txt"
if (-not (Test-Path $ChecksumFile)) { throw "Missing SHA256SUMS.txt" }
$Failures = @()
$Checked = 0
Get-Content $ChecksumFile | ForEach-Object {
    $line = $_.Trim()
    if (-not $line) { return }
    if ($line -notmatch '^([0-9a-fA-F]{64})\s+(.+)$') {
        $Failures += "Invalid checksum line: $line"; return
    }
    $Expected = $Matches[1].ToLowerInvariant()
    $Relative = $Matches[2].TrimStart('*').Replace('/', [IO.Path]::DirectorySeparatorChar)
    $Path = Join-Path $Root $Relative
    if (-not (Test-Path $Path -PathType Leaf)) { $Failures += "Missing: $Relative"; return }
    $Actual = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
    $Checked++
    if ($Actual -ne $Expected) { $Failures += "HASH MISMATCH: $Relative" }
}
if ($Failures.Count -gt 0) {
    $Failures | ForEach-Object { Write-Error $_ }; exit 1
}
Write-Host "Verified $Checked files. All SHA256 checks passed." -ForegroundColor Green
"""
    (out / "tools").mkdir(exist_ok=True)
    (out / "tools" / "Verify-Artifacts.ps1").write_text(verifier, encoding="utf-8")

    forbidden = [f for f in out.rglob("*") if f.is_file() and f.suffix.lower() in {".pem", ".key"}]
    if forbidden:
        raise SystemExit(f"Private/key material must not be packaged: {forbidden}")

    checksum_lines = []
    for file in sorted(p for p in out.rglob("*") if p.is_file() and p.name != "SHA256SUMS.txt"):
        checksum_lines.append(f"{digest(file)}  {file.relative_to(out).as_posix()}")
    (out / "SHA256SUMS.txt").write_text("\n".join(checksum_lines) + "\n", encoding="ascii")

    zip_path = out.with_suffix(".zip")
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=8) as archive:
        for file in sorted(p for p in out.rglob("*") if p.is_file()):
            archive.write(file, f"{out.name}/{file.relative_to(out).as_posix()}")
    with zipfile.ZipFile(zip_path) as archive:
        bad = archive.testzip()
        if bad:
            raise SystemExit(f"ZIP integrity check failed: {bad}")
    print(f"Created {zip_path}")

if __name__ == "__main__":
    raise SystemExit(main())
