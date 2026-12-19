"""Phase-4 extraction quality: per-language Precision/Recall/F1 vs manual Ground Truth.

Methodology:
- Ground truth is hand-reviewed `tests/fixtures/quality/<lang>/expected.json`
  (`ground_truth` list + `negative` names that must NOT appear).
- Matching is by exact name (`name` in predicted list). Duplicates in prediction
  count as ONE hit (set semantics) but duplicates are separately flagged
  (dup rate) since they indicate a real extractor defect.
- Metrics are computed PER LANGUAGE and PER METHOD (TREE_SITTER vs REGEX) and
  NEVER pooled into a single "accuracy" number (pooling would hide the tier gap).
- Fortran GRID: lenient recall (see expected.json note) — missing PROGRAM name
  is recorded as a miss, not silently waived.

Raw per-fixture results are written to research/audits/phase-4/raw/quality.json
so every figure in extraction_quality_report.md is re-computable.
"""
import json
import unittest
from pathlib import Path

from blackbox.adapters import collect_facts

BASE = Path("tests/fixtures/quality")
LID = {"csharp": "csharp", "javascript": "javascript", "typescript": "typescript",
       "cpp": "cpp"}


def _score_pred(exp_names, pred_names):
    exp = set(exp_names)
    pred_set = set(pred_names)
    tp = len(exp & pred_set)
    fp = len(pred_set - exp)
    fn = len(exp - pred_set)
    dup = len(pred_names) - len(pred_set)
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "dup": dup,
            "precision": round(prec, 3), "recall": round(rec, 3), "f1": round(f1, 3)}


def run_quality_collection():
    rows = []
    for lang_dir in sorted(BASE.iterdir()):
        if not lang_dir.is_dir():
            continue
        exp_path = lang_dir / "expected.json"
        src = next((p for p in lang_dir.iterdir() if p.name.startswith("sample.")), None)
        if not exp_path.exists() or src is None:
            continue
        exp = json.loads(exp_path.read_text())
        lid = LID.get(lang_dir.name, lang_dir.name)
        f = collect_facts(str(src), lid, src.read_text(errors="ignore"))
        pred = [s.name for s in f.symbols]
        exp_names = [x["name"] for x in exp.get("ground_truth", [])]
        negatives = exp.get("negative", [])
        metrics = _score_pred(exp_names, pred)
        neg_ok = all(n not in pred for n in negatives)
        method = "TREE_SITTER" if f.parser_status == "OK" else ("REGEX" if f.parser_status == "FALLBACK" else f.parser_status)
        rows.append({"lang": lang_dir.name, "lid": lid, "src": str(src),
                     "method": method, "parser_status": f.parser_status,
                     "adapter_id": f.adapter_id, "pred": pred, "exp": exp_names,
                     "negatives": negatives, "neg_ok": neg_ok, **metrics})
    return rows


class QualityTests(unittest.TestCase):
    def test_ts_actually_used_for_8(self):
        """4.2 proof: all 8 modern langs use TREE_SITTER, never silent Regex."""
        from blackbox.adapters.base import ts_available as _ts
        if not all(_ts(l) for l in ("python", "javascript", "typescript", "php", "java", "c", "cpp", "csharp")):
            self.skipTest("tree-sitter grammars UNAVAILABLE on this host (8 modern langs required)")
        rows = run_quality_collection()
        by_lang = {r["lang"]: r for r in rows}
        for lang in ["python", "javascript", "typescript", "php", "java", "c", "cpp", "csharp"]:
            self.assertIn(lang, by_lang, f"missing fixture {lang}")
            self.assertEqual(by_lang[lang]["method"], "TREE_SITTER", lang)
            self.assertEqual(by_lang[lang]["parser_status"], "OK", lang)

    def test_regex_fallback_visible_for_legacy(self):
        rows = run_quality_collection()
        by_lang = {r["lang"]: r for r in rows}
        for lang in ["cobol", "vb6", "delphi", "fortran"]:
            self.assertEqual(by_lang[lang]["method"], "REGEX", lang)
            self.assertEqual(by_lang[lang]["parser_status"], "FALLBACK", lang)

    def test_quality_scores_written(self):
        from blackbox.adapters.base import ts_available as _ts
        if not all(_ts(l) for l in ("python", "javascript", "typescript", "php", "java", "c", "cpp", "csharp")):
            self.skipTest("tree-sitter grammars UNAVAILABLE (F1=1.0 requires TREE_SITTER)")
        rows = run_quality_collection()
        out = Path("research/audits/phase-4/raw/quality.json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rows, indent=2, ensure_ascii=False))
        # Headline expectations (Phase-4.1 fixes: TS abstract/interface + Fortran PROGRAM)
        by_lang = {r["lang"]: r for r in rows}
        # All tuned fixtures now pass (TS: Base/Shape via abstract/interface cls;
        # Fortran: GRID via PROGRAM pattern). Misses below were the failure cases.
        for lang in ["python", "cpp", "csharp", "java", "php", "c", "vb6", "cobol",
                     "typescript", "fortran", "delphi", "javascript"]:
            self.assertEqual(by_lang[lang]["f1"], 1.0, f"{lang}: {by_lang[lang]}")
        # negatives respected everywhere
        for r in rows:
            self.assertTrue(r["neg_ok"], r)


if __name__ == "__main__":
    unittest.main()
