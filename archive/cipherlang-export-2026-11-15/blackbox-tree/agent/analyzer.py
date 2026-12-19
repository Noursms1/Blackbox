"""analyze — architecture snapshot (read-only)."""
import pathlib
import hashlib

def _hash_tree(root: pathlib.Path, max_files: int = 500) -> dict:
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts:
            try:
                out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()[:512*1024]).hexdigest()[:12]
                if len(out) >= max_files:
                    break
            except Exception:
                pass
    return out

def analyze(root: pathlib.Path) -> dict:
    root = pathlib.Path(root)
    files = _hash_tree(root)
    # duplicate basenames (potential drift)
    names = [pathlib.Path(k).name for k in files]
    dups = sorted({n for n in names if names.count(n) > 1})
    return {"file_count": len(files), "sha": files, "duplicate_basenames": dups, "root": str(root)}
