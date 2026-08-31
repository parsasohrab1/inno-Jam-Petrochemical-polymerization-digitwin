"""IP-Vault: authenticated at-rest encryption for the protected IP zone.

Envelope: scrypt(passphrase) -> 256-bit key -> AES-256-GCM per file.
Ciphertext blobs (``*.enc``) are safe to commit; plaintext never is. The
passphrase is supplied out-of-band via ``DT_IPVAULT_KEY`` and is held only by
personnel authorised for invention disclosure JAM-DT-001.

This is compartmentalisation, not concealment: the blob files, this tool and the
loader are all in version control, and the platform states clearly at runtime
when the protected capability is loaded vs. disabled.
"""
from __future__ import annotations

import json
import os
import struct
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC = b"JAMDT1\x00"
_SCRYPT_N = 2**15
_SCRYPT_R = 8
_SCRYPT_P = 1
ENV_KEY = "DT_IPVAULT_KEY"


def _derive(passphrase: str, salt: bytes) -> bytes:
    kdf = Scrypt(salt=salt, length=32, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P)
    return kdf.derive(passphrase.encode("utf-8"))


def encrypt_bytes(plaintext: bytes, passphrase: str, aad: bytes = b"") -> bytes:
    salt = os.urandom(16)
    nonce = os.urandom(12)
    key = _derive(passphrase, salt)
    ct = AESGCM(key).encrypt(nonce, plaintext, aad)
    return MAGIC + struct.pack(">H", len(aad)) + aad + salt + nonce + ct


def decrypt_bytes(blob: bytes, passphrase: str) -> bytes:
    if blob[: len(MAGIC)] != MAGIC:
        raise ValueError("not an IP-Vault blob (bad magic)")
    off = len(MAGIC)
    (aad_len,) = struct.unpack(">H", blob[off : off + 2])
    off += 2
    aad = blob[off : off + aad_len]
    off += aad_len
    salt = blob[off : off + 16]
    nonce = blob[off + 16 : off + 28]
    ct = blob[off + 28 :]
    key = _derive(passphrase, salt)
    return AESGCM(key).decrypt(nonce, ct, aad)


def get_passphrase() -> str | None:
    val = os.environ.get(ENV_KEY)
    if val and val.strip():
        return val.strip()
    return None


def encrypt_tree(src_dir: Path, vault_dir: Path, passphrase: str) -> dict:
    vault_dir.mkdir(parents=True, exist_ok=True)
    manifest = {"files": []}
    for path in sorted(src_dir.glob("*.py")):
        if path.name == "__init__.py":
            continue
        data = path.read_bytes()
        blob = encrypt_bytes(data, passphrase, aad=path.name.encode())
        out = vault_dir / (path.name + ".enc")
        out.write_bytes(blob)
        manifest["files"].append({"name": path.name, "blob": out.name, "bytes": len(data)})
    (vault_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def decrypt_tree(vault_dir: Path, passphrase: str) -> dict[str, str]:
    manifest = json.loads((vault_dir / "manifest.json").read_text())
    out: dict[str, str] = {}
    for entry in manifest["files"]:
        blob = (vault_dir / entry["blob"]).read_bytes()
        out[entry["name"]] = decrypt_bytes(blob, passphrase).decode("utf-8")
    return out
