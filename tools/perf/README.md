# Synthetic performance benchmark

`bench_synthetic.py` ينشئ Vault مؤقتة تحتوي على بيانات اصطناعية فقط، ثم يقيس نقاط API و`load()` و`save()`.

لا يفتح السكربت `CAESAR_Vault` حقيقية، ويضع `CAESAR_VAULT_DIR` داخل مجلد مؤقت يُحذف بعد انتهاء التشغيل. كما يعطل Telegram والطباعة التلقائية ويستخدم ترخيصًا اصطناعيًا داخل عملية القياس فقط.

## التشغيل

من جذر المستودع:

```bash
python3 -m pip install -r requirements-lock.txt
python3 tools/perf/bench_synthetic.py
```

تطبع الأداة JSON يحوي البيانات المستخدمة، الأزمنة، أحجام الاستجابات، وحجم ملفات `data.json` و`caesar.sqlite3` المؤقتة. إذا كانت الاعتماديات موجودة في مسار غير قياسي، يمكن تمرير المسار عبر `CAESAR_BENCH_DEPS`.

السكربت لا يطبق أي تحسين ولا يكتب ملفات نتائج داخل المستودع.
