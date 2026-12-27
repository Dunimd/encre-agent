---
name: deep-research
description: Use this skill instead of a single web search for ANY question requiring web research. Trigger on queries like "what is X", "explain X", "compare X and Y", "research X", or before content-generation tasks. Provides a systematic multi-angle research methodology with cross-validation instead of superficial searches.
---

# Deep Research

## Overview

A systematic methodology for thorough web research with the built-in `web_search` and
`web_fetch` tools. Load this skill **before** any content-generation task so the answer
is grounded in multiple angles, depths, and sources.

## When to Use

- **Research questions** — "what is X", "explain X", "research X", "investigate X", or
  any question needing current information from multiple sources.
- **Pre-research for content generation** — presentations, frontend designs, articles,
  reports, documentation, videos, or anything needing real-world facts and examples.

## Core Principle

Never answer or generate content from general knowledge alone. The quality of the output
depends on the breadth and credibility of the research done beforehand; a single
`web_search` call is never enough when the question is multi-faceted or time-sensitive.

## Tools You Use

| Task | Tool | Notes |
|---|---|---|
| Find sources | `web_search` | Multiple queries, different phrasings |
| Read a source in full | `web_fetch` | Use on authoritative results, not just snippets |
| Record findings | `file_write` | Save notes / citations for long research |
| Find existing notes | `grep` / `file_read` | Re-check workspace material before searching the web |

If `web_search` or `web_fetch` fails or is unavailable, report the failure and what you
could not verify — never fabricate search results, URLs, or statistics.

## Research Methodology

### Phase 1: Broad Exploration

1. **Initial survey** — search the main topic to understand the overall context.
2. **Identify dimensions** — list the subtopics, themes, and angles that need deeper
   exploration (e.g., for "AI in healthcare": diagnostic AI, treatment recommendation,
   administrative automation, patient monitoring, regulation, ethics).
3. **Map the territory** — note the different stakeholders and viewpoints.

### Phase 2: Deep Dive

For each important dimension:

1. **Specific queries** — precise keywords per subtopic, several phrasings.
2. **Fetch full content** — use `web_fetch` on important sources, not just snippets.
3. **Follow references** — when a source points at other key material, search for it too.

### Phase 3: Diversity & Validation

Seek each information type before concluding:

| Information Type | Purpose | Example Queries |
|---|---|---|
| Facts & data | Concrete evidence | "statistics", "market size", "data" |
| Examples & cases | Real-world application | "case study", "implementation" |
| Expert opinions | Authority perspective | "expert analysis", "interview" |
| Trends & predictions | Future direction | "trends", "forecast" |
| Comparisons | Context and alternatives | "vs", "alternatives" |
| Challenges & criticisms | Balanced view | "limitations", "criticism" |

### Phase 4: Synthesis Check

- [ ] Searched from at least 3-5 different angles
- [ ] Fetched and read the most important sources in full
- [ ] Collected concrete data, examples, and expert perspectives
- [ ] Explored both benefits and challenges/limitations
- [ ] Information is current and comes from authoritative sources

If any answer is NO, keep researching before generating content.

## Search Strategy

### Effective queries

```
# Be specific with context
Bad:  "AI trends"
Good: "enterprise AI adoption trends 2026"

# Add authoritative source hints
"[topic] research paper"
"[topic] industry report"
"[topic] case study"
"[topic] statistics"
```

### Temporal awareness

Use the **Current Date** block in your system context (today's date, year, and
configured timezone) before forming any time-sensitive query; never hardcode a past
year.

| User intent | Temporal precision | Example query |
|---|---|---|
| "today / just released" | month + day + year | `"tech news February 28 2026"` |
| "this week" | week range | `"technology releases week of Feb 24 2026"` |
| "recently / latest" | month + year | `"AI breakthroughs February 2026"` |
| "this year / trends" | year | `"software trends 2026"` |

- For "today" questions, put month + day + year in the query; a year-only query will not
  surface same-day news.
- Mix numeric (`2026-02-28`), written (`February 28 2026`), and relative (`today`,
  `this week`) forms across different queries.

### When to use `web_fetch`

Fetch the full page when a result looks highly relevant or authoritative, when the
snippet lacks the data or context you need, or when the source has case studies, data,
or expert analysis.

### Iterative refinement

After each round: review what you learned, identify gaps, form new targeted queries, and
repeat until coverage is comprehensive.

## Cross-Validation

- **≥3 independent sources** confirm a claim before you trust it. Re-syndicated copies of
  the same wire story count as ONE source.
- **Prefer primary sources** (original paper, official filing, direct statement) over
  secondary summaries that may distort nuance.
- **Guard against single-source and confirmation bias** — deliberately search opposing
  viewpoints and `"[claim] criticism"` / `"[claim] debunked"`.
- **Date first, content second** — check publication dates before reading; prefer recent
  sources for fast-moving topics.
- **Confidence + sources on every key conclusion** — state high/medium/low confidence and
  list the backing sources; mark single-source or conflicting claims as low confidence.

## Quality Bar

Research is sufficient when you can answer: key facts and data points; 2-3 concrete
examples; expert perspectives; current trends and future direction; challenges and
limitations; and why the topic matters now.

## Common Mistakes

- Stopping after 1-2 searches, or relying on snippets without reading full sources.
- Searching only one aspect of a multi-faceted topic.
- Ignoring contradicting viewpoints or outdated publication dates.
- Starting content generation before research is complete.
- Presenting a single unreviewed source as established fact.

## Output

After research you should hold: a multi-angle understanding of the topic, specific facts
and statistics, real-world examples, expert perspectives with sources, and current
context — only then proceed to content generation.
