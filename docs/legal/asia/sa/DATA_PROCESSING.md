# معالجة البيانات – المملكة العربية السعودية

**آخر تحديث:** 29 ديسمبر 2026 · **الإصدار:** 0.5.1

**النطاق:** توضح هذه الوثيقة كيف يعمل Encre Agent ومنتجات Dunimd الأخرى وتُعالج البيانات في سياق استخدامها في المملكة العربية السعودية. وهي ملخص تشغيلي يُقرأ مع [سياسة الخصوصية](PRIVACY.md).

**اللغة والنسخة المعتمدة:** صدرت هذه الوثيقة باللغتين العربية والإنجليزية. وحيثما يقتضي النظام السعودي أن تكون النسخة العربية هي المعتمدة، تسود النسخة العربية عند أي تعارض.

> **الوثائق الست:** [الخصوصية](PRIVACY.md) · [الشروط](TERMS.md) · [اتفاقية المستخدم](USER_AGREEMENT.md) · [خصوصية القاصرين](MINORS_PRIVACY.md) · [إرشادات المحتوى](CONTENT_GUIDELINES.md) · [معالجة البيانات](DATA_PROCESSING.md)

## المحتويات

1. [النطاق والأدوار والعلاقة بإشعار الخصوصية](#ar-1)
2. [البنية وتدفقات البيانات](#ar-2)
3. [فئات البيانات والأغراض](#ar-3)
4. [المعالجة حسب الخدمة](#ar-4)
5. [القياس عن بعد والتشخيص والموافقة](#ar-5)
6. [المعالجون الفرعيون والأطراف الثالثة](#ar-6)
7. [النقل الدولي](#ar-7)
8. [التدابير الأمنية](#ar-8)
9. [الاحتفاظ والحذف](#ar-9)
10. [طلبات أصحاب البيانات](#ar-10)
11. [التغييرات والاتصال](#ar-11)

---

<a id="ar-1"></a>
## 1. النطاق والأدوار والعلاقة بإشعار الخصوصية

1.1 يحدد Dunimd، بصفته متحكماً، أغراض معالجة البيانات الشخصية ووسائلها في الخدمات التي يقدمها مباشرة. وعندما يعالج مزود خدمة البيانات نيابة عنا، فهو معالج يعمل بتعليماتنا وعقودنا.

1.2 في خدمات المؤسسات، قد يكون العميل هو المتحكم ونحن المعالج، وفق اتفاقية معالجة بيانات (DPA) منفصلة. وفي هذه الحالة، تُحدد الاتفاقية أدوار الطرفين وتعليمات المعالجة والأمن والإشعار بالاختراق والتدقيق والحذف.

1.3 توضح [سياسة الخصوصية](PRIVACY.md) حقوق الأفراد وأساس المعالجة، بينما توضح هذه الوثيقة التدفقات التقنية والتنظيمية. وعند التعارض مع نظام آمر، يسود النظام.

<a id="ar-2"></a>
## 2. البنية وتدفقات البيانات

2.1 **الوضع المحلي:** يعمل Encre Agent محلياً أولاً. تبقى تعريفات الوكلاء والأوامر والردود وسجل الدردشة والذاكرة والإعدادات ومفاتيح API والتكاملات على جهاز المستخدم. ولا يرسل التطبيق هذه البيانات إلى Dunimd لمجرد الاستخدام المحلي.

2.2 **الميزات السحابية:** لا تُعالج البيانات على خوادمنا إلا إذا فعّل المستخدم ميزة سحابية مثل حساب أو فوترة أو دعم أو استدلال مستضاف أو تخزين سحابي اختياري. وعند التفعيل، تُرسل البيانات اللازمة فقط لتلك الميزة.

2.3 **مزودو الخدمات الذين يختارهم المستخدم:** عند تهيئة مزود LLM أو خدمة خارجية، يرسل Encre Agent المحتوى **مباشرة من جهاز المستخدم** إلى المزود. ولا يعمل Dunimd وسيطاً في هذا النقل ولا يتحكم في معالجة المزود.

2.4 **الاستدلال المستضاف:** تعالج PiscesLx الطلبات لتوليد الاستجابة، ولا تخزن الأوامر والردود افتراضياً. وتقتصر البيانات الوصفية المحتفظ بها لأغراض التشغيل والفوترة والأمن على الطوابع الزمنية ومعرّفات النماذج وأعداد الرموز وزمن الاستجابة ورموز الأخطاء.

2.5 **القياس عن بعد:** متوقف افتراضياً ولا يُفعّل إلا بموافقة صريحة. وعند تفعيله، يُرسل أحداثاً تشغيلية محدودة لا تشمل ضغطات المفاتيح أو تسجيل الشاشة أو الحافظة أو السجل الكامل للدردشة.

<a id="ar-3"></a>
## 3. فئات البيانات والأغراض

| الفئة | أمثلة | الأغراض | الأساس |
|---|---|---|---|
| بيانات الحساب | معرف الحساب، البريد، الاسم، إعدادات الحساب | إنشاء الحساب، تسجيل الدخول، الدعم، الأمن | تنفيذ العقد، المصلحة المشروعة |
| بيانات الفوترة | الاسم، عنوان الفوترة، سجل المعاملة، الضريبة | الفوترة، المحاسبة، منع الاحتيال، الامتثال | تنفيذ العقد، الالتزام النظامي |
| بيانات الدعم | نص الطلب، المرفقات، مراسلات الدعم | الرد على الطلب، حل المشكلات، تحسين الجودة | تنفيذ العقد، المصلحة المشروعة |
| بيانات القياس عن بعد الاختياري | نوع الميزة، رمز الخطأ، زمن الاستجابة، إصدار التطبيق | استقرار الخدمة، تشخيص الأعطال، الأداء | الموافقة |
| بيانات الاستدلال المستضافة | الطوابع الزمنية، معرف النموذج، عدد الرموز، زمن الاستجابة، رمز الخطأ | تقديم الاستدلال، الفوترة، الأمن، التحليل المجمع | تنفيذ العقد، المصلحة المشروعة |
| سجلات الأمن والتدقيق | عنوان IP، وقت الوصول، الحدث، معرّف الطلب | الأمن، منع الاحتيال، التحقيق، الامتثال | المصلحة المشروعة، الالتزام النظامي |
| بيانات الجهاز المحلية | الأوامر، الردود، السجل، الذاكرة، مفاتيح API | تشغيل الميزات المحلية لحساب المستخدم | تنفيذ الخدمة المطلوبة؛ تبقى على الجهاز |

3.1 لا نجمع عن قصد بيانات حساسة أو خاصة بطبيعتها عبر الاستخدام العادي، ولا نبيع البيانات الشخصية، ولا نستخدمها لتدريب النماذج دون موافقة منفصلة وصريحة.

<a id="ar-4"></a>
## 4. المعالجة حسب الخدمة

| الخدمة | دور المعالجة | ملاحظات رئيسية |
|---|---|---|
| **Encre Agent** | محلي أولاً؛ لا معالجة سحابية افتراضية | يدعم **28** منصة دردشة و**53** مزود LLM و**256** حزمة إضافية؛ المزودون الخارجيون يتلقون المحتوى مباشرة من الجهاز. |
| **PiscesLx** | متحكم للاستضافة والضبط الدقيق والاستدلال المستضاف | يعالج الأوامر لتوليد الاستجابة؛ لا يخزنها افتراضياً؛ بيانات وصفية محدودة. |
| **Dunimd Enterprise** | متحكم أو معالج بحسب الاتفاق | اتفاقية معالجة بيانات للمؤسسات عند الحاجة؛ إدارة وصلاحيات وتدقيق. |
| **StadionOS** | نظام تشغيل بترخيص منفصل | لا تتضمن هذه الوثيقة معالجة خاصة به إلا عند استخدامه مع خدمات Dunimd. |
| **Dunimd Cloud** | خدمات سحابية مُدارة اختيارية | معالجة حسب الخدمة المفعلة والطلب؛ تدابير أمنية موحدة. |
| **Dunimd Studio** | بيئة إعداد وإدارة حلول Dunimd | تعالج إعدادات الحساب والمشاريع التي يختار المستخدم حفظها سحابياً. |
| **Dunimd Support** | دعم فني وتشغيلي | يعالج بيانات التواصل والطلبات والمرفقات اللازمة للدعم. |

<a id="ar-5"></a>
## 5. القياس عن بعد والتشخيص والموافقة

5.1 القياس عن بعد **متوقف افتراضياً** في Encre Agent ولا يُفعّل إلا بموافقة صريحة منفصلة. ويجب أن يكون التفعيل واضحاً وقابلاً للسحب في أي وقت من إعدادات التطبيق.

5.2 لا يجمع القياس عن بعد ضغطات المفاتيح أو تسجيل الشاشة أو محتوى الحافظة أو السجل الكامل للدردشة أو الأوامر والردود. ويقتصر على أحداث تشغيلية محدودة مثل نوع الميزة ورمز الخطأ وزمن الاستجابة وإصدار التطبيق.

5.3 يمكنك سحب الموافقة في أي وقت، وعندها نتوقف عن جمع القياس عن بعد الجديد ونحذف البيانات المرتبطة به وفق جدول الاحتفاظ، دون تأثير على المعالجة السابقة المشروعة.

<a id="ar-6"></a>
## 6. المعالجون الفرعيون والأطراف الثالثة

6.1 نستعين بمقدمي خدمات مصنفين بحسب الوظيفة: الاستضافة السحابية، الفوترة والمدفوعات، الدعم الفني، البريد الإلكتروني، الأمن والمراقبة، والتحليلات التشغيلية عند تفعيل القياس عن بعد. ونربطهم بعقود سرية وأمن ومعالجة بيانات.

6.2 مزودو الذكاء الاصطناعي والخدمات الذين يهيئهم المستخدم ليسوا معالجين فرعيين لنا في ذلك النقل، لأن المحتوى يرسل مباشرة من جهاز المستخدم إليهم. ويخضعون لشروطهم وسياساتهم.

6.3 يجوز للعميل المؤسسي طلب قائمة المعالجين الفرعيين الحاليين وفق اتفاقية معالجة البيانات. ونبلغ العملاء بالتغييرات الجوهرية حيثما تقتضي الاتفاقية أو النظام.

6.4 لا نبيع البيانات الشخصية ولا نشاركها لأغراض تسويقية مستقلة. وقد نكشف عنها للسلطات المختصة عند وجود التزام نظامي أو خطر أمني أو لحماية الحقوق، وللخلف أو المشتري في حالة إعادة تنظيم مع استمرار الحماية.

<a id="ar-7"></a>
## 7. النقل الدولي

7.1 في الوضع المحلي لا نقوم بأي نقل دولي من جانبنا. وعند تهيئة مزود خارجي، قد ينقل المستخدم المحتوى مباشرة من جهازه إلى المزود وفق شروطه.

7.2 عندما ننقل بيانات شخصية خارج المملكة، نعتمد إطار نظام حماية البيانات الشخصية ولوائحه وقواعد سدايا ذات الصلة، مثل مستوى الحماية المناسب أو المعايير المعتمدة، أو الضمانات التعاقدية والتدابير المناسبة، أو تقييم المخاطر وتوثيق الضمانات، أو أي موافقة أو تصريح أو تسجيل تطلبه سدايا حيث ينطبق. ونوثق الترتيبات ونراجعها.

7.3 لا ننقل بيانات إلى دولة أو جهة يحظر النظام النقل إليها، ونطبق أي قيود خاصة على البيانات الحساسة أو بيانات الأطفال.

<a id="ar-8"></a>
## 8. التدابير الأمنية

8.1 نطبق تشفير النقل باستخدام **TLS 1.2 أو أعلى**، وتشفير مفاتيح API والبيانات الحساسة عند السكون باستخدام **AES-256-GCM**، وتقليل الصلاحيات إلى الحد الأدنى، وتسجيل الوصول والتدقيق، والفصل بين البيئات، ومراجعة الأمن الدوري، والنسخ الاحتياطي المحمي.

8.2 نطبّق إجراءات إدارة الحوادث والاستجابة للاختراق. وإذا وقع اختراق للبيانات الشخصية، نُبلغ **سدايا** والأفراد المتأثرين **دون تأخير غير مبرر** وفق نظام حماية البيانات الشخصية ولوائحه وقواعد سدايا ذات الصلة، بما في ذلك أي مهلة أو إجراء تحدده سدايا.

8.3 يمكن الإبلاغ عن الثغرات عبر [docs/SECURITY.md](../../../SECURITY.md) أو dunimd@outlook.com بعنوان «Security». ونرحب بالإفصاح المسؤول ونمنع الانتقام من المُبلّغين.

<a id="ar-9"></a>
## 9. الاحتفاظ والحذف

| الفئة | مدة الاحتفاظ |
|---|---|
| بيانات الجهاز المحلية | حتى يحذفها المستخدم أو يزيل التطبيق؛ النسخ الاحتياطية للمستخدم خارجة عن سيطرتنا |
| بيانات الحساب | مدة نشاط الحساب + **12 شهراً** بعد الإغلاق |
| سجلات الفوترة والمحاسبة | **5 سنوات** بعد المعاملة أو المدة التي يقتضيها النظام |
| تذاكر الدعم | **24 شهراً** بعد إغلاق التذكرة |
| القياس عن بعد الاختياري | حتى **12 شهراً**، ثم تجميع أو حذف |
| البيانات الوصفية للاستدلال المستضافة | حتى **90 يوماً**، ثم تجميع أو حذف، ما لم يقتضِ نظام أو نزاع مدة أطول |
| سجلات الأمن والتدقيق | **12 شهراً**، ويمكن تمديدها للتحقيق أو الالتزام النظامي |
| النسخ الاحتياطية | تدويرها وحذفها خلال **90 يوماً** ما لم يوجد التزام نظامي أو نزاع |

9.1 عند انتهاء الغرض أو طلب الحذف، نحذف البيانات أو نخفي هويتها من الأنظمة النشطة ونبلغ المعالجين حيث ينطبق. وقد تبقى نسخ احتياطية محدودة للمدة المذكورة.

9.2 قد نعلّق الحذف إذا كان الاحتفاظ مطلوباً نظاماً أو لحماية حقوقنا أو منع الاحتيال، مع تقييد المعالجة على ذلك الغرض.

<a id="ar-10"></a>
## 10. طلبات أصحاب البيانات

10.1 يمكنك ممارسة حقوقك وفق [سياسة الخصوصية](PRIVACY.md) عبر dunimd@outlook.com بعنوان «Privacy». وتشمل الطلبات الوصول والتصحيح والحذف والتقييد والاعتراض وسحب الموافقة والنقل حيث ينطبق.

10.2 نتحقق من الهوية بما يتناسب مع حساسية الطلب، ونستجيب دون تأخير غير مبرر وفي موعد أقصاه **30 يوماً** من استلام الطلب المكتمل، ما لم يقتضِ نظام خاص أو تعقيد الطلب مدة مختلفة. ونخبرك بأي تمديد وأسبابه.

10.3 إذا رفضنا طلباً، نخبرك بالأسباب وبحقك في تقديم شكوى إلى **سدايا (SDAIA)**، دون الإخلال بحقك في اللجوء إلى الجهات القضائية المختصة.

<a id="ar-11"></a>
## 11. التغييرات والاتصال

11.1 قد نحدّث هذه الوثيقة لتعكس تغييرات نظامية أو تقنية أو تنظيمية. ننشر النسخة المحدّثة وتاريخ السريان، ونقدم إشعاراً لا يقل عن **30 يوماً** قبل التغييرات الجوهرية، ما لم يقتضِ النظام أو الأمن مدة أقصر.

11.2 للأسئلة أو طلبات المعالجة أو قوائم المعالجين الفرعيين: **dunimd@outlook.com** بعنوان «Privacy» أو «Data Processing» · **https://dunimd.com**. والإفصاح الأمني عبر [docs/SECURITY.md](../../../SECURITY.md).

---

*هذه الوثيقة جزء من مجموعة الوثائق وتُقرأ مع اتفاقية المستخدم. وهي ليست استشارة قانونية. تسود الأنظمة المحلية الآمرة حيثما تعارضت مع أي حكم هنا.*

---
---

# Data Processing Overview – Kingdom of Saudi Arabia

**Last updated:** 29 December 2026 · **Version:** 0.5.1

**Scope:** This document explains how Encre Agent and other Dunimd products operate and how data is processed when used in the Kingdom of Saudi Arabia. It is an operational summary read with the [Privacy Notice](PRIVACY.md).

**Language and prevailing version:** This document is issued in Arabic and English. Where Saudi law requires the Arabic version, the Arabic version prevails in the event of any conflict.

> **The six documents:** [Privacy](PRIVACY.md) · [Terms](TERMS.md) · [User Agreement](USER_AGREEMENT.md) · [Minors Privacy](MINORS_PRIVACY.md) · [Content Guidelines](CONTENT_GUIDELINES.md) · [Data Processing](DATA_PROCESSING.md)

## Table of contents

1. [Scope, roles and relationship to the Privacy Notice](#en-1)
2. [Architecture and data flows](#en-2)
3. [Data categories and purposes](#en-3)
4. [Per-service processing](#en-4)
5. [Telemetry, diagnostics and opt-in](#en-5)
6. [Subprocessors and third parties](#en-6)
7. [International transfers](#en-7)
8. [Security measures](#en-8)
9. [Retention and deletion](#en-9)
10. [Data subject requests](#en-10)
11. [Changes and contact](#en-11)

---

<a id="en-1"></a>
## 1. Scope, roles and relationship to the Privacy Notice

1.1 Dunimd, as controller, determines the purposes and means of processing personal data in the services it provides directly. Where a service provider processes data on our behalf, it acts as our processor under our instructions and contracts.

1.2 In enterprise services, the customer may be the controller and Dunimd the processor under a separate data processing agreement (DPA). That agreement sets the parties' roles, processing instructions, security, breach notice, audit and deletion terms.

1.3 The [Privacy Notice](PRIVACY.md) explains individuals' rights and the bases for processing; this document explains technical and organisational flows. Mandatory law prevails in case of conflict.

<a id="en-2"></a>
## 2. Architecture and data flows

2.1 **Local mode:** Encre Agent is local-first. Agent definitions, prompts, responses, chat history, memory, settings, API keys and integrations remain on the user's device. The application does not send that data to Dunimd merely because the user runs it locally.

2.2 **Cloud features:** data is processed on our servers only when the user enables a cloud feature such as an account, billing, support, hosted inference or optional cloud storage. Only the data needed for that feature is sent.

2.3 **User-configured providers:** when a user configures an LLM provider or external service, Encre Agent sends content **directly from the user's device** to that provider. Dunimd is not an intermediary for that transfer and does not control the provider's processing.

2.4 **Hosted inference:** PiscesLx processes requests to generate responses and does not store prompts or responses by default. Retained operational, billing and security metadata is limited to timestamps, model IDs, token counts, latency and error codes.

2.5 **Telemetry:** off by default and enabled only with explicit consent. When enabled, it sends bounded operational events and does not include keystrokes, screen recordings, clipboard contents or full chat history.

<a id="en-3"></a>
## 3. Data categories and purposes

| Category | Examples | Purposes | Basis |
|---|---|---|---|
| Account data | Account ID, email, name, account settings | Account creation, sign-in, support, security | Contract, legitimate interests |
| Billing data | Name, billing address, transaction record, tax | Billing, accounting, fraud prevention, compliance | Contract, legal obligation |
| Support data | Request text, attachments, support correspondence | Responding to requests, troubleshooting, quality | Contract, legitimate interests |
| Optional telemetry | Feature type, error code, latency, app version | Stability, diagnostics, performance | Consent |
| Hosted inference data | Timestamps, model ID, token counts, latency, error code | Inference, billing, security, aggregate analysis | Contract, legitimate interests |
| Security and audit logs | IP address, access time, event, request ID | Security, fraud prevention, investigation, compliance | Legitimate interests, legal obligation |
| Device-local data | Prompts, responses, history, memory, API keys | Local features for the user | Requested service; remains on device |

3.1 We do not intentionally collect special-category or sensitive data through ordinary use, do not sell personal data and do not train models on it without separate, explicit consent.

<a id="en-4"></a>
## 4. Per-service processing

| Service | Processing role | Key points |
|---|---|---|
| **Encre Agent** | Local-first; no default cloud processing | Supports **28** chat-platform integrations, **53** LLM providers and **256** plugin packages; external providers receive content directly from the device. |
| **PiscesLx** | Controller for hosting, fine-tuning and hosted inference | Processes prompts to generate responses; does not store them by default; limited metadata. |
| **Dunimd Enterprise** | Controller or processor depending on the agreement | Enterprise DPA where needed; administration, access control and audit. |
| **StadionOS** | Operating-system project under a separate licence | This document does not cover its standalone processing except when used with Dunimd services. |
| **Dunimd Cloud** | Optional managed cloud services | Processing depends on the service enabled and the order; common security measures apply. |
| **Dunimd Studio** | Environment for configuring and managing Dunimd solutions | Processes account settings and projects the user chooses to store in the cloud. |
| **Dunimd Support** | Technical and operational support | Processes contact and request data and attachments needed for support. |

<a id="en-5"></a>
## 5. Telemetry, diagnostics and opt-in

5.1 Telemetry is **off by default** in Encre Agent and is enabled only with separate explicit consent. Activation must be clear and withdrawable at any time in the application settings.

5.2 Telemetry does not collect keystrokes, screen recordings, clipboard contents, full chat history, prompts or responses. It is limited to bounded operational events such as feature type, error code, latency and application version.

5.3 You may withdraw consent at any time; we then stop new collection and delete related telemetry under the retention schedule, without affecting earlier lawful processing.

<a id="en-6"></a>
## 6. Subprocessors and third parties

6.1 We use service providers by function: cloud hosting, billing and payments, technical support, email, security and monitoring, and operational analytics where telemetry is enabled. They are bound by confidentiality, security and data-processing terms.

6.2 AI providers and services configured by the user are not our subprocessors for that direct transfer, because content goes directly from the user's device to them. Their own terms and policies apply.

6.3 Enterprise customers may request the current subprocessor list under their DPA. We notify customers of material changes where the DPA or law requires.

6.4 We do not sell personal data or share it for independent marketing. We may disclose it to competent authorities where legally required or to protect safety or rights, and to a successor in a reorganisation with continued protection.

<a id="en-7"></a>
## 7. International transfers

7.1 In local mode we make no international transfer on our part. When a user configures an external provider, the user may transfer content directly from their device to that provider under its terms.

7.2 When we transfer personal data outside the Kingdom, we follow the **Personal Data Protection Law**, its regulations and SDAIA rules, such as an adequate level of protection or approved standards, contractual and other appropriate safeguards, a documented risk assessment, and any approval, permit or registration required by SDAIA. We document and review these arrangements.

7.3 We do not transfer data to a prohibited country or entity, and we apply any special restrictions on sensitive data or children's data.

<a id="en-8"></a>
## 8. Security measures

8.1 We use **TLS 1.2 or higher** for transport, **AES-256-GCM** at rest for API keys and sensitive data, least-privilege access, access and audit logging, environment separation, periodic security review and protected backups.

8.2 We maintain incident management and breach response. If a personal data breach occurs, we notify **SDAIA** and affected individuals **without undue delay** under the Personal Data Protection Law, its regulations and SDAIA rules, including any deadline or procedure SDAIA sets.

8.3 Report vulnerabilities under [docs/SECURITY.md](../../../SECURITY.md) or to dunimd@outlook.com with the subject "Security". We welcome responsible disclosure and prohibit retaliation against reporters.

<a id="en-9"></a>
## 9. Retention and deletion

| Category | Retention period |
|---|---|
| Device-local data | Until the user deletes it or uninstalls the app; the user's own backups are outside our control |
| Account data | Life of the account + **12 months** after closure |
| Billing and accounting records | **5 years** after the transaction or the period required by law |
| Support tickets | **24 months** after ticket closure |
| Optional telemetry | Up to **12 months**, then aggregated or deleted |
| Hosted inference metadata | Up to **90 days**, then aggregated or deleted, unless a legal or dispute need requires longer |
| Security and audit logs | **12 months**, extendable for investigation or legal obligation |
| Backups | Rotated and deleted within **90 days** unless legally required |

9.1 When the purpose ends or deletion is requested, we delete or anonymise data from active systems and instruct processors where applicable. Limited backups may persist for the period above.

9.2 We may delay deletion where retention is legally required or needed to protect our rights or prevent fraud, limiting processing to that purpose.

<a id="en-10"></a>
## 10. Data subject requests

10.1 You may exercise your rights under the [Privacy Notice](PRIVACY.md) at dunimd@outlook.com with the subject "Privacy". Requests include access, correction, deletion, restriction, objection, withdrawal of consent and portability where applicable.

10.2 We verify identity in proportion to the sensitivity of the request and respond without undue delay and within **30 days** of a complete request, unless a specific law or complexity requires a different period. We tell you about any extension and why.

10.3 If we refuse a request, we explain why and tell you how to complain to **SDAIA**, without prejudice to your right to bring a claim before the competent courts.

<a id="en-11"></a>
## 11. Changes and contact

11.1 We may update this document to reflect legal, technical or organisational changes. We publish the revised version with its effective date and give at least **30 days'** notice before material changes, unless the law or security requires a shorter period.

11.2 For questions, processing requests or subprocessor lists: **dunimd@outlook.com** with the subject "Privacy" or "Data Processing" · **https://dunimd.com**. For security disclosures see [docs/SECURITY.md](../../../SECURITY.md).

---

*This document forms part of the document set and is read with the User Agreement. It is not legal advice. Mandatory local law prevails over any conflicting provision.*
