from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import make_client, register


def test_first_user_is_admin_then_professional(client):
    assert register(client, "a@example.org")["role"] == "admin"
    other = make_client()
    assert register(other, "b@example.org")["role"] == "professional"


def test_password_is_hashed(client):
    from sqlalchemy import select

    from app.database import SessionLocal
    from app.models import User

    register(client, "a@example.org", password="Secur3Passw0rd")
    with SessionLocal() as db:
        u = db.scalar(select(User))
        assert u.password_hash.startswith("$argon2id$")
        assert "Secur3Passw0rd" not in u.password_hash


def test_login_logout_me(client):
    register(client, "a@example.org")
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    r = client.post("/api/auth/login", json={"email": "a@example.org", "password": "Secur3Passw0rd"})
    assert r.status_code == 200
    assert client.get("/api/auth/me").json()["email"] == "a@example.org"


def test_session_cookie_is_httponly(client):
    r = client.post("/api/auth/register", json={"name": "Al", "email": "a@example.org", "password": "Secur3Passw0rd"})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_wrong_password_and_validation(client):
    register(client, "a@example.org")
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"email": "a@example.org", "password": "nope"}).status_code == 401
    assert client.post("/api/auth/register", json={"name": "B", "email": "b@example.org", "password": "short"}).status_code == 422
    assert client.post("/api/auth/register", json={"name": "B", "email": "b@example.org", "password": "onlyletterslong"}).status_code == 422
    assert client.post("/api/auth/register", json={"name": "Bo", "email": "a@example.org", "password": "Secur3Passw0rd"}).status_code == 409


def test_login_throttle(client):
    register(client, "a@example.org")
    codes = [client.post("/api/auth/login", json={"email": "a@example.org", "password": "bad"}).status_code for _ in range(11)]
    assert codes[-1] == 429


def test_csrf_header_required_for_mutations():
    raw = TestClient(app)
    r = raw.post("/api/auth/register", json={"name": "Al", "email": "a@example.org", "password": "Secur3Passw0rd"})
    assert r.status_code == 403


def test_protected_routes_require_auth(client):
    for path in ["/api/patients", "/api/documents", "/api/dashboard", "/api/events"]:
        assert client.get(path).status_code == 401


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/health/ready").json()["database"] == "up"
