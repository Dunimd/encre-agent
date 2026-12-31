# Data Processing Rules (European Union / EEA)

**Last updated: 29 December 2026**
**Version: 0.5.1**
**Scope:** All Dunimd services — users in the European Union and the European Economic Area (EEA)
**Language / prevailing version:** This English version applies to users in the European Union and the EEA. Where translated versions conflict, this English version prevails on matters governed by EU/EEA law.

> **Dunimd EU/EEA service documents (six-document set):**
> [Privacy Notice](PRIVACY.md) · [Terms of Service](TERMS.md) · [User Agreement](USER_AGREEMENT.md) · [Minors' Privacy Notice](MINORS_PRIVACY.md) · [Content Guidelines](CONTENT_GUIDELINES.md) · [Data Processing Rules](DATA_PROCESSING.md)

---

## Table of contents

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

---

## 1. Scope, roles and relationship to the Privacy Notice

These Data Processing Rules describe how **Dunimd** processes personal data when providing **Encre Agent** and the other Dunimd services described in the [Terms of Service](TERMS.md) to users in the **European Union and the EEA**, and how our processing is structured.

- For the purposes of the GDPR, **Dunimd is the controller** of personal data processed for account, billing, support, security and hosted-service purposes described here and in the [Privacy Notice](PRIVACY.md).
- Where a business customer uses **Dunimd Enterprise** or another hosted service under a separate agreement, Dunimd may act as a **processor** on that customer's behalf. In that case the customer is the controller and a separate **data processing agreement (DPA)** governs the processing, as required by GDPR Article 28.
- These Rules are a description of our processing architecture and safeguards. They supplement, and are read with, the [Privacy Notice](PRIVACY.md), which explains your rights and the legal bases for processing.

Encre Agent is **local-first**: by default, no personal data is transmitted to Dunimd. Where a customer or user enables cloud features or configures third-party providers, the data flows described below apply. Mandatory EU and national law prevails over anything in these Rules.

## 2. Architecture and data flows

| Flow | Destination | Default | Notes |
|---|---|---|---|
| Agent definitions, prompts, responses, chat history, memory, settings | Local device storage | Always local unless a cloud feature is enabled | Encrypted at rest with AES-256-GCM for stored credentials |
| API keys and integration credentials | Local device | Always local | Encrypted at rest with AES-256-GCM |
| User-configured AI provider requests | Third-party provider | Only when configured by the user | Sent **directly from the device**; Dunimd is not an intermediary |
| Hosted inference (PiscesLx, Dunimd Cloud) | Dunimd hosted infrastructure | Only when the user enables the feature | Prompts and responses not stored server-side by default; metadata only |
| Telemetry and diagnostics | Dunimd telemetry endpoint | **Off by default**; opt-in only | No keystrokes, screen capture, clipboard or full history |
| Account, billing and support data | Dunimd and its processors | Only for account-based services | Governed by the Privacy Notice |

## 3. Data categories and purposes

| Data category | Examples | Purpose | Legal basis (GDPR) | Retention |
|---|---|---|---|---|
| Account data | Name, email, account ID, authentication data | Provide and secure accounts | Contract (Art. 6(1)(b)) | While account is active, then up to 30 days |
| Billing data | Plan, invoices, payment references, tax details | Process payments, tax and accounting | Contract; legal obligation (Art. 6(1)(c)) | As required by tax law (normally 6–10 years) |
| Support data | Messages, attachments, diagnostics | Respond to support requests | Contract; legitimate interests (Art. 6(1)(f)) | Up to 24 months after closure |
| Telemetry | Technical and usage events | Improve reliability and performance | Consent (Art. 6(1)(a)) | Up to 12 months |
| Hosted-inference metadata | Timestamps, model IDs, token counts, latency, error codes | Operate and bill hosted inference; security | Contract; legitimate interests | Up to 90 days |
| Security logs | IP address, device and session identifiers, access timestamps | Security, fraud prevention, audit | Legitimate interests; legal obligation | Up to 12 months |

We do not collect special categories of personal data through ordinary use of the services. We do not sell personal data.

## 4. Per-service processing

| Service | Processing summary |
|---|---|
| **Encre Agent** | Local-first client. Agent definitions, prompts, responses, chat history, memory, settings, API keys and integrations remain on the device unless a cloud feature or third-party provider is enabled. Supports 28 chat-platform integrations, 53 LLM providers and 256 plugin packages. |
| **PiscesLx** | LLM hosting, fine-tuning and hosted inference. Processes prompts and responses only when the user submits them; metadata is limited to timestamps, model IDs, token counts, latency and error codes. Prompts and responses are not stored by default. |
| **Dunimd Enterprise** | Enterprise deployment and administration. Processes account, configuration and audit data under the customer's instructions; a separate DPA applies where Dunimd acts as processor. |
| **StadionOS** | Agent operating environment. Processes configuration, runtime and diagnostic data needed to operate the environment, subject to the user's settings. |
| **Dunimd Cloud** | Managed hosting. Processes customer data, access logs and operational metadata to deliver hosted services under the applicable agreement and DPA. |
| **Dunimd Studio** | Authoring and development tools. Processes project and account data; local-first defaults apply where tools run on the device. |
| **Dunimd Support** | Processes support correspondence, account identifiers and diagnostics you provide, solely to resolve your request. |

## 5. Telemetry, diagnostics and opt-in

- **Off by default:** telemetry is disabled unless you explicitly opt in, and you may withdraw consent at any time in the application settings.
- **What we collect when enabled:** technical and usage events such as feature usage counts, error codes and performance metrics.
- **What we never collect:** keystrokes, screen captures, clipboard contents, or your full chat history.
- **Diagnostics:** if you choose to send diagnostics to Dunimd Support, we use them only to troubleshoot your request and retain them as described in section 9.
- **ePrivacy compliance:** cookies and similar technologies are used only as permitted by the ePrivacy Directive as transposed into national law and, where required, with your consent.

## 6. Subprocessors and third parties

We use service providers in the following categories, acting under written Article 28 GDPR terms and our instructions:

- cloud hosting and infrastructure providers;
- payment processors;
- email and support-tool providers;
- security and monitoring providers.

We maintain a list of subprocessors and provide it on request by emailing **dunimd@outlook.com** with the subject "Privacy". We require subprocessors to implement appropriate safeguards and to notify us of any breach affecting our data.

**User-configured providers:** when you configure a third-party AI provider, your content is sent **directly from your device** to that provider. Dunimd is not an intermediary for that transfer, and the provider's own terms and privacy notice apply. We do not receive that content.

**Enterprise DPA:** business customers using Dunimd Enterprise or other hosted services may enter into a separate DPA that sets out controller/processor roles, instructions, assistance obligations and audit rights.

## 7. International transfers

- **Local mode:** no transfer to Dunimd occurs; data stays on your device.
- **Device-direct transfers:** where you configure a provider outside the EEA, you instruct that transfer directly.
- **Transfers by Dunimd:** where we transfer personal data outside the EEA, we rely on an **adequacy decision** adopted by the European Commission under GDPR Article 45, or on **Standard Contractual Clauses (Commission Implementing Decision (EU) 2021/914)**, supplemented by a transfer impact assessment. You may request a copy of the applicable safeguard.

## 8. Security measures

We implement technical and organisational measures proportionate to the risk, including:

- **TLS 1.2 or higher** for data in transit;
- **AES-256-GCM** encryption for API keys and stored credentials at rest;
- **least-privilege access**, role separation and **audit logging**;
- regular review of subprocessors, vulnerability management and security testing;
- a coordinated vulnerability disclosure process described in [docs/SECURITY.md](../../../SECURITY.md).

We notify the competent **supervisory authority without undue delay and within 72 hours** of becoming aware of a personal data breach likely to result in a risk to data subjects' rights and freedoms, where feasible, and inform affected individuals without undue delay where there is a high risk.

## 9. Retention and deletion

| Data category | Retention period |
|---|---|
| Account data | While the account is active, then deleted or anonymised within 30 days of closure |
| Billing and tax records | As required by EU and national tax and accounting law (normally 6–10 years) |
| Support correspondence | Up to 24 months after the request is closed |
| Telemetry (opt-in) | Up to 12 months, then aggregated or deleted |
| Hosted-inference metadata | Up to 90 days, unless needed for security or billing reconciliation |
| Security and audit logs | Up to 12 months |
| Backups | Encrypted backups are retained for a limited cycle and then securely deleted |

On verified deletion, we remove or anonymise the data within one month (extendable by up to two further months for complex requests). Residual copies may remain in encrypted backups until the backup cycle expires.

## 10. Data subject requests

Data subject rights and how to exercise them are described in section 10 of the [Privacy Notice](PRIVACY.md). In summary:

- Send requests to **dunimd@outlook.com** with the subject "Privacy";
- We verify identity and respond within **one month**, extendable by up to two further months for complex or numerous requests;
- We provide access, rectification, erasure, restriction, objection, portability and withdrawal of consent, and safeguards against solely automated decisions, as required by the GDPR;
- If you are dissatisfied, you may complain to us or to the competent **supervisory authority** in your Member State.

## 11. Changes and contact

We may update these Rules to reflect changes in our services, subprocessors or the law. We will give at least **30 days' notice** of material changes where practicable and update the "Last updated" date and version.

Contact: **dunimd@outlook.com** (subject "Privacy") · [dunimd.com](https://dunimd.com) · Security disclosures: [docs/SECURITY.md](../../../SECURITY.md).

---

*This document forms part of the Dunimd EU/EEA six-document set and is read with the [User Agreement](USER_AGREEMENT.md). It is not legal advice. Mandatory EU and national law prevails over any conflicting provision.*
