"""Fernet token encryption at rest. Key from TOKEN_ENCRYPTION_KEY."""
from cryptography.fernet import Fernet
from config import Config

_fernet = None

def _get_fernet():
    global _fernet
    if _fernet is not None:
        return _fernet
    key = (Config.TOKEN_ENCRYPTION_KEY or "").strip()
    if not key:
        if Config.ENVIRONMENT == "production":
            raise RuntimeError("TOKEN_ENCRYPTION_KEY missing (production fail-secure)")
        # ephemereal dev key: tokens will not survive restart; never store in git
        key = Fernet.generate_key().decode()
    _fernet = Fernet(key)
    return _fernet

def encrypt(plaintext: str) -> bytes:
    return _get_fernet().encrypt((plaintext or "").encode("utf-8"))

def decrypt(blob: bytes) -> str:
    return _get_fernet().decrypt(blob).decode("utf-8")
