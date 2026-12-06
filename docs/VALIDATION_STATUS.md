# Verification status

## Implemented static changes

- Pinned Zephyr v4.4.0 commit `684c9e8f32e4373a21098559f748f06915f950c9` and SDK 1.0.1 remain unchanged.
- The workflow requires `OTA_SIGNING_KEY_PEM`; no fallback or automatic key generation remains.
- The workflow validates an unencrypted ECDSA P-256 private key and compares its derived public key to `keys/ota-signing-public.pem`.
- Each build verifies the Sysbuild MCUboot and application key paths, compares the generated `autogen-pubkey.c` with `imgtool getpub`, and runs `imgtool verify` on the signed application.
- Signing material is stored under `RUNNER_TEMP` and removed by an `if: always()` cleanup step.
- Private key material is not included in the release package; only an explicit artifact allowlist is copied.
- App and MCUboot are configured to emit Intel HEX; Zephyr linker map outputs are collected when generated.

## Required user setup

- Add `keys/ota-signing-public.pem` exported from the exact private key that provisioned the existing MCUboot bootloader.
- Add that matching private PEM as repository secret `OTA_SIGNING_KEY_PEM`.
- Do not proceed if the original signing identity is unavailable or uncertain.

## Not yet performed

The authoring sandbox does not have the pinned Zephyr workspace, west, Zephyr SDK or Docker worker. Therefore these are not claimed as passed:
- Zephyr 4.4.0 Devicetree / Kconfig / CMake / compile / link;
- `autogen-pubkey.c` comparison on the actual worker;
- MCUboot `imgtool verify` on generated images;
- HEX/MAP generation on the actual runner;
- physical flashing, BLE OTA, rollback and power-failure tests.

These must be validated on the existing self-hosted worker and Adafruit Feather ESP32-S3 before release.
