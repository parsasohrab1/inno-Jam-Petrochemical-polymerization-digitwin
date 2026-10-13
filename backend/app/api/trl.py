"""Technology-readiness assessment, validation runs and ingestion status."""
from __future__ import annotations

import threading
import time

from fastapi import APIRouter, HTTPException

from app import trl
from app.services import ingest_runtime

router = APIRouter()

_state: dict = {"running": False, "quick": None, "progress": [], "started": None,
                "finished": None, "error": None, "passed": None, "failed": None}
_lock = threading.Lock()


def _run(quick: bool) -> None:
    try:
        from app.validation.harness import Harness
        from app.validation.run import save_report

        def prog(cid: str, i: int, n: int) -> None:
            _state["progress"].append({"id": cid, "i": i, "n": n, "t": time.time()})

        rep = Harness(quick=quick, progress=prog).run()
        # a quick (reduced-sample) run is a smoke test: it must not replace the official
        # full-run evidence the TRL level is computed from
        from app.validation.run import report_path
        out = report_path().with_name("validation_report_quick.json") if quick else None
        save_report(rep, out)
        _state.update(passed=rep["summary"]["passed"], failed=rep["summary"]["failed"], error=None)
    except Exception as exc:  # pragma: no cover
        _state["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        _state.update(running=False, finished=time.time())


@router.get("/trl")
def trl_assessment() -> dict:
    return trl.evaluate()


@router.post("/trl/validate")
def start_validation(quick: bool = True) -> dict:
    with _lock:
        if _state["running"]:
            raise HTTPException(409, "اعتبارسنجی در حال اجراست")
        _state.update(running=True, quick=quick, progress=[], started=time.time(), finished=None,
                      error=None, passed=None, failed=None)
    threading.Thread(target=_run, args=(quick,), daemon=True, name="trl-validation").start()
    return {"started": True, "quick": quick}


@router.get("/trl/validate/status")
def validation_status() -> dict:
    out = {k: v for k, v in _state.items() if k != "progress"}
    out["checks_done"] = len(_state["progress"])
    out["last_check"] = _state["progress"][-1]["id"] if _state["progress"] else None
    return out


@router.get("/ingestion/status")
def ingestion_status() -> dict:
    return ingest_runtime.status()
