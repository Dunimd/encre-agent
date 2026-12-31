# Data Processing Overview — Nigeria

**Last updated:** 29 December 2026  
**Version:** 0.5.1  
**Scope:** This overview explains how Dunimd processes personal data when providing Encre Agent and other Dunimd services to users in the Federal Republic of Nigeria, and is read with the [Privacy Notice](PRIVACY.md), [Terms of Service](TERMS.md), [User Agreement](USER_AGREEMENT.md), [Minors' Privacy Notice](MINORS_PRIVACY.md) and [Content Guidelines](CONTENT_GUIDELINES.md).  
**Language:** This document is provided in English. Mandatory Nigerian law prevails.

> Related documents: [Privacy Notice](PRIVACY.md) · [Terms of Service](TERMS.md) · [User Agreement](USER_AGREEMENT.md) · [Minors' Privacy](MINORS_PRIVACY.md) · [Content Guidelines](CONTENT_GUIDELINES.md)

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

1.1 This overview describes the technical and organisational processing of personal data for Encre Agent and Dunimd services in Nigeria.

1.2 Under the NDPA, Dunimd is generally the **data controller** for personal data it processes to provide the services. Where Dunimd processes personal data on behalf of an enterprise customer, Dunimd acts as a **data processor** under a written agreement.

1.3 This overview supplements the [Privacy Notice](PRIVACY.md). If there is a conflict, the Privacy Notice and mandatory law prevail.

## 2. Architecture and data flows

2.1 **Local mode (default):** Encre Agent runs on your device. Agent definitions, prompts, responses, chat history, memory, settings, API keys and integrations stay on the device; no personal data is sent to Dunimd.

2.2 **Optional cloud features:** if you enable a cloud feature, the minimum data needed for that feature is sent to Dunimd over TLS 1.2 or higher and processed as described below.

2.3 **User-configured providers:** if you configure a third-party AI provider, your device sends content **directly** to that provider. Dunimd is not an intermediary for that transfer, and the provider's own terms and privacy notice apply.

2.4 **Hosted inference (PiscesLx):** requests are processed to return outputs. Metadata is limited to timestamps, model identifiers, token counts, latency and error codes. Prompts and responses are not stored server-side by default.

2.5 **Telemetry:** off by default and opt-in only. When enabled, it sends usage and performance events, not keystrokes, screen content, clipboard data or full chat history.

## 3. Data categories and purposes

| Data category | Examples | Purpose | NDPA basis |
|---|---|---|---|
| Account data | Name, email, organisation | Account management | Contract |
| Billing data | Payment details, invoices | Billing, tax, fraud prevention | Contract; legal obligation |
| Support data | Messages, attachments, diagnostics | Support | Contract; legitimate interests |
| Cloud metadata | Timestamps, model IDs, token counts, latency, error codes | Service delivery, reliability, security | Contract; legitimate interests |
| Opt-in telemetry | Usage and performance events | Product improvement | Consent |
| Security logs | Access logs, audit records | Security, incident response | Legitimate interests; legal obligation |

3.1 We do not collect special categories of personal data through ordinary use, do not sell personal data, and do not use it for behavioural advertising.

## 4. Per-service processing

| Service | Processing summary |
|---|---|
| **Encre Agent** | Local-first; data stays on device unless a cloud feature or third-party provider is configured; opt-in telemetry only |
| **PiscesLx** | Hosted inference, fine-tuning and hosting; processes requests and limited metadata as configured by the customer |
| **Dunimd Enterprise** | Enterprise deployment and administration; processing governed by the enterprise agreement and DPA |
| **StadionOS** | Managed operating environment; processes operational and telemetry data needed to run workloads |
| **Dunimd Cloud** | Optional hosted features; processes account, feature and metadata needed for the enabled feature |
| **Dunimd Studio** | Authoring and development; project data processed as configured by the user |
| **Dunimd Support** | Support requests and diagnostics provided by you |

## 5. Telemetry, diagnostics and opt-in

5.1 Telemetry is **off by default**. We do not enable it without your explicit opt-in, and it is not a condition of using Encre Agent.

5.2 Telemetry does **not** collect keystrokes, screen capture, clipboard contents or full chat history.

5.3 You may disable telemetry at any time in the application settings. Withdrawal does not affect processing already carried out.

5.4 Diagnostics you send to Dunimd Support are used only to resolve your request and are retained as described in section 9.

## 6. Subprocessors and third parties

6.1 We use service providers in categories such as hosting, payment processing, email delivery and support. They are bound by written agreements requiring confidentiality, security and processing only on our instructions.

6.2 **User-configured providers** receive content directly from your device; they are not our subprocessors for that transfer.

6.3 **Enterprise customers** may appoint Dunimd as a data processor under a data processing agreement.

6.4 A list of subprocessors is available on request from **dunimd@outlook.com**.

## 7. International transfers

7.1 **Local mode:** no international transfer by Dunimd occurs.

7.2 **User-configured providers:** your device may transfer content directly to a provider outside Nigeria under that provider's terms.

7.3 **Our transfers:** where Dunimd or its processors transfer personal data outside Nigeria, we rely on NDPA mechanisms — adequate protection, appropriate safeguards such as binding corporate rules or contractual clauses, or a lawful derogation such as consent or necessity.

## 8. Security measures

8.1 We apply technical and organisational measures including TLS 1.2 or higher in transit, AES-256-GCM for API keys at rest, least-privilege access, audit logging, access reviews and staff confidentiality obligations.

8.2 We monitor for vulnerabilities and incidents and maintain an incident response process. Vulnerabilities may be reported under [SECURITY.md](../../../SECURITY.md).

8.3 If a breach occurs, we notify the **NDPC without undue delay** (and within **72 hours** where feasible, in line with NDPC guidance) and notify affected data subjects where there is a risk to their rights and freedoms.

## 9. Retention and deletion

| Data category | Typical retention |
|---|---|
| Local device data | Until deleted by you |
| Account and billing records | Account lifetime plus statutory tax/accounting periods |
| Support correspondence | Up to 3 years after resolution, unless needed for a legal claim |
| Cloud metadata | Up to 90 days |
| Opt-in telemetry | Up to 90 days |
| Security and audit logs | Up to 12 months, unless law requires longer |

9.1 We delete or de-identify personal data when it is no longer needed, subject to legal retention obligations.

9.2 On deletion requests, we confirm completion and purge backup copies on the normal backup cycle, typically within 90 days.

## 10. Data subject requests

10.1 Data subjects may exercise NDPA rights — access, correction, deletion, restriction, objection, withdrawal of consent, portability where applicable, and complaint to the NDPC — by emailing **dunimd@outlook.com** with the subject "Privacy".

10.2 We may verify identity and respond within a reasonable period, generally within 30 days or sooner where law requires. We do not charge a fee except where law permits. See the [Privacy Notice](PRIVACY.md) for details.

## 11. Changes and contact

11.1 We may update this overview. Material changes will be notified at least **30 days** before they take effect, and the "Last updated" date will change.

11.2 Contact: **dunimd@outlook.com** · **https://dunimd.com**. This overview is not legal advice; mandatory Nigerian law prevails.

---

*This document forms part of the Encre Agent legal documentation and is read with the [User Agreement](USER_AGREEMENT.md). It is not legal advice. Mandatory local law prevails.*
