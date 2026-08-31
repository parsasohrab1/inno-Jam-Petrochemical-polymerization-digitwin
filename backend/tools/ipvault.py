"""IP-Vault CLI - seal / unseal / status for the protected IP zone.

Usage (run from backend/, with DT_IPVAULT_KEY set for seal/unseal):

    python -m tools.ipvault status
    python -m tools.ipvault seal        # _src/*.py  -> _vault/*.py.enc  (+ manifest)
    python -m tools.ipvault unseal      # _vault/*.py.enc -> _src/*.py   (authoring)
    python -m tools.ipvault verify      # decrypt in memory, check it imports

Only `seal` output (the .enc blobs + manifest.json) is committed. `_src/` is
git-ignored.
"""
from __future__ import annotations

import sys
from pathlib import Path

from app.security.ipvault import ENV_KEY, decrypt_tree, encrypt_tree, get_passphrase

_PKG = Path(__file__).resolve().parent.parent / "app" / "proprietary"
_SRC = _PKG / "_src"
_VAULT = _PKG / "_vault"


def _need_key() -> str:
    key = get_passphrase()
    if not key:
        sys.exit(f"error: set {ENV_KEY} in the environment first")
    return key


def cmd_status() -> None:
    from app import proprietary

    st = proprietary.status()
    print(f"proprietary IP zone: available={st['available']} source={st['source']}")
    if st["load_error"]:
        print(f"  note: {st['load_error']}")
    print(f"  _src/ present : {_SRC.exists()}")
    print(f"  _vault/ sealed: {(_VAULT / 'manifest.json').exists()}")
    print(f"  {ENV_KEY} set : {get_passphrase() is not None}")


def cmd_seal() -> None:
    key = _need_key()
    if not _SRC.exists():
        sys.exit("error: no _src/ to seal")
    manifest = encrypt_tree(_SRC, _VAULT, key)
    print(f"sealed {len(manifest['files'])} file(s) -> {_VAULT}")
    for f in manifest["files"]:
        print(f"  {f['name']} ({f['bytes']} B) -> {f['blob']}")


def cmd_unseal() -> None:
    key = _need_key()
    sources = decrypt_tree(_VAULT, key)
    _SRC.mkdir(parents=True, exist_ok=True)
    for name, text in sources.items():
        (_SRC / name).write_text(text, encoding="utf-8")
    print(f"unsealed {len(sources)} file(s) -> {_SRC}")


def cmd_verify() -> None:
    key = _need_key()
    sources = decrypt_tree(_VAULT, key)
    for name, text in sources.items():
        compile(text, name, "exec")
    print(f"ok: {len(sources)} file(s) decrypt and compile")


def main(argv: list[str]) -> None:
    cmds = {"status": cmd_status, "seal": cmd_seal, "unseal": cmd_unseal, "verify": cmd_verify}
    if len(argv) != 1 or argv[0] not in cmds:
        sys.exit(f"usage: python -m tools.ipvault [{'|'.join(cmds)}]")
    cmds[argv[0]]()


if __name__ == "__main__":
    main(sys.argv[1:])
