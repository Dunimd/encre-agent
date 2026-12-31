# Privacy Notice (Singapore)

**Last updated: 29 December 2026** · **Version 0.5.1**

**Scope:** Dunimd Services — users in the Republic of Singapore.

**Language / prevailing version:** This document is written in English. It is the sole applicable version for Singapore; where any translation conflicts, the English text prevails on matters of Singapore law, without limiting any mandatory right under Singapore law.

> **Singapore six-document set:** [Privacy Notice](PRIVACY.md) · [Terms of Service](TERMS.md) · [User Agreement](USER_AGREEMENT.md) · [Minors' Privacy](MINORS_PRIVACY.md) · [Content Guidelines](CONTENT_GUIDELINES.md) · [Data Processing](DATA_PROCESSING.md)

## Table of Contents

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

## 1. Legal framework and scope

This Privacy Notice explains how Dunimd ("**Dunimd**", "**we**", "**us**") collects, uses, discloses and protects personal data when you access or use Encre Agent and the other Dunimd Services (together, the "**Services**"). It applies to users located in Singapore and to personal data collected in Singapore.

The principal law is the **Personal Data Protection Act 2012** (the "**PDPA**"), as amended by the Personal Data Protection (Amendment) Act 2020, supervised by the **Personal Data Protection Commission** ("**PDPC**"). The PDPA's **Do Not Call** provisions, the **Consumer Protection (Fair Trading) Act** ("**CPFTA**"), the **Electronic Transactions Act 2010** ("**ETA**"), and the **Penal Code**, **Computer Misuse Act 1993**, **Children and Young Persons Act** and applicable **online safety** legislation also inform how we operate. This Notice is read together with the [Terms of Service](TERMS.md), the [User Agreement](USER_AGREEMENT.md), the [Content Guidelines](CONTENT_GUIDELINES.md), the [Minors' Privacy](MINORS_PRIVACY.md) and the [Data Processing](DATA_PROCESSING.md) document.

Where this Notice conflicts with mandatory Singapore law, the mandatory law prevails. Nothing in this Notice is legal advice.

## 2. Controller, contact and key definitions

