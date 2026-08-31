import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="dt_test_")
os.environ.setdefault("DT_SIMULATOR_ENABLED", "false")
os.environ.setdefault("DT_MODEL_TRAIN_SAMPLES", "160")
os.environ.setdefault("DT_ARTIFACTS_DIR", os.path.join(_TMP, "artifacts"))
os.environ.setdefault("DT_DATABASE_URL", f"sqlite:///{os.path.join(_TMP, 'dt_test.db')}")

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c
