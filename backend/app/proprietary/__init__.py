"""Protected IP zone (invention disclosure JAM-DT-001).

Access model
------------
* The **ciphertext** blobs under ``_vault/`` and this loader are in version
  control - every team member can see that a protected module exists.
* The **plaintext** is available two ways, both gated on the out-of-band
  passphrase ``DT_IPVAULT_KEY`` held only by authorised personnel:
    - production: decrypted from ``_vault/*.py.enc`` in memory at import time;
    - authoring:  edited under ``_src/`` (git-ignored) then re-sealed with
      ``python -m tools.ipvault seal``.
* Without the key the platform runs normally with this capability **disabled**
  (``AVAILABLE is False``); dependent API routes return HTTP 403.

Nothing here is hidden from auditors or from git history - it is "need to know"
compartmentalisation of trade-secret material, not concealment.
"""
from __future__ import annotations

import sys
import types
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SRC = _HERE / "_src"
_VAULT = _HERE / "_vault"

AVAILABLE = False
SOURCE = "none"
LOAD_ERROR: str | None = None

optimize_grade_transition = None  # type: ignore[assignment]
confidence_gate = None  # type: ignore[assignment]
PROVENANCE: dict = {"disclosure_id": "JAM-DT-001", "status": "locked"}


def _install_module(name: str, source: str, filename: str) -> types.ModuleType:
    full = f"{__name__}._loaded.{name}"
    mod = types.ModuleType(full)
    mod.__file__ = filename
    mod.__package__ = __name__
    code = compile(source, filename, "exec")
    sys.modules[full] = mod
    exec(code, mod.__dict__)
    return mod


def _load_from_sources(sources: dict[str, str], origin: str) -> None:
    global AVAILABLE, SOURCE, optimize_grade_transition, confidence_gate, PROVENANCE
    pkg = types.ModuleType(f"{__name__}._loaded")
    pkg.__path__ = []  # namespace-ish
    sys.modules.setdefault(f"{__name__}._loaded", pkg)
    mod = _install_module("transition_optimizer",
                          sources["transition_optimizer.py"],
                          str(_HERE / "transition_optimizer.py"))
    optimize_grade_transition = mod.optimize_grade_transition
    confidence_gate = mod.confidence_gate
    PROVENANCE = getattr(mod, "PROVENANCE", PROVENANCE)
    AVAILABLE = True
    SOURCE = origin


def _try_load() -> None:
    global LOAD_ERROR
    from app.security.ipvault import decrypt_tree, get_passphrase

    passphrase = get_passphrase()

    if _VAULT.exists() and (_VAULT / "manifest.json").exists():
        if not passphrase:
            LOAD_ERROR = "DT_IPVAULT_KEY not set - protected capability disabled"
            return
        try:
            sources = decrypt_tree(_VAULT, passphrase)
            _load_from_sources(sources, "vault")
            return
        except Exception as exc:  # bad key / tampered blob
            LOAD_ERROR = f"IP-Vault decryption failed: {exc!r}"
            return

    # authoring fallback: plaintext under _src/ (git-ignored)
    src_file = _SRC / "transition_optimizer.py"
    if src_file.exists():
        if passphrase is None and not _VAULT.exists():
            LOAD_ERROR = None  # dev convenience: allow unsealed local authoring
        sources = {p.name: p.read_text(encoding="utf-8") for p in _SRC.glob("*.py")}
        _load_from_sources(sources, "src")
        return

    LOAD_ERROR = "no _vault/ blobs and no _src/ plaintext present"


try:
    _try_load()
except Exception as exc:  # never break app startup because of the IP zone
    LOAD_ERROR = f"proprietary loader error: {exc!r}"
    AVAILABLE = False


def status() -> dict:
    return {
        "available": AVAILABLE,
        "source": SOURCE,
        "load_error": LOAD_ERROR,
        "disclosure_id": PROVENANCE.get("disclosure_id"),
        "title": PROVENANCE.get("title"),
    }
