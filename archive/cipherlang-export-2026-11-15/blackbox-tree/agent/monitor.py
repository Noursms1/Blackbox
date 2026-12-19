"""ProjectMonitor — read-only. No writes to watched sources."""
import subprocess
import pathlib
import time

class ProjectMonitor:
    def __init__(self, root: pathlib.Path):
        self.root = pathlib.Path(root).resolve()

    def _git(self, *args) -> str:
        try:
            out = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True, timeout=10)
            return out.stdout.strip()
        except Exception:
            return ""

    def head(self) -> str:
        return self._git("rev-parse", "HEAD")

    def status(self) -> list[str]:
        out = self._git("status", "--porcelain")
        return [l for l in out.splitlines() if l.strip()]

    def diff_names(self) -> list[str]:
        return [l for l in self._git("diff", "--name-only").splitlines() if l.strip()]

    def untracked(self) -> list[str]:
        return [l[3:] for l in self._git("status", "--porcelain").splitlines() if l.startswith("??")]

    def detect_changes(self, previous: dict) -> dict:
        cur = {"head": self.head(), "status": self.status(), "diff": self.diff_names(), "untracked": self.untracked()}
        # conflicts: files in both diff and untracked (should not overlap, but report if mapped)
        conflicts = sorted(set(cur["diff"]) & set(cur["untracked"]))
        return {"new": cur, "previous": previous, "conflicts": conflicts, "head_changed": cur["head"] != previous.get("head")}
