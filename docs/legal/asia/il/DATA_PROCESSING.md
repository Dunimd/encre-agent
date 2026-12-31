# עיבוד מידע — מדינת ישראל | Data Processing — State of Israel

**עודכן לאחרונה: 29 בדצמבר 2026** · **Last updated: 29 December 2026** · **גרסה 0.5.1** · **Version 0.5.1**

**תחולה:** מסמך זה מתאר כיצד Dunimd מעבד מידע בעת מתן שירותיה למשתמשים בישראל, לרבות **Encre Agent**. / **Scope:** This document describes how Dunimd processes data when providing its services to users in Israel, including **Encre Agent**.

**הגרסה הקובעת:** מסמך זה מוצג בעברית ובאנגלית, והגרסה העברית קובעת ככל שהדין הישראלי מחייב. / **Prevailing version:** Provided in Hebrew and English; the Hebrew version prevails where Israeli law requires it.

**מסמכים קשורים:** [מדיניות פרטיות](PRIVACY.md) · [תנאי השירות](TERMS.md) · [הסכם המשתמש](USER_AGREEMENT.md) · [פרטיות קטינים](MINORS_PRIVACY.md) · [הנחיות תוכן](CONTENT_GUIDELINES.md) · [גילוי אבטחה](../../../SECURITY.md)

## תוכן עניינים

