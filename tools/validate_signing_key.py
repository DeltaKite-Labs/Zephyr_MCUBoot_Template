#!/usr/bin/env python3
"""Validate a stable MCUboot ECDSA P-256 private key against a committed public trust anchor."""
from __future__ import annotations
import argparse
import hashlib
import sys
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

def fail(message: str) -> int:
    print(f"ERROR: {message}", file=sys.stderr)
    return 1

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", type=Path, help="Unencrypted ECDSA P-256 private PEM")
    parser.add_argument("--trusted-public-key", type=Path, required=True,
                        help="Committed public PEM representing the provisioned MCUboot identity")
    parser.add_argument("--public-output", type=Path, required=True,
                        help="Temporary path for the derived public PEM")
    parser.add_argument("--fingerprint-output", type=Path, required=True,
                        help="Temporary path for the SHA-256 SPKI fingerprint")
    args = parser.parse_args()
    try:
        private_key = serialization.load_pem_private_key(args.key.read_bytes(), password=None)
    except (OSError, ValueError, TypeError) as exc:
        return fail(f"Invalid or encrypted PEM private key ({type(exc).__name__}).")
    if not isinstance(private_key, ec.EllipticCurvePrivateKey):
        return fail("Signing key must be an EC private key.")
    if not isinstance(private_key.curve, ec.SECP256R1):
        return fail(f"Expected ECDSA P-256/secp256r1, got {private_key.curve.name}.")
    try:
        trusted = serialization.load_pem_public_key(args.trusted_public_key.read_bytes())
    except (OSError, ValueError, TypeError) as exc:
        return fail(f"Cannot read trusted public key ({type(exc).__name__}).")
    derived = private_key.public_key()
    if not isinstance(trusted, ec.EllipticCurvePublicKey):
        return fail("Trusted public key is not an EC public key.")
    if not isinstance(trusted.curve, ec.SECP256R1):
        return fail("Trusted public key is not ECDSA P-256.")
    if derived.public_numbers() != trusted.public_numbers():
        return fail("Signing private key does NOT match keys/ota-signing-public.pem. Refusing to sign; key rotation is not automatic.")
    public_pem = derived.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    public_der = derived.public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    fingerprint = hashlib.sha256(public_der).hexdigest()
    args.public_output.parent.mkdir(parents=True, exist_ok=True)
    args.public_output.write_bytes(public_pem)
    args.fingerprint_output.parent.mkdir(parents=True, exist_ok=True)
    args.fingerprint_output.write_text(fingerprint + "\n", encoding="ascii")
    print("Signing key validated: unencrypted ECDSA P-256.")
    print("Trusted public-key identity: MATCH.")
    print(f"Public-key SHA256 (SPKI DER): {fingerprint}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
