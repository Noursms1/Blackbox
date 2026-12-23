import subprocess


def run_tool(tool_id, argv, scope_hosts=None):
    return subprocess.run([tool_id] + argv, check=False)
