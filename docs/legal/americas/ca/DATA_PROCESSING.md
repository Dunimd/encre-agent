# Encre Agent Data Processing Overview — Canada

| | |
|---|---|
| **Last updated** | 29 December 2026 |
| **Version** | 0.5.1 |
| **Scope** | Organisations and individuals in Canada that use Encre Agent and the Dunimd services |
| **Language** | English, with French-language notices for Quebec. A French version of this overview is available on request; where Quebec law requires the French version, it prevails. |

> **Related documents:** [Privacy Notice](PRIVACY.md) · [Terms of Service](TERMS.md) · [User Agreement](USER_AGREEMENT.md) · [Minors' Privacy](MINORS_PRIVACY.md) · [Content Guidelines](CONTENT_GUIDELINES.md)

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

---

## 1. Scope, roles and relationship to the Privacy Notice

1.1 This overview explains how **Dunimd** processes personal information when providing **Encre Agent** and the Dunimd services in Canada, focusing on roles, data flows and operational measures. It supplements the [Privacy Notice](PRIVACY.md), which describes your rights and our practices in consumer-facing terms.

1.2 **Roles.** For consumer use of Encre Agent and our hosted services, Dunimd is the **organisation with control** of personal information under PIPEDA and the provincial PIPA statutes. For enterprise customers that direct us to process data on their behalf (for example, Dunimd Enterprise, Dunimd Cloud or managed deployments), Dunimd acts as a **service provider** and the customer controls the personal information. Where a customer acts as a service provider to another organisation, it remains responsible for its own obligations.

1.3 **Enterprise DPA.** Where Dunimd acts as a service provider, we enter into a written data processing agreement with the customer that sets out processing instructions, confidentiality, security, subprocessor management, assistance and deletion, consistent with PIPEDA and provincial law. Contact dunimd@outlook.com to request a DPA.

1.4 **Local-first.** Encre Agent is local-first. Most data — agent definitions, prompts, responses, chat history, memory, settings, API keys and integrations — remains on the user's device and is not processed by Dunimd unless a cloud feature is enabled or a third-party provider is configured.

1.5 In case of conflict, mandatory law prevails. The [Privacy Notice](PRIVACY.md) governs your rights; this overview is an operational summary.

## 2. Architecture and data flows

2.1 **Local mode.** The Encre Agent Core (Rust engine), Encre Agent Harness (Python agent library) and Encre Agent Desktop (Electron) run on your device. Prompts, responses, agent definitions, chat history and memory are stored locally. No content is sent to Dunimd.

2.2 **Cloud features.** If you enable PiscesLx hosted inference, Dunimd Cloud, Dunimd Enterprise, Dunimd Studio or Dunimd Support, the data needed for that feature is transmitted over TLS 1.2+ to Dunimd or its processors. Prompts and responses are not stored server-side by default; hosted-inference metadata is limited to timestamps, model identifiers, token counts, latency and error codes.

2.3 **User-configured providers.** When you configure one of the **53 LLM providers**, **28 chat-platform integrations** or third-party plugins, content is sent **directly from your device** to that provider. Dunimd is not an intermediary for that transfer and does not receive the content. The provider's terms and privacy notice apply.

2.4 **Telemetry.** Off by default. If you opt in, the client sends limited diagnostics as described in Section 5.

2.5 **Accounts and billing.** Account registration and paid services involve transmitting account, billing and transaction data to Dunimd and its payment processor.

## 3. Data categories and purposes

| Category | Examples | Purpose | Recipients |
|---|---|---|---|
| Account data | Name, email, account ID, organisation | Authentication, service delivery | Dunimd, hosting provider |
| Billing data | Billing address, tax ID, payment metadata, invoices | Payment, tax, accounting | Dunimd, payment processor |
| Support data | Support messages, attachments, bug reports | Support, troubleshooting | Dunimd, support platform |
| Opt-in telemetry | Version, OS, device type, crash reports, usage counters, latency, error codes | Diagnostics, reliability | Dunimd |
| Hosted-inference metadata | Timestamps, model IDs, token counts, latency, error codes | Billing, abuse prevention, capacity planning | Dunimd |
| Website and download data | IP address, browser type, pages viewed | Website operation, security | Dunimd, hosting provider |
| User content (cloud only) | Prompts, responses, files you send to a cloud feature | Provide the feature you request | Dunimd or the provider you selected |

3.1 We do not collect keystrokes, screen captures, clipboard contents or full chat history. We do not use personal information for behavioural advertising, and we do not sell personal information.

3.2 **Quebec sensitive data.** We apply heightened safeguards to any data that Quebec law treats as sensitive, and we limit collection to what is necessary.

## 4. Per-service processing

| Service | Processing | Notes |
|---|---|---|
| **Encre Agent** | Local by default; optional account, telemetry (opt-in), cloud features | Open source under Apache License 2.0; local data stays on device |
| **PiscesLx** | Hosted inference, fine-tuning, LLM hosting | Prompts/responses not stored server-side by default; metadata limited to timestamps, model IDs, token counts, latency, error codes |
| **Dunimd Enterprise** | Enterprise deployment, administration, support | Service-provider role under customer DPA; customer controls data |
| **StadionOS** | Operating-system project | Separate licensing and privacy terms |
| **Dunimd Cloud** | Optional hosted cloud services | Region selection honoured where offered |
| **Dunimd Studio** | Authoring and development tools | Account and project metadata; user content stays local unless synced |
| **Dunimd Support** | Customer support and professional services | Support records retained per Section 9 |

4.1 Each service processes only the data needed for its function. Optional features require explicit enablement.

## 5. Telemetry, diagnostics and opt-in

5.1 **Off by default.** Telemetry is disabled unless you affirmatively opt in. You may withdraw at any time in the settings.

5.2 **What we collect when enabled.** Client version, operating-system and device type, crash reports and stack traces, feature-usage counters, latency and error codes, and basic configuration flags. We do not collect keystrokes, screen captures, clipboard contents, full chat history, prompts or responses.

5.3 **Purpose.** Diagnose crashes, improve reliability and prioritise fixes. Telemetry is not used for advertising or sold.

5.4 **No training.** Telemetry is not used to train AI models without a separate, explicit opt-in.

5.5 **Minors.** We do not collect telemetry from accounts identified as belonging to children under 13.

## 6. Subprocessors and third parties

6.1 **Categories of subprocessors.** Hosting and infrastructure, payment processing, email delivery, customer support, security and monitoring, and analytics (only where you opt in). A current list is available on request from dunimd@outlook.com.

6.2 **User-configured third parties.** You may connect **53 LLM providers**, **28 chat-platform integrations** and **256 plugin packages**. Those third parties receive data directly from your device under their own terms. Dunimd does not control them.

6.3 **Enterprise DPA.** Customers may require notice of subprocessor changes and a right to object under their DPA.

6.4 **Legal requests and business transfers.** We disclose data when required by law and in a business transfer subject to confidentiality and continued protection.

## 7. International transfers

7.1 **Local mode** involves no transfer to Dunimd.

7.2 **User-configured providers** receive content directly from your device and may process it outside Canada under your configuration and their terms.

7.3 **Our transfers.** Where Dunimd transfers personal information to affiliates or subprocessors outside Canada, we remain accountable under PIPEDA and provincial law. We use contractual safeguards and security measures, assess whether the data will receive comparable protection, and limit access to what is necessary. You may obtain information about our policies for transfers abroad by contacting us.

7.4 **Quebec.** Before transferring personal information outside Quebec, we assess whether it will receive adequate protection under Law 25 and enter into written agreements where required. Transfers are subject to the same safeguards.

7.5 **Region selection.** Where a cloud feature offers a data region, we honour your selection.

## 8. Security measures

8.1 **In transit.** TLS 1.2 or higher for all network communication.

8.2 **At rest.** API keys and stored secrets are encrypted with **AES-256-GCM**.

8.3 **Access.** Least-privilege access, role-based permissions, multi-factor authentication for administrative access, and audit logging.

8.4 **Operations.** Secure development practices, vulnerability management, incident response and periodic review of subprocessors.

8.5 **Vulnerability disclosure.** Report security issues through `docs/SECURITY.md` ([link](../../../SECURITY.md)) or dunimd@outlook.com. We investigate good-faith reports and do not retaliate.

8.6 **Breach response.** If a breach affects personal information and poses a real risk of significant harm (PIPEDA) or a risk of serious injury (Quebec), we report it to the OPC (and the CAI in Quebec) and notify affected individuals **as soon as feasible** and without unreasonable delay, and comply with provincial breach-reporting duties.

## 9. Retention and deletion

| Category | Retention period |
|---|---|
| Account and billing records | Life of account plus 3 years, or longer where tax/accounting law requires |
| Support records | Up to 3 years after resolution |
| Opt-in telemetry | Up to 12 months, then deleted or aggregated |
| Hosted-inference metadata | Up to 90 days |
| Website and security logs | Up to 12 months |
| Legal-hold data | Until the matter is closed and the hold is lifted |

9.1 We delete or de-identify data when the retention period ends or when you request deletion, subject to legal retention obligations.

9.2 **Backups.** Residual copies may remain in backups until the backup cycle overwrites them, after which they are deleted or de-identified. We maintain a documented backup rotation schedule.

9.3 **Device data.** Data stored solely on your device is not deleted by account deletion; you control it through the application.

## 10. Data subject requests

10.1 **Rights.** Depending on your province, you may have rights to access, correct, delete, withdraw consent, portability, de-indexing, information about automated decisions and complaint. See Section 10 of the [Privacy Notice](PRIVACY.md).

10.2 **Process.** Email dunimd@outlook.com with the subject "Privacy". We verify your identity, acknowledge receipt, and respond within **30 days**, or within the period required by applicable law. We provide access in the form requested where reasonably practicable.

10.3 **Enterprise requests.** Where a customer controls the data, access requests should be directed to that customer; we assist the customer as required by the DPA.

10.4 **Complaints.** If we deny a request, we explain why and how to complain to the OPC, the CAI, the OIPC of British Columbia or the OIPC of Alberta, as applicable.

10.5 **Avis en français.** *Vous pouvez exercer vos droits d'accès, de rectification, de suppression et de retrait du consentement en écrivant à dunimd@outlook.com avec l'objet « Privacy ». Nous répondons dans les 30 jours. Vous pouvez déposer une plainte auprès de la Commission d'accès à l'information du Québec.*

## 11. Changes and contact

11.1 We may update this overview. Material changes are notified at least **30 days** before they take effect by email, in-product notice or website notice, unless a shorter period is required by law.

11.2 **Contact.** Dunimd · **dunimd@outlook.com** · https://dunimd.com · https://github.com/Dunimd/encre-agent.

11.3 This overview is not legal advice. Mandatory local law prevails over any inconsistent provision.

---

*This document forms part of and is read with the [Encre Agent User Agreement](USER_AGREEMENT.md) and the [Privacy Notice](PRIVACY.md). It is not legal advice. Mandatory local law prevails.*
