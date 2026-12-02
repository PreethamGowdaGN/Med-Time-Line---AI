"""Encrypted document storage on local disk or a private Supabase bucket."""
import hashlib
import os
import secrets
from pathlib import Path
from urllib.parse import quote

import httpx
from app.config import get_settings
from app.security.crypto import decrypt_bytes, encrypt_bytes


def _supabase_object_url(storage_path: str) -> tuple[str, dict[str, str]]:
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_service_role_key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required for Supabase storage")
    if not storage_path.startswith("supabase://"):
        raise ValueError("Invalid Supabase storage path")
    object_key = storage_path[len("supabase://"):]
    parts = object_key.split("/")
    if not object_key or any(part in {"", ".", ".."} for part in parts):
        raise ValueError("Invalid Supabase storage path")
    url = (
        f"{settings.supabase_url.rstrip('/')}/storage/v1/object/"
        f"{quote(settings.supabase_storage_bucket, safe='')}/{quote(object_key, safe='/')}"
    )
    headers = {
        "apikey": settings.supabase_service_role_key,
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
    }
    return url, headers


def _request_supabase(method: str, storage_path: str, data: bytes | None = None) -> bytes:
    url, headers = _supabase_object_url(storage_path)
    if data is not None:
        headers["Content-Type"] = "application/octet-stream"
        headers["x-upsert"] = "false"
    with httpx.Client(timeout=60) as client:
        response = client.request(method, url, headers=headers, content=data)
    response.raise_for_status()
    return response.content


def _root() -> Path:
    root = Path(get_settings().storage_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def save_encrypted(data: bytes, patient_id: int) -> tuple[str, str]:
    """Encrypt and store bytes. Returns (relative storage path, sha256 of plaintext)."""
    digest = hashlib.sha256(data).hexdigest()
    if get_settings().storage_backend == "supabase":
        rel = f"supabase://patient_{patient_id}/{secrets.token_hex(16)}.bin"
        _request_supabase("POST", rel, encrypt_bytes(data))
        return rel, digest
    rel = Path(f"patient_{patient_id}") / f"{secrets.token_hex(16)}.bin"  # no user-controlled names
    path = _root() / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encrypt_bytes(data))
    os.chmod(path, 0o600)
    return str(rel), digest


def _resolve(rel: str) -> Path:
    path = (_root() / rel).resolve()
    if _root() not in path.parents:
        raise ValueError("Invalid storage path")
    return path


def load_decrypted(rel: str) -> bytes:
    if rel.startswith("supabase://"):
        return decrypt_bytes(_request_supabase("GET", rel))
    return decrypt_bytes(_resolve(rel).read_bytes())


def delete_file(rel: str) -> None:
    if rel.startswith("supabase://"):
        _request_supabase("DELETE", rel)
        return
    try:
        _resolve(rel).unlink(missing_ok=True)
    except ValueError:
        pass
