# Data Processing (India)

**Last updated: 29 December 2026** · **Version 0.5.1**

**Scope:** Dunimd Services — users in the Republic of India.

**Language / prevailing version:** This document is written in English. It is the sole applicable version for India; where any translation conflicts, the English text prevails on matters of Indian law, without limiting any mandatory right under Indian law.

> **India six-document set:** [Privacy Notice](PRIVACY.md) · [Terms of Service](TERMS.md) · [User Agreement](USER_AGREEMENT.md) · [Minors' Privacy](MINORS_PRIVACY.md) · [Content Guidelines](CONTENT_GUIDELINES.md) · [Data Processing](DATA_PROCESSING.md)

## Table of Contents

1. [Scope, roles and relationship to the Privacy Notice](#1-scope-roles-and-relationship-to-the-privacy-notice)
2. [Architecture and data flows](#2-architecture-and-data-flows)
3. [Data categories and purposes](#3-data-categories-and-purposes)
4. [Per-service processing](#4-per-service-processing)
5. [Telemetry, diagnostics and opt-in](#5-telemetry-diagnostics-and-opt-in)
6. [Subprocessors and third parties](#6-subprocessors-and-third-parties)
7. [International transfers](#7-international-transfers)
8. [Security measures](#8-security-measures)
9. [Retention and deletion](#9-retention-and-deletion)
10. [Data subject requests](#10-data-subject-requests)
11. [Changes and contact](#11-changes-and-contact)

## 1. Scope, roles and relationship to the Privacy Notice

This document describes how **Dunimd** processes personal data across Encre Agent and the other Dunimd Services for users in India. It is a technical and operational description that supplements the [Privacy Notice](PRIVACY.md).

For personal data we process to provide the Services to you, **Dunimd is the Data Fiduciary** under the **Digital Personal Data Protection Act, 2023** ("**DPDP Act**"). Where an enterprise customer uses Dunimd Enterprise or another Service under a separate data processing agreement, Dunimd acts as a **Data Processor** on that customer's instructions and the enterprise agreement governs. Encre Agent is **local-first**, so in ordinary local use we process no user content at all. Where this document conflicts with the [Privacy Notice](PRIVACY.md) or mandatory Indian law, the [Privacy Notice](PRIVACY.md) and mandatory law prevail.

## 2. Architecture and data flows

| Mode | Data flow |
|---|---|
| **Pure local mode** | Prompts, responses, chat history, memory, settings, skills and API keys remain on your device. No data passes through Dunimd servers. |
| **Cloud feature enabled** | Only the data needed for the feature you enable (for example hosted inference or cloud sync) is transmitted to Dunimd infrastructure over **TLS 1.2+**. |
| **User-configured provider** | Content is sent **directly from your device** to the third-party provider you choose. Dunimd is not an intermediary for that transfer. |
| **Hosted inference (PiscesLx)** | Prompts and responses are processed to return results; content is not retained by default, and only metadata (timestamps, model IDs, token counts, latency, error codes) is kept. |
| **Opt-in telemetry** | Device and usage diagnostics are sent only after you give explicit consent; telemetry is **off by default**. |

## 3. Data categories and purposes

| Category | Examples | Purpose | Basis |
|---|---|---|---|
| Account data | Name, email, organisation, plan | Account management, authentication | Contract |
| Billing data | Payment details, invoices, tax records | Billing, tax compliance | Contract / legal obligation |
| Support data | Messages, attachments, diagnostics you send | Customer support | Contract / consent |
| Telemetry (opt-in) | Device type, OS version, crash traces | Product improvement, stability | Consent |
| Hosted metadata | Timestamps, model IDs, token counts, latency, error codes | Hosted inference operation, capacity planning | Contract / legitimate use |
| Security logs | IP address, auth events, audit records | Security, fraud prevention | Legitimate use / legal obligation |

We do not use your content to train AI models without your **separate, explicit opt-in**, and we do not sell personal data.

## 4. Per-service processing

- **Encre Agent** — local-first client. Agent definitions, prompts, responses, chat history, memory, settings, skills and API keys stay on your device. API keys are encrypted at rest with **AES-256-GCM**. Cloud backends receive data directly only if you configure them.
- **PiscesLx** — LLM hosting, fine-tuning and hosted inference on Dunimd infrastructure or a customer environment. Content is not retained by default; metadata is limited as described above.
- **Dunimd Enterprise** — deployed in the customer's environment under an enterprise agreement; the customer typically acts as Data Fiduciary and Dunimd as Data Processor.
- **StadionOS** — runs on customer-controlled hardware; telemetry is off by default.
- **Dunimd Cloud** — processes the workloads you choose to run in the region you select.
- **Dunimd Studio** — local development tools with an anonymous licence check; no content collection.
- **Dunimd Support** — processes only the materials you submit when you contact support.

## 5. Telemetry, diagnostics and opt-in

Telemetry and crash diagnostics are **off by default**. We collect them only after you give explicit, informed consent, which you may withdraw at any time. We do **not** collect keystrokes, screen captures, clipboard contents or full chat history. Diagnostic data is limited to what is needed to identify and fix faults (device type, OS and application version, error traces and feature-usage counters) and is retained for no longer than **12 months** before aggregation or deletion.

## 6. Subprocessors and third parties

We engage service providers (Data Processors) in categories such as cloud hosting, payment processing, email delivery, customer support and security monitoring. They are bound by written contracts, confidentiality obligations and appropriate security and transfer safeguards, and we remain responsible for their processing.

**User-configured providers** are not our subprocessors: when you connect a third-party AI provider, content is sent directly from your device to that provider and its own terms and privacy notice apply. Where an enterprise customer uses Dunimd as a Data Processor, the enterprise agreement and any customer-approved subprocessor list govern. We will provide a list of our subprocessors on request to [dunimd@outlook.com](mailto:dunimd@outlook.com).

## 7. International transfers

In **pure local mode** there is no international transfer. If you configure an offshore provider, content flows directly from your device to that provider at your choice; Dunimd is not a party to that transfer.

Where we transfer personal data outside India, we comply with **section 16 of the DPDP Act** and the **DPDP Rules** as they commence, including any restrictions notified by the Central Government on transfers to specified countries or territories, and we put in place appropriate contractual and security safeguards with our Data Processors.

## 8. Security measures

We apply reasonable security safeguards, including **TLS 1.2+** for data in transit, **AES-256-GCM** encryption for API keys at rest, least-privilege access controls, audit logging and staff confidentiality obligations. Vulnerabilities can be reported through our [Security disclosure](../../../SECURITY.md) process. Under the **DPDP Act and DPDP Rules**, if a personal data breach occurs, we notify the **Data Protection Board of India** and affected data principals **without delay**, with further details within the timeframe prescribed by the Rules (including a detailed report within **72 hours** where required).

## 9. Retention and deletion

| Data | Retention |
|---|---|
| Local device data | Controlled by you; deleted when you delete it |
| Hosted prompt/response content | Not retained by default |
| Hosted-inference metadata | Up to 90 days, then anonymised or deleted |
| Support records | Up to 24 months after closure |
| Billing and tax records | As required by Indian tax and accounting law |
| Opt-in telemetry | Up to 12 months, then aggregated or deleted |
| Security logs | Up to 12 months unless needed for an investigation |

When a retention period ends, we delete or anonymise the data. Residual copies may remain in backups for a limited period until backup rotation. You may request erasure of your account and data at any time.

## 10. Data subject requests

You may exercise your rights under the DPDP Act — access, correction, erasure, grievance redressal, nomination and withdrawal of consent — as described in the [Privacy Notice](PRIVACY.md) section 10. Send requests to [dunimd@outlook.com](mailto:dunimd@outlook.com) with the subject "Privacy". We may verify your identity before acting and respond within the timelines prescribed by the DPDP Rules. Enterprise customers should direct requests to their organisation where Dunimd acts as Data Processor.

## 11. Changes and contact

We may update this document from time to time. For **material changes** we will give at least **30 days' notice** on [dunimd.com](https://dunimd.com), including if the local-first defaults ever change.

Contact: [dunimd@outlook.com](mailto:dunimd@outlook.com) · [dunimd.com](https://dunimd.com). This document is not legal advice.

---

*This document forms part of and is read together with the [User Agreement](USER_AGREEMENT.md) and the [Privacy Notice](PRIVACY.md). It is not legal advice. Mandatory Indian law prevails over anything inconsistent in this document.*
