# Blackbox — 홍От التحليل الهندسي وتحديث الأنظمة القديمة

**Original scope (preserve):**
> BLACKBOX — الهدف: بناء منصة هندسية لتحليل الأنظمة والمكتبات البرمجية القديمة، وفهمها، وربطها
> باللغات الحديثة، وتحديثها مع الحفاظ على سلوكها الأصلي.
> سنبدأ تجارياً من مصر والسعودية والإمارات، ثم نتوسع عالمياً.

## ما الذي يفعله (MVP)
أداة CLI تُحلل أي مشروع برمجي قديم وتنتج تقارير:

1. **كشف اللغات** — حسب الامتدادات + بصمات المحتوى (COBOL، VB6، ASP، Delphi/Pascal،
   FoxPro، Fortran، C/C++، C#، Java، PHP، Python، JS/TS).
2. **مقاييس** — أسطر كود/تعليقات/فارغة، تعقيد مبدئي، عدد الإجراءات، حجم متوسط الإجراء.
3. **استخراج البنية** — إجراءات/دوال/وحدات مع مواقع النطاق، ومكالمات وأدوات استيراد.
4. **خريطة التبعيات** — مستوى الملف والدالة (JSON + Graphviz DOT).
5. **درجة أولوية التحديث** — ترتيب الوحدات حسب المخاطر/القيمة، مع اقتراح اللغة الهدف.

### طلب التشغيل
```bash
python3 -m blackbox scan samples/demo -o out/
python3 -m blackbox scan samples/demo -o out/ --strict          # TIER_A only (ثمان ملفات legacy ستُحظر، تُحفَظ STRICT_BLOCKED)
python3 -m blackbox scan samples/demo -o out/ --timeout 15    # عزل subprocess لملف علّق (timeout حقيقي)
```
النتائج في `out/blackbox-report.json` و`out/blackbox-report.md` و`out/depends.dot`.
كل صف/حافة يحمل `extraction_method` + `provenance_tier` (unmeasured provenance، لا قياس دقة) + `parser_status`.

## المعمارية الحالية (IR + provenance)
`detector → adapters.collect_facts (tree-sitter أو Regex fallback) → IR (blackbox/ir.py)
→ cli.scan (strict/timeout عزل) → graph (legacy shape) → score → report`
كل نتيجة تحمل `provenance_tier` (TIER_A/B/C) و`parser_status` (FALLBACK/STRICT_BLOCKED/…). الأحرف الصاعدة `TIER_*` تسميات مُصدر غير مقاسة — لا توجد Ground Truth، ولا يُقرأ الرقم as confidence.
لا تُنفَّذ Graph/لغات جديدة قبل Paper 03.

## التحقق الميداني (Termux — الحقيقي الخائف)
`scripts/termux_validate.py` hardened (anti-spoof متعدد الأدلة؛ NO PASS قبل Evidence).
النتائج السابقة (مرحلة 4.3): 46/46. نتائج phase-4.4.2: 64/64 (أداة + edge provenance).
شغّل على الهاتف: `python3 scripts/termux_validate.py` (داخل Termux) → ينتج `research/audits/phase-4.4/raw/device_*.json` أو `NOT PERFORMED` بصدق.

## المستهدفات للمنطقة (أول جولة تجارية)
- مصر: أنظمة VB6/ASP/FoxPro في الشركات الصغيرة والمتوسطة، وصيغ قديمة في خزائن الحكومات.
- السعودية/الإمارات: COBOL/Mainframe في البنوك، وDelphi/PowerBuilder في المقاطع الخاصة.
- التحوّى الافتراضي: PHP/Laravel للأنظمة الخفيفة، Java/C# للمؤسسي، Python للتحليل والعلوم، TS للواجهات.

See docs/ROADMAP.md و docs/MARKET.md و docs/ARCHITECTURE.md.
