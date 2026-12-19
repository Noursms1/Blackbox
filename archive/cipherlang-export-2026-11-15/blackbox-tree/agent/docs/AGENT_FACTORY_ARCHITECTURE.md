# AGENT_FACTORY_ARCHITECTURE
Factory lives inside agent/workspace/ only.
Tools: workspace/tools/<id>/{main.py, deps.json, manifest.json}
Run: subprocess cwd=tool/ (isolation, not OS sandbox). Export after owner approval.