| Item | Detail |
|---|---|
| Organisation responsible for your personal data | Dunimd |
| Privacy contact | [dunimd@outlook.com](mailto:dunimd@outlook.com) (subject "Privacy") |
| Website | [dunimd.com](https://dunimd.com) |
| Supervisory authority | Personal Data Protection Commission (PDPC) |
| Security disclosure | [docs/SECURITY.md](../../../SECURITY.md) |

"**Personal data**" means data about an identifiable individual, as defined in the PDPA. "**Encre Agent**" is Dunimd's cross-platform agentic AI client, comprising Encre Agent Core, Encre Agent Harness and Encre Agent Desktop. "**Local-first**" means the default design in which your agent definitions, prompts, responses, chat history, memory, settings, API keys and integrations stay on your device. "**Hosted inference**" means model inference we run on Dunimd infrastructure, such as PiscesLx. "**User-configured provider**" means a third-party AI provider you choose and connect yourself.

## 3. Personal data we collect and sources

Encre Agent is local-first. In ordinary local use we do not receive your prompts, responses, chat history, memory, skills, settings or API keys. We collect personal data only in the following circumstances and from the following sources:

- **Account and billing data** (name, email address, organisation, payment and invoicing details, plan and entitlement records), provided by you at signup or purchase and confirmed by our payment processors.
- **Support records** (messages, attachments and diagnostics you choose to send us), provided by you when you contact Dunimd Support.
- **Opt-in telemetry and crash diagnostics** (device type, operating system version, application version, feature-usage counters and crash traces), collected only after you give explicit consent; telemetry is **off by default**.
- **Hosted-inference metadata** (timestamps, model identifiers, token counts, latency and error codes), generated when you use hosted inference such as PiscesLx; prompt and response content is **not stored server-side by default**.
- **Technical and security logs** (IP address, connection metadata, authentication events and audit records), generated automatically when you connect to a Dunimd service.

We do not ordinarily collect special-category data (such as health, biometric, religious or political data). If you voluntarily include such data in a support request or hosted prompt, you do so at your own choice and we handle it only for the purpose you provided it.

## 4. Purposes and legal bases

We process personal data for the following purposes, relying on the corresponding basis under the PDPA:

| Purpose | Basis |
|---|---|
| Providing, maintaining and securing the Services | Performance of our contract with you / legitimate interests |
| Account, billing, invoicing and tax compliance | Contract and legal obligation |
| Customer support and responding to your requests | Contract / consent / legitimate interests |
| Opt-in telemetry and product improvement | Your consent (withdrawable at any time) |
| Hosted-inference operation and capacity planning | Contract / legitimate interests, using metadata only |
| Fraud prevention, abuse detection and security monitoring | Legitimate interests and legal obligation |
| Compliance with lawful requests and applicable law | Legal obligation |

Under the PDPA we may also rely on **deemed consent** (for example, where you voluntarily provide data for a purpose that is reasonable in the circumstances) and on the **legitimate interests** and **business asset transaction** exceptions where the conditions are met. We do not use your content to train AI models without your **separate, explicit opt-in**. You may withdraw consent at any time; withdrawal does not affect processing already carried out.

## 5. Local-first design and on-device data

Encre Agent is engineered so that the following stay on your device and are not transmitted to Dunimd in local mode: agent definitions, prompts, model responses, chat and session history, memory and indexes, settings, skills, plugins and API keys. You control whether to connect a cloud backend or a user-configured provider.

API keys are encrypted at rest on your device using **AES-256-GCM**. You should protect your device with a strong passcode or biometric lock and keep your operating system and Encre Agent installation up to date. Because local data is stored on your device, backup and device-loss protection are your responsibility; we cannot recover data that never reached us.

When you enable a cloud feature (for example PiscesLx hosted inference or Dunimd Cloud), the data needed for that feature is transmitted to and processed on Dunimd infrastructure as described in the [Data Processing](DATA_PROCESSING.md) document.

## 6. Sharing, processors and third parties

We do **not sell** personal data. We disclose personal data only as follows:

- **Service providers and processors** that help us operate the Services (hosting, payment, email delivery, customer support and security), bound by written contracts and confidentiality obligations.
- **User-configured providers**: when you connect a third-party AI provider, your content is sent **directly from your device** to that provider. Dunimd is not an intermediary for that transfer, and that provider's own terms and privacy notice apply.
- **Legal and regulatory requests**: where required by law, court order or a lawful request from a Singapore authority, or to protect rights, safety and security, subject to lawful process.
- **Business transfer**: in a merger, acquisition, reorganisation or sale of assets, personal data may be transferred as part of the transaction, subject to the PDPA's business asset transaction rules and appropriate safeguards.
- **With your consent**: for any other disclosure you authorise.

We do not disclose personal data to third parties for their own marketing without your consent.

## 7. International transfers

In **pure local mode** there is no international transfer because no personal data leaves your device to us. If you configure an offshore AI provider, content flows directly from your device to that provider at your choice; Dunimd is not a party to that transfer.

Where we ourselves transfer personal data out of Singapore, we comply with **section 26 of the PDPA** and the PDPC's transfer-limitation guidance: we ensure the recipient is bound by enforceable obligations providing a comparable standard of protection, or rely on an applicable exception (such as your consent or contractual necessity). Our service providers are selected with data-protection commitments that meet this standard.

## 8. Retention and deletion

We keep personal data only for as long as needed for the purposes described above or as required by law:

| Category | Retention |
|---|---|
| Local device data | Controlled by you; deleted when you delete it on your device |
| Account and billing records | Duration of your account plus statutory tax and accounting periods |
| Support records | Up to 24 months after the request is closed |
| Hosted-inference metadata | Up to 90 days, then anonymised or deleted |
| Hosted prompt/response content | Not retained by default |
| Opt-in telemetry | Up to 12 months, then aggregated or deleted |

You may request deletion of your account and associated personal data at any time by writing to us. We will action a valid request within a reasonable time and confirm completion. Residual copies may remain in backups for a limited period until backup rotation, and in records we must keep by law.

## 9. Security and breach response

We apply reasonable security arrangements to protect personal data in our possession, including **TLS 1.2+** for transport, **AES-256-GCM** encryption for API keys at rest, least-privilege access controls, and audit logging. Our [Security disclosure](../../../SECURITY.md) process lets researchers report vulnerabilities responsibly.

Under **Part 6 of the PDPA**, if we have reason to believe that a **data breach** has occurred that results in, or is likely to result in, **significant harm** to affected individuals, or that affects **500 or more individuals**, we will notify the **PDPC** within **3 calendar days** of becoming aware of the breach, and will notify affected individuals as required. We will take reasonable steps to contain, assess and remediate the breach and to reduce harm.

## 10. Your rights and how to exercise them

Subject to the PDPA and applicable exceptions, you have the right to:

- **Access** the personal data we hold about you and information about how it has been used or disclosed;
- **Correct** inaccurate or incomplete personal data;
- **Withdraw consent** for future processing, including opt-in telemetry;
- **Request deletion** of your account and data, where applicable;
- **Ask about automated processing** and the logic involved in automated decision-making, where relevant;
- **Complain** to the PDPC if you believe we have breached the PDPA.

To exercise any right, email [dunimd@outlook.com](mailto:dunimd@outlook.com) with the subject "Privacy". We may need to verify your identity before acting. We respond to access and correction requests **within 30 days** of receiving a complete request (or such longer period as the PDPA permits, with notice). Where a fee is permitted, we will tell you before charging it. If we refuse a request, we will explain the reason.

## 11. AI-specific disclosures

- **No training without consent:** we do not use your prompts, responses or other content to train AI models without your **separate, explicit opt-in**.
- **Probabilistic outputs:** AI outputs may be inaccurate, incomplete or biased. You should verify outputs before relying on them for professional, legal, medical, financial or safety-critical purposes.
- **Human review:** where AI output affects a decision about you, you may ask for human review and may object to a solely automated decision where required by law.
- **Transparency:** we provide information about how the Services work and the role of AI, and we do not represent AI outputs as human-generated.
- **Synthetic media:** AI-generated or altered media must be labelled when published or shared.
- **Automated decision-making:** we do not make decisions with legal or similarly significant effects about you based solely on automated processing without appropriate safeguards.

## 12. Children's privacy

The Services are not directed at children. For this Notice, a minor is a person below 18 years of age, and we have regard to the **Children and Young Persons Act** and PDPC guidance. Where a child under 13 uses a service that requires an account or consent, we seek **parental or guardian consent** before collecting personal data, and we do not knowingly collect personal data from children without it. We do not carry out behavioural advertising or profiling of minors. See the [Minors' Privacy](MINORS_PRIVACY.md) document for details and guardian rights.

## 13. Changes, complaints and contact

We may update this Notice from time to time. For **material changes** we will give at least **30 days' notice** by posting the revised Notice on [dunimd.com](https://dunimd.com) and, where appropriate, by in-product or email notice. Changes do not apply retrospectively where prohibited by law.

If you have a question, concern or complaint about how we handle personal data, contact [dunimd@outlook.com](mailto:dunimd@outlook.com) (subject "Privacy") or visit [dunimd.com](https://dunimd.com). If you are not satisfied, you may complain to the **Personal Data Protection Commission** (PDPC). This Notice is not legal advice.

---

*This document forms part of and is read together with the [User Agreement](USER_AGREEMENT.md). It is not legal advice. Mandatory Singapore law prevails over anything inconsistent in this Notice.*
