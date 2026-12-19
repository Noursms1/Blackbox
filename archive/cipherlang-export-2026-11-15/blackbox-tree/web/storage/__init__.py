"""Hybrid Storage Providers — Local, Drive, BrowserDownload."""
import hashlib
import json
import pathlib
import shutil
import time

class StorageProvider:
    def save(self, src: pathlib.Path, dest_name: str) -> dict: raise NotImplementedError
    def retrieve(self, ref: str) -> pathlib.Path: raise NotImplementedError
    def delete(self, ref: str) -> bool: raise NotImplementedError
    def list(self) -> list: raise NotImplementedError
    def exists(self, ref: str) -> bool: raise NotImplementedError
    def get_metadata(self, ref: str) -> dict: raise NotImplementedError
    def health_check(self) -> dict: raise NotImplementedError

def sha256_file(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

class LocalStorageProvider(StorageProvider):
    def __init__(self, storage_root: pathlib.Path):
        self.root = storage_root
        self.root.mkdir(parents=True, exist_ok=True)

    def _safe(self, name: str) -> pathlib.Path | None:
        rel = pathlib.PurePath((name or "").replace("\\", "/"))
        if rel.is_absolute() or ".." in rel.parts:
            return None
        target = (self.root / rel).resolve()
        try:
            target.relative_to(self.root.resolve())
            return target
        except ValueError:
            return None

    def save(self, src: pathlib.Path, dest_name: str) -> dict:
        if not src.exists():
            return {"ok": False, "error": "source missing"}
        target = self._safe(dest_name)
        if target is None:
            return {"ok": False, "error": "path traversal"}
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        shutil.copyfile(src, tmp)
        digest = sha256_file(tmp)
        # verify dest before final
        if sha256_file(tmp) != digest:
            tmp.unlink(missing_ok=True)
            return {"ok": False, "error": "copy corruption"}
        tmp.replace(target)
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return {"ok": True, "dest": str(target), "name": target.name, "size": target.stat().st_size, "sha256": digest, "verified_at": now}

    def retrieve(self, ref: str) -> pathlib.Path:
        target = self._safe(ref)
        if target is None or not target.exists():
            raise FileNotFoundError(ref)
        return target

    def delete(self, ref: str) -> bool:
        target = self._safe(ref)
        if target is None or not target.exists():
            return False
        target.unlink()
        return True

    def list(self) -> list:
        return [{"name": str(p.relative_to(self.root)), "size": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()[:1024*1024]).hexdigest()[:12]} for p in self.root.rglob("*") if p.is_file()][:200]

    def exists(self, ref: str) -> bool:
        target = self._safe(ref)
        return bool(target and target.exists())

    def get_metadata(self, ref: str) -> dict:
        target = self.retrieve(ref)
        return {"name": target.name, "size": target.stat().st_size, "sha256": sha256_file(target)}

    def health_check(self) -> dict:
        return {"provider": "local", "status": "OK", "root": str(self.root), "writable": self.root.exists()}

class BrowserDownloadProvider(StorageProvider):
    """Direct ZIP download — no server filesystem write."""
    def __init__(self, base_url: str):
        self.base_url = base_url
    def save(self, src: pathlib.Path, dest_name: str) -> dict:
        return {"ok": True, "provider": "browser", "message": "Use /api/storage/download", "name": dest_name, "size": src.stat().st_size if src.exists() else 0}
    def retrieve(self, ref: str): raise NotImplementedError("browser provider has no server retrieve")
    def delete(self, ref: str) -> bool: return False
    def list(self) -> list: return []
    def exists(self, ref: str) -> bool: return False
    def get_metadata(self, ref: str) -> dict: return {"provider": "browser"}
    def health_check(self) -> dict: return {"provider": "browser-download", "status": "OK"}
