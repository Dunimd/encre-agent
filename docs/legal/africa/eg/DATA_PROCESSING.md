# معالجة البيانات — جمهورية مصر العربية | Data Processing — Arab Republic of Egypt

**آخر تحديث: 29 ديسمبر 2026** · **Last updated: 29 December 2026** · **الإصدار 0.5.1** · **Version 0.5.1**

**النطاق:** يصف هذا المستند كيفية معالجة Dunimd للبيانات عند تقديم خدماتها للمستخدمين في مصر، بما فيها **Encre Agent**. / **Scope:** This document describes how Dunimd processes data when providing its services to users in Egypt, including **Encre Agent**.

**النسخة النافذة:** يُقدَّم هذا المستند بالعربية والإنجليزية، والنسخة العربية نافذة حيثما يقتضي القانون المصري ذلك. / **Prevailing version:** Provided in Arabic and English; the Arabic version prevails where Egyptian law requires it.

**المستندات ذات الصلة:** [سياسة الخصوصية](PRIVACY.md) · [الشروط](TERMS.md) · [اتفاقية المستخدم](USER_AGREEMENT.md) · [خصوصية الأطفال](MINORS_PRIVACY.md) · [إرشادات المحتوى](CONTENT_GUIDELINES.md) · [الإفصاح الأمني](../../../SECURITY.md)

## المحتويات

