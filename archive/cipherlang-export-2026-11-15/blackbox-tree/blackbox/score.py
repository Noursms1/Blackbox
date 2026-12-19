"""Modernization priority score per file: coupling, size, complexity, legacy weight."""
FAMILY_WEIGHT = {"legacy": 1.0, "modern": 0.55}
LANG_WEIGHT = {"cobol": 1.0, "vb6": 0.85, "asp": 0.7, "foxpro": 0.6,
               "delphi": 0.75, "powerbuilder": 0.7, "fortran": 0.65}


def score_files(files_scanned, fan):
    ranked = []
    for rel, info in files_scanned.items():
        lid = info["language"]
        s = info
        loc = s["metrics"]["code"]
        cplx = s["complexity"]
        coupling = fan.get(rel, {})
        cc = coupling["in"] + coupling["out"]
        fam = FAMILY_WEIGHT.get("legacy" if s["family"] == "legacy" else "modern", 0.5)
        lang_w = LANG_WEIGHT.get(lid, 0.5)
        # normalise into 0..~5 scoreboard
        size_p = min(1.0, loc / 600)
        cplx_p = min(1.0, cplx / 180)
        coupl_p = min(1.0, cc / 24)
        risk = (0.35 * coupl_p + 0.30 * size_p + 0.25 * cplx_p + 0.10 * fam) * lang_w * 4
        ranked.append({
            "path": rel, "language": lid, "score": round(risk, 2),
            "num_loc": loc, "complexity": cplx, "coupling": cc,
            "suggested_target": s["suggested_target"],
        })
    ranked.sort(key=lambda r: -r["score"])
    for i, r in enumerate(ranked, 1):
        r["rank"] = i
    return ranked
