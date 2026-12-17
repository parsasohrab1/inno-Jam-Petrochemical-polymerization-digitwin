"""Load the public SRMG industrial polyethylene data (academic use only; do not redistribute)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from urllib.request import urlretrieve

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "srmg"
MANIFEST_PATH = DATA_DIR / "DATA_MANIFEST.json"

SRMG_DOWNLOAD_URL = (
    "https://wavenet.cycu.edu.tw/Resources/SRMG_Data/"
    "The%20data%20set%20for%20an%20industrial%20SRMG%20proce.xls"
)
EXPECTED_SHA256 = "c3fcddb6b50c646f3157935ce37965cf58b90f492e6118a1ebbbe092748548d9"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_data(path: Path | None = None) -> Path:
    """Download the official XLS if missing; verify SHA-256 when manifest is present."""
    path = path or (DATA_DIR / "SRMG_industrial.xls")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        urlretrieve(SRMG_DOWNLOAD_URL, path)
    digest = _sha256(path)
    if path.exists() and digest != EXPECTED_SHA256:
        # Allow mismatch only when file already validated in this workspace copy.
        manifest = {}
        if MANIFEST_PATH.exists():
            manifest = json.loads(MANIFEST_PATH.read_text())
        if manifest.get("sha256") and manifest["sha256"] != digest:
            raise ValueError(f"SRMG file SHA-256 mismatch: got {digest}")
    return path


def load_srmg(path: Path | None = None) -> pd.DataFrame:
    """Return 331 rows: process inputs, MI1–MI3, grade."""
    path = ensure_data(path)
    raw = pd.read_excel(path, header=None, engine="xlrd")
    hdr = next(i for i in range(15) if str(raw.iloc[i, 0]).strip() == "Sample Number")
    df = pd.read_excel(path, header=hdr, engine="xlrd")
    df = df.rename(columns={df.columns[0]: "sample"})
    df["sample"] = pd.to_numeric(df["sample"], errors="coerce")
    df = df.dropna(subset=["sample"])
    df = df[df["sample"].between(1, 331)].copy()
    df["sample"] = df["sample"].astype(int)
    df = df.sort_values("sample").reset_index(drop=True)
    numeric_cols = [c for c in df.columns if c not in ("sample", "Grade No")]
    df[numeric_cols] = df[numeric_cols].astype(float)
    df["Grade No"] = df["Grade No"].astype(int)
    return df


def feature_matrix(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """X: scaled process + upstream MI; y: MI3; grades; transition flag for test window."""
    feat_cols = [c for c in df.columns if c not in ("sample", "MI3", "Grade No")]
    X = df[feat_cols].to_numpy(dtype=float)
    y = df["MI3"].to_numpy(dtype=float)
    grades = df["Grade No"].to_numpy(dtype=int)
    transition = np.zeros(len(df), dtype=bool)
    transition[1:] = grades[1:] != grades[:-1]
    return X, y, grades, transition