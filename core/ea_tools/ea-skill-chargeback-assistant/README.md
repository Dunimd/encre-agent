# Chargeback Assistant

Helps consumers file chargebacks and dispute unauthorized payments — a structured advocate for the consumer.

## What it does

A four-step dispute workflow that turns a vague complaint into a case a bank can approve:

1. **Triage** — identify the dispute type and map it to the correct reason code.
2. **Evidence checklist** — universal evidence always needed, plus the evidence specific to the dispute type.
3. **Write the dispute letter** — structured to match exactly what the bank needs to see, with clear tone rules.
4. **Deadline and submission guidance** — tell the user what to submit, where, and by when.

It treats a chargeback as a consumer protection right, not a loophole: banks approve disputes when the reason is legitimate, the evidence matches the reason code, and the letter is clear and specific. Network reason codes and deadlines change, so the skill instructs the agent to verify them with `web_search`/`web_fetch` against official network or issuer guides instead of relying on stale references.

## How to use

Trigger whenever a user wants to dispute a charge, file a chargeback, contest a transaction, or fight an unauthorized payment.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; no extra setup. Uses the bundled web search/fetch tools to verify current reason codes and deadlines.