1. [תחולה, תפקידים ויחס להודעת הפרטיות](#he-1)
2. [ארכיטקטורה וזרימות מידע](#he-2)
3. [קטגוריות מידע ומטרות](#he-3)
4. [עיבוד לפי שירות](#he-4)
5. [טלמטריה, אבחון והסכמה](#he-5)
6. [מעבדי משנה וצדדים שלישיים](#he-6)
7. [העברות בינלאומיות](#he-7)
8. [אמצעי אבטחה](#he-8)
9. [שמירה ומחיקה](#he-9)
10. [בקשות נושאי מידע](#he-10)
11. [שינויים ויצירת קשר](#he-11)

---

## נוסח עברי

<a id="he-1"></a>
### 1. תחולה, תפקידים ויחס להודעת הפרטיות

1.1 Dunimd פועל כ"בעל שליטה" במידע שהיא קובעת את מטרות עיבודו ואמצעיו לפי חוק הגנת הפרטיות, התשמ"א-1981.

1.2 במתן שירותים לארגונים, Dunimd עשויה לפעול כ"מעבד" לפי הסכם עיבוד מידע ארגוני (DPA).

1.3 [מדיניות הפרטיות](PRIVACY.md) היא ההודעה למשתמש; מסמך זה מסביר את הזרימות והאמצעים ונקרא יחד אתה.

1.4 לפי החוק, מאגרי מידע מסוימים טעונים רישום אצל הרשות להגנת הפרטיות; אנו פועלים לפי דרישות הרישום ככל שהן חלות עלינו.

<a id="he-2"></a>
### 2. ארכיטקטורה וזרימות מידע

2.1 **מצב מקומי:** הגדרות סוכנים, הנחיות, תשובות, היסטוריה, זיכרון, הגדרות, מפתחות API ואינטגרציות נשארים במכשיר המשתמש.

2.2 **תכונות ענניות:** כשמופעלות, נשלח רק המידע הנדרש ל-Dunimd או לספקיה.

2.3 **ספקים שהמשתמש הגדיר:** מקבלים תוכן ישירות ממכשיר המשתמש; אין אנו מתווכים בהעברה.

2.4 **הסקה מתארחת:** המטא-דאטה מוגבל לחותמות זמן, מזהי מודלים, ספירות טוקנים, זמני תגובה וקודי שגיאה.

2.5 **טלמטריה:** כבויה כברירת מחדל, ואינה כוללת הקשות מקלדת, צילום מסך, לוח העתקה או היסטוריית שיחות מלאה.

<a id="he-3"></a>
### 3. קטגוריות מידע ומטרות

| קטגוריית מידע | מטרה | בסיס |
|---|---|---|
| מידע מקומי (הנחיות, תשובות, היסטוריה) | תכונות מקומיות | חוזה |
| מידע חשבון וחיוב | שירות והנהלת חשבונות | חוזה / דין |
| מידע תמיכה | מענה לבקשות | חוזה |
| טלמטריה אבחונית | שיפור יציבות | הסכמה |
| מטא-דאטה של הסקה | הפעלת שירות ואבטחה | חוזה / אינטרס לגיטימי |
| רשומות אירועי אבטחה | אבטחה ועמידה בדין | חובה חוקית |

<a id="he-4"></a>
### 4. עיבוד לפי שירות

| שירות | סוג העיבוד |
|---|---|
| Encre Agent | מקומי-תחילה; עיבוד במכשיר כברירת מחדל |
| PiscesLx | הסקה מתארחת וכיוונון עדין |
| Dunimd Enterprise | עיבוד ארגוני לפי DPA |
| StadionOS | הפעלת תשתית |
| Dunimd Cloud | שירותי ענן מנוהלים |
| Dunimd Studio | כלי בנייה ופיתוח |
| Dunimd Support | בקשות תמיכה טכנית |

<a id="he-5"></a>
### 5. טלמטריה, אבחון והסכמה

5.1 הטלמטריה **כבויה כברירת מחדל** ומופעלת רק בהסכמתך המפורשת.

5.2 אין אנו אוספים הקשות מקלדת, צילום מסך, לוח העתקה או היסטוריית שיחות מלאה.

5.3 ניתן לחזור בך מההסכמה בכל עת.

<a id="he-6"></a>
### 6. מעבדי משנה וצדדים שלישיים

6.1 אנו משתמשים בקטגוריות של מעבדי משנה (אירוח, תשלומים, תמיכה) במסגרת חוזים.

6.2 ספקים שהמשתמש הגדיר מקבלים תוכן ישירות ותנאיהם חלים.

6.3 ארגונים יכולים לקבל רשימת מעבדי משנה לפי בקשה.

6.4 **אין אנו מוכרים מידע אישי.**

<a id="he-7"></a>
### 7. העברות בינלאומיות

7.1 במצב מקומי לא מתרחשת העברה בינלאומית.

7.2 העברה ישירה לספקים שהמשתמש הגדיר נעשית לבחירתך.

7.3 כאשר אנו מעבירים מידע מחוץ לישראל, אנו פועלים בהתאם לדין הישראלי ולעמדות הרשות להגנת הפרטיות, לרבות הגנות חוזיות והסכמות נדרשות.

<a id="he-8"></a>
### 8. אמצעי אבטחה

8.1 הצפנת תעבורה TLS 1.2+ והצפנה במנוחה AES-256-GCM.

8.2 הרשאה מינימלית ורישום ביקורת.

8.3 דיווח על חולשות דרך [SECURITY.md](../../../SECURITY.md).

<a id="he-9"></a>
### 9. שמירה ומחיקה

| קטגוריה | תקופה |
|---|---|
| מידע מקומי | עד שתמחק |
| מידע חשבון | עד מחיקת החשבון |
| מטא-דאטה של הסקה | עד 90 יום |
| רשומות חיוב | בהתאם לדין |
| רשומות אירועים | תקופת חקירה ועמידה בדין |

9.1 ניתן לבקש מחיקה בכתובת dunimd@outlook.com; אנו משיבים בתוך 30 יום.

<a id="he-10"></a>
### 10. בקשות נושאי מידע

10.1 ניתן לממש את זכויותיך (עיון, תיקון, מחיקה, הגבלה, התנגדות, ניוד, חזרה מהסכמה) דרך dunimd@outlook.com בנושא "Privacy".

10.2 אנו משיבים בתוך 30 יום מקבלת הבקשה, עם הארכות המותרות בדין.

10.3 ראו [PRIVACY.md](PRIVACY.md) לפרטים.

<a id="he-11"></a>
### 11. שינויים ויצירת קשר

11.1 אנו מודיעים על שינויים מהותיים לפחות 30 יום לפני כניסתם לתוקף.

11.2 יצירת קשר: dunimd@outlook.com · https://dunimd.com.

---

## English Section

<a id="en-1"></a>
### 1. Scope, roles and relationship to the Privacy Notice

1.1 Dunimd acts as "controller" for data whose purposes and means it determines under the Privacy Protection Law 5741-1981.

1.2 For enterprise services, Dunimd may act as "processor" under an enterprise data processing agreement (DPA).

1.3 The [Privacy Notice](PRIVACY.md) is the user-facing notice; this document explains the flows and measures and is read with it.

1.4 Under the Privacy Protection Law, certain databases require registration with the Privacy Protection Authority; we comply with registration requirements to the extent they apply to us.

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

7.3 Where we transfer data outside Israel we comply with Israeli law and PPA positions, including contractual safeguards and required consents.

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

*מסמך זה מהווה חלק מהסכם המשתמש ונקרא יחד אתו, ואינו ייעוץ משפטי. הוראות הדין המקומי הקוגנטיות גוברות. / This document forms part of the User Agreement and is read with it; it is not legal advice. Mandatory local law prevails.*
