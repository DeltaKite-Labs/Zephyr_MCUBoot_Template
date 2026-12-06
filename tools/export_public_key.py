#!/usr/bin/env python3
"""Export a public-only PEM from the existing ECDSA P-256 private key."""
from __future__ import annotations
import argparse
import hashlib
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-key", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--force", action="store_true",
                        help="Allow replacing an existing public-key trust anchor")
    args = parser.parse_args()
    if args.output.exists() and not args.force:
        parser.error(f"{args.output} already exists; refusing to overwrite the trust anchor")
    key = serialization.load_pem_private_key(args.private_key.read_bytes(), password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(key.curve, ec.SECP256R1):
        parser.error("Expected an unencrypted ECDSA P-256 private key")
    public = key.public_key()
    pem = public.public_bytes(encoding=serialization.Encoding.PEM,
                              format=serialization.PublicFormat.SubjectPublicKeyInfo)
    der = public.public_bytes(encoding=serialization.Encoding.DER,
                              format=serialization.PublicFormat.SubjectPublicKeyInfo)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(pem)
    print(f"Public key written: {args.output}")
    print(f"SHA256 SPKI fingerprint: {hashlib.sha256(der).hexdigest()}")
    print("This file contains public material only; never copy the private key into the repository.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
