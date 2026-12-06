# Zephyr MCUboot Template — Feather ESP32-S3 OTA lab

Target: Adafruit Feather ESP32-S3, 4 MiB flash / 2 MiB PSRAM, GPIO13 LED, USB serial console. External RAM allocation is not enabled by this lab. Zephyr v4.4.0 (commit `684c9e8f32e4373a21098559f748f06915f950c9`), SDK 1.0.1.

## GitHub Actions

1. Give this private repository access to the existing organization runner with label `zephyr-builder`.
2. Copy this project into the repository and commit, including `.github/workflows/build.yml`.
3. Open Actions → Feather S3 Zephyr OTA build → Run workflow.
4. Download `feather-s3-ota-lab` after all three builds and structural checks pass.

The workflow uses `zephyr-cache run` with a pinned commit and Espressif blobs enabled. No worker rebuild or source cache purge is required for the overlay fix.

For repeatable lab signing, set the repository Actions secret `OTA_SIGNING_KEY_PEM` to the contents of your existing ECDSA P-256 private lab key. Never commit the key. Without the secret, CI generates one temporary key shared by v1, v2 and rollback in that run only; firmware from later runs will not necessarily be accepted by a previously flashed bootloader. Do not use lab keys in production. Local builds still use `keys/lab-ecdsa.pem` or the `OTA_SIGNING_KEY` path.

## Local build inside configured worker

From a checkout available inside the worker:

```bash
export ZEPHYR_ESPRESSIF_BLOBS=1
zephyr-cache run 684c9e8f32e4373a21098559f748f06915f950c9 -- bash -c 'for p in v1 v2 rollback; do bash /absolute/path/to/project/tools/build.sh "$p" || exit; done'
```

Replace the example path with the actual checkout path. Use the same signing key for all three profiles. Build output stays in `build-v1`, `build-v2`, `build-rollback` in the checkout.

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
