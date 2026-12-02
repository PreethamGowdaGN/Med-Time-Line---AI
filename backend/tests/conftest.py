"""Test configuration.

Tests run against SQLite by default (fast, no server). Set TEST_DATABASE_URL to a PostgreSQL
URL to run the same suite against PostgreSQL. The NLP layer runs in lexicon mode so the suite
works offline; the BioBERT code path is exercised in test_biobert.py with locally built
token-classification models (and, optionally, the real checkpoints — see that file).
"""
import os
import sys
import tempfile
from pathlib import Path

from cryptography.fernet import Fernet

_TMP = tempfile.mkdtemp(prefix="medtimeline-test-")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_TMP}/test.db")
os.environ["STORAGE_DIR"] = f"{_TMP}/storage"
os.environ["FILE_ENCRYPTION_KEY"] = Fernet.generate_key().decode()
os.environ["NLP_MODE"] = "lexicon"
os.environ["DATE_ORDER"] = "DMY"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[2] / "sample_data"
HDR = {"X-Requested-With": "MedTimeline"}


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    from app.routers import auth

    auth._ATTEMPTS.clear()
    yield


def make_client() -> TestClient:
    c = TestClient(app)
    c.headers.update(HDR)
    return c


@pytest.fixture
def client() -> TestClient:
    return make_client()


def register(c: TestClient, email: str, name: str = "Test User", password: str = "Secur3Passw0rd"):
    r = c.post("/api/auth/register", json={"name": name, "email": email, "password": password})
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
def admin(client):
    register(client, "admin@example.org", "Admin")
    return client


@pytest.fixture
def patient(admin):
    r = admin.post("/api/patients", json={"internal_patient_code": "SYN-0001", "is_synthetic": True})
    assert r.status_code == 201, r.text
    return r.json()


def upload_samples(c: TestClient, patient_id: int, names=None):
    files = []
    for p in sorted(SAMPLES.glob("*.txt")):
        if names is None or p.name in names:
            files.append(("files", (p.name, p.read_bytes(), "text/plain")))
    r = c.post("/api/documents/upload", data={"patient_id": str(patient_id)}, files=files)
    assert r.status_code == 201, r.text
    return r.json()
