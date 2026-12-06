# بناء CAESAR POS على Windows

## المتطلبات

يستخدم البناء Python 3.12 وبيئة التشغيل والمكتبات المحمولة في `Lib/site-packages`. تتضمن الحزمة PyInstaller وFlask وPyWebView و`cryptography`، وامتداد CFFI الأصلي `_cffi_backend.cp312-win_amd64.pyd` المطابق لـWindows x64 وCPython 3.12. يسجل `embedded_packages_manifest.json` تفاصيل المكتبات؛ لا يعتمد البناء على Python العام عند اكتمال runtime.

يجب شحن مرساة Ed25519 القديمة `app\license_public_key.pem` وقائمة المفاتيح العامة `app\license_public_keys.pem` معًا. المفاتيح الخاصة المشفّرة وعبارات المرور خارج المستودع دائمًا؛ لا تنشئ مفاتيح جديدة مع كل بناء. راجع [دليل الترخيص](docs/LICENSE_ED25519_AR.md). تتحقق `tools/validate_license_assets.py` من جميع كتل PEM العامة فقط؛ يرفض البناء غياب أي ملف أو مفتاح غير Ed25519 أو مادة خاصة/نص زائد، ويقارن بايتات ملفي الثقة في OneFolder بالمصدر. يفحص شجرة `app` وOneFolder كاملًا لمنع بيانات أو تراخيص أو أدوات مورّد أو مفاتيح خاصة.

## الاختبارات

من PowerShell في جذر المستودع:

```powershell
$env:PYTHONPATH = "$PWD\Lib\site-packages;$PWD\app;$PWD"
.\python.exe -m unittest discover -s tests -p "test_*.py" -v
.\python.exe -m unittest discover -s tools\tests -v
node tests\verify_frontend.mjs
```

يجب أن يجتاز المصدر Windows CI قبل النشر. نجاح اختبارات Linux أو ZIP لا يثبت نجاح PyInstaller أو تشغيل Windows.

## بناء النسخة وحزم التسليم

```powershell
.\Setup_CAESAR_OneFile.ps1
```

ينتج البناء مجلد OneFolder، ويتحقق من مجموعة المفاتيح العامة كاملة ووجود شاشة الحسابات وتخطيط الواجهة وخلو الحزمة من بيانات العميل، ثم ينشئ:

```text
dist\CAESAR_POS\CAESAR_POS.exe
CAESAR_POS_OneFolder_Commercial_v4.0.1.zip
dist\CAESAR_POS_Update_v4.0.1.zip
```

يقرأ رقم الإصدار من `CURRENT_VERSION` في `app\server.py`. ZIP التجاري لعميل جديد، ويبدأ من دون رخصة. ZIP التحديث لتثبيت قائم فقط. يسمح التحديث بأصول التطبيق الثابتة المحددة في `app/factory_data.json` و`app/license_public_key.pem` و`app/license_public_keys.pem`، وبملف `Python.Runtime.deps.json` المحدد لمسارات pythonnet عند الحاجة؛ لا يُسمح بأي JSON آخر أو PEM عشوائي. تدعم قائمة السماح مواقع `app` و`_internal/app` و`runtime/_internal/app` الدقيقة فقط، ويُتحقق من ملفي الثقة قبل إنشاء ZIP. يستبعد بيانات المطعم وVault وSQLite وWAL/SHM والسجلات والتراخيص والأسرار وأدوات الإصدار/إنشاء المفاتيح وحاويات الشهادات الخاصة. يفحص Windows CI كلا ZIPي العميل والتحديث بحثًا عن اكتمال ملفي الثقة ومطابقتهما؛ يستخدم مفتاح دوران مؤقتًا إضافيًا ولا ينشر الحزم.

## تسليم تحديث العميل عبر GitHub

ارفع `CAESAR_POS_Update_v*.zip` كأصل GitHub Release وأرسل رابط تنزيل الأصل المباشر. لا ترسل رابط المستودع أو أرشيف المصدر. الرابط لا يثبت التحديث تلقائيًا. يفك العميل ضغط ZIP ويشغّل `Apply_CAESAR_Update.bat` ثم يحدد مجلد التثبيت الذي يحتوي `CAESAR_POS.exe`.

يستبدل المُحدّث الملفات الواردة فقط، ويحتفظ بنسخ مؤقتة للملفات المستبدلة ليتراجع عند الفشل. لا يلمس `CAESAR_Vault` أو الترخيص المحلي ولا يحذف ملفات أخرى. يبدأ العميل التطبيق يدويًا بعد رسالة النجاح. خذ نسخة احتياطية واختبر الحزمة على Windows قبل إرسالها.
