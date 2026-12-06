#!/usr/bin/env python3
"""Convert an existing ECDSA P-256 PEM to an unencrypted PKCS#8 PEM without changing the keypair."""
from __future__ import annotations
import argparse
import getpass
import sys
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Existing private PEM")
    parser.add_argument("--output", required=True, type=Path, help="New unencrypted private PEM")
    parser.add_argument("--force", action="store_true", help="Allow replacing an existing output file")
    args = parser.parse_args()

    if not args.input.is_file():
        parser.error(f"Input private key not found: {args.input}")
    if args.input.resolve() == args.output.resolve():
        parser.error("Input and output must be different files; preserve the original key.")
    if args.output.exists() and not args.force:
        parser.error(f"Output already exists: {args.output}; use --force only after verifying it.")

    data = args.input.read_bytes()
    try:
        key = serialization.load_pem_private_key(data, password=None)
    except (TypeError, ValueError):
        password = getpass.getpass("Existing private-key password: ")
        try:
            key = serialization.load_pem_private_key(data, password=password.encode("utf-8"))
        except (TypeError, ValueError) as exc:
            parser.error(f"Cannot decrypt the supplied private key ({type(exc).__name__}).")

    if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(key.curve, ec.SECP256R1):
        parser.error("Expected an ECDSA P-256 private key. No output was written.")

    output = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(output)
    try:
        args.output.chmod(0o600)
    except OSError:
        pass
    print(f"Unencrypted ECDSA P-256 key written to: {args.output}")
    print("The mathematical keypair is unchanged. Keep this file private and do not commit it.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
