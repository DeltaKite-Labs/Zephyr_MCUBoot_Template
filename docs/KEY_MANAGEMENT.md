# MCUboot signing-key lifecycle

## Permanent signing identity

- GitHub Actions secret: `OTA_SIGNING_KEY_PEM` (private, unencrypted ECDSA P-256 PEM).
- Version-controlled trust anchor: `keys/ota-signing-public.pem` (public-only PEM).
- The trust anchor must be exported from the exact private key that was used to provision the MCUboot bootloader already installed on the lab devices.
- The workflow compares the private key's derived public key with the committed trust anchor and fails on any mismatch.
- No fallback key generation is permitted in CI or `tools/build.sh`.

## Prepare the trust anchor once

On Windows, install the Python cryptography package if needed:

```powershell
py -m pip install cryptography
```

If the existing private PEM is encrypted, convert it without changing the keypair (OpenSSL is not required):

```powershell
py -m pip install cryptography
py tools/convert_private_key.py `
  --input C:\secure\path\old-key.pem `
  --output C:\secure\path\lab-ecdsa.pem
```

The helper prompts for the old password and writes an unencrypted PKCS#8 PEM. It refuses to overwrite the output unless explicitly forced. Keep both private files secure and never commit either one.

Export the public-only PEM from the existing private key:

```powershell
py tools/export_public_key.py `
  --private-key C:\secure\path\lab-ecdsa.pem `
  --output keys\ota-signing-public.pem
```

Commit only the public file. Add that matching private PEM to the GitHub repository secret `OTA_SIGNING_KEY_PEM`:

Repository → Settings → Secrets and variables → Actions → New repository secret.

Do not upload the private key to Git source control, release artifacts, Docker image layers, or the Zephyr source-cache volume.

## CI flow

1. The workflow receives the private PEM only in the signing-key validation step.
2. It writes the PEM with restrictive permissions to a job-specific directory under `RUNNER_TEMP`.
3. OpenSSL validates the PEM and P-256 curve.
4. The derived public key is compared byte-for-byte (DER SubjectPublicKeyInfo) with the committed trust anchor.
5. Only file paths and the public-key fingerprint are exported through `GITHUB_ENV`; private-key contents are not.
6. `tools/build.sh` passes the temporary key path to Sysbuild for application signing and MCUboot public-key generation.
7. `tools/verify_bootloader_key.py` checks that MCUboot and application `.config` files point at the validated key, compares `autogen-pubkey.c` with `imgtool getpub`, and runs `imgtool verify` on the signed application.
8. The release packager copies an explicit allowlist of BIN, HEX, ELF, MAP, Devicetree and metadata files. It never copies PEM/private-key files.
9. An `if: always()` cleanup step removes the temporary signing directory, including after failed builds.

The private key is not stored in the Docker image or Zephyr source-cache volume. The generated MCUboot header contains public-key material only. CMake metadata may retain the temporary key path, but not the private-key contents; the runner workspace is separate from the Zephyr source cache.

## What CI can and cannot prove

CI proves that the bootloader produced by this build embeds the public key derived from the current secret and that the application image verifies with that key.

CI cannot independently inspect a physical board's already-programmed bootloader. The committed trust anchor must therefore be created from the exact key used when that bootloader was originally provisioned. Retain the original bootloader build/release manifest and public-key fingerprint, or perform controlled readback/hardware validation.

If the original key is unavailable or its identity is uncertain, stop OTA releases. Do not replace it with a newly generated key and assume existing devices will accept the update.

## Key rotation is a separate release

The normal build workflow never generates or rotates keys. Changing `OTA_SIGNING_KEY_PEM` without updating the committed public trust anchor causes CI to fail.

A key rotation requires a separately reviewed migration plan:
1. Generate and escrow the new private key offline.
2. Plan how deployed bootloaders will learn to trust the new public key (for example, a transition bootloader trusting both keys, if the current MCUboot configuration and device-update path support it).
3. Build, provision and validate the transition bootloader on representative hardware.
4. Migrate devices and confirm recovery paths.
5. Only then update the GitHub secret and committed public trust anchor in an approved release.
6. Retire the old key only after fleet migration and recovery strategy are complete.

Do not treat changing a GitHub secret as a key-rotation procedure.
