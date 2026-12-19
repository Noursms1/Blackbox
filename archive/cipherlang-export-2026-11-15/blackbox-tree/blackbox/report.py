"""Report generators: JSON (machine) + Markdown (human)."""
import json
from . import report_md  # single-purpose module keeps this file light


def write_outputs(result, out_json, out_md):
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    with open(out_md, "w", encoding="utf-8") as f:
        f.write(report_md.render(result))
