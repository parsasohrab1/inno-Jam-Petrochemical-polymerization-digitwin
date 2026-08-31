"""IP-Vault crypto + protected-module loader tests."""
from pathlib import Path

import pytest

from app.security.ipvault import decrypt_bytes, decrypt_tree, encrypt_bytes


def test_encrypt_decrypt_roundtrip():
    pt = b"invention JAM-DT-001 -- secret coefficients"
    blob = encrypt_bytes(pt, "correct horse battery staple", aad=b"file.py")
    assert blob != pt
    assert decrypt_bytes(blob, "correct horse battery staple") == pt


def test_wrong_passphrase_fails_authentication():
    from cryptography.exceptions import InvalidTag

    blob = encrypt_bytes(b"x" * 32, "right-key")
    with pytest.raises(InvalidTag):
        decrypt_bytes(blob, "wrong-key")


def test_sealed_vault_present_and_committed():
    import app.proprietary as prop

    vault = Path(prop.__file__).resolve().parent / "_vault"
    assert (vault / "manifest.json").exists(), "run: python -m tools.ipvault seal"
    assert list(vault.glob("*.py.enc"))


def test_loader_reports_consistent_status():
    import app.proprietary as prop

    st = prop.status()
    assert st["disclosure_id"] == "JAM-DT-001"
    assert isinstance(st["available"], bool)
    if not st["available"]:
        assert st["load_error"] is not None
    else:
        assert prop.optimize_grade_transition is not None


def test_vault_decrypts_with_env_key():
    """If DT_IPVAULT_KEY is set (authorised dev), the sealed source must decrypt."""
    import os

    import app.proprietary as prop

    key = os.environ.get("DT_IPVAULT_KEY")
    if not key:
        pytest.skip("DT_IPVAULT_KEY not set in this environment")
    vault = Path(prop.__file__).resolve().parent / "_vault"
    sources = decrypt_tree(vault, key)
    assert "transition_optimizer.py" in sources
    compile(sources["transition_optimizer.py"], "transition_optimizer.py", "exec")
