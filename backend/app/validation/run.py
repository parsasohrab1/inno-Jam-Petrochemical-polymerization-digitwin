"""CLI: run the TRL-5 validation harness and store the evidence report.

    python -m app.validation.run [--quick] [--out PATH]

The report is written to ``<artifacts>/validation_report.json`` (read by the
dashboard) and, with ``--evidence``, also copied to ``docs/validation/`` so the
evidence is versioned together with the code.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path


def report_path(artifacts: Path | None = None) -> Path:
    from app.config import get_settings
    return (artifacts or get_settings().artifacts_dir) / "validation_report.json"


def evidence_path() -> Path:
    return Path(__file__).resolve().parents[3] / "docs" / "validation" / "validation_report.json"


def save_report(rep: dict, out: Path | None = None, evidence: bool = False) -> Path:
    out = out or report_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(rep, ensure_ascii=False, indent=2)
    out.write_text(text, encoding="utf-8")
    if evidence:
        ev = evidence_path()
        ev.parent.mkdir(parents=True, exist_ok=True)
        ev.write_text(text, encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Jam DT — TRL-5 validation harness")
    ap.add_argument("--quick", action="store_true", help="reduced sample sizes (~3 min)")
    ap.add_argument("--out", default=None, help="report path (default: artifacts dir)")
    ap.add_argument("--evidence", action="store_true", help="also write docs/validation/validation_report.json")
    args = ap.parse_args(argv)

    # isolate the run from the developer database
    tmp = tempfile.mkdtemp(prefix="jam_val_")
    os.environ.setdefault("DT_DATABASE_URL", f"sqlite:///{Path(tmp, 'val.db').as_posix()}")
    os.environ.setdefault("DT_SIMULATOR_ENABLED", "false")

    from app.db import init_db
    from app.validation.harness import Harness

    init_db()

    def progress(cid: str, i: int, n: int) -> None:
        print(f"  [{i:>2}] {cid}", flush=True)

    h = Harness(quick=args.quick, progress=progress)
    rep = h.run()
    out = save_report(rep, Path(args.out) if args.out else None, args.evidence)

    s = rep["summary"]
    print(f"\nvalidation: {s['passed']}/{s['checks']} checks passed "
          f"in {rep['meta']['duration_s']}s  ->  {out}")
    for c in rep["checks"]:
        mark = "PASS" if c["passed"] else "FAIL"
        v = "—" if c["value"] is None else c["value"]
        print(f"  {mark} {c['id']:<5} {c['metric'][:44]:<44} {v} {c['op']} {c['threshold']} {c['unit']}"
              + (f"   !! {c['error']}" if c["error"] else ""))
    return 0 if s["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
