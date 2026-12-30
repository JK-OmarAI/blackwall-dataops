# BLACKWALL DataOps

[English](README.md) · [فيديو فعلي](docs/demo.mp4) · [الصور](docs/gallery.md) · [نتائج الاختبار](docs/verification.md) · [CI](https://github.com/JK-OmarAI/blackwall-dataops/actions)

لوحة محلية لتجميع مبيعات الشركات من CSV وExcel، وتوحيد تنسيقاتها، وفحص الأخطاء والتكرارات، وإنشاء تقارير قابلة للتحديث. كل دفعة تمثل فترة كاملة ولها سجل مستقل. البيانات اصطناعية بالدولار الأمريكي.

[تنزيل عينة Excel حقيقية تحتوي على Power Query وجدول محوري](docs/native-demo.xlsx)

<picture>
  <source media="(max-width: 950px)" srcset="docs/mobile.png">
  <img src="docs/desk.png" alt="DataOps · واجهة العرض الفعلية">
</picture>

## التشغيل

يتطلب التشغيل Python 3.11 وDocker Compose v2. نفّذ إعداد المفتاح مرة واحدة من جذر المشروع.

```sh
python scripts/setup.py
docker compose up -d --build --wait
```

افتح [لوحة التقارير](http://127.0.0.1:8200) واستخدم `OPS_KEY` من ملف `.env` المحلي. ارفع ملفي [الأمثلة](examples) معًا. فلتر حسب المنطقة والقناة والشهر، وافتح قائمة الصفوف المستبعدة. التصدير يشمل الدفعة كلها. استخدم مرشحات جدول Sales داخل Excel لتحديث الأرقام المرئية في Overview.

المدخلات المطلوبة هي رقم طلب فريد وتاريخ ومنطقة وقناة ومبيعات وتكلفة. يدعم التاريخ بصيغة السنة أولًا أو اليوم/الشهر/السنة. تُوحَّد الفواصل العشرية ويُستخدم السنت في الجمع. القيمة الناقصة في المنطقة أو القناة تصبح Unknown. يستبعد النظام المبلغ المفقود أو التاريخ الخاطئ، ويحسب النسخ المتطابقة مرة واحدة ويستبعد جميع الصفوف المتضاربة لنفس الطلب. راجع [تفاصيل الصيغ والحدود](README.md).

الربح الإجمالي هو المبيعات ناقص التكلفة، والهامش هو الربح مقسومًا على المبيعات. عند انعدام المبيعات لا يُحسب الهامش. نتيجة المثال ٧٢ طلبًا مقبولًا ومبيعات ٤٤٬٠٣٢ دولارًا وربح ١٦٬٥٦٠٫٦٨ دولارًا.

## تدفق العمل

<picture>
  <source media="(max-width: 950px)" srcset="docs/visual-architecture/workflow-mobile.png">
  <img src="docs/visual-architecture/workflow-dark.png" alt="مراحل العمل ومسارات الخطأ">
</picture>

[Diagram JSON](docs/visual-architecture/diagram.json) · [Source trace](docs/visual-architecture/SOURCES.md) · [Workflow SVG](docs/visual-architecture/workflow-dark.svg)

## معمارية النظام

<picture>
  <source media="(max-width: 950px)" srcset="docs/visual-architecture/architecture-mobile.png">
  <img src="docs/visual-architecture/architecture.png" alt="معمارية النظام">
</picture>

[Architecture SVG](docs/visual-architecture/architecture.svg) · [Mobile layouts and portfolio](docs/gallery.md)

## الاختبارات والتحديث الدوري

داخل بيئة Python 3.11 منفصلة شغّل التالي.

```sh
python -m pip install --only-binary=:all: -r requirements-test.txt
python -m pip check
ruff check .
ruff format --check .
node --check web/app.js
python -m pytest -q
```

ضع دفعة كاملة داخل مجلد `inbox`، ثم ثبّت قائمة بصمات الملفات وشغّل التحديث. نفذ الأمر الأول مجددًا بعد كل تغيير متعمّد على الدفعة.

```sh
python schedule_reports.py seal
python schedule_reports.py once
python schedule_reports.py watch --seconds 86400
```

يبدأ التحديث فورًا ثم ينتظر بين الدورات. يوجد آخر تقرير داخل `exports/latest.xlsx`. أوقف المهمة بـCtrl+C. لا يتم تعديل جدولة الجهاز. لمشاركة السجل بين المهمة والواجهة شغّلهما محليًا بمجلد `DATA_DIR` واحد. تخزين Docker منفصل افتراضيًا.

ملف التصدير الأساسي يعمل دون Excel مثبت. لإنشاء نسخة محلية بجدول محوري وPower Query على Windows مع Excel مثبت، استخدم ملفًا صادرًا من التطبيق فقط واسمًا جديدًا للناتج.

```powershell
python -m pip install -r requirements-native.txt
python scripts/native_excel.py sales-1.xlsx sales-native.xlsx
```

اختُبر التحديث داخل Excel. نزّل [لوحة Power BI](powerbi/BLACKWALL-DataOps.pbix) وافتحها في Power BI Desktop على ويندوز. اختر عمود يناير للتأكد من ظهور ١٢ طلبًا بإجمالي ٥٬٨٤٢ دولارًا. ألغِ التحديد للعودة إلى ٧٢ طلبًا.

للتعديل نزّل المستودع بالكامل وافتح [مشروع PBIP](powerbi/DataOps.pbip) ثم اختر Refresh now. يقرأ التقرير نسخة مضمّنة من بيانات Ledger الاصطناعية، ولا يتصل تلقائيًا بالملف أو بالتطبيق. لتجديد النسخة أغلق المشروع وشغّل `python scripts/build_powerbi.py` ثم افتح PBIP وحدّث البيانات واحفظ PBIX جديدًا. لا تنشر أي نموذج يتضمن بيانات خاصة.

 التطبيق عرض محلي بمفتاح واحد. لا تعرض المنافذ للإنترنت أو تستخدم بيانات عملاء. [أدلة الفحص والقيود](docs/verification.md).

## التقارير المتجددة محليًا

يمكنك [تشغيل ناقل البيانات تلقائيًا عند تسجيل الدخول إلى Windows](docs/windows.md). يظل عرض الرسوم مرتبطًا بفتح صفحة التقرير. افتح [مشروع DirectQuery](powerbi/live/DataOps-Live.pbip) من مجلده كاملًا. يتصل بقاعدة PostgreSQL المحلية بدل المصنف. ينقل برنامج مستقل آخر دفعة مقبولة من SQLite إلى جدول التقارير. أبقِ البرنامج والصفحة النشطة مفتوحين. لا يحتاج هذا المسار اشتراكًا أو خدمة سحابية. يتطلب الاتصال الأول بيانات قارئ محلي. اختُبر التحديث التلقائي كل ١٥ ثانية في Power BI Desktop. زادت المبيعات التجريبية من ٤٤٬٠٣٢ إلى ٤٥٬٠٣٢ دولارًا ثم عادت للقيمة الأصلية مع ثبات عدد الطلبات عند ٧٢. [الإعداد وحالة التحقق](docs/live.md).

أنشئ قاعدة dataops ودورين محدودين على 127.0.0.1 والمنفذ 58216. طبّق scripts/reporting.sql بمالك القاعدة، وثبّت requirements-live.txt. استخدم ops_writer للناقل وحده وops_reader داخل Power BI. عيّن DATA_DIR إلى مجلد آخر دفعة ناجحة وشغّل `python live.py watch --seconds 15`. تُقبل تغييرات الملفات بعد اكتمال الاستيراد المعتاد أو اعتماد دفعة المجدول. لا تُفعّل أي مهمة بدء تشغيل تلقائي. للتراجع أوقف الناقل وافتح ملف PBIX السابق.

## مراقبة وسيط التقارير

[خريطة التقارير](docs/visual-architecture/relay.svg) · [اختبار الاستعادة](docs/live.md#relay-observability). استخدم مجلد DATA_DIR نفسه للتطبيق ووسيط واحد. تعرض اللوحة آخر تحقق ناجح وآخر نشر بالتوقيت المحلي. تظهر تحذيرات للاتصال المتعطل والدفعة المعلقة والسجل المتقادم بعد 60 ثانية. غياب السجل لا يثبت تعطل PostgreSQL. ملف Excel السليم يظل متاحًا. التحقق من الوسيط لا يثبت حداثة بيانات المصدر أو وقت تحديث Power BI.

<picture>
  <source media="(max-width: 950px)" srcset="docs/visual-architecture/relay-mobile.png">
  <img src="docs/visual-architecture/relay.png" alt="وسيط التقارير">
</picture>

[نتائج اختبار الحاوية والتعافي](docs/live.md#release-regression) تشمل تشغيل الوسيط كل 15 ثانية ببيانات اصطناعية. يبقى اختبار تسجيل الدخول الفعلي إلى Windows مؤجلًا حتى أول موعد آمن.
