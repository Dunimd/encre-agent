# Academic Paper Review

Produces structured, peer-review-quality analyses of academic papers and research publications.

## What it does

This skill follows the review standards used by top-tier venues (NeurIPS, ICML, ACL, Nature, IEEE) to deliver rigorous, constructive, and balanced assessments. The review covers **summary, strengths, weaknesses, methodology assessment, contribution evaluation, literature positioning, and actionable recommendations** — all grounded in evidence from the paper itself.

The methodology runs in three phases:

1. **Paper comprehension** — read the paper thoroughly before forming any judgment.
2. **Critical analysis** — assess methodology soundness, validity of claims, and the novelty/impact of the contribution.
3. **Review synthesis** — produce a structured review from a template with a clear verdict and prioritized recommendations.

## How to use

Trigger it when the user requests a review, analysis, critique, or summary of academic papers, research articles, preprints, or scientific publications — on paper URLs, uploaded PDFs, arXiv links, or requests like "review this paper", "analyze this research", "summarize this study", or "write a peer review".

The skill uses `file_read` for uploaded papers, `web_search`/`web_fetch` for literature context, and `file_write` to save the finished review as a Markdown file in the workspace.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; no extra setup. Uses the bundled web search/fetch and file tools.
