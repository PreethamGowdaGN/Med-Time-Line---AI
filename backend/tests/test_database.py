from sqlalchemy.pool import NullPool

from app import database


def test_vercel_engine_disables_psycopg_prepared_statements(monkeypatch):
    captured = {}

    def fake_create_engine(url, **kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setattr(database, "create_engine", fake_create_engine)

    database._make_engine("postgresql+psycopg://user:pass@localhost/db")

    assert captured["poolclass"] is NullPool
    assert captured["connect_args"] == {"prepare_threshold": None}
