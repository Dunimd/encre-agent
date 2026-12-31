# Encre Agent Privacy Notice — Canada

| | |
|---|---|
| **Last updated** | 29 December 2026 |
| **Version** | 0.5.1 |
| **Scope** | Individuals located in Canada who use Encre Agent and other Dunimd services |
| **Language** | English, with French-language notices for Quebec. A French version of this notice is available on request; where Quebec law requires the French version, it prevails. |

> **Related documents:** [Terms of Service](TERMS.md) · [User Agreement](USER_AGREEMENT.md) · [Minors' Privacy](MINORS_PRIVACY.md) · [Content Guidelines](CONTENT_GUIDELINES.md) · [Data Processing Overview](DATA_PROCESSING.md)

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

---

## 1. Legal framework and scope

1.1 This Privacy Notice explains how **Dunimd** ("Dunimd", "we", "us") handles personal information in connection with **Encre Agent** and the Dunimd services described in the [Terms of Service](TERMS.md). It applies to individuals located in Canada.

1.2 The framework includes:

- the **Personal Information Protection and Electronic Documents Act (PIPEDA)**, which applies to commercial activity in all provinces and territories, and to all federally regulated organisations;
- **Quebec's Act respecting the protection of personal information in the private sector**, as modernised by **Law 25**;
- the **Personal Information Protection Act (PIPA) of British Columbia** and the **Personal Information Protection Act of Alberta**;
- the **Access to Information and Privacy Acts** of other provinces where applicable;
- the **Canada Anti-Spam Legislation (CASL)** for commercial electronic messages;
- the **Copyright Act** (notice-and-notice regime), the **Criminal Code** and **provincial consumer protection statutes**.

1.3 **Regulators.** The **Office of the Privacy Commissioner of Canada (OPC)** supervises PIPEDA. The **Commission d'accès à l'information du Québec (CAI)** supervises Quebec's private-sector law. The **Office of the Information and Privacy Commissioner for British Columbia** and the **Office of the Information and Privacy Commissioner of Alberta** supervise the provincial PIPA statutes. Complaints may be directed to the competent authority.

1.4 This notice is read with the [User Agreement](USER_AGREEMENT.md), the [Terms of Service](TERMS.md) and the [Data Processing Overview](DATA_PROCESSING.md). Where mandatory federal, provincial or territorial law gives you greater protection, that law prevails over this notice.

## 2. Controller, contact and key definitions

| Item | Detail |
|---|---|
| Controller | Dunimd |
| Privacy contact | dunimd@outlook.com (subject "Privacy") |
| Privacy officer | Privacy Officer, Dunimd, reachable at dunimd@outlook.com |
| Website | https://dunimd.com |
| Source code | https://github.com/Dunimd/encre-agent · https://gitee.com/dunimd/encre-agent |
| Security disclosure | `docs/SECURITY.md` ([link](../../../SECURITY.md)) |

2.1 **Personal information** means information about an identifiable individual, as defined by PIPEDA and applicable provincial law.

2.2 **Local mode** means use of Encre Agent in which agent definitions, prompts, responses, chat history, memory, settings, API keys and integrations remain on your device and are not transmitted to Dunimd.

2.3 **Cloud features** means optional hosted services you enable, such as PiscesLx hosted inference, Dunimd Cloud, Dunimd Enterprise, Dunimd Studio and Dunimd Support.

2.4 **User-configured provider** means a third-party AI provider or integration you configure and whose services you access directly from your device.

## 3. Personal data we collect and sources

3.1 **Local-first by default.** Encre Agent is designed so that prompts, responses, chat history, agent definitions, memory, settings, API keys and integrations stay on your device. We do not receive that content unless you enable a cloud feature or configure a provider that receives it directly.

3.2 **Account and billing data** (if you create an account or buy a paid service): name, email address, account identifiers, organisation name, billing address, tax identifiers, payment-method metadata and transaction history. Payment card data is processed by our payment processor; we do not store full card numbers.

3.3 **Support and communications data**: messages you send to support, bug reports, attachments you choose to provide, and records of your requests. Do not send sensitive information unless necessary.

3.4 **Opt-in telemetry and diagnostics**: crash reports, version, operating-system and device type, feature-usage counters, latency and error codes — only if you turn telemetry on. Telemetry is **off by default**.

3.5 **Hosted-inference metadata** (only when you use a hosted service such as PiscesLx): timestamps, model identifiers, token counts, latency and error codes. We do not store your prompts or responses server-side by default.

3.6 **Website and market data**: IP address, browser type, pages viewed and similar technical data collected by our website, and download/update records.

3.7 **Sources.** We collect data from you, automatically from your device when you enable a cloud feature or telemetry, from your organisation if it administers an enterprise account, and from service providers such as payment and support platforms.

3.8 **No special-category data by ordinary use.** Ordinary use of Encre Agent does not require us to collect government identifiers, health data, biometric identifiers, precise geolocation, racial or ethnic origin, religious beliefs, sexual orientation or similar sensitive data. If you choose to include such data in content you send to a cloud feature or support, you do so at your own direction. Quebec law treats certain data as sensitive and requires heightened protection.

## 4. Purposes and legal bases

| Purpose | Examples | Legal basis / ground |
|---|---|---|
| Provide the services | Account, licence, cloud features, hosted inference | Contract / service |
| Process payments | Billing, invoices, fraud prevention | Contract; legal obligation |
| Support | Respond to requests, troubleshoot | Contract; legitimate interest |
| Security | Protect accounts, prevent abuse, audit access | Legitimate interest; legal obligation |
| Legal compliance | Tax, accounting, lawful requests | Legal obligation |
| Product improvement | Aggregate, de-identified analytics; opt-in telemetry | Consent (where required); legitimate interest |
| Communications | Service notices; commercial electronic messages only with consent under CASL | Contract; consent |
| AI model training | Only with separate, explicit opt-in | Consent |

4.1 We do **not** train models on your prompts, responses or other user content without a separate, explicit opt-in. We do not use content for behavioural advertising.

4.2 **CASL.** Commercial electronic messages we send identify us, include the prescribed information, and provide a functional unsubscribe mechanism honoured within **10 business days**. We send such messages only with express or implied consent as required by CASL.

4.3 **Quebec consent.** For Quebec, consent must be clear, free and informed, and obtained for each purpose separately where Law 25 requires. Consent for certain purposes (such as sharing with third parties or profiling) is separate from general terms.

## 5. Local-first design and on-device data

5.1 Agent definitions, prompts, responses, chat history, memory, settings, API keys and integrations are stored on your device. You control export, backup and deletion of that data through the application.

5.2 **API keys** are encrypted at rest with **AES-256-GCM** and are never transmitted to Dunimd except as needed to authenticate a cloud feature you enable.

5.3 **Transport** uses **TLS 1.2 or higher**.

5.4 **User-configured providers.** When you configure a third-party AI provider, your content is sent **directly from your device** to that provider. Dunimd is not an intermediary for that transfer, does not receive the content, and the provider's own terms and privacy notice apply. You should review them before use.

5.5 You can disable telemetry, cloud features and integrations at any time. Disabling them does not affect core local functionality.

## 6. Sharing, processors and third parties

6.1 **No sale.** We do not sell personal information.

6.2 **Service providers.** We use processors such as hosting, payment, email delivery, customer support and security providers, bound by contracts that limit their use of personal information to providing services to us.

6.3 **User-configured providers and integrations.** When you connect a chat platform or AI provider, content moves between your device and that third party under their terms. Dunimd is not responsible for those third parties' practices.

6.4 **Enterprise customers.** If your organisation provides your account, it may access account and usage data under its agreement with us. We process that data as directed by the organisation.

6.5 **Legal requests.** We disclose information when required by law, subpoena or court order, or when necessary to protect rights, safety or security, subject to lawful objections and notice where permitted.

6.6 **Business transfer.** In a merger, acquisition, financing or sale of assets, personal information may be transferred subject to confidentiality and continued protection, with notice where required by law.

6.7 **Aggregate and de-identified data.** We may use aggregated or de-identified data that cannot reasonably be linked to you, provided we maintain it in that form and do not attempt re-identification.

## 7. International transfers

7.1 **Local mode** involves no transfer to Dunimd. Your data stays on your device.

7.2 **User-configured providers** receive content directly from your device, possibly outside Canada, under your own configuration and their terms.

7.3 **Our transfers.** When we transfer personal information from Canada to our affiliates or service providers in other countries, we remain responsible under PIPEDA and applicable provincial law. We use contractual safeguards and security measures, assess comparable protection, and limit access to what is necessary. You may obtain information about our policies for transfers abroad by contacting us.

7.4 **Quebec.** Before transferring personal information outside Quebec, we assess whether it will receive adequate protection under Law 25, and we enter into written agreements where required. Transfers are subject to the same safeguards.

7.5 Where a cloud feature stores or processes data in a region you select, we honour that choice.

## 8. Retention and deletion

| Category | Typical retention |
|---|---|
| Account and billing records | Duration of account plus 3 years, or longer where tax/accounting law requires |
| Support records | Up to 3 years after resolution |
| Telemetry and diagnostics (opt-in) | Up to 12 months, then deleted or aggregated |
| Hosted-inference metadata | Up to 90 days for billing, security and abuse prevention |
| Website and security logs | Up to 12 months |
| Legal-hold data | Until the matter is closed and the hold is lifted |

8.1 You may request deletion of your account and associated personal information at any time by writing to dunimd@outlook.com with the subject "Privacy". We verify your identity and respond within **30 days**, or the period required by applicable law. Under PIPEDA we respond to access requests within 30 days, extendable where permitted with notice.

8.2 Deleting your account does not delete data stored solely on your device; you control that data directly. We may retain limited records where required by law or for fraud prevention and security.

8.3 **Backups.** Residual copies may persist in backups for a limited period until the backup cycle overwrites them, after which they are deleted or de-identified.

## 9. Security and breach response

9.1 We apply technical and organisational safeguards: TLS 1.2+ in transit; AES-256-GCM for API keys and stored secrets; least-privilege access; access logging and audit trails; secure development and vulnerability management.

9.2 **Vulnerability disclosure.** Report security issues through the process in `docs/SECURITY.md` ([link](../../../SECURITY.md)) or to dunimd@outlook.com. We investigate in good faith and do not retaliate against good-faith research.

9.3 **Breach notification.** If a breach of security safeguards involves personal information and poses a **real risk of significant harm** (PIPEDA) or a **risk of serious injury** (Quebec Law 25), we report it to the **OPC** (and, in Quebec, the **CAI**) and notify affected individuals **as soon as feasible** and without unreasonable delay. We keep records of breaches as required. Notice describes the breach, the data involved, steps we are taking and steps you can take.

9.4 **Provincial laws.** Where BC PIPA, Alberta PIPA or other provincial law imposes breach-reporting duties, we comply with those duties as well.

## 10. Your rights and how to exercise them

10.1 Depending on your province of residence, you may have the right to:

- **access** the personal information we hold about you and information about its use and disclosure;
- **correct** inaccurate or incomplete personal information;
- **withdraw consent** to processing, subject to legal or contractual restrictions and reasonable notice;
- **delete** personal information where it is no longer necessary, subject to legal exceptions;
- **portability** (Quebec), to receive computerized personal information in a structured, commonly used format;
- **de-indexing and cessation of dissemination** (Quebec) in the circumstances provided by Law 25;
- **information about automated decision-making** (Quebec) and to request correction of the data used;
- **complaint** to the OPC or the relevant provincial commissioner.

10.2 **How to exercise.** Email dunimd@outlook.com with the subject "Privacy". Describe your request and your province or territory. We may verify your identity; authorised agents may submit requests with written authority. We provide access in the form requested where reasonably practicable.

10.3 **Response time.** We respond within **30 days** of receiving a request, or within the period required by applicable law. If we need more time or deny a request, we explain why and tell you how to complain to the OPC or the relevant commissioner.

10.4 **Quebec rights summary (French).** *Droits : accès, rectification, suppression, retrait du consentement, portabilité, désindexation, cessation de diffusion, information sur les décisions automatisées et plainte auprès de la Commission d'accès à l'information. Pour exercer vos droits, écrivez à dunimd@outlook.com avec l'objet « Privacy ».*

10.5 **Automated decisions.** We do not make decisions producing legal or similarly significant effects about you based solely on automated processing, except as necessary to provide a service you request (for example, hosted inference output). Where Quebec law applies, you may request information about automated decisions and the data used.

## 11. AI-specific disclosures

11.1 **No training without consent.** We do not use your prompts, responses, chat history or other content to train or fine-tune AI models without a separate, explicit opt-in. Opt-in is granular and can be withdrawn.

11.2 **Probabilistic outputs.** AI outputs are probabilistic and may be inaccurate, incomplete or biased. They are not professional advice. You must verify outputs before any legal, medical, financial, safety-critical or other professional use.

11.3 **Human review.** Do not rely on AI output for decisions affecting rights, health, safety or substantial financial matters without human review.

11.4 **Transparency.** We provide information about how our AI features work, what data they use and their limitations.

11.5 **Synthetic media.** AI-generated or manipulated media must be labelled as required by applicable law and our [Content Guidelines](CONTENT_GUIDELINES.md). Impersonation and deceptive deepfakes are prohibited.

11.6 **Automated decision-making.** Where law grants rights concerning automated decision-making or profiling, you may request information and exercise applicable rights by contacting us.

## 12. Children's privacy

12.1 Encre Agent and our services are **not directed at children**. We do not knowingly collect personal information from children without consent of a parent or guardian where required by law.

12.2 **Quebec.** Under Law 25, consent to the processing of personal information of a minor **under 14** must be given by the person having parental authority or the tutor. In other provinces, parental consent is required where the child is under 13 or where provincial law so requires.

12.3 Users below the age of majority (18, or 19 in some provinces and territories) require parental consent. We do not engage in behavioural advertising or profiling of minors.

12.4 Parents and guardians may review, correct or delete their child's personal information by contacting dunimd@outlook.com with the subject "Minors". See [Minors' Privacy](MINORS_PRIVACY.md) for details.

12.5 If we learn that we have collected personal information from a child without required consent, we delete it promptly.

## 13. Changes, complaints and contact

13.1 We may update this notice. For material changes we will provide at least **30 days' notice** by email, in-product notice or website notice before they take effect, unless a shorter period is required by law. Continued use after the effective date constitutes acceptance to the extent permitted by law; mandatory rights are unaffected.

13.2 Questions, requests and complaints: **dunimd@outlook.com** (subject "Privacy"). Website: **https://dunimd.com**.

13.3 You may also complain to the **OPC** (priv.gc.ca), the **CAI** (cai.gouv.qc.ca), the **OIPC of British Columbia** (oipc.bc.ca), the **OIPC of Alberta** (oipc.ab.ca), or another competent supervisory authority.

13.4 **French notice / Avis en français.** *Vous pouvez demander une version française de cet avis. Pour les consommateurs du Québec, la version française prévaut lorsque la loi l'exige. Responsable de la protection des renseignements personnels : dunimd@outlook.com.*

13.5 This notice is not legal advice. Mandatory local law prevails over any inconsistent provision.

---

*This document forms part of and is read with the [Encre Agent User Agreement](USER_AGREEMENT.md) and the other documents linked above. It is not legal advice. Mandatory local law prevails.*
