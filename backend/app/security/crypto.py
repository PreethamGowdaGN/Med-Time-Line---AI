"""At-rest encryption for uploaded documents (Fernet: AES-128-CBC + HMAC-SHA256)."""
from functools import lru_cache

from cryptography.fernet import Fernet

from app.config import get_settings


class EncryptionNotConfigured(RuntimeError):
    pass


@lru_cache
def _fernet() -> Fernet:
    key = get_settings().file_encryption_key
    if not key:
        raise EncryptionNotConfigured(
            "FILE_ENCRYPTION_KEY is not set. Generate one with: python scripts/generate_key.py"
        )
    return Fernet(key.encode())


def encrypt_bytes(data: bytes) -> bytes:
    return _fernet().encrypt(data)


def decrypt_bytes(token: bytes) -> bytes:
    return _fernet().decrypt(token)
