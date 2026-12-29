# PR-I قياس قبل/بعد — الكاش والمزلاج

> خزنة مؤقتة اصطناعية فقط؛ لم تُفتح أي خزنة حقيقية. الأزمنة وسيط 5 محاولات على هذا الجهاز (Linux)، وليست قياس Windows.

| البند | قبل | بعد |
|---|---|---|
| `/api/menu` مشروط (If-None-Match) | 200 كامل دائمًا | 304 (2.452 ms، توفير 142 بايت) |
| `/api/menu` كامل | — | 2.544 ms |
| `/images/<sha256>` Cache-Control | no-store (تدهسه disable_caching) | `public, max-age=31536000, immutable` (0.684 ms) |
| static (JS) Cache-Control/ETag | no-store بلا إعادة تحقق مفيدة | `no-cache` / ETag=True (0.637 ms) |
| HTML Cache-Control | no-store | `no-store, no-cache, must-revalidate, max-age=0` (0.621 ms) |
| مزلاج النسخة الواحدة داخل Vault؟ | نعم (ملف مقفل) | False — المسار: `/tmp/caesar_server_1000.lock` |
| ملفات Vault مقروءة أثناء الإمساك بالمزلاج | — | 6 ملفًا |

حدود القياس: أزمنة Linux على عميل اختبار Flask داخل العملية؛ لا تشمل شبكة ولا قرص Windows. فائدة الصور والـ static الأساسية متكررة (لا إعادة تنزيل)، وفائدة المنيو المشروط هي إلغاء الجسم كاملًا عند عدم التغيّر.
