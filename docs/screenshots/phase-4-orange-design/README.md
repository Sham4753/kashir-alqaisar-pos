# المرحلة 4 — مراجعة التصميم البرتقالي

**تاريخ التسليم: 2026-12-06.** هذا ملف مراجعة للمصدر والواجهة، وليس حزمة تثبيت أو تحديث عميل.

[طلب المراجعة PR #27](https://github.com/Sham4753/kashir-alqaisar-pos/pull/27) من `phase-4-orange-design` إلى **`phase-3d-closing-count` فقط**، مبني على `7a610c3c7a862f390bb1a27db73e4bdedc857349`. لم يُدمج إلى `main`.

## ما نُفذ

ثيم نهاري برتقالي/أبيض وليلي برتقالي/أسود، وتبديل ثابت يحمي قراءة وكتابة `caesar-ui-theme` داخل try/catch. توجد مجموعة SVG محلية موحدة دون CDN أو إضافة إيموجي. شريط التنقل الأسود عمودي عند 1081px فأكثر، وأفقي/متجاوب على الشاشات الأصغر.

تتضمن واجهة الكاشير بطاقات أصناف وأزرار لمس ودفع أكبر، وبحثًا وتبويب «الكل» وأزرار سلة غير مقصوصة. لوحة التوصيل المعلق عمود دائم على سطح المكتب، ودرج من اليمين عند 600px فأقل. عولج تداخل الثيم مع حالة تحديث المنيو، وحجب حقل مرجع شام كاش بالتذييل الثابت في الدفع المختلط.

كُبّرت أرقام وأصناف وإجراءات المطبخ، وأرقام شاشة الانتظار. أُعيد تنظيم الطلبات والوردية، ونماذج الإدارة والتحليلات والمنيو والمصاريف والموظفين والمواد والطابعات. تحافظ الجداول الطويلة على التمرير الداخلي بدل توسيع الصفحة.

| المرحلة | commit المستقل |
|---|---|
| أ — المتغيرات والأيقونات والشريط | `f93a0ad` |
| ب — الكاشير والدفع والتوصيل | `5945f7e` |
| ج — المطبخ والانتظار والطلبات والوردية | `f67d1f8` |
| د — الصفحات الإدارية | `0f59eea` |

تلتها commits اختبارات وتصحيحات بصرية. كل طبقات التصميم الجديدة محصورة في screen؛ لا تُضاف قواعد طباعة جديدة. فحص Windows يتحقق من وجود الأصول الخمسة ومطابقة SHA256 بين المصدر والحزمة، مع الإبقاء على فحص التخطيط الأصلي المتوافق.

## سلامة الأعمال والبيانات

ملفات الخادم والصلاحيات والحسابات والعملة وإعادة الطباعة وإعادة المحاولة وبيانات المصنع المحمية مطابقة بالبايت للأساس. جميع قيم id وdata-* وتسلسل مسارات API في صفحات HTML الـ25 لم تتغير. سكربتات الأعمال الداخلية مطابقة؛ الاستثناء الوحيد مرجع مسارات SVG المحلي في الكاشير. راجع [دليل المقارنة الآلي](invariants.json).

لم يُستورد أو يُشغّل خادم Flask للتصوير، ولم تُقرأ Vault أو قاعدة عميل. يستخدم التصوير خادم ملفات مؤقتًا مربوطًا بـ127.0.0.1، واعتراضات API صارمة ببيانات اصطناعية وأسماء وهمية. تُمنع عمليات التعديل والطباعة والشبكة الخارجية. جميع الصور الأصلية تُستبدل بأصول اصطناعية؛ معاينة الإيصال PNG اختبارية وليست تحققًا من طابعة أو إخراج الخادم.

## نتائج الاختبارات

| الفحص | النتيجة |
|---|---|
| Linux unittest على المصدر النهائي | 233 اختبارًا ناجحًا |
| Linux pytest | 242 ناجحًا و369 subtests ناجحة |
| `node tests/verify_frontend.mjs` | ناجح دون تغيير الاختبارات القديمة |
| `node --check` لكل ملفات app/*.js | ناجح |
| عقد المرحلة 4 | 8 اختبارات ناجحة |
| اختبارات fixtures وأداة التباين | 5 اختبارات fixtures وفحوص متصفح ذاتية ناجحة |
| `git diff --check` | ناجح |
| Windows CI على مصدر `e80f685` | ناجح؛ اختبارات وبناء OneFolder وZIP تحديث وفحص محتويات الحزم وتطبيق/استرجاع التحديث |

[تشغيل Windows النهائي الناجح](https://github.com/Sham4753/kashir-alqaisar-pos/actions/runs/47605958699). يجمع unittest على Windows 233 اختبارًا، مع 7 تخطيات لفحوص مرجع Git غير المتاح في checkout الضحل؛ المقارنة الكاملة نجحت محليًا وهي مرفقة. أُصلح إخفاق سابق خاص بقراءة ملف الاختبار بترميز Windows الافتراضي باستعمال UTF‑8 صراحة، ثم نجح البناء. استُخدم مفتاح CI مؤقت ولم تُنشر حزمة عميل. التغييرات بعد هذا المصدر هي توثيق ولقطات فقط.

## التغطية المرئية والتباين

**126 صورة PNG**: جميع الصفحات الـ25 × الثيمين × المقاسين 1366×768 و390×844، إضافة إلى حالات الكاشير/المدير والسلة والدفع والتوصيل. المقاس هو viewport، وDPR=1، والصور لقطات للنافذة الظاهرة وليست لكل المحتوى بعد التمرير. بعض حالات النماذج الطويلة ملتقطة بعد تمرير حقيقي إلى الحقول. لا توجد صفحة مفقودة؛ حالتا درج السلة على سطح المكتب غير منطبقتين لأن السلة لوحة دائمة. راجع [ملف الصفحات غير الملتقطة وأسباب الاستثناء](MISSING_PAGES_AR.md).

لا أخطاء JavaScript في الالتقاط الاعتيادي، ولا تمرير أفقي للصفحة، ولا تداخل حالة المنيو مع الثيم، ولا API غير مغطى بالبيانات الاصطناعية، ولا محاولة تعديل أو طباعة. فحوص الدور/hidden الثمانية ناجحة، وخلفية شريط الإدارة سوداء فعليًا في جميع الحالات التي يظهر فيها.

**فحص التباين:** 3817 قياسًا ناجحًا؛ **0 إخفاق آلي مؤكد**؛ 272 حالة مراجعة يدوية؛ 12 عنصرًا معطلًا مستثنى وفق WCAG. تشمل المنهجية النص الظاهر وقيم/تلميحات الحقول وألوان خطوط/تعبئة SVG القابلة للتفاعل، مع تركيب الشفافية عبر الخلفيات الموروثة، وحد 4.5:1 للنص العادي و3:1 للنص الكبير والرموز. صُححت إخفاقات التباين التي كشفها الفحص، ومنها تسميات الشريط والرمز البرتقالي على خلفية برتقالية.

هذه **ليست شهادة امتثال WCAG كاملة**. التدرجات والزخارف pseudo-elements والمرشحات/الشفافية المعقدة مصنفة مراجعة يدوية ولم تُحتسب نجاحًا. حالات hover/focus/pressed وحدود كل المكونات والصور النقطية ليست معتمدة بهذا القياس. [تقرير التباين المفصل](contrast-results.md) و[البيانات الخام](contrast-results.json) يحفظان القياسات والحدود والأسباب.

## ملاحظات موروثة لم تُخفَ

1. `qr_menu.html` يعرّف `load()` دون استدعاء تلقائي. في الحالات الأربع استدعت أداة التصوير الدالة الأصلية عند الحاجة ليظهر المنيو الاصطناعي؛ سُجل ذلك كملاحظة تهيئة، ولم تُعدّل صفحة الأعمال لإخفائه.
2. من 200 حالة لاختبار التخزين، 188 بلا أخطاء على مستوى الصفحة و12 تفشل بسبب قراءة تفضيلات سابقة غير محمية في `daily_guide.html` و`kitchen.html` و`printer_settings.html` عند حظر القراءة كليًا. التبديل نفسه ظل يعمل مع القراءة/الكتابة المحظورتين؛ الإخفاقات أخطاء تفضيلات أخرى وليست انهيار زر الثيم. تُركت سكربتات هذه الصفحات كما هي، خاصة منطق الطباعة. [تفاصيل التخزين](storage-regression.json).
3. المعاينة الأصلية لم تتوفر في سياق المهمة؛ التنفيذ مبني على الوصف المعتمد. لم يُختبر لابتوب المطعم أو طابعة/درج نقد حقيقي. نجاح Windows CI ليس تجربة عتاد، ولا يوجد نشر أو تثبيت على جهاز العميل.

## فهرس الصفحات — الثيمان والمقاسان

| الصفحة | نهاري 1366×768 | ليلي 1366×768 | نهاري 390×844 | ليلي 390×844 |
|---|---|---|---|---|
| التحليلات — `analytics.html` | [الصورة](analytics--default--light--1366x768.png) | [الصورة](analytics--default--dark--1366x768.png) | [الصورة](analytics--default--light--390x844.png) | [الصورة](analytics--default--dark--390x844.png) |
| الحضور — `attendance.html` | [الصورة](attendance--default--light--1366x768.png) | [الصورة](attendance--default--dark--1366x768.png) | [الصورة](attendance--default--light--390x844.png) | [الصورة](attendance--default--dark--390x844.png) |
| العملاء — `customers.html` | [الصورة](customers--default--light--1366x768.png) | [الصورة](customers--default--dark--1366x768.png) | [الصورة](customers--default--light--390x844.png) | [الصورة](customers--default--dark--390x844.png) |
| الدليل اليومي — `daily_guide.html` | [الصورة](daily_guide--default--light--1366x768.png) | [الصورة](daily_guide--default--dark--1366x768.png) | [الصورة](daily_guide--default--light--390x844.png) | [الصورة](daily_guide--default--dark--390x844.png) |
| لوحة المؤشرات — `dashboard.html` | [الصورة](dashboard--default--light--1366x768.png) | [الصورة](dashboard--default--dark--1366x768.png) | [الصورة](dashboard--default--light--390x844.png) | [الصورة](dashboard--default--dark--390x844.png) |
| الديون — `debts.html` | [الصورة](debts--default--light--1366x768.png) | [الصورة](debts--default--dark--1366x768.png) | [الصورة](debts--default--light--390x844.png) | [الصورة](debts--default--dark--390x844.png) |
| التوصيل — `delivery.html` | [الصورة](delivery--default--light--1366x768.png) | [الصورة](delivery--default--dark--1366x768.png) | [الصورة](delivery--default--light--390x844.png) | [الصورة](delivery--default--dark--390x844.png) |
| الموظفون — `employees.html` | [الصورة](employees--default--light--1366x768.png) | [الصورة](employees--default--dark--1366x768.png) | [الصورة](employees--default--light--390x844.png) | [الصورة](employees--default--dark--390x844.png) |
| المصاريف — `expenses.html` | [الصورة](expenses--default--light--1366x768.png) | [الصورة](expenses--default--dark--1366x768.png) | [الصورة](expenses--default--light--390x844.png) | [الصورة](expenses--default--dark--390x844.png) |
| الكاشير — `index.html` | [الصورة](index--default--light--1366x768.png) | [الصورة](index--default--dark--1366x768.png) | [الصورة](index--default--light--390x844.png) | [الصورة](index--default--dark--390x844.png) |
| المطبخ — `kitchen.html` | [الصورة](kitchen--default--light--1366x768.png) | [الصورة](kitchen--default--dark--1366x768.png) | [الصورة](kitchen--default--light--390x844.png) | [الصورة](kitchen--default--dark--390x844.png) |
| تسجيل الدخول — `login.html` | [الصورة](login--default--light--1366x768.png) | [الصورة](login--default--dark--1366x768.png) | [الصورة](login--default--light--390x844.png) | [الصورة](login--default--dark--390x844.png) |
| عمليات المدير — `manager_ops.html` | [الصورة](manager_ops--default--light--1366x768.png) | [الصورة](manager_ops--default--dark--1366x768.png) | [الصورة](manager_ops--default--light--390x844.png) | [الصورة](manager_ops--default--dark--390x844.png) |
| إدارة المنيو — `menu_manager.html` | [الصورة](menu_manager--default--light--1366x768.png) | [الصورة](menu_manager--default--dark--1366x768.png) | [الصورة](menu_manager--default--light--390x844.png) | [الصورة](menu_manager--default--dark--390x844.png) |
| واجهة النادل — `mobile.html` | [الصورة](mobile--default--light--1366x768.png) | [الصورة](mobile--default--dark--1366x768.png) | [الصورة](mobile--default--light--390x844.png) | [الصورة](mobile--default--dark--390x844.png) |
| الطلبات — `orders_list.html` | [الصورة](orders_list--default--light--1366x768.png) | [الصورة](orders_list--default--dark--1366x768.png) | [الصورة](orders_list--default--light--390x844.png) | [الصورة](orders_list--default--dark--390x844.png) |
| الطابعات — `printer_settings.html` | [الصورة](printer_settings--default--light--1366x768.png) | [الصورة](printer_settings--default--dark--1366x768.png) | [الصورة](printer_settings--default--light--390x844.png) | [الصورة](printer_settings--default--dark--390x844.png) |
| منيو QR — `qr_menu.html` | [الصورة](qr_menu--default--light--1366x768.png) | [الصورة](qr_menu--default--dark--1366x768.png) | [الصورة](qr_menu--default--light--390x844.png) | [الصورة](qr_menu--default--dark--390x844.png) |
| المواد الخام — `raw_materials.html` | [الصورة](raw_materials--default--light--1366x768.png) | [الصورة](raw_materials--default--dark--1366x768.png) | [الصورة](raw_materials--default--light--390x844.png) | [الصورة](raw_materials--default--dark--390x844.png) |
| الإعدادات — `settings.html` | [الصورة](settings--default--light--1366x768.png) | [الصورة](settings--default--dark--1366x768.png) | [الصورة](settings--default--light--390x844.png) | [الصورة](settings--default--dark--390x844.png) |
| الإعداد الأولي — `setup.html` | [الصورة](setup--default--light--1366x768.png) | [الصورة](setup--default--dark--1366x768.png) | [الصورة](setup--default--light--390x844.png) | [الصورة](setup--default--dark--390x844.png) |
| الوردية — `shift.html` | [الصورة](shift--default--light--1366x768.png) | [الصورة](shift--default--dark--1366x768.png) | [الصورة](shift--default--light--390x844.png) | [الصورة](shift--default--dark--390x844.png) |
| الطاولات — `tables.html` | [الصورة](tables--default--light--1366x768.png) | [الصورة](tables--default--dark--1366x768.png) | [الصورة](tables--default--light--390x844.png) | [الصورة](tables--default--dark--390x844.png) |
| شاشة الانتظار — `waiting_screen.html` | [الصورة](waiting_screen--default--light--1366x768.png) | [الصورة](waiting_screen--default--dark--1366x768.png) | [الصورة](waiting_screen--default--light--390x844.png) | [الصورة](waiting_screen--default--dark--390x844.png) |
| اختيار الحساب — `welcome.html` | [الصورة](welcome--default--light--1366x768.png) | [الصورة](welcome--default--dark--1366x768.png) | [الصورة](welcome--default--light--390x844.png) | [الصورة](welcome--default--dark--390x844.png) |

## حالات الكاشير الإضافية

| الحالة | نهاري 1366×768 | ليلي 1366×768 | نهاري 390×844 | ليلي 390×844 |
|---|---|---|---|---|
| دور المدير | [الصورة](index--manager--light--1366x768.png) | [الصورة](index--manager--dark--1366x768.png) | [الصورة](index--manager--light--390x844.png) | [الصورة](index--manager--dark--390x844.png) |
| درج السلة | غير منطبق: لوحة دائمة | غير منطبق: لوحة دائمة | [الصورة](index--cart-mobile--light--390x844.png) | [الصورة](index--cart-mobile--dark--390x844.png) |
| الدفع النقدي | [الصورة](index--payment--light--1366x768.png) | [الصورة](index--payment--dark--1366x768.png) | [الصورة](index--payment--light--390x844.png) | [الصورة](index--payment--dark--390x844.png) |
| الدفع المختلط | [الصورة](index--payment-mixed--light--1366x768.png) | [الصورة](index--payment-mixed--dark--1366x768.png) | [الصورة](index--payment-mixed--light--390x844.png) | [الصورة](index--payment-mixed--dark--390x844.png) |
| شام كاش | [الصورة](index--payment-wallet--light--1366x768.png) | [الصورة](index--payment-wallet--dark--1366x768.png) | [الصورة](index--payment-wallet--light--390x844.png) | [الصورة](index--payment-wallet--dark--390x844.png) |
| التوصيل المعلق | [الصورة](index--pending-delivery--light--1366x768.png) | [الصورة](index--pending-delivery--dark--1366x768.png) | [الصورة](index--pending-delivery--light--390x844.png) | [الصورة](index--pending-delivery--dark--390x844.png) |
| تسوية التوصيل | [الصورة](index--delivery-settlement--light--1366x768.png) | [الصورة](index--delivery-settlement--dark--1366x768.png) | [الصورة](index--delivery-settlement--light--390x844.png) | [الصورة](index--delivery-settlement--dark--390x844.png) |

## إعادة التنفيذ

من جذر المستودع، بعد توفير Python Playwright وChromium:

```bash
python3 tests/phase4_visual_qa.py --self-test
python3 tests/phase4_visual_qa.py --capture
node tests/verify_frontend.mjs
```

تشغيل capture يعيد توليد الأدلة وقد ينتهي بالرمز 1 بسبب ملاحظات QR والتخزين الموروثة الموضحة أعلاه، وليس بسبب غياب لقطات. لا تحذف النتائج أو تُحوّل الحالات اليدوية إلى نجاح آلي. [manifest التفصيلي](manifest.md) و[manifest JSON](manifest.json) يوضحان كل حالة وملاحظاتها. تُلتقط المقاسات والثيمات آليًا؛ مراجعة المالك البصرية على الجهاز الفعلي تظل مطلوبة قبل أي دمج.
