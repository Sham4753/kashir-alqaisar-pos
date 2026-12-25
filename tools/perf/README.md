# Synthetic performance benchmark

`bench_synthetic.py` ينشئ Vault مؤقتة تحتوي على بيانات اصطناعية فقط، ثم يقيس `load()` و`GET /api/menu` وصفحة الطلبات و`save()` و`POST /api/orders` وأحجام `data.json` وSQLite.

لا يفتح السكربت `CAESAR_Vault` حقيقية، ويضع `CAESAR_VAULT_DIR` داخل مجلد مؤقت يُحذف بعد انتهاء التشغيل. كما يتجاوز فحص الترخيص داخل عملية القياس فقط، ويعطل Telegram والطباعة الفعلية. لا يغيّر السكربت كود التطبيق ولا يكتب ملفات نتائج داخل المستودع.

## التشغيل

من جذر المستودع:

```bash
python3 -m pip install -r requirements-lock.txt
python3 tools/perf/bench_synthetic.py > /tmp/caesar-bench-results.json
```

إذا كانت الاعتماديات موجودة في مسار غير قياسي، مرّر المسار اختياريًا عبر متغير البيئة، دون تعديل السكربت:

```bash
CAESAR_BENCH_DEPS=/path/to/dependencies \
  python3 tools/perf/bench_synthetic.py > /tmp/caesar-bench-results.json
```

## السيناريوهات

التشغيل الافتراضي ينفذ ستة تشغيلات مستقلة، لكل حجم تشغيل Base64 وتشغيل ملفات خارجية:

- 300 صنفًا، لكل صورة 150 KiB، داخل JSON كـ Base64.
- 300 صنفًا، لكل صورة 150 KiB، كملف خارجي.
- 300 صنفًا، لكل صورة 600 KiB، داخل JSON كـ Base64.
- 300 صنفًا، لكل صورة 600 KiB، كملف خارجي.
- 300 صنفًا، لكل صورة 1.5 MiB، داخل JSON كـ Base64.
- 300 صنفًا، لكل صورة 1.5 MiB، كملف خارجي.

كل تشغيل يستخدم 50,000 طلب اصطناعيًا، و25 مادة، و100 عملية شراء، و500 حركة مخزون. يمكن تقليل عدد الطلبات لاختبار سريع:

```bash
python3 tools/perf/bench_synthetic.py --orders 10
```

## المخرجات

يطبع JSON نهائيًا يحوي لكل سيناريو:

- median زمن `load()` و`GET /api/menu` وصفحة الطلبات.
- حجم `data.json` وحجم SQLite.
- زمن `POST /api/orders` وعدد استدعاءات `save()` وزمن كل استدعاء.
- تفصيل `save()` إلى جلسة اتصال SQLite، وكتابة `data.json` الذرية، ولقطة الفلاش، و`fsync` وعدده.
- أعداد البيانات وحجم الصورة المفردة والإجمالي الخام للصور.

في نمط الملفات الخارجية لا يدخل حجم ملفات الصور في `data.json` أو SQLite، لذلك يجب قراءة الحجم الخام الإجمالي من `counts.image_total_raw_bytes` عند مقارنة التخزين. الأداة تسجل ما يحدث في التطبيق كما هو؛ لا تنفذ تحسينات أو ترحيلات.