1. [النطاق والأدوار والعلاقة بسياسة الخصوصية](#ar-1)
2. [الهيكل وتدفقات البيانات](#ar-2)
3. [فئات البيانات والأغراض](#ar-3)
4. [المعالجة حسب الخدمة](#ar-4)
5. [القياس عن بُعد والتشخيص والموافقة](#ar-5)
6. [المعالجون الفرعيون والأطراف الثالثة](#ar-6)
7. [النقل الدولي](#ar-7)
8. [تدابير الأمن](#ar-8)
9. [الاحتفاظ والحذف](#ar-9)
10. [طلبات أصحاب البيانات](#ar-10)
11. [التغييرات والاتصال](#ar-11)

---

## القسم العربي

<a id="ar-1"></a>
### 1. النطاق والأدوار والعلاقة بسياسة الخصوصية

1.1 يعمل Dunimd بوصفه «المسؤول عن المعالجة» للبيانات التي يحدد أغراضها ووسائلها بموجب قانون حماية البيانات الشخصية رقم 151 لسنة 2020 ولائحته التنفيذية.

1.2 عند تقديم الخدمات للمؤسسات، قد يعمل Dunimd «معالجًا» بموجب اتفاقية معالجة بيانات مؤسسية (DPA).

1.3 [سياسة الخصوصية](PRIVACY.md) إشعار للمستخدم؛ وهذا المستند يوضح التدفقات والتدابير، ويُقرأ معها.

1.4 يقتضي القانون المصري حصول المسؤولين عن المعالجة على ترخيص من الجهة المختصة، وتعيين ممثل محلي للمسؤولين الأجانب حيث ينطبق؛ نلتزم بذلك وفق الإجراءات التنظيمية.

<a id="ar-2"></a>
### 2. الهيكل وتدفقات البيانات

2.1 **الوضع المحلي:** تبقى تعريفات الوكلاء والأوامر والردود والسجل والذاكرة والإعدادات ومفاتيح API والتكاملات على جهاز المستخدم.

2.2 **الميزات السحابية:** عند تفعيلها، تُرسل البيانات الضرورية فقط إلى خوادم Dunimd أو مزودي الخدمة.

2.3 **المزودون المهيؤون من المستخدم:** يتلقون المحتوى مباشرة من جهاز المستخدم؛ ولسنا وسيطًا في هذا النقل.

2.4 **الاستدلال المستضاف:** تقتصر البيانات الوصفية على الطوابع الزمنية ومعرّفات النماذج وأعداد الرموز وزمن الاستجابة ورموز الأخطاء.

2.5 **القياس عن بُعد:** معطّل افتراضيًا، ولا يتضمن ضغطات المفاتيح أو لقطات الشاشة أو الحافظة أو سجل المحادثات الكامل.

<a id="ar-3"></a>
### 3. فئات البيانات والأغراض

| فئة البيانات | الغرض | الأساس |
|---|---|---|
| بيانات محلية (أوامر، ردود، سجل) | تشغيل الوظائف المحلية | العقد |
| بيانات الحساب والفوترة | تقديم الخدمة والمحاسبة | العقد / القانون |
| بيانات الدعم | الاستجابة للطلبات | العقد |
| القياس عن بُعد التشخيصي | تحسين الاستقرار | الموافقة |
| البيانات الوصفية للاستدلال | تشغيل الخدمة والأمن | العقد / المصلحة المشروعة |
| سجلات الحوادث الأمنية | الأمن والامتثال | التزام قانوني |

<a id="ar-4"></a>
### 4. المعالجة حسب الخدمة

| الخدمة | نوع المعالجة |
|---|---|
| Encre Agent | محلي أولًا؛ معالجة على الجهاز افتراضيًا |
| PiscesLx | استدلال مستضاف وتخصيص نماذج |
| Dunimd Enterprise | معالجة مؤسسية بموجب DPA |
| StadionOS | تشغيل البنية التحتية |
| Dunimd Cloud | خدمات سحابية مُدارة |
| Dunimd Studio | أدوات البناء والتطوير |
| Dunimd Support | دعم فني وطلبات |

<a id="ar-5"></a>
### 5. القياس عن بُعد والتشخيص والموافقة

5.1 القياس عن بُعد **معطّل افتراضيًا** ولا يُفعَّل إلا بموافقتك الصريحة.

5.2 لا نجمع ضغطات المفاتيح أو لقطات الشاشة أو الحافظة أو سجل المحادثات الكامل.

5.3 يمكنك سحب الموافقة في أي وقت.

<a id="ar-6"></a>
### 6. المعالجون الفرعيون والأطراف الثالثة

6.1 نستخدم فئات من المعالجين الفرعيين (الاستضافة، الدفع، الدعم) بموجب عقود.

6.2 المزودون المهيؤون من المستخدم يتلقون المحتوى مباشرة، وتنطبق شروطهم.

6.3 يمكن للمؤسسات الحصول على قائمة المعالجين الفرعيين عند الطلب.

6.4 **لا نبيع البيانات الشخصية.**

<a id="ar-7"></a>
### 7. النقل الدولي

7.1 في الوضع المحلي لا يحدث نقل دولي.

7.2 النقل المباشر إلى المزود المهيأ يتم باختيارك.

7.3 حيث ننقل البيانات خارج مصر، نلتزم بمتطلبات قانون حماية البيانات الشخصية، بما في ذلك الضمانات التعاقدية والموافقات المطلوبة من الجهة المختصة.

<a id="ar-8"></a>
### 8. تدابير الأمن

8.1 تشفير النقل TLS 1.2+، وتشفير التخزين AES-256-GCM.

8.2 أقل صلاحية ممكنة وتسجيل التدقيق.

8.3 الإبلاغ عن الثغرات عبر [SECURITY.md](../../../SECURITY.md).

<a id="ar-9"></a>
### 9. الاحتفاظ والحذف

| الفئة | المدة |
|---|---|
| البيانات المحلية | حتى تحذفها |
| بيانات الحساب | حتى حذف الحساب |
| البيانات الوصفية للاستدلال | حتى 90 يومًا |
| سجلات الفوترة | وفق القانون |
| سجلات الحوادث | مدة التحقيق والامتثال |

9.1 يمكنك طلب الحذف عبر dunimd@outlook.com، ونستجيب خلال 30 يومًا.

<a id="ar-10"></a>
### 10. طلبات أصحاب البيانات

10.1 يمكنك ممارسة حقوقك (الوصول، التصحيح، الحذف، التقييد، الاعتراض، النقل، سحب الموافقة) عبر dunimd@outlook.com بعنوان «Privacy».

10.2 نستجيب خلال 30 يومًا من استلام الطلب، مع تمديد حيث يسمح القانون.

10.3 راجع [PRIVACY.md](PRIVACY.md) للتفاصيل.

<a id="ar-11"></a>
### 11. التغييرات والاتصال

11.1 نعلن عن التغييرات الجوهرية قبل 30 يومًا على الأقل من سريانها.

11.2 الاتصال: dunimd@outlook.com · https://dunimd.com.

---

## English Section

<a id="en-1"></a>
### 1. Scope, roles and relationship to the Privacy Notice

1.1 Dunimd acts as "controller" for data whose purposes and means it determines under Personal Data Protection Law No. 151 of 2020 and its Executive Regulations.

1.2 For enterprise services, Dunimd may act as "processor" under an enterprise data processing agreement (DPA).

1.3 The [Privacy Notice](PRIVACY.md) is the user-facing notice; this document explains the flows and measures and is read with it.

1.4 Egyptian law requires controllers to be licensed by the competent authority and, where applicable, to appoint a local representative for foreign controllers; we comply through the applicable regulatory process.

<a id="en-2"></a>
### 2. Architecture and data flows

2.1 **Local mode:** agent definitions, prompts, responses, history, memory, settings, API keys and integrations stay on the user's device.

2.2 **Cloud features:** when enabled, only the data needed is sent to Dunimd or its service providers.

2.3 **User-configured providers:** receive content directly from the user's device; we are not an intermediary for that transfer.

2.4 **Hosted inference:** metadata is limited to timestamps, model IDs, token counts, latency and error codes.

2.5 **Telemetry:** off by default; no keystrokes, screen capture, clipboard or full chat history.

<a id="en-3"></a>
### 3. Data categories and purposes

| Data category | Purpose | Basis |
|---|---|---|
| Local data (prompts, responses, history) | Local features | Contract |
| Account and billing data | Service and accounting | Contract / law |
| Support data | Responding to requests | Contract |
| Diagnostic telemetry | Stability improvement | Consent |
| Inference metadata | Service operation and security | Contract / legitimate interests |
| Security incident logs | Security and compliance | Legal obligation |

<a id="en-4"></a>
### 4. Per-service processing

| Service | Processing |
|---|---|
| Encre Agent | Local-first; on-device processing by default |
| PiscesLx | Hosted inference and fine-tuning |
| Dunimd Enterprise | Enterprise processing under a DPA |
| StadionOS | Infrastructure runtime |
| Dunimd Cloud | Managed cloud services |
| Dunimd Studio | Build and development tools |
| Dunimd Support | Technical support requests |

<a id="en-5"></a>
### 5. Telemetry, diagnostics and opt-in

5.1 Telemetry is **off by default** and enabled only with your explicit consent.

5.2 We do not collect keystrokes, screen capture, clipboard or full chat history.

5.3 You may withdraw consent at any time.

<a id="en-6"></a>
### 6. Subprocessors and third parties

6.1 We use categories of subprocessors (hosting, payments, support) under contracts.

6.2 User-configured providers receive content directly and their terms apply.

6.3 Enterprises may obtain a subprocessor list on request.

6.4 **We do not sell personal data.**

<a id="en-7"></a>
### 7. International transfers

7.1 In local mode no international transfer occurs.

7.2 Direct transfers to user-configured providers occur at your choice.

7.3 Where we transfer data outside Egypt we comply with the Personal Data Protection Law, including contractual safeguards and approvals required from the competent authority.

<a id="en-8"></a>
### 8. Security measures

8.1 TLS 1.2+ in transit and AES-256-GCM at rest.

8.2 Least-privilege access and audit logging.

8.3 Report vulnerabilities via [SECURITY.md](../../../SECURITY.md).

<a id="en-9"></a>
### 9. Retention and deletion

| Category | Period |
|---|---|
| Local data | Until you delete it |
| Account data | Until account deletion |
| Inference metadata | Up to 90 days |
| Billing records | As required by law |
| Incident records | Investigation and compliance period |

9.1 You may request deletion at dunimd@outlook.com; we respond within 30 days.

<a id="en-10"></a>
### 10. Data subject requests

10.1 You may exercise your rights (access, correction, deletion, restriction, objection, portability, withdrawal of consent) via dunimd@outlook.com with subject "Privacy".

10.2 We respond within 30 days of receipt, with extensions where the law permits.

10.3 See [PRIVACY.md](PRIVACY.md) for details.

<a id="en-11"></a>
### 11. Changes and contact

11.1 We announce material changes at least 30 days before they take effect.

11.2 Contact: dunimd@outlook.com · https://dunimd.com.

---

*يشكل هذا المستند جزءًا من اتفاقية المستخدم ويُقرأ معها، وليس استشارة قانونية. تسود أحكام القانون المحلي الآمرة. / This document forms part of the User Agreement and is read with it; it is not legal advice. Mandatory local law prevails.*
