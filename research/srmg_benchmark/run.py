#!/usr/bin/env python3
"""Reproduce Table 1 metrics on public SRMG data (maturity level 5 evidence)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .data_io import MANIFEST_PATH, SRMG_DOWNLOAD_URL, ensure_data, load_srmg, feature_matrix
from .evaluate import block_bootstrap_rmse_diff, metrics, rolling_eval

OUT = Path(__file__).resolve().parents[2] / "research" / "srmg_benchmark" / "outputs"
RESULTS_PATH = OUT / "results.json"


def main() -> dict:
    path = ensure_data()
    if not MANIFEST_PATH.exists():
        MANIFEST_PATH.write_text(
            json.dumps(
                {
                    "name": "SRMG industrial sequential-reactor multi-grade polyethylene",
                    "source": "Chung Yuan Christian University (Liu, Gao & Chen, 2013)",
                    "url": SRMG_DOWNLOAD_URL,
                    "citation": "Liu, Y., Gao, Z. and Chen, J. (2013) Chem. Eng. Sci. 102, 602–612",
                    "licence": "Academic research only; do not redistribute the file",
                    "local_file": str(path.relative_to(path.parents[2])),
                    "sha256": __import__("hashlib").sha256(path.read_bytes()).hexdigest(),
                },
                indent=2,
            )
            + "\n"
        )

    df = load_srmg(path)
    X, y, grades, transition = feature_matrix(df)
    ev = rolling_eval(X, y, grades, transition, test_start=166)

    out_methods = {}
    base = ev.preds["last_lab_same_grade"]
    for name, pred in ev.preds.items():
        m_all = metrics(ev.y_true, pred)
        steady = ~ev.transition_mask
        m_steady = metrics(ev.y_true[steady], pred[steady])
        m_trans = metrics(ev.y_true[ev.transition_mask], pred[ev.transition_mask])
        row = {
            "rmse_all": m_all["rmse"],
            "r2_all": m_all["r2"],
            "mape_all": m_all["mape"],
            "rmse_steady": m_steady["rmse"],
            "rmse_transition": m_trans["rmse"],
        }
        if name not in ("last_lab_same_grade", "last_lab_any_grade"):
            lo, hi = block_bootstrap_rmse_diff(ev.y_true, pred, base)
            row["rmse_diff_vs_baseline_ci95"] = [lo, hi]
        out_methods[name] = row

    payload = {
        "study": "srmg_melt_index_soft_sensor_baseline_benchmark",
        "maturity_level": 5,
        "dataset": {
            "n_samples": int(len(df)),
            "n_test": int(len(ev.y_true)),
            "n_transition_test": int(ev.transition_mask.sum()),
            "mi3_mean": float(df["MI3"].mean()),
            "mi3_std": float(df["MI3"].std()),
            "grades": {str(int(k)): int(v) for k, v in df["Grade No"].value_counts().sort_index().items()},
            "manifest": str(MANIFEST_PATH.relative_to(path.parents[2])),
        },
        "evaluation": {
            "protocol": "rolling-origin one-step-ahead; train 1..t-1 predict MI3 at t",
            "test_range_samples": "166-331",
            "inputs": "scaled process variables reactors 1-3 plus MI1 MI2 (not MI3)",
            "models": "ridge (13 alphas CV), random forest 100 trees, JIT k=10 inverse-distance weighted mean",
            "baseline": "last laboratory MI3 of same grade",
            "bootstrap": "moving block size 5, 5000 resamples for RMSE difference vs baseline",
        },
        "mutex": {
            "production_process": "Fortuna debutanizer / SRU SO2 only — no PE melt-index in that pack",
        },
        "methods": out_methods,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps(payload["methods"], indent=2))
    return payload


if __name__ == "__main__":
    main()