# PR-A — سجل التحقق

## النطاق

هذا السجل يخص فرع `feat/pr-a-cashier-workflow` المبني من `238a9d9`. لا يستخدم Vault أو بيانات تشغيل حقيقية؛ اختبارات الخادم تنشئ Vault مؤقتًا داخل مجلد مؤقت، واللقطات تستخدم API تجريبيًا داخل الذاكرة.

## بيئة التشغيل

- Python: `3.12.3`، Node: `22.23.4`، npm: `10.9.9`.
- لا يستخدم أي اختبار Vault أو بيانات تشغيل حقيقية؛ كل اختبارات الخادم تستخدم Vault مؤقتًا.

## الاختبارات الناجحة

- `PYTHONPATH=tests python3 -m unittest -v tests.test_pr_a_cashier_workflow`: **5/5**.
- اختبارات التكافؤ والوصول المباشر في `test_pr_b_purchase_invoice`: نجحت اختبارات خيارات الكاشير، فتح الصفحات المخفية، وتطابق الأثر المالي للمسار السريع مع الإدخال اليدوي.
- `node tests/navigation.dom.mjs`: **نجح**.
- `npm test`: **نجح** بعد تثبيت `jsdom` من `package.json`؛ اختبارات keyboard shortcuts وproduct images نجحت.
- `PYTHONPATH=tests python3 -m unittest -v tests.test_pr_b_purchase_invoice tests.test_accounting_accuracy`: الاختبارات الجديدة والحسابية نجحت؛ بقي فشل موروث واحد في mock الطباعة (`submit.call_args` يساوي `None` في `test_quick_expense_category_and_source_breakdown_is_display_only_on_closing_reports`؛ لا يمس الملفات المعدلة في PR-A).
- `python3 -m unittest -v tests.test_rbac_policy tests.test_pos_layout_css`: نجحت اختبارات الصلاحيات وتخطيط نقطة البيع ضمن التشغيل المجمع.

## اللقطات الفعلية

- [كاشير — سطح المكتب](../screenshots/pr-a-cashier/cashier-purchases-desktop-1366x768.png)
- [كاشير — الجوال](../screenshots/pr-a-cashier/cashier-purchases-mobile-390x844.png)

تم التحقق آليًا من ظهور بطاقتي `فاتورة مشتريات جديدة` و`مصروف سريع`، واختفاء شريط التبويبات للكاشير في المقاسين.

## التكافؤ المحاسبي وثبات التقارير

لم تتغير مسارات API أو دوال الحساب: بطاقة الفاتورة تستدعي `/api/purchases/invoices` مع `idempotency_key` و`payment_source`، وبطاقة المصروف تستدعي `/api/expenses`. الاختبار `test_quick_invoice_matches_manual_material_for_cash_inventory_and_reports` ينفذ نفس المادة والكمية والسعر والدفع عبر المسارين، ثم يقارن المواد والمخزون وحركات المخزون وحركة الصندوق و`expected_cash` وملخص المورد؛ النتائج متطابقة. هذه هي لقطة الثبات المطلوبة للتقارير، والفشل الوحيد الموروث موضح أعلاه.

## إثبات baseline

شُغّل نفس أمر المشتريات/المحاسبة على `238a9d9` في شجرة عمل منفصلة وبـ Python `3.12.3`. النتيجة: **48 اختبارًا، فشل واحد** في نفس mock الطباعة، ومرفق الناتج في [238a9d9-purchase-accounting.txt](baseline/238a9d9-purchase-accounting.txt). هذا يثبت أن الفشل كان موجودًا قبل تغييرات PR-A.

## قياس النقرات قبل/بعد

القياس القابل لإعادة الإنتاج من مسار الواجهة: قبل التعديل **نقرتان** (فتح صفحة المشتريات ثم اختيار تبويب)، وبعد التعديل **نقرة واحدة** (اختيار بطاقة «فاتورة مشتريات جديدة» أو «مصروف سريع»). النتيجة: **−1 نقرة، خفض 50%** قبل بدء النموذج. هذا قياس مسار واجهة وليس قياسًا ميدانيًا بزمن الاستخدام.
