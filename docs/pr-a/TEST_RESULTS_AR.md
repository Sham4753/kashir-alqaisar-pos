# PR-A — سجل التحقق

## النطاق

هذا السجل يخص فرع `feat/pr-a-cashier-workflow` المبني من `238a9d9`. لا يستخدم Vault أو بيانات تشغيل حقيقية؛ اختبارات الخادم تنشئ Vault مؤقتًا داخل مجلد مؤقت، واللقطات تستخدم API تجريبيًا داخل الذاكرة.

## بيئة التشغيل

- Python: `3.12.3`، Node: `22.23.4`، npm: `10.9.9`.
- لا يستخدم أي اختبار Vault أو بيانات تشغيل حقيقية؛ كل اختبارات الخادم تستخدم Vault مؤقتًا.

## الاختبارات الناجحة

- `PYTHONPATH=tests python3 -m unittest discover -s tests -p 'test_*.py' -q`: **413 اختبارًا ناجحًا، 3 متخطاة** على Python `3.12.3`.
- `PYTHONPATH=tests python3 -m unittest -v tests.test_pr_a_cashier_workflow tests.test_pr_b_purchase_invoice tests.test_security_and_print tests.test_rbac_policy`: نجحت جميع الاختبارات المستهدفة، بما فيها فتح `mobile.html` للكاشير، حجب المسارات الإدارية، وخيارات آخر مورد.
- اختبارات حدود الصلاحيات وحماية النطاق: **16 اختبارًا ناجحًا، 3 متخطاة**.
- `node tests/navigation.dom.mjs`: **نجح**.
- `npm test`: **نجح**؛ اختبارات keyboard shortcuts وproduct images نجحت.
- `python3 -m py_compile app/permissions.py app/server.py` و`node --check app/navigation.js`: **نجحا**.

## اللقطات الفعلية

- [كاشير — سطح المكتب](../screenshots/pr-a-cashier/cashier-purchases-desktop-1366x768.png)
- [كاشير — الجوال](../screenshots/pr-a-cashier/cashier-purchases-mobile-390x844.png)

تم التحقق آليًا من ظهور بطاقتي `فاتورة مشتريات جديدة` و`مصروف سريع`، واختفاء شريط التبويبات للكاشير في المقاسين.

## التكافؤ المحاسبي وثبات التقارير

لم تتغير مسارات API أو دوال الحساب: بطاقة الفاتورة تستدعي `/api/purchases/invoices` مع `idempotency_key` و`payment_source`، وبطاقة المصروف تستدعي `/api/expenses`. الاختبار `test_quick_invoice_matches_manual_material_for_cash_inventory_and_reports` ينفذ نفس المادة والكمية والسعر والدفع عبر المسارين، ثم يقارن المواد والمخزون وحركات المخزون وحركة الصندوق و`expected_cash` وملخص المورد؛ النتائج متطابقة. هذه هي لقطة الثبات المطلوبة للتقارير، والفشل الوحيد الموروث موضح أعلاه.

## إثبات baseline

شُغّل نفس أمر المشتريات/المحاسبة على `238a9d9` في شجرة عمل منفصلة وبـ Python `3.12.3`. النتيجة: **48 اختبارًا، فشل واحد** في نفس mock الطباعة، ومرفق الناتج في [238a9d9-purchase-accounting.txt](baseline/238a9d9-purchase-accounting.txt). هذا يثبت أن الفشل كان موجودًا قبل تغييرات PR-A.

## قياس النقرات قبل/بعد

القياس القابل لإعادة الإنتاج لمسار كامل:

- فاتورة مشتريات: قبل **11** نقرة، وبعد **8** (−3، خفض **27.27%**) بفضل تعبئة الوحدة والسعر والمورد والدفع النقدي تلقائيًا.
- مصروف سريع: قبل **8** نقرات، وبعد **7** (−1، خفض **12.5%**).

تتضمن المقارنة أيضًا اختصار البداية: قبل نقرتين لفتح الصفحة والتبويب، وبعد نقرة واحدة لاختيار بطاقة العملية. هذا قياس لمسار الواجهة وليس قياسًا ميدانيًا بزمن الاستخدام.
