"""Encrypted document storage on the local filesystem (mount a persistent disk in production)."""
import hashlib
import os
import secrets
from pathlib import Path

from app.config import get_settings
from app.security.crypto import decrypt_bytes, encrypt_bytes


def _root() -> Path:
    root = Path(get_settings().storage_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def save_encrypted(data: bytes, patient_id: int) -> tuple[str, str]:
    """Encrypt and store bytes. Returns (relative storage path, sha256 of plaintext)."""
    digest = hashlib.sha256(data).hexdigest()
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
    return decrypt_bytes(_resolve(rel).read_bytes())


def delete_file(rel: str) -> None:
    try:
        _resolve(rel).unlink(missing_ok=True)
    except ValueError:
        pass
