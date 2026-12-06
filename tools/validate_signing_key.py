#!/usr/bin/env python3
"""Validate an MCUboot ECDSA P-256 signing key without printing key material."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", type=Path, help="Path to an unencrypted PEM private key")
    args = parser.parse_args()

    if not args.key.is_file():
        print(f"ERROR: signing key file does not exist: {args.key}", file=sys.stderr)
        return 2

    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec
    except ImportError as exc:
        print(f"ERROR: Python 'cryptography' package is unavailable: {exc}", file=sys.stderr)
        return 2

    try:
        key_data = args.key.read_bytes()
        key = serialization.load_pem_private_key(key_data, password=None)
    except (OSError, ValueError, TypeError) as exc:
        print(
            "ERROR: invalid or encrypted PEM private key. Supply the complete, "
            "unencrypted ECDSA P-256 private key (not a public key or Base64 text).",
            file=sys.stderr,
        )
        print(f"Details: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    if not isinstance(key, ec.EllipticCurvePrivateKey):
        print("ERROR: signing key must be an EC private key, not RSA/Ed25519/public key.", file=sys.stderr)
        return 1
    if not isinstance(key.curve, ec.SECP256R1):
        print(
            f"ERROR: expected ECDSA P-256 (secp256r1), got {key.curve.name}.",
            file=sys.stderr,
        )
        return 1

    print("Signing key validated: unencrypted ECDSA P-256 private key.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
