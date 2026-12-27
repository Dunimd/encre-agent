---
name: academic-paper-review
description: Use this skill when the user requests to review, analyze, critique, or summarize academic papers, research articles, preprints, or scientific publications. Supports structured reviews covering methodology assessment, contribution evaluation, literature positioning, and constructive feedback. Trigger on paper URLs, uploaded PDFs, arXiv links, or requests like "review this paper", "analyze this research", "summarize this study", or "write a peer review".
---

# Academic Paper Review

## Overview

Produce structured, peer-review-quality analyses of papers using the conventions of top-tier venues (NeurIPS, ICML, ACL, Nature, IEEE). Every judgment must be grounded in evidence from the paper itself.

## When to Use

- The user provides a paper URL (arXiv, DOI, conference/journal link) or uploads a PDF.
- The user asks to review, analyze, critique, assess, or summarize a research paper.
- The user wants a peer-review-style evaluation or help preparing a submission review.

## Tools

- `file_read` — read uploaded PDFs or fetched text.
- `web_search` / `web_fetch` — fetch the paper from a URL and check related work, state of the art, or venue norms.
- `file_write` — save the finished review to a Markdown file in the workspace.

## Review Methodology

### Phase 1: Paper Comprehension

Read the whole paper before forming judgments.

1. **Metadata** — title, authors and affiliations, venue/status, year, domain, paper type (empirical, theoretical, survey, systems, position).
2. **Reading pass** — abstract/introduction (claimed contributions), related work, methodology, experiments/results (datasets, baselines, metrics), discussion/limitations, conclusion.
3. **Key claims** — list each claim with the evidence the paper gives for it and grade the evidence strength (strong / moderate / weak).

### Phase 2: Critical Analysis

**Literature context** — use `web_search` and `web_fetch` to check the state of the art, key comparisons, and missing related work. Never invent sources.

**Methodology assessment** (rate 1–5 and justify each):

| Criterion | Questions |
|---|---|
| Soundness | Technically correct? Logical flaws? |
| Novelty | Genuinely new vs. incremental? |
| Reproducibility | Details/code/data sufficient to reproduce? |
| Experimental design | Fair baselines? Adequate ablations? Appropriate datasets? |
| Statistical rigor | Significance reported? Error bars? Multiple runs? |
| Scalability | Cost/compute discussed? Does it scale? |

**Contribution level** — Landmark / Significant / Moderate / Marginal / Below threshold.

**Strengths and weaknesses** — for each, state what (specific observation), where (section/figure/table), and why it matters.

### Phase 3: Review Synthesis

```markdown
# Paper Review: [Title]

## Metadata
- Authors / Venue / Year / Domain / Paper Type

## Executive Summary
[2–3 paragraphs: core contribution, approach, main findings, overall assessment.]

## Summary of Contributions
1. [One sentence per claimed contribution]

## Strengths
### S1: [Title]
[Explanation with specific section/figure references and why it matters.]

## Weaknesses
### W1: [Title]
[Explanation with references, impact on the claims, and how to address it.]

## Methodology Assessment
| Criterion | Rating (1-5) | Justification |
|---|---|---|

## Questions for the Authors
1. [Genuine ambiguity or methodological question]

## Minor Issues
- [Typos, unclear figures, missing references]

## Literature Positioning
[Relation to state of the art, fairness of comparisons, missing related work.]

## Recommendations
- **Overall Assessment**: Accept / Weak Accept / Borderline / Weak Reject / Reject
- **Confidence**: High / Medium / Low — [justification]
- **Contribution Level**: Landmark / Significant / Moderate / Marginal / Below threshold
- **Actionable Suggestions**:
  1. [Specific, constructive suggestion]
```

## Review Principles

- **Constructive** — always suggest how to fix a weakness; give credit where due; cite exact sections, figures, and tables.
- **Specific** — ❌ "poorly written" → ✅ "Section 3.2 introduces notation X without defining it; add a notation table before Theorem 1."
- **Objective** — ignore author reputation; judge the work on its merits; flag ethical concerns constructively; keep unpublished work confidential.
- **Honest about limits** — state if parts of the paper (e.g. appendices) could not be verified.

## Adaptation by Paper Type

| Type | Focus |
|---|---|
| Empirical | Experimental design, baselines, significance, ablations, reproducibility |
| Theoretical | Proof correctness, assumptions, bound tightness, practical relevance |
| Survey | Coverage, taxonomy quality, recency, synthesis |
| Systems | Architecture, scalability evidence, deployment reality, engineering |
| Position | Argument coherence, evidence, impact, fairness |

## Pitfalls to Avoid

- Reviewing the paper you wish had been written, or demanding unreasonable extra work.
- Penalizing the paper for not solving a different problem.
- Letting writing quality outweigh technical contribution.
- Providing a summary without critical analysis.

## Output Format

- Write the review in Markdown.
- Save it with `file_write` to a workspace-relative path (for example `review-<paper-topic>.md`) and tell the user the path.
- Present a short summary in chat and mention the saved file; do not paste the whole review twice.

## Notes

- The `deep-research` skill (when available) pairs well when the review needs broader field context.
- For paywalled papers, work with the abstract, preprint versions, or accessible content.
- Adapt depth to the request: quick triage vs. full submission review.
- When comparing multiple papers, keep the same criteria across reviews.
