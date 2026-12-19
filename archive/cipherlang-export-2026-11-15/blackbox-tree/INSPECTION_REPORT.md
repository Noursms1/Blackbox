# INSPECTION_REPORT.md — فحص ما قبل المرحلة 1 (نواة المشروع)
بتاريخ 2026-11-06 — قِبل كتابة أي كود جديد.

## الحالة الفعلية
| عنصر | الحالة |
|---|---|
| Git | نظيف — 2 commits: `c46c3e9 First commit` + `76d5257 MVP` |
| Python | 3.12.3 |
| الاختبارات | 6 اختبارات، النتيجة: **OK** (بدون تعديل) |
| سكان سهل demo | 8 ملفات، 164 LOC، 21 وحدة، 6 لغات، 100% legacy — نجاح |
| الملفات موجودة | blackbox/{languages,metrics,extract,graph,score,report,report_md,cli}.py، tests/test_blackbox.py، samples/demo، docs/{ROADMAP,MARKET,ARCHITECTURE}.md |

## فحص البيئة (Dependencies)
| الحزمة | الحالة | قرار |
|---|---|---|
| tree-sitter runtime | ✅ متاح (0.26.0) داخل .venv | تُعتبر المحرك الأساسي للغات المدعومة AST |
| tree_sitter_python/javascript/typescript/php/java/c/cpp/c_sharp | ✅ كلها مثبتة | 9 لغات AST حالية |
| grammars لغات قديمة (cobol/vb6/delphi/foxpro/fortran) | ❌ لا تُتَّاح حزم نشر رسمية ثابتة | تبقى Legacy على محرك Regex (fallback معلوم بوضوح) |
| FastAPI / uvicorn / pydantic / multipart | ✅ مثبتة داخل .venv | واجهة ويب + API جزء من المرحلة 1 |

## قيود الواقع (وهي مطلوبة في تعريف المهمة)
1. Regex ≠ AST: الاستخراج بالـ AST لغات حديثة ذو ثقة أكبر (0.95) من Regex legacy (0.60).
2. AST غير مسموح بكتابة كلمات لغات لا يوجد لها parser موثوق؛ لا نعانها بنتائج وهمية.
3. عدم تنفيذ أي كود المشروع المفحوص حماية أمنية مطلقة.

## خطة المرحلة 1 (خطة العمل)
1. **adapters/**: `BaseAdapter` + `ASTAdapter` (لـ 9 لغات) + `RegexAdapter` (legacy) — مصدر نتيجة + ثقة.
2. **graph.py**: توسيع العلاقات بمصدرها ودرجة الثقة + كشف الدورات + External Gates + تصدير JSON/DOT/**HTML Interactive**.
3. **metrics.py / extract.py**: حجم الدالة + إشارات الاعتماد العام + احتمالات الأعراض الجانبية؛ لا نسمي تقديرات كقياس دقيق.
4. **compatibility/**: تحليل واجهة (COBOL PIC / أنواع البيانات / تواريخ وترميز) + اقتراح برامج توافق + API Contracts.
5. **migration/**: تحديد صعوبة التحويل + المخاطر + قائمة مراجعة بشرية + الاعتماديات.
6. **behavioral/**: إطار موازنة سلوك بعد تنقل حريته: Golden Tests + Decimal + Date + Encoding.
7. **server/**: FastAPI + SQLite + رفع ZIP آمن (حدود + Zip Slip/Path traversal ممنوع).
8. واجهة ويب: 11 شاشة، Arabic RTL/LTR، Dark/Light، Chart.js.
9. اختبارات شاملة لكل ميزة.

## الطريقة للتثبيت (Termux / البيئة)
```bash
python3 -m venv .venv
.venv/bin/pip install tree-sitter tree_sitter_python tree_sitter_javascript tree_sitter_typescript tree_sitter_php tree_sitter_java tree_sitter_c tree_sitter_cpp tree_sitter_c_sharp fastapi uvicorn python-multipart
```
(تم توثيقها في docs/INSTALL_TERMUX.md)
