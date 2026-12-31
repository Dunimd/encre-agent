# Privacy Notice (United Kingdom)

**Last updated: 29 December 2026**
**Version: 0.5.1**
**Scope:** All Dunimd services — users in the United Kingdom
**Language / prevailing version:** This English version applies to users in the United Kingdom. Where translated versions conflict, this English version prevails on matters governed by UK law.

> **Dunimd UK service documents (six-document set):**
> [Privacy Notice](PRIVACY.md) · [Terms of Service](TERMS.md) · [User Agreement](USER_AGREEMENT.md) · [Minors' Privacy Notice](MINORS_PRIVACY.md) · [Content Guidelines](CONTENT_GUIDELINES.md) · [Data Processing Rules](DATA_PROCESSING.md)

---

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

This Privacy Notice explains how Dunimd ("we", "us", "our") handles personal data in connection with **Encre Agent** and the other Dunimd services described in the [Terms of Service](TERMS.md) when used by individuals in the United Kingdom.

It is issued under and operates alongside:

- the **UK General Data Protection Regulation (UK GDPR)**, as retained and amended in UK law;
- the **Data Protection Act 2018 (DPA 2018)**, including the rules on the age of consent for information society services (section 9);
- the **Privacy and Electronic Communications (EC Directive) Regulations 2003 (PECR)**, as amended, for cookies, similar technologies and electronic marketing;
- the **Data (Use and Access) Act 2025 (DUAA)**, which amends the UK GDPR, DPA 2018 and PECR in staged commencements and is applied as and when its provisions are in force;
- guidance issued by the **Information Commissioner's Office (ICO)**.

This Notice is a transparency document and does not itself create contractual rights. It is read with the [Data Processing Rules](DATA_PROCESSING.md) and the rest of the six-document set. Where this Notice conflicts with mandatory UK law, mandatory law prevails to the extent of the conflict. Where the UK GDPR gives you a stronger right than described here, that right applies.

The services are not directed at children. See section 12 and the [Minors' Privacy Notice](MINORS_PRIVACY.md).

## 2. Controller, contact and key definitions

| Item | Details |
|---|---|
| Controller | **Dunimd** |
| Supervisory authority | **Information Commissioner's Office (ICO)** — [ico.org.uk](https://ico.org.uk) |
| Privacy contact | [dunimd@outlook.com](mailto:dunimd@outlook.com) (subject "Privacy") |
| Website | [dunimd.com](https://dunimd.com) |

**Key definitions.** "Personal data" means information relating to an identified or identifiable living individual. "Special category data" means data revealing racial or ethnic origin, political opinions, religious or philosophical beliefs, trade union membership, genetic data, biometric data for identification, health data, or data concerning sex life or sexual orientation. "Processing" means any operation performed on personal data. "Local-first" means that the primary copy of your content is stored on your own device and is not transmitted to us unless you enable a cloud feature or configure a third-party provider.

## 3. Personal data we collect and sources

Encre Agent is local-first. Agent definitions, prompts, responses, chat history, memory, settings, API keys and integration configurations stay on your device. We do not receive that content by default.

We collect only the following categories, and only where relevant:

- **Account and identity data** — name, email address, account identifier, authentication data — provided by you when you create an account for a hosted service.
- **Billing and transaction data** — plan, invoices, payment references and tax details — provided by you or generated through our payment processor (we do not store full card numbers).
- **Support correspondence** — messages, attachments and diagnostics you send to Dunimd Support.
- **Opt-in telemetry** — technical and usage events, collected **only after you opt in**, described in section 5.
- **Hosted-inference metadata** — timestamps, model identifiers, token counts, latency and error codes. **Prompts and responses are not stored server-side by default.**
- **Security and audit logs** — IP address, device and session identifiers, access timestamps — generated automatically when you use a hosted service.

We do not ordinarily collect special category data. If you voluntarily include such data in support messages or user content, you do so on your own responsibility; we do not use it for any other purpose.

## 4. Purposes and legal bases

| Purpose | UK GDPR basis |
|---|---|
| Provide, operate and maintain the services you request | Performance of a contract (Art. 6(1)(b)) |
| Process payments and maintain accounting records | Contract; legal obligation (Art. 6(1)(c)) |
| Optional telemetry and product analytics | Consent (Art. 6(1)(a)) — withdrawable at any time |
| Security, fraud prevention and abuse mitigation | Legitimate interests (Art. 6(1)(f)); the DUAA "recognised legitimate interests" basis where applicable |
| Respond to your requests and exercise your rights | Legal obligation; legitimate interests |
| Comply with legal requests and enforce our terms | Legal obligation; legitimate interests |

We do **not** sell personal data. We do **not** use your content to train models unless you give separate, explicit opt-in consent. Where processing relies on legitimate interests, we have carried out a legitimate interests assessment and you may object (section 10).

## 5. Local-first design and on-device data

- **What stays on your device:** conversations, prompts, responses, chat history, memory, agent definitions, settings, API keys and integration credentials.
- **User controls:** you can view, edit, export and delete this data locally; you can disable telemetry and cloud features at any time in the application settings.
- **API key protection:** API keys stored by Encre Agent are encrypted at rest using **AES-256-GCM**. Keys are decrypted only in memory when needed for a request you initiate.
- **Telemetry is off by default.** When enabled, telemetry is limited to technical and usage events. We do not collect keystrokes, screen captures, clipboard contents or your full chat history.
- **Device-direct connections:** requests you send to a user-configured AI provider leave your device directly to that provider.

## 6. Sharing, processors and third parties

We disclose personal data only where a lawful basis exists and only as described here:

- **Service providers (processors):** hosting, payment, email and support-tool providers acting on our written instructions under Article 28 UK GDPR terms. They may not use your data for their own purposes.
- **User-configured AI providers:** when you configure a third-party provider, your content is sent **directly from your device** to that provider. Dunimd is not an intermediary for that transfer, and the provider's own terms and privacy notice apply.
- **Legal and safety requests:** where required by law, court order or a competent authority, or where necessary to protect rights, safety and security. We assess each request for validity and minimise disclosure.
- **Business transfer:** in a merger, acquisition, reorganisation or sale of assets, personal data may transfer subject to appropriate safeguards and continued protection under this Notice.
- **No sale:** we do not sell or rent personal data, and we do not share it for cross-context behavioural advertising.

## 7. International transfers

- **Local mode:** no transfer to Dunimd occurs, because the data stays on your device.
- **Device-direct transfers:** if you configure a provider located outside the UK, you instruct that transfer directly; that provider is responsible for its own compliance.
- **Transfers by Dunimd:** where we transfer personal data out of the UK, we rely on an adequacy regulation made under UK GDPR Article 45, or on the ICO's **International Data Transfer Agreement (IDTA)** or the **UK Addendum** to the EU Standard Contractual Clauses, supported by a transfer risk assessment. You may request a copy of the relevant safeguard by emailing us.

## 8. Retention and deletion

| Data category | Retention period |
|---|---|
| Account data | While your account is active, then deleted or anonymised within 30 days of closure |
| Billing and tax records | As required by UK tax and accounting law (normally 6 years) |
| Support correspondence | Up to 24 months after the request is closed |
| Opt-in telemetry | Up to 12 months, then aggregated or deleted |
| Hosted-inference metadata | Up to 90 days, unless needed for security or billing reconciliation |
| Security and audit logs | Up to 12 months |

You may request deletion of your account and personal data at any time (section 10). We complete verified deletion requests within **one month**, extendable by up to two further months for complex requests, and inform you of any extension. Residual copies may remain in encrypted backups for a limited period until the backup cycle expires, after which they are securely deleted.

## 9. Security and breach response

We maintain technical and organisational measures proportionate to the risk, including:

- **TLS 1.2 or higher** for all data in transit;
- **AES-256-GCM** encryption for API keys and stored credentials;
- least-privilege access controls, role separation and **audit logging**;
- regular review of subprocessors and vulnerability management;
- a coordinated vulnerability disclosure process described in [docs/SECURITY.md](../../../SECURITY.md).

If we become aware of a personal data breach that is likely to result in a risk to your rights and freedoms, we notify the **ICO without undue delay and within 72 hours** where feasible, and we notify affected individuals without undue delay where there is a **high risk** to them. We keep an internal breach register and document the facts, effects and remedial measures.

## 10. Your rights and how to exercise them

Under the UK GDPR and DPA 2018 you have the right to:

1. **Access** your personal data and receive information about processing (subject access request);
2. **Rectification** of inaccurate or incomplete data;
3. **Erasure** where the grounds apply;
4. **Restriction** of processing;
5. **Objection** to processing based on legitimate interests or for direct marketing;
6. **Portability** of data you provided, where processing is based on consent or contract and is automated;
7. **Withdraw consent** at any time, without affecting the lawfulness of prior processing;
8. **Automated decision-making safeguards** — not to be subject to decisions with legal or similarly significant effects based solely on automated processing, and to request human intervention where such decisions occur.

Under the DUAA, as commenced, we conduct **reasonable and proportionate searches** when responding to subject access requests, may **stop the clock** while awaiting clarification from you, operate a complaints procedure including an electronic route, and tell you the outcome of your complaint.

Send requests to **dunimd@outlook.com** with the subject "Privacy". We normally respond within **one month** of receiving a verified request, extendable by up to two further months for complex or numerous requests. Requests are free of charge except where manifestly unfounded or excessive. If you are dissatisfied, you may complain to us or to the **ICO** ([ico.org.uk](https://ico.org.uk)).

## 11. AI-specific disclosures

- **No training without opt-in:** we do not train, fine-tune or improve models on your prompts, responses or other content without your separate, explicit opt-in consent.
- **Probabilistic outputs:** AI outputs may be inaccurate, incomplete or biased. You must verify them before professional, legal, medical, financial or safety-critical use.
- **Human review:** you remain responsible for reviewing outputs before relying on them or publishing them.
- **Transparency:** we provide information about the models and features available and about when a feature sends data to a hosted service.
- **Synthetic media:** AI-generated or manipulated media must be clearly labelled. Impersonation of real people is prohibited (see [Content Guidelines](CONTENT_GUIDELINES.md)).
- **Automated decision-making:** we do not make decisions with legal or similarly significant effects about you solely by automated means. If that changes, we will provide the information and safeguards described in section 10.

## 12. Children's privacy

The services are not directed at children. Under section 9 of the DPA 2018, the age at which a child can consent to information society services offered directly to them is **13** in the UK; below that age, parental or guardian consent is required where the law requires it. We do not knowingly collect personal data from children without appropriate consent, and we do not carry out behavioural advertising or profiling of minors. See the [Minors' Privacy Notice](MINORS_PRIVACY.md) for details. Parents and guardians can contact **dunimd@outlook.com** with the subject "Minors".

## 13. Changes, complaints and contact

We may update this Notice to reflect changes in our services or the law. For material changes we will give at least **30 days' notice** where practicable by email or in-product notice, and we will update the "Last updated" date and version above. Continued use after the effective date constitutes acceptance to the extent permitted by law; mandatory rights are unaffected.

If you have a question or complaint, contact **dunimd@outlook.com** (subject "Privacy"). You also have the right to lodge a complaint with the **ICO**. This Notice is provided in English; where translated versions conflict, the English version prevails for UK law. This Notice is **not legal advice**.

---

*This document forms part of the Dunimd UK six-document set and is read with the [User Agreement](USER_AGREEMENT.md). It is not legal advice. Mandatory UK law prevails over any conflicting provision.*
