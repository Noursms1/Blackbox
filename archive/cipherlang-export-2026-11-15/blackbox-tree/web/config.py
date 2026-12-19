"""Central config from environment (never commit secrets)."""
import os
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent

class Config:
    APP_DIR = APP_DIR
    BB_ROOT = APP_DIR.parent
    ENVIRONMENT = os.environ.get("ENVIRONMENT", "development")  # development|production
    DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{APP_DIR / 'jobs.db'}")
    GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
    GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
    GOOGLE_REDIRECT_URI = os.environ.get("GOOGLE_REDIRECT_URI", "")
    SESSION_SECRET = os.environ.get("SESSION_SECRET", "")
    TOKEN_ENCRYPTION_KEY = os.environ.get("TOKEN_ENCRYPTION_KEY", "")
    AIMOVE_BASE_URL = os.environ.get("AIMOVE_BASE_URL", "http://127.0.0.1:4747")
    SOVEREIGN_BASE_URL = os.environ.get("SOVEREIGN_BASE_URL", "")  # filesystem integration by default
    BLACKBOX_ROOT = os.environ.get("BLACKBOX_ROOT", str(APP_DIR.parent))
    SOVEREIGN_ROOT = os.environ.get("SOVEREIGN_ROOT", "/root/sovereign")
    NEXUS_BASE_URL = os.environ.get("NEXUS_BASE_URL", "http://127.0.0.1:8000")
    BRIDGE_ROOT = os.environ.get("BRIDGE_ROOT", "/sdcard/sovereign-bridge")
    STORAGE_ROOT = Path(os.environ.get("STORAGE_ROOT", str(APP_DIR / "storage_root")))
    ALLOW_TEST_AUTH = os.environ.get("ALLOW_TEST_AUTH", "0") == "1"
    AUTH_REQUIRED = os.environ.get("AUTH_REQUIRED", "0") == "1"  # force login in prod
    SESSION_TTL_H = int(os.environ.get("SESSION_TTL_H", "24"))
    MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_BYTES", str(20 * 1024 * 1024)))

    @classmethod
    def google_configured(cls) -> bool:
        return bool(cls.GOOGLE_CLIENT_ID and cls.GOOGLE_CLIENT_SECRET and cls.GOOGLE_REDIRECT_URI)

    @classmethod
    def validate(cls) -> list[str]:
        errs = []
        if cls.ENVIRONMENT == "production":
            if not cls.AUTH_REQUIRED:
                errs.append("AUTH_REQUIRED=1 required in production")
            if not cls.GOOGLE_CLIENT_ID or not cls.GOOGLE_CLIENT_SECRET:
                errs.append("GOOGLE_CLIENT_ID/SECRET required in production")
            if not cls.SESSION_SECRET:
                errs.append("SESSION_SECRET required in production")
            if not cls.TOKEN_ENCRYPTION_KEY:
                errs.append("TOKEN_ENCRYPTION_KEY required in production")
        if cls.AUTH_REQUIRED and cls.ENVIRONMENT != "production":
            errs.append("AUTH_REQUIRED=1 requires ENVIRONMENT=production")
        return errs
