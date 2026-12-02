import hashlib

import httpx

from app import config
from app.services import storage


def test_supabase_storage_keeps_files_encrypted_and_uses_private_bucket(monkeypatch):
    settings = config.Settings(
        storage_backend="supabase",
        supabase_url="https://project.supabase.co",
        supabase_service_role_key="server-secret",
        supabase_storage_bucket="private-files",
    )
    monkeypatch.setattr(storage, "get_settings", lambda: settings)
    monkeypatch.setattr(storage, "encrypt_bytes", lambda data: b"encrypted:" + data)
    monkeypatch.setattr(
        storage,
        "decrypt_bytes",
        lambda data: data.removeprefix(b"encrypted:"),
    )

    requests = []

    def handle(request):
        requests.append(request)
        if request.method == "POST":
            assert request.content == b"encrypted:document"
            return httpx.Response(200, json={"Key": "stored"})
        if request.method == "GET":
            return httpx.Response(200, content=b"encrypted:document")
        return httpx.Response(200, json={"message": "deleted"})

    transport = httpx.MockTransport(handle)
    original_client = httpx.Client

    def mock_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    monkeypatch.setattr(storage.httpx, "Client", mock_client)

    path, digest = storage.save_encrypted(b"document", 12)

    assert path.startswith("supabase://patient_12/")
    assert digest == hashlib.sha256(b"document").hexdigest()
    assert storage.load_decrypted(path) == b"document"
    storage.delete_file(path)

    assert [request.method for request in requests] == ["POST", "GET", "DELETE"]
    assert all(request.url.host == "project.supabase.co" for request in requests)
    assert all("/private-files/" in request.url.path for request in requests)
    assert all(request.headers["authorization"] == "Bearer server-secret" for request in requests)
