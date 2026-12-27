---
name: consulting-analysis
description: "Use this skill when the user requests a professional research report — market analysis, consumer insights, brand analysis, financial analysis, industry research, competitive intelligence, or investment due diligence. Runs in two phases — (1) build the analysis framework (chapter skeleton, data query requirements, analysis logic), and (2) after data is collected, synthesize the consulting-grade report with embedded charts and strategic insights."
---

# Professional Research Report

## Overview

Produces consulting-grade research reports in Markdown across domains such as
**market analysis, consumer insights, brand strategy, financial analysis, industry
research, competitive intelligence, investment research, and macro analysis**. It runs
in two phases:

1. **Phase 1 — Analysis Framework Generation**: given a research subject, produce a
   rigorous framework — chapter skeleton, per-chapter data requirements, analysis logic,
   and visualization plan.
2. **Phase 2 — Report Generation**: after data has been collected (by other skills or
   the user), synthesize all inputs into the final report.

Write the report in the user's language (match the request; default to Chinese for
Chinese requests and English for English requests). The tone follows McKinsey/BCG
consulting voice standards.

The complete reference — framework catalog, data-requirement and visualization-plan
formats, Phase 2 templates, worked example, and checklists — lives in
[`references/excerpt.md`](references/excerpt.md). Read it before starting Phase 1 or
Phase 2 in full.

## Data Authenticity Protocol

All data in the report and in charts MUST come directly from the provided **Data
Summary** or **External Search Findings**.

- **No hallucination**: never invent, estimate, or smooth data. If a value is missing,
  state "Data not available" instead of fabricating it.
- **Traceable sources**: every major claim and chart must trace back to the input data.
- **No fabricated tool output**: if a data or charting tool is unavailable, fall back to
  comparison tables and say so; never pretend a chart was generated.

## When to Use

- User asks for a market, consumer, brand, financial, industry, competitive, or
  due-diligence report.
- User provides a research subject and needs a structured analysis framework before
  data collection.
- User provides data summaries, an analysis framework, or chart files to be synthesized
  into a report.
- The task turns research findings into structured strategic narratives.

## Core Capabilities

- Design analysis frameworks from a research subject and scope alone.
- Transform raw data into structured, high-depth reports.
- Follow the **"Visual Anchor → Data Contrast → Integrated Analysis"** flow per
  sub-chapter.
- Produce insights along **"Data → User Psychology → Strategy Implication"**.
- Embed pre-generated charts and build comparison tables.
- Format inline citations and references per **GB/T 7714-2015**.

---

## Phase 1: Analysis Framework Generation

**Inputs**: Research Subject (required); Scope / Constraints, Specific Angles, Domain
(optional or inferred).

### Step 1.1 — Understand the subject

Identify the core entity, the analytical domain (market, finance, industry, brand,
consumer, investment, competitive, macro), and the natural dimensions of that domain.
The domain → dimensions table is in
[`references/excerpt.md`](references/excerpt.md#step-11-domain-dimensions).

### Step 1.2 — Select analysis frameworks

Pick **2-4** complementary, data-feasible frameworks and map each one to a chapter.

| Category | Frameworks |
|---|---|
| Strategic & environmental | SWOT, PEST/PESTEL, Porter's Five Forces, Porter's Diamond, VRIO |
| Market & growth | STP, BCG Matrix, Ansoff Matrix, Product Life Cycle, TAM-SAM-SOM, Technology Adoption Lifecycle |
| Consumer & behavioral | Consumer Decision Journey, AARRR, RFM, Maslow, Jobs-to-be-Done |
| Financial & valuation | DuPont, DCF, Comparable Company Analysis, EVA |
| Competitive & positioning | Benchmarking, Strategic Group Mapping, Value Chain, Blue Ocean, Perceptual Mapping |
| Industry & supply chain | Industry Value Chain, Gartner Hype Cycle, GE-McKinsey Matrix |

Selection principles: domain-first, complementary, depth over breadth, data-feasible,
explicit per-chapter mapping. Full framework descriptions and the selection output
format are in [`references/excerpt.md`](references/excerpt.md#step-12-framework-catalog).

### Step 1.3 — Design the chapter skeleton

Each chapter carries: title, analysis objective, analysis logic (referencing the chosen
framework), and core hypothesis. Then define data requirements, a visualization plan,
and the consolidated framework document:

- **Step 1.4 — Data query requirements** per chapter: metric, data type, suggested
  sources, search keywords, priority (P0/P1/P2), time range.
- **Step 1.5 — Visualization & content plan** per chapter: chart type, title, data
  mapping, comparison table design, argument structure (What → Why → So What).
- **Step 1.6 — Assemble the framework document**: research overview, framework
  selection, chapter skeleton, data collection task list.

Exact tables and output formats: [`references/excerpt.md`](references/excerpt.md#phase-1-workflow-continued).

> This skill does **not** perform data collection. Phase 1 produces the framework; data
> collection and chart generation happen in the handoff described in the reference file.

---

## Phase 2: Report Generation

**Inputs**: Analysis Framework (required); Data Summary (required); Chart Files and
External Search Findings (optional).

1. **Receive and validate inputs** — confirm required sections and P0 data; flag missing
   P0 data in the report.
2. **Map the report structure** — Abstract → Introduction → Body chapters → Conclusion
   → References.
3. **Generate planned charts** — before writing prose, generate every chart from the
   framework's visualization plan; skip if chart files are already provided; fall back
   to comparison tables when no chart tool is available.
4. **Write the report** — per sub-chapter: Visual Evidence Block → Data Contrast Table
   → Integrated Narrative Analysis ("What → Why → So What"), ending with a robust
   analytical paragraph (min. 200 words).
5. **Final structure self-check** — confirm section order, embedded charts, and
   references.

Details, templates, and the full checklist: [`references/excerpt.md`](references/excerpt.md#phase-2-report-generation).

### Formatting & Tone

- Consulting voice: authoritative, objective, professional.
- Numbered headings (`1.`, `1.1`) with no "Chapter/Part/Section" prefixes.
- English commas for thousands separators; bold key viewpoints and numbers.
- Start directly with `# Report Title`; no horizontal rules (`---`).
- Reference section strictly per GB/T 7714-2015; the Conclusion is flowing prose with
  no bullet points.

Full rules: [`references/excerpt.md`](references/excerpt.md#formatting--tone-standards).

## Files

| File | Purpose |
|---|---|
| `SKILL.md` | Entry point: phases, core rules, data authenticity protocol |
| `references/excerpt.md` | Full framework catalog, output formats, templates, checklists |
