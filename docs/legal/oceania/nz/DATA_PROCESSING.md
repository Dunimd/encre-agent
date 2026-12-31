# Data Processing Overview – New Zealand

**Last updated:** 29 December 2026
**Version:** 0.5.1
**Scope:** This Overview describes how Dunimd processes personal information across its services for users in New Zealand, including Encre Agent, PiscesLx, Dunimd Enterprise, StadionOS, Dunimd Cloud, Dunimd Studio and Dunimd Support.
**Language and prevailing version:** This Overview is written in English. Where mandatory New Zealand law gives you a right or protection that differs from this Overview, that law prevails.

> Documents in this set: [Privacy Notice](PRIVACY.md) · [Terms of Service](TERMS.md) · [User Agreement](USER_AGREEMENT.md) · [Minors' Privacy](MINORS_PRIVACY.md) · [Content Guidelines](CONTENT_GUIDELINES.md) · [Data Processing](DATA_PROCESSING.md)

## Contents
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
1.1 This Overview explains the technical and organisational way Dunimd processes personal information. It supplements the [Privacy Notice](PRIVACY.md), which sets out your rights and our obligations under the **Privacy Act 2020** and the Information Privacy Principles (IPPs). If this Overview and the Privacy Notice conflict, the Privacy Notice prevails.

1.2 **Roles.** Dunimd is the **controller** (the entity that decides the purposes and means of processing) for account, billing and support data relating to our services; website and marketing data; service and security metadata; and hosted inference metadata and the transient processing of hosted inference requests.

1.3 **Enterprise customers.** Where an organisation uses Dunimd Enterprise or another service under an order form and the organisation determines the purposes and means of processing, the organisation is the controller and Dunimd acts as its **processor** under a data processing agreement (DPA). The DPA governs that processing and prevails over this Overview to the extent of any inconsistency.

1.4 **User-configured providers.** When you configure a third-party AI provider or integration, your device sends content directly to that provider. Dunimd is not a controller, processor or intermediary for that transfer, and this Overview does not apply to it.

1.5 **Local-first and transparency.** Encre Agent is designed so that core processing happens on your device. This Overview focuses on the limited processing that occurs on Dunimd systems or on systems we engage, and is a transparency document that does not itself create rights beyond those in the Privacy Act 2020, the [User Agreement](USER_AGREEMENT.md) and the [Terms of Service](TERMS.md).

## 2. Architecture and data flows
2.1 **Local mode.** Encre Agent Core (Rust), Encre Agent Harness (Python) and Encre Agent Desktop (Electron) run on the user's device. Agent definitions, prompts, responses, chat history, memory, settings, API keys, integration credentials and workspace data remain local. No personal information is sent to Dunimd in local mode.

2.2 **Cloud features.** When you enable an optional cloud feature (for example, account sync, hosted inference, cloud storage or a paid subscription), the client sends the minimum data needed for that feature to Dunimd systems over **TLS 1.2 or higher**. The specific data is described in sections 3 and 4.

2.3 **User-configured providers.** Encre Agent supports **53 LLM providers**, **28 chat-platform integrations** and **256 plugin packages**. When you connect a provider or integration, your device sends the relevant content directly to that third party. The third party's terms and privacy notice apply. We do not receive a copy of that content unless you also enable a Dunimd cloud feature.

2.4 **Hosted inference (PiscesLx).** When you use hosted inference, your request is transmitted to PiscesLx, processed to generate a response and returned to your device. Request content is processed transiently and is not stored server-side by default. Metadata (timestamps, model IDs, token counts, latency and error codes) is recorded for operation, billing and security.

2.5 **Telemetry, website and support.** Telemetry is **off by default**; if you opt in, the client sends the limited diagnostic and usage data described in section 5, never keystrokes, screen contents, clipboard contents, full chat history, prompts or responses. When you visit our website or contact support, we process the data described in sections 3 and 4, including standard web-server logs and the content of your support request.

## 3. Data categories and purposes
| Data category | Examples | Purpose | Ground under the Privacy Act | Typical retention |
|---|---|---|---|---|
| Account data | display name, email address, account ID | authentication, account management, service delivery | purpose connected with the service requested (IPP 1, IPP 3, IPP 10) | account lifetime + 30 days |
| Billing data | billing contact, transaction ID, tax details | payment, invoicing, tax and accounting | contract and legal obligation | generally 7 years (tax law) |
| Support data | emails, attachments, diagnostic details you volunteer | resolving your request, service improvement | consent or connected purpose | 24 months after closure |
| Service and security metadata | IP address, timestamps, client version, error codes, request IDs | security, abuse prevention, debugging, reliability | necessary for our functions (IPP 10, IPP 11) | maximum 30 days |
| Opt-in telemetry | crash reports, feature counters, performance metrics | diagnostics and product improvement | consent (withdrawable) | maximum 90 days |
| Hosted inference content (PiscesLx) | prompts and responses sent to hosted models | generating the response you requested | purpose connected with the service requested | transient; deleted after processing |
| Hosted inference metadata | timestamps, model IDs, token counts, latency, error codes | billing, capacity planning, abuse prevention, reliability | necessary for our functions | maximum 90 days |
| Website and marketing data | cookie preferences, email engagement, unsubscribe status | website operation, consented marketing | consent (Unsolicited Electronic Messages Act 2007) | until unsubscribe + necessary period |
| Enterprise service data | configuration, audit logs, user directories | providing the enterprise service under the order form | contract / DPA | per order form |

3.1 We use personal information only for the purpose for which it was collected or for a directly related purpose, unless an exception in IPP 10 or IPP 11 applies (for example, your consent or a legal requirement). We do not collect sensitive information by ordinary use, and we do not sell personal information or use it for cross-context behavioural advertising. We do not train or fine-tune models on user content without separate, explicit, opt-in consent.

## 4. Per-service processing
4.1 **Encre Agent.** Local-first client. Core functions run on your device without an account. Dunimd processes account, billing and support data only if you create an account or purchase a service, plus optional opt-in telemetry. Encre Agent is open source under the **Apache License 2.0**; the source code itself does not send data to us.

4.2 **PiscesLx.** Provides LLM hosting, fine-tuning and hosted inference. For inference, request content is processed transiently and not stored server-side by default; metadata is limited to timestamps, model IDs, token counts, latency and error codes. For fine-tuning, you provide training data under a separate order or feature terms that describe the processing, retention and deletion of that data; we do not use your fine-tuning data to train shared models without your consent.

4.3 **Dunimd Enterprise.** Enterprise deployment, administration, governance and support under an order form and DPA. The customer organisation is the controller and Dunimd is the processor. Processing includes configuration, user directories, audit logs and support data as described in the DPA.

4.4 **StadionOS.** Dunimd's operating-system project. Processing is limited to the components you install and enable, software update checks and any optional cloud services you connect. Local device data stays on the device unless you enable a cloud feature.

4.5 **Dunimd Cloud.** Managed cloud services and hosted capabilities. Processing is limited to the resources you provision, service metadata, billing data and security logs. Data resides in the region selected for the service where that option is available.

4.6 **Dunimd Studio.** Authoring environment for agents, prompts, plugins and workflows. Projects and assets are stored where you choose (locally or in an enabled cloud workspace). Dunimd processes account and workspace data needed to operate the service you enable.

4.7 **Dunimd Support.** Technical support and incident assistance. We process the correspondence, attachments and diagnostic details you provide, plus service metadata needed to investigate. Do not send passwords, API keys or unnecessary sensitive information in support requests.

## 5. Telemetry, diagnostics and opt-in
5.1 **Off by default.** Telemetry is disabled unless you explicitly turn it on. You can enable or disable it at any time in the application settings, and disabling it stops future collection. When enabled, telemetry may include crash reports, error codes, feature-usage counters, performance metrics, client and operating-system version, and anonymised or pseudonymised installation identifiers.

5.2 **What telemetry never includes.** Telemetry does not collect keystrokes, screen captures, clipboard contents, full chat history, prompts, model responses, files, API keys or credentials. We do not use telemetry to reconstruct your activity or to build advertising profiles.

5.3 **Diagnostics you send voluntarily and withdrawal.** If you contact support and attach logs or diagnostics, we process them only to resolve your request, under the retention period for support data; you should remove sensitive details before sending logs. Withdrawing consent does not affect processing carried out before withdrawal, and telemetry already collected is deleted within 90 days.

## 6. Subprocessors and third parties
6.1 We use service providers (subprocessors) in the following categories:

| Category | Purpose | Examples of data |
|---|---|---|
| Cloud hosting and infrastructure | hosting cloud features, storage, compute | account data, service metadata, hosted inference metadata |
| Content delivery and networking | secure delivery, DDoS protection | IP address, request metadata |
| Payment processing | charging and fraud prevention | billing data |
| Email delivery | transactional and consented marketing email | email address, engagement data |
| Error monitoring (opt-in only) | crash and performance diagnostics | telemetry data if enabled |
| Customer support tooling | managing support requests | support data |
| Security and analytics | security monitoring, abuse prevention | service and security metadata |

6.2 Subprocessors act on our instructions under written contracts that require confidentiality, security, restricted use and appropriate safeguards. They may not use personal information for their own purposes.

6.3 **User-configured providers.** Third-party AI providers, chat platforms and plugins are not our subprocessors. Your device sends content directly to them, and their terms and privacy notices apply.

6.4 **Enterprise customers, list and legal disclosures.** Where Dunimd acts as a processor under a DPA, the DPA governs subprocessors, including notification of changes and the customer's right to object. A current list of subprocessor categories and locations is available on request from **dunimd@outlook.com** with the subject "Privacy". We disclose personal information to authorities only where required or authorised by New Zealand law, after reviewing the request for validity and scope and disclosing the minimum necessary, and we notify affected users where lawful.

## 7. International transfers
7.1 **Local mode.** No personal information is transferred to Dunimd or overseas by us in local mode. When you configure a third-party provider, your device sends content directly to that provider, which may be located outside New Zealand; that transfer is made by you, and the provider's own privacy notice governs it.

7.2 **Our transfers.** Before disclosing personal information to an overseas recipient, we comply with **IPP 12**. In practice we take reasonable steps to ensure the recipient is subject to safeguards that provide comparable protection to the Privacy Act 2020, or we rely on another IPP 12 exception such as your informed consent. We use contractual data-protection terms, security assessments and access controls.

7.3 **Enterprise customers and requests.** Where Dunimd acts as a processor, international transfers are governed by the DPA and the customer's instructions. You may ask for details of the safeguards applied to a particular transfer at **dunimd@outlook.com**.

## 8. Security measures
8.1 We take reasonable steps to protect personal information from loss, unauthorised access, use, modification or disclosure, and from other misuse, as required by **IPP 5**.

8.2 Our measures include:

- **Transport security:** TLS 1.2 or higher for data in transit.
- **Encryption at rest:** AES-256-GCM for API keys and other secrets, and encryption at rest for cloud storage.
- **Access control:** least-privilege access, role-based permissions, multi-factor authentication for administrative accounts and regular access reviews.
- **Audit logging:** logging of administrative and security-relevant actions, retained for the period in section 9.
- **Secure development:** code review, dependency review, vulnerability management and security testing.
- **Incident response:** a documented plan and assessment of every suspected breach to determine whether it has caused or is likely to cause **serious harm**; notification to the **Office of the Privacy Commissioner** and affected individuals as soon as practicable where required under Part 6 of the Privacy Act 2020.
- **Vulnerability disclosure:** a process for reporting security issues described in [docs/SECURITY.md](../../../SECURITY.md).

8.3 No system is completely secure. You are responsible for keeping your device, credentials and API keys secure, and for reporting suspected incidents to **dunimd@outlook.com** immediately.

## 9. Retention and deletion
| Category | Retention period | Deletion method |
|---|---|---|
| Account data | account lifetime + 30 days after closure or valid request | deletion or irreversible de-identification |
| Billing and transaction records | generally 7 years, or as required by tax law | secure deletion after the legal period |
| Service and security metadata | maximum 30 days, unless needed for an investigation | automatic deletion |
| Opt-in telemetry | maximum 90 days | automatic deletion |
| Hosted inference content (PiscesLx) | transient; deleted after processing | automatic deletion |
| Hosted inference metadata | maximum 90 days | automatic deletion |
| Support correspondence | 24 months after ticket closure | deletion |
| Marketing preferences | until unsubscribe + necessary period | deletion of marketing data, retention of opt-out record |
| Enterprise service data | per the order form and DPA | per the DPA |

9.1 **Backups.** Encrypted backups are deleted in the normal rotation, at most **90 days**. Backups are used only for disaster recovery and are not accessed for other purposes.

9.2 **Deletion requests and local data.** You may request deletion at any time. We delete or de-identify data unless we are required or authorised by law to retain it, in which case we tell you why and restrict its use. Data on your device is deleted by you through the application or your operating system; we cannot delete it remotely because we do not hold it. We may preserve data where required by law, a court order, a regulatory notice or an ongoing investigation, and will tell you where lawful.

## 10. Data subject requests
10.1 In this Overview, "data subject request" means a request by an individual to exercise a right under the Privacy Act 2020, including access (IPP 6), correction (IPP 7), deletion, restriction, withdrawal of consent or a complaint. Send requests to **dunimd@outlook.com** with the subject "Privacy". We may need to verify your identity and will tell you what is needed. An authorised agent may act on your behalf with written authority. For a child under 16, requests are generally made through a parent or guardian.

10.2 **Timelines and charges.** We respond to access and correction requests as soon as reasonably practicable and no later than **20 working days** after receiving the request. We may extend the time where permitted by the Privacy Act and will tell you. We aim to acknowledge all requests within **5 working days** and to resolve other requests within **20 working days** where practicable. We do not charge for making a request; we may charge a reasonable charge for making information available, and we will tell you before doing so.

10.3 **Refusals, enterprise customers and local data.** We may refuse a request only on the limited grounds in the Privacy Act 2020 and will explain the reason and the review options, including complaint to the **Office of the Privacy Commissioner** (privacy.org.nz). Where Dunimd acts as a processor, requests from end users are handled by the customer organisation as controller, and we assist the customer as required by the DPA. Requests about data stored only on your device should be directed to your own device, because we do not hold that data.

## 11. Changes and contact
11.1 We may update this Overview to reflect changes in our architecture, services or legal obligations. We will publish the updated version with a new version number and "Last updated" date and give at least **30 days' notice** of material changes by email, in-app notice or on our website.

11.2 **Contact:** **dunimd@outlook.com** (subject "Privacy") · **https://dunimd.com**. Security issues: [docs/SECURITY.md](../../../SECURITY.md). Repositories: **https://github.com/Dunimd/encre-agent** and **https://gitee.com/dunimd/encre-agent**. This Overview is written in English; if you need it in another language or accessible format, contact us and we will try to help.

---

*This document forms part of and is to be read with the User Agreement and the other documents in this set. It is provided for information and does not constitute legal advice. Where mandatory New Zealand law provides a right or protection that differs from this Overview, that law prevails.*
