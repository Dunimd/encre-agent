# Privacy Notice – Australia

**Last updated:** 29 December 2026
**Version:** 0.5.1
**Scope:** This Privacy Notice applies to the services provided by Dunimd to users located in Australia, including Encre Agent, PiscesLx, Dunimd Enterprise, StadionOS, Dunimd Cloud, Dunimd Studio and Dunimd Support.
**Language and prevailing version:** This document is written in English. Where mandatory Australian law gives you a right or protection that differs from this Notice, that law prevails.

> Documents in this set: [Privacy Notice](PRIVACY.md) · [Terms of Service](TERMS.md) · [User Agreement](USER_AGREEMENT.md) · [Minors' Privacy](MINORS_PRIVACY.md) · [Content Guidelines](CONTENT_GUIDELINES.md) · [Data Processing](DATA_PROCESSING.md)

## Contents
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
1.1 Dunimd handles personal information in accordance with the **Privacy Act 1988 (Cth)** and the **Australian Privacy Principles (APPs)**, which govern how personal information is collected, used, disclosed, stored, accessed and corrected.

1.2 Other Australian laws relevant to this Notice include:

| Instrument | Relevance to our services |
|---|---|
| Privacy Act 1988 (Cth), Part IIIC | Notifiable Data Breaches (NDB) scheme |
| Privacy and Other Legislation Amendment Act 2024 | statutory tort for serious invasions of privacy, automated decision-making transparency and the Children's Online Privacy Code |
| Australian Consumer Law (Competition and Consumer Act 2010 (Cth), Schedule 2) | consumer guarantees and fair dealing that apply alongside this Notice |
| Spam Act 2003 (Cth) | consent-based marketing and commercial electronic messages |
| Online Safety Act 2021 (Cth) | content-safety duties and reporting (see [Content Guidelines](CONTENT_GUIDELINES.md)) |
| Copyright Act 1968 (Cth) | intellectual property in user content |

1.3 The privacy regulator is the **Office of the Australian Information Commissioner (OAIC)** (oaic.gov.au). The **eSafety Commissioner** (esafety.gov.au) is the regulator for online safety matters.

1.4 This Notice is a transparency document read with the [User Agreement](USER_AGREEMENT.md), the [Terms of Service](TERMS.md), the [Minors' Privacy Notice](MINORS_PRIVACY.md), the [Content Guidelines](CONTENT_GUIDELINES.md) and the [Data Processing Overview](DATA_PROCESSING.md). Where a provision is inconsistent with mandatory Australian law, the law prevails and the rest of the Notice continues to apply.

## 2. Controller, contact and key definitions
2.1 **Controller:** Dunimd is the entity that decides why and how personal information is handled for the services described in this Notice, and is responsible for the acts and practices of its own personnel and contractors.

2.2 **Contact:** privacy questions, requests and complaints may be sent to **dunimd@outlook.com** with the subject "Privacy". General information is available at **https://dunimd.com**. Security issues should be reported as described in [docs/SECURITY.md](../../../SECURITY.md).

2.3 Key definitions: **personal information** has the meaning in the Privacy Act 1988 (Cth) (information or an opinion about an identified individual, or an individual who is reasonably identifiable); **sensitive information** includes health, biometric, racial or ethnic origin, political opinion, religious belief, sexual orientation and criminal-record information (Privacy Act, s 6); **local-first** means the core functions of Encre Agent run on your device and your data stays there unless you enable a cloud feature or connect a third-party provider; **telemetry** means optional diagnostic and usage data you may choose to send to us.

## 3. Personal data we collect and sources
3.1 **Local-first by design.** Encre Agent is a cross-platform agentic AI client. Agent definitions, prompts, responses, chat history, memory, settings, API keys and integration credentials are stored on your device by default. We do not receive them unless you enable an optional cloud feature or configure a third-party provider.

3.2 We collect personal information only in the following circumstances:

| Category | Examples | Source | When collected |
|---|---|---|---|
| Account data | name or display name, email address, account identifier | you | when you create an account for a cloud or paid service |
| Billing data | billing contact, transaction identifiers, tax details | you and payment processors | when you purchase a paid service |
| Support data | correspondence, attachments you send, diagnostic details you volunteer | you | when you contact support |
| Service and security metadata | timestamps, IP address, device and client version, error codes, request identifiers | automatically | when you use a cloud feature or visit our website |
| Opt-in telemetry | crash reports, feature-usage counters, performance diagnostics | you (opt-in) | only after you turn telemetry on |
| Hosted inference metadata (PiscesLx) | timestamps, model IDs, token counts, latency, error codes | automatically | when you use hosted inference |
| Website and marketing data | cookie preferences, email engagement, unsubscribe status | you and standard web technologies | when you visit our site or subscribe to updates |

3.3 **No sensitive information by ordinary use.** The ordinary use of our services does not require health, biometric, political, religious, sexual-orientation or criminal-record information. If you include sensitive information in prompts, support messages or content you choose to upload, you do so voluntarily and should avoid unnecessary details.

3.4 **No keystrokes, screen contents, clipboard or full history.** We do not collect keystrokes, screen captures, clipboard contents or your complete chat history. Telemetry is off by default and never includes prompt or response content. We do not sell personal information or share it for cross-context behavioural advertising.

## 4. Purposes and legal bases
4.1 The APPs do not use the European "legal basis" labels, but in practice we rely on the following grounds permitted by the Privacy Act:

| Purpose | Ground under the APPs | Notes |
|---|---|---|
| Providing, maintaining and securing the services | reasonably necessary to provide the service you requested (APP 3, APP 6) | authentication, cloud features and abuse prevention |
| Processing payments and accounting | reasonably necessary for the contract and legal obligations (APP 6; tax law) | billing records kept as required by law |
| Customer support | consent or reasonable expectation arising from your request (APP 3) | only the details needed to resolve your request |
| Opt-in telemetry and diagnostics | your consent (APP 3) | withdrawable at any time in the settings |
| Hosted inference operation (PiscesLx) | reasonably necessary to provide the service you requested | request content processed transiently; metadata limited |
| Security, fraud prevention and incident response | reasonably necessary for our functions (APP 6) and APP 11 | least-privilege access and audit logging apply |
| Legal claims and regulatory compliance | required or authorised by law (APP 6, APP 11) | disclosure only where legally required |
| Marketing (where you opt in) | your consent (Spam Act 2003; APP 7) | every message includes an unsubscribe mechanism |

4.2 **No model training without consent.** We do not use your prompts, responses, files or other user content to train or fine-tune AI models unless you give separate, explicit, opt-in consent. Local content is never uploaded for training.

4.3 Where we rely on consent, you may withdraw it at any time. Withdrawal does not affect processing carried out before the withdrawal and may mean that a feature that depends on the consent is no longer available.

## 5. Local-first design and on-device data
5.1 **What stays on your device.** By default the following remain on your device and are not transmitted to Dunimd: agent definitions, system prompts, your prompts and model responses, chat history, memory files, workspace files you open, settings, API keys, integration credentials and plugin configuration.

5.2 **User controls.** You can delete conversations, memories, agents and workspace data at any time through the application; export data in the formats the application provides; disable telemetry; remove integrations; and uninstall the application. Deleting local data in the application removes it from your device, subject to your operating system's backup and file-recovery behaviour.

5.3 **API keys and secrets.** API keys stored by Encre Agent are encrypted at rest with **AES-256-GCM** and are never sent to Dunimd except as part of a request you configure to a provider. You remain responsible for keeping your device and credentials secure.

5.4 **No server-side prompt storage by default.** Prompts and responses are not stored on Dunimd servers by default. If you enable a cloud feature that requires server-side processing, the relevant processing is described in section 3 and in the [Data Processing Overview](DATA_PROCESSING.md). When you configure an AI provider or integration, your device sends content directly to that provider; Dunimd is not an intermediary for that transfer (see section 6).

## 6. Sharing, processors and third parties
6.1 **No sale.** We do not sell personal information and do not rent it for marketing.

6.2 **Service providers (processors).** We use providers for hosting, content delivery, payment processing, email delivery, error monitoring (only if telemetry is enabled) and customer support tooling. They act on our instructions under written contracts that require confidentiality, security and restricted use, and they may not use your information for their own purposes.

6.3 **User-configured AI providers and integrations.** Encre Agent supports **53 LLM providers**, **28 chat-platform integrations** and **256 plugin packages**. When you connect a provider or integration, your device transmits the relevant content directly to that third party, which handles it under its own terms and privacy notice; we are not the intermediary and do not control its processing.

6.4 **Legal requests.** We disclose personal information where required or authorised by Australian law, a valid court order or a lawful request from a regulator or law-enforcement agency, and where we believe disclosure is necessary to prevent serious harm. We review requests for validity and scope, disclose only the minimum necessary, and notify affected users where lawful.

6.5 **Business transfer and aggregated data.** If Dunimd is involved in a merger, acquisition, reorganisation or sale of assets, personal information may be transferred as part of that transaction; the recipient will be required to honour this Notice, and we will notify you of any change of controller before your information is used for a new purpose. We may use aggregated and de-identified information that cannot reasonably identify you to improve our services and for security research, and we do not attempt to re-identify it.

## 7. International transfers
7.1 **Local mode.** When you use Encre Agent in local mode, no personal information is transferred to us or overseas by us.

7.2 **Device-direct transfers.** When you configure a third-party provider, your device sends content directly to that provider, which may be located outside Australia. That transfer is made by you, not by Dunimd, and the provider's own privacy notice governs it.

7.3 **Our transfers.** Where we disclose personal information to an overseas recipient (for example, a cloud host or support provider), we take reasonable steps to ensure the recipient does not breach the APPs, as required by **APP 8**. In practice we use contractual data-protection terms consistent with recognised international standards, security assessments and access controls, and we take into account whether the recipient is subject to a substantially similar law or a binding scheme. If you would like details of the safeguards applied to a particular transfer, contact us at dunimd@outlook.com.

## 8. Retention and deletion
8.1 We keep personal information only for as long as it is needed for the purpose for which it was collected or as required by law.

| Category | Retention period |
|---|---|
| Account data | while your account is active, then deleted within 30 days after account closure or a valid deletion request |
| Billing and transaction records | for the period required by tax and accounting law (generally 5 years) |
| Service and security metadata | maximum 30 days, unless needed for an ongoing security investigation |
| Opt-in telemetry and diagnostics | maximum 90 days from collection |
| Hosted inference request content (PiscesLx) | processed transiently and deleted after processing |
| Hosted inference metadata | maximum 90 days |
| Support correspondence | 24 months after the ticket is closed |
| Marketing preferences and unsubscribe records | until you unsubscribe, plus the period needed to honour your opt-out |

8.2 **Deletion requests.** You may ask us to delete personal information we hold about you. We will delete or de-identify it unless we are required or authorised by law to retain it; where we cannot delete data, we will tell you why and restrict its use.

8.3 **Backups and local data.** Data in encrypted backups is deleted in the normal backup rotation, which is at most 90 days; backup copies are not used for any other purpose and are restored only where necessary for disaster recovery. Data that remains on your device is deleted by you through the application or your operating system; we cannot delete local data remotely because we do not hold it.

## 9. Security and breach response
9.1 We take reasonable steps to protect personal information from misuse, interference, loss, unauthorised access, modification and disclosure, as required by **APP 11**.

9.2 Our measures include:

- encryption of data in transit using **TLS 1.2 or higher**;
- encryption of API keys and other secrets at rest using **AES-256-GCM**;
- least-privilege access, with administrative access limited to personnel who need it;
- audit logging of administrative and security-relevant actions;
- secure development practices, dependency review and vulnerability management;
- contractual security obligations for processors; and
- a vulnerability disclosure process described in [docs/SECURITY.md](../../../SECURITY.md).

9.3 **Notifiable Data Breaches scheme.** We maintain an incident-response plan. If we become aware of a suspected eligible data breach, we assess it within **30 days** as required by Part IIIC of the Privacy Act. Where the breach is likely to result in serious harm to affected individuals, we notify the **OAIC** and affected individuals as soon as practicable, including the nature of the breach, the information involved, the likely consequences and the steps taken or recommended. If you suspect a security incident involving your account, contact us immediately at dunimd@outlook.com; we may reset credentials, suspend affected features or require additional verification while we investigate.

## 10. Your rights and how to exercise them
10.1 **Access (APP 12).** You may request access to the personal information we hold about you. We will respond within a reasonable period, generally **30 days**, and will provide access in the manner you request where practicable. We may charge a reasonable fee for copying or sending information, but not for making the request. We may refuse access in the limited circumstances permitted by the Privacy Act and will explain any refusal and available review options.

10.2 **Correction (APP 13).** You may ask us to correct personal information that is inaccurate, out of date, incomplete, irrelevant or misleading. We will respond within **30 days** and will take reasonable steps to correct it and notify any recipient who received the information, where required.

10.3 **Other requests.** You may also ask us to delete personal information we hold (see section 8); restrict or stop a particular use where the APPs or other law allow it; withdraw consent to telemetry or marketing; provide a portable copy of information you gave us in a structured, commonly used format; and explain our automated decision-making and the information used in it.

10.4 **How to exercise.** Send your request to **dunimd@outlook.com** with the subject "Privacy". We may need to verify your identity before acting, and we will tell you what is needed. An authorised agent may act on your behalf with your written authority.

10.5 **Complaints.** If you are unhappy with how we handle your personal information, contact us first at dunimd@outlook.com with the subject "Privacy Complaint". We aim to respond within **30 days**. If you are not satisfied, or if you prefer, you may complain to the **OAIC** (oaic.gov.au), which generally expects you to have raised the matter with us first.

10.6 **Automated decisions.** You have the right to request information about automated decision-making that significantly affects you, including the kinds of information used and the logic involved, to the extent required by the Privacy Act and the Privacy and Other Legislation Amendment Act 2024.

## 11. AI-specific disclosures
11.1 **No training without consent.** We do not train or fine-tune models on your prompts, responses or other user content without separate, explicit, opt-in consent. We do not sell your content or use it for advertising.

11.2 **Probabilistic outputs.** AI outputs are generated probabilistically and may be inaccurate, incomplete, biased or out of date. You must verify outputs before using them for professional, legal, medical, financial, safety-critical or other important decisions. Our services are not a substitute for qualified professional advice.

11.3 **Human review and transparency.** Where an output is used to make a decision about a person, a human should review the output and the information behind it. We do not use user content to make automated decisions about users' rights or access. Where you interact with an AI system through our services, you are informed that you are interacting with AI, and synthetic media is labelled as required by applicable law and our [Content Guidelines](CONTENT_GUIDELINES.md).

11.4 **Third-party models and no advertising profiles.** When you connect a third-party provider, that provider's practices (including any model training it performs) are governed by its own terms, which you should review before sending content. We do not build behavioural advertising profiles from your use of Encre Agent, and we do not use minors' data for advertising or profiling.

## 12. Children's privacy
12.1 Our services are **not directed at children under 13**. We do not knowingly collect personal information from children under 13. If we learn that we have collected personal information from a child under 13 without appropriate consent, we will delete it promptly.

12.2 Where Australian law requires consent from a parent or guardian, or where a user is under 18, we require parental or guardian consent as a prudent standard. We apply additional safeguards for young users, including no behavioural advertising and no profiling, and we support the **Children's Online Privacy Code** being developed by the eSafety Commissioner under the Online Safety Act 2021 and will align our practices with it when it takes effect.

12.3 Parents and guardians can contact **dunimd@outlook.com** with the subject "Minors" to request access to, correction of or deletion of a child's information. See the [Minors' Privacy Notice](MINORS_PRIVACY.md) for details.

## 13. Changes, complaints and contact
13.1 We may update this Notice to reflect changes in our services, technology or legal obligations. We will publish the updated Notice with a new "Last updated" date and version number, and we will give at least **30 days' notice** of material changes by email, in-app notice or on our website before they take effect. Where the change requires your consent, we will ask for it.

13.2 If you have a question, request or complaint, contact **dunimd@outlook.com** (subject "Privacy") or write through **https://dunimd.com**. We aim to acknowledge privacy requests within 5 business days and to resolve complaints within 30 days. You may complain to the **OAIC** at oaic.gov.au if you are not satisfied with our response, and may contact the **eSafety Commissioner** (esafety.gov.au) about online-safety matters.

13.3 This Notice is available in English. If you need it in another language or accessible format, contact us and we will try to help.

---

*This document forms part of and is to be read with the User Agreement and the other documents in this set. It is provided for information and does not constitute legal advice. Where mandatory Australian law provides a right or protection that differs from this Notice, that law prevails.*
