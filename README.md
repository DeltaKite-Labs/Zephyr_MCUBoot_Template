# Zephyr MCUboot Template — Feather ESP32-S3 OTA lab

Target: Adafruit Feather ESP32-S3, 4 MiB flash / 2 MiB PSRAM, GPIO13 LED, USB serial console. External RAM allocation is not enabled by this lab. Zephyr v4.4.0 (commit `684c9e8f32e4373a21098559f748f06915f950c9`), SDK 1.0.1.

## GitHub Actions

1. Give this private repository access to the existing organization runner with label `zephyr-builder`.
2. Add the exact existing private key to Repository → Settings → Secrets and variables → Actions as `OTA_SIGNING_KEY_PEM`.
3. If the existing PEM is encrypted, first convert it without changing the keypair using `tools/convert_private_key.py`. Then export the public-only half to `keys/ota-signing-public.pem` using `tools/export_public_key.py` and commit only that public file.
4. Open Actions → Feather S3 Zephyr OTA build → Run workflow.
5. Download `feather-s3-ota-release-package` after all three profiles build and signing-key checks pass.

The workflow requires the permanent private key. It never generates a fallback key. It checks the secret against the committed public trust anchor, verifies that MCUboot embeds the matching public key, verifies each signed application with `imgtool`, and removes the temporary key directory in an `if: always()` cleanup step.

The private key is written only under `RUNNER_TEMP`; it is not copied into the Docker image or Zephyr source-cache volume. The generated MCUboot header contains public material only. The release packager copies an explicit artifact allowlist and excludes PEM files.

See `docs/KEY_MANAGEMENT.md` for permanent key lifecycle, trust-anchor setup and the separate key-rotation process.

## Flash layout (shared by both images)

| Region | Offset | Size |
|---|---:|---:|
| MCUboot | 0x000000 | 0x020000 |
| Primary | 0x020000 | 0x1E0000 |
| Secondary | 0x200000 | 0x1E0000 |
| Storage | 0x3E0000 | 0x020000 |

`app/boards/flash4m.dtsi` is shared by the application and MCUboot overlays. Fixed partitions use offsets relative to flash; the invalid three-cell `ranges` property was removed. The layout is unchanged from the supplied project.

## Provision and test

After a successful build, use the v1 Sysbuild flash configuration (`west flash -d build-v1` on a machine with the matching build environment and physical board). Flashing overwrites the existing firmware; preserve any existing data and bootloader you need before proceeding. Use generated runner configuration rather than guessing flash addresses. For OTA upload use only the signed application from v2 or rollback, not the MCUboot binary. Do not flash later profiles directly when testing rollback. Use artifacts from the same signing-key set.

v1: 1.0.0 / 500 ms LED toggle. v2: 1.1.0 / 150 ms. rollback: 1.2.0 / deliberately refuses trial confirmation. BLE advertising and authenticated SMP design are unchanged.

See `docs/TEST_PLAN.md` for hardware acceptance and `docs/VALIDATION_STATUS.md` for actual verification limits. This is a lab template, not a production-qualified firmware release.

### Permanent signing-key setup

If your original private PEM is encrypted, convert it first without changing the keypair. This helper works on Windows and does not require OpenSSL:

```powershell
py -m pip install cryptography
py tools/convert_private_key.py `
  --input C:\secure\path\old-key.pem `
  --output C:\secure\path\lab-ecdsa.pem
```

It prompts for the existing password and writes an unencrypted PKCS#8 PEM. If the original key is already unencrypted, skip this conversion.

Create one repository secret:

- Name: `OTA_SIGNING_KEY_PEM`
- Value: the complete, unencrypted ECDSA P-256 private PEM, including the BEGIN and END lines.

Use the exact private key that provisioned the MCUboot bootloader already installed on the devices. Do not generate a replacement key to fix a CI failure.

Also commit the corresponding public-only PEM as `keys/ota-signing-public.pem`. On Windows, export it from the existing private key with:

```powershell
py -m pip install cryptography
py tools/export_public_key.py `
  --private-key C:\secure\path\lab-ecdsa.pem `
  --output keys\ota-signing-public.pem
```

Only the public PEM is committed. The private PEM is stored in GitHub Secrets and written temporarily under `RUNNER_TEMP` during the job. CI validates that both halves match, checks the public key generated into MCUboot, and removes the temporary key directory even when the build fails.

See `docs/KEY_MANAGEMENT.md` for the full lifecycle and controlled key-rotation policy.

## Release package

CI creates one organized ZIP with `v1`, `v2`, and `rollback` profiles. Each profile includes MCUboot `.bin` and `.hex`, signed application `.bin` and `.hex`, application and bootloader `.elf`, linker `.map` files when generated, generated Devicetree, and a manifest containing SHA256 and the signing public-key fingerprint.

The signed application `.bin` is the OTA payload. The `.hex` files are for programmers that support Intel HEX; ESP32 esptool normally uses BIN plus an explicit flash address. The release ZIP is not a complete factory merged image.
