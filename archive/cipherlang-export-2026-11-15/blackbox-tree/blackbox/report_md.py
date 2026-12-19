"""Markdown renderer for scan results."""


def render(result):
    s = result["summary"]

    def tr(cells):
        return "| " + " | ".join(str(c) for c in cells) + " |"

    lines = [
        "# BLACKBOX — تقرير التحليل الهندسي",
        f"**الجذر المستهدف:** `{result['root']}`",
        f"**تاريخ الفحص (UTC):** {result['generated_utc']}",
        "",
        "## ملخص",
        tr(["مقياس", "قيمة"]),
        tr(["-", "-"]),
        tr(["ملفات", s["n_files"]]),
        tr(["أسطر كود فعلي", s["loc_code"]]),
        tr(["إجراءات/دوال/وحدات", s["n_symbols"]]),
        tr(["لغات", ", ".join(s["languages"])]),
        tr(["نسبة الـ legacy %", s["legacy_pct"]]),
        tr(["مجموع مؤشر التعقيد", s["total_complexity"]]),
        tr(["حسب استخراج (غير مقاس)", ", ".join(f"{k}={v}" for k, v in s.get("by_extraction_method", {}).items()) or "-"]),
        tr(["حالة المحلل", ", ".join(f"{k}={v}" for k, v in s.get("by_parser_status", {}).items()) or "-"]),
        "",
        "> **ملاحظة provenance (C1):** الطبقات TIER_A (TREE_SITTER) و TIER_B (REGEX) تسميات مُصدر غير مقاسة — لا توجد Ground Truth ولا Precision/Recall. ليست قياسات دقة.",
        "",
        "## الهيكل العام (توزيع اللغات)",
    ]
    for lang, cnt in s["per_language_top"].items():
        lines.append(f"- **{lang}**: {cnt} ملف")

    lines += [
        "",
        "## أولوية التحديث (درجة مخاطرة هندسية — ليست قياس دقة)",
        "",
        tr(["صف", "ملف", "لغة", "استخراج", "طبقة (غير مقاس)", "LOC", "تعقيد", "ارتباط", "درجة", "الهدف"]),
        tr(["-", "-", "-", "-", "-", "-", "-", "-", "-", "-"]),
    ]
    for r in result["ranked"][:40]:
        fv = result["files"].get(r["path"], {})
        lines.append(tr([r["rank"], f"`{r['path']}`", r["language"],
                         fv.get("extraction_method", "-"), fv.get("provenance_tier", "-"),
                         r["num_loc"], r["complexity"], r["coupling"], r["score"],
                         ", ".join(r["suggested_target"])]))

    lines += ["", "## أخطاء المحلل / fallback (لا يُخفى)", ""]
    any_err = False
    for rel, fv in sorted(result["files"].items()):
        if fv.get("parser_status") != "OK" or fv.get("parser_errors"):
            any_err = True
            lines.append(f"- `{rel}` status={fv.get('parser_status')} adapter={fv.get('adapter_id')}")
            for e in (fv.get("parser_errors") or []):
                lines.append(f"  - error[{e.get('kind')}]: {e.get('cause')}")
            for n in (fv.get("notes") or []):
                if "fallback" in n.lower():
                    lines.append(f"  - note: {n}")
    if not any_err:
        lines.append("- none (all files OK)")

    lines += ["", "## تبعيات الملفات", ""]
    for src, tgts in sorted(result["file_edges"].items()):
        for t in tgts:
            lines.append(f"- `{src}` → `{t}`")

    lines += ["", "## مكالمات عبر الوحدات (إجراء → إجراء)", ""]
    for e in result["sym_edges"]:
        src_file, src_sym = e["from"]
        for tgt in e["to"]:
            lines.append(f"- `{src_file}:{src_sym}` → `{tgt[0]}:{tgt[1]}`")
    if result["sym_edges"]:
        lines.append("")
        lines.append("> مطابقة بالاسم (heuristic) في MVP؛ التدقيق الدلالي عبر AST في المرحلة 1.")

    lines += [
        "",
        "---",
        "> خطة ما بعد MVP موجودة في `docs/ROADMAP.md`، وخطة التوسّع التجاري في `docs/MARKET.md`.",
    ]
    return "\n".join(lines)
