from app.config import Settings


def test_storage_defaults_to_supabase_on_vercel(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("STORAGE_BACKEND", raising=False)

    assert Settings(_env_file=None).storage_backend == "supabase"


def test_explicit_storage_backend_overrides_vercel_default(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("STORAGE_BACKEND", "local")

    assert Settings(_env_file=None).storage_backend == "local"


def test_storage_defaults_to_local_outside_vercel(monkeypatch):
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("STORAGE_BACKEND", raising=False)

    assert Settings(_env_file=None).storage_backend == "local"
