import os

SOURCE = '''# installed per run
import os
_scope = os.environ.get("SCOPE", "").strip()
if _scope:
    import guard
    guard.install()
'''


def prepare(sandbox):
    path = os.path.join(sandbox, "sitecustomize.py")
    with open(path, "w", encoding="utf-8") as stream:
        stream.write(SOURCE)
    return {"PYTHONPATH": sandbox}
