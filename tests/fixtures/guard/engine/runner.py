import subprocess

from engine import bootstrap


def run_tool(sandbox, argv):
    env = bootstrap.prepare(sandbox)
    return subprocess.run(argv, env=env, capture_output=True)


def run_unguarded(argv):
    return subprocess.run(argv, capture_output=True)
