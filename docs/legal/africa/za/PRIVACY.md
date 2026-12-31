# Privacy Notice — South Africa

**Last updated:** 29 December 2026  
**Version:** 0.5.1  
**Scope:** This Privacy Notice applies to users of Encre Agent and other Dunimd services located in, or accessing the services from, the Republic of South Africa. It should be read with the [Terms of Service](TERMS.md), [User Agreement](USER_AGREEMENT.md), [Minors' Privacy Notice](MINORS_PRIVACY.md), [Content Guidelines](CONTENT_GUIDELINES.md) and [Data Processing Overview](DATA_PROCESSING.md).  
**Language:** This notice is provided in English. Where mandatory South African law grants you stronger rights, that law prevails.

> Related documents: [Terms of Service](TERMS.md) · [User Agreement](USER_AGREEMENT.md) · [Minors' Privacy](MINORS_PRIVACY.md) · [Content Guidelines](CONTENT_GUIDELINES.md) · [Data Processing Overview](DATA_PROCESSING.md)

## Table of contents

1. [Legal framework and scope](#1-legal-framework-and-scope)
2. [Controller, contact and key definitions](#2-controller-contact-and-key-definitions)
3. [Personal data we collect and sources](#3-personal-data-we-collect-and-sources)
4. [Purposes and legal bases](#4-purposes-and-legal-bases)
5. [Local-first design and on-device data](#5-local-first-design-and-on-device-data)
6. [Sharing, processors and third parties](#6-sharing-processors-and-third-parties)
7. [International transfers](#7-international-transfers)
8. [Retention and deletion](#8-retention-and-deletion)
9. [Security and breach response](#9-security-and-breach-response)
10. [Your rights and how to exercise them](#10-your-rights-and-how-to-exercise-them)
11. [AI-specific disclosures](#11-ai-specific-disclosures)
12. [Children's privacy](#12-childrens-privacy)
13. [Changes, complaints and contact](#13-changes-complaints-and-contact)

---

## 1. Legal framework and scope

1.1 This notice explains how Dunimd processes personal information under the **Protection of Personal Information Act 4 of 2013 (POPIA)**. POPIA has been fully in force since 1 July 2021 and applies to the processing of personal information of persons in South Africa.

1.2 The following instruments also inform this notice:

| Instrument | Relevance |
|---|---|
| POPIA 4 of 2013 | General data protection, conditions for lawful processing, data subject rights, breach notification |
| Promotion of Access to Information Act 2 of 2000 (PAIA) | Access-to-information requests and the PAIA manual |
| Consumer Protection Act 68 of 2008 (CPA) | Consumer rights, direct marketing opt-in, cooling-off |
| Electronic Communications and Transactions Act 25 of 2002 (ECTA) | Electronic transactions and communications |
| Cybercrimes Act 19 of 2020 | Unlawful access, interception, data interference and harmful communications |
| Children's Act 38 of 2005 | Definition of a child and child protection |

1.3 The regulator is the **Information Regulator (South Africa)**. Complaints may be lodged with the Regulator after you have raised the matter with us. Where mandatory law gives you a higher level of protection than this notice, that law prevails.

## 2. Controller, contact and key definitions

| Item | Detail |
|---|---|
| Responsible party (controller) | Dunimd, provider of Encre Agent, PiscesLx, Dunimd Enterprise, StadionOS, Dunimd Cloud, Dunimd Studio and Dunimd Support |
| Contact | dunimd@outlook.com · https://dunimd.com |
| Security disclosure | [SECURITY.md](../../../SECURITY.md) |
| Source code | https://github.com/Dunimd/encre-agent and https://gitee.com/dunimd/encre-agent |

2.1 "Personal information" means information relating to an identifiable person as defined in POPIA s.1. "Processing" has the meaning in POPIA s.1. "Data subject" means the person to whom the information relates. "Operator" means a person who processes personal information for a responsible party under contract, as defined in POPIA s.1.

2.2 Encre Agent is developed by Dunimd and is open source under the Apache License 2.0. For optional hosted services, Dunimd acts as the responsible party unless a separate enterprise agreement states otherwise.

## 3. Personal data we collect and sources

3.1 **Local-first by default.** Agent definitions, prompts, responses, chat history, memory, settings, API keys and integration configuration stay on your device unless you enable a cloud feature or configure a third-party provider.

3.2 **Account and billing data** (only if you create an account or buy a paid service): name, email address, organisation, billing details and transaction records. Source: you or your payment provider.

3.3 **Support data**: messages, attachments and diagnostic details you send to Dunimd Support. Source: you.

3.4 **Optional cloud-service metadata**: timestamps, model identifiers, token counts, latency and error codes for hosted inference. Prompts and responses are not stored server-side by default.

3.5 **Opt-in telemetry**: usage and performance events only if you explicitly enable telemetry. Telemetry is off by default and is not a condition of using Encre Agent.

3.6 **We do not collect special personal information** (for example health, biometric or religious information) through ordinary use of the services, and we do not collect keystrokes, screen content, clipboard data or full chat history.

3.7 **No sale.** We do not sell personal information and do not use it for behavioural advertising.

## 4. Purposes and legal bases

| Purpose | POPIA s.11 ground |
|---|---|
| Providing the services you request | Performance of a contract (s.11(1)(b)) |
| Account, billing and support | Performance of a contract; legal obligation (s.11(1)(b), (c)) |
| Security, abuse prevention and incident response | Legitimate interests (s.11(1)(f)) |
| Opt-in telemetry and optional cloud features | Consent (s.11(1)(a)) |
| Compliance with tax, accounting and lawful requests | Legal obligation (s.11(1)(c)) |
| Direct marketing (if ever offered) | Consent under POPIA s.69; opt-in only |

4.1 We do not use your prompts, responses or other user content to train AI models without your separate, explicit opt-in. You may withdraw consent at any time without affecting processing already carried out.

## 5. Local-first design and on-device data

5.1 Encre Agent keeps agent definitions, prompts, responses, chat history, memory, settings, API keys and integrations on your device by default. You control export, backup and deletion of this data.

5.2 API keys are encrypted at rest with AES-256-GCM. Network transport uses TLS 1.2 or higher.

5.3 Optional cloud features send only the data needed for the feature you enable. You can disable telemetry and cloud features at any time in the application settings.

5.4 If you configure a third-party AI provider, your device sends content directly to that provider; Dunimd is not an intermediary for that transfer. See section 6.

## 6. Sharing, processors and third parties

6.1 We do not sell personal information. We share it only as described below.

6.2 **Operators and service providers**: hosting, payment processing, email and support providers, bound by written agreements that meet POPIA s.20–21 (including security safeguards and confidentiality). They process personal information only on our instructions.

6.3 **User-configured providers**: when you configure an AI provider, content goes directly from your device to that provider under that provider's own terms and privacy notice. Dunimd does not receive that content as an intermediary.

6.4 **Legal requests**: we may disclose information where required by law, court order or a valid request from a competent authority, and we review each request for validity and scope.

6.5 **Business transfer**: if Dunimd or a service is reorganised, merged or sold, personal information may be transferred as part of that transaction, subject to POPIA safeguards and notice.

## 7. International transfers

7.1 **Local mode:** because data stays on your device, no international transfer by Dunimd occurs in local mode.

7.2 **User-configured providers:** your device may transfer content directly to a provider outside South Africa; that transfer is governed by the provider's terms and your configuration.

7.3 **Our transfers:** where Dunimd or its operators transfer personal information outside South Africa, we rely on POPIA s.72 conditions — adequate protection in the destination, binding rules or contract, the data subject's consent, or necessity for contract performance or legal claims. Where POPIA s.58 requires prior authorisation from the Information Regulator, we will obtain it. Transfers to a destination with adequate protection are assessed against the Information Regulator's list and applicable law.

## 8. Retention and deletion

| Category | Typical retention |
|---|---|
| Local device data | Until you delete it on your device |
| Account and billing records | Duration of the account plus statutory tax and accounting periods |
| Support correspondence | Up to 3 years after resolution, unless needed for a legal claim |
| Cloud-service metadata | Up to 90 days |
| Opt-in telemetry | Up to 90 days |
| Security and audit logs | Up to 12 months, unless a longer period is required by law |

8.1 We delete or de-identify personal information when it is no longer needed for the purpose for which it was collected, subject to legal retention obligations.

8.2 You may request deletion of account and cloud data by contacting dunimd@outlook.com. We respond within a reasonable period and confirm completion. Backup copies are purged on the normal backup cycle, typically within 90 days.

## 9. Security and breach response

9.1 We maintain appropriate, reasonable technical and organisational measures to secure personal information, including TLS 1.2 or higher in transit, AES-256-GCM for API keys at rest, least-privilege access, audit logging, access reviews and staff confidentiality obligations.

9.2 We test and review safeguards and maintain an incident response process. Vulnerabilities may be reported under [SECURITY.md](../../../SECURITY.md).

9.3 **Breach notification:** if there are reasonable grounds to believe that personal information has been accessed or acquired by an unauthorised person, we notify the Information Regulator and the affected data subjects **as soon as reasonably possible** after discovery, as required by POPIA s.22, and cooperate with the Regulator. Where a processor detects a breach, it notifies us without undue delay.

9.4 Notices describe the nature of the breach, the likely consequences, the measures taken or proposed, and contact details for further information.

## 10. Your rights and how to exercise them

10.1 Under POPIA you may:

- request **access** to your personal information (s.23) and the record of processing;
- request **correction** of inaccurate, incomplete or misleading information (s.24);
- request **deletion** of information that is no longer authorised to be retained (s.24);
- **object** to processing based on legitimate interests (s.11(3));
- **withdraw consent** at any time where processing is based on consent;
- request **portability** of information you provided, where applicable;
- lodge a **complaint** with the Information Regulator.

10.2 To exercise a right, email dunimd@outlook.com with the subject "Privacy". We may verify your identity and respond within a reasonable period, generally within 30 days, or sooner where law requires. We do not charge a fee except where law permits.

10.3 You may also submit a PAIA request for records. Our PAIA manual is available on request. If you are dissatisfied with our response, you may complain to the Information Regulator.

## 11. AI-specific disclosures

11.1 AI outputs are probabilistic and may be inaccurate, incomplete or biased. You must verify outputs before professional, legal, medical, financial or safety-critical use. Outputs are not a substitute for professional advice.

11.2 We do not train models on your content without separate, explicit opt-in. Where you opt in to model improvement, you may withdraw at any time.

11.3 Synthetic media (images, audio, video or text generated or altered by AI) must be labelled as AI-generated where required by law or where it could mislead. Impersonating a real person without authority is prohibited.

11.4 We do not make decisions producing legal or similarly significant effects about you solely by automated means without human review.

11.5 You remain responsible for how you use outputs and for complying with POPIA and other law when processing personal information through the services.

## 12. Children's privacy

12.1 The services are not directed at children. Under the Children's Act 38 of 2005, a child is a person under 18. Where local law requires, a parent or guardian must consent to a child's use of the services.

12.2 We do not knowingly process children's personal information without the required parental or guardian consent, and we do not carry out behavioural advertising or profiling of minors. See [Minors' Privacy Notice](MINORS_PRIVACY.md).

12.3 If you believe a child has provided personal information without the required consent, contact dunimd@outlook.com with the subject "Minors" and we will take appropriate steps.

## 13. Changes, complaints and contact

13.1 We may update this notice. Material changes will be notified at least 30 days before they take effect by a notice in the service or by email, and the "Last updated" date will change. Continued use after the effective date means the updated notice applies, subject to your statutory rights.

13.2 Questions, requests and complaints: **dunimd@outlook.com** · **https://dunimd.com**. You may complain to the **Information Regulator (South Africa)**.

13.3 This notice is provided for transparency and does not constitute legal advice. Mandatory South African law prevails over any provision of this notice that conflicts with it.

---

*This document forms part of the Encre Agent legal documentation and is read with the [User Agreement](USER_AGREEMENT.md). It is not legal advice. Mandatory local law prevails.*
