# ملخص التسليم الأولي

هذا Draft PR مخصص للقياس والتشخيص والتخطيط فقط. لا يحتوي تحسينات أداء ولا تعديلات على كود التطبيق ولا تغييرًا في صيغة التخزين.

أُعدت خطة نمطي الماركت والصيدلية مع `business_type` واحد، ومسارات الكود الحالي، والفجوات، والجهد، والمخاطر، وخارطة PRs ذرية. كما أُضيف تقرير خط أساس رقمي يوضح حجم البيانات، حجم الصور، محتوى زمن حفظ البيع، مواصفات جهاز القياس، وأكبر خمسة اختناقات.

أُضيف السكربت القابل لإعادة التشغيل في `tools/perf/bench_synthetic.py` مع تعليماته في `tools/perf/README.md`. ينشئ السكربت Vault مؤقتة اصطناعية ولا يفتح Vault حقيقية ولا يكتب نتائج داخل المستودع.

أُعدت مسودة سيناريو وstoryboard وقائمة لقطات للفيديو. لم تُعتبر اللقطات غير المسجلة لقطات حقيقية، ولم يُنشأ MP4 نهائي قبل اعتماد المسودة وتسجيل الشاشة من البرنامج.

## الملفات

- `docs/business-modes-plan.md`
- `docs/performance-baseline-draft.md`
- `docs/video-script-draft-ar.md`
- `docs/video-shot-list-draft-ar.md`
- `docs/video-storyboard-draft.md`
- `docs/delivery-summary-ar.md`
- `tools/perf/bench_synthetic.py`
- `tools/perf/README.md`
