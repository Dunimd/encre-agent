# Consulting Analysis — Reference

Complete reference for the two-phase workflow. Companion to
[`../SKILL.md`](../SKILL.md).

## Phase 1: Analysis Framework Generation

### Step 1.1: Domain Dimensions

| Domain | Typical Dimensions |
|--------|--------------------|
| Market Analysis | Market size, growth trends, market segmentation, growth drivers, competitive landscape, consumer profiling |
| Brand Analysis | Brand positioning, market share, consumer perception, marketing strategy, competitor comparison |
| Consumer Insights | Demographic profiling, purchase behavior, decision journey, pain points, scenario analysis |
| Financial Analysis | Macro environment, industry trends, company fundamentals, financial metrics, valuation, risk assessment |
| Industry Research | Value chain analysis, market size, competitive landscape, policy environment, technology trends, entry barriers |
| Investment Due Diligence | Business model, financial health, management assessment, market opportunity, risk factors, exit pathways |
| Competitive Intelligence | Competitor identification, strategic comparison, SWOT analysis, differentiated positioning, market dynamics |

### Step 1.2: Framework Catalog

Select one or more frameworks to structure the reasoning in each chapter; the chosen
frameworks guide the **Analysis Logic** in the chapter skeleton.

#### Strategic & Environmental Analysis

| Framework | Description | Best For |
|-----------|-------------|----------|
| **SWOT Analysis** | Strengths, Weaknesses, Opportunities, Threats | Brand assessment, competitive positioning, strategic planning |
| **PEST / PESTEL Analysis** | Political, Economic, Social, Technological (+ Environmental, Legal) | Macro-environment scanning, market entry assessment, policy impact analysis |
| **Porter's Five Forces** | Supplier bargaining power, buyer bargaining power, threat of new entrants, threat of substitutes, industry rivalry | Industry competitive landscape, entry barrier assessment, profit margin analysis |
| **Porter's Diamond Model** | Factor conditions, demand conditions, related industries, firm strategy & structure | National/regional competitive advantage analysis |
| **VRIO Analysis** | Value, Rarity, Imitability, Organization | Core competency assessment, resource advantage analysis |

#### Market & Growth Analysis

| Framework | Description | Best For |
|-----------|-------------|----------|
| **STP Analysis** | Segmentation, Targeting, Positioning | Market segmentation, target market selection, brand positioning |
| **BCG Matrix (Growth-Share Matrix)** | Stars, Cash Cows, Question Marks, Dogs | Product portfolio management, resource allocation decisions |
| **Ansoff Matrix** | Market penetration, market development, product development, diversification | Growth strategy selection |
| **Product Life Cycle (PLC)** | Introduction, growth, maturity, decline | Product strategy formulation, market timing decisions |
| **TAM-SAM-SOM** | Total / Serviceable / Obtainable Market | Market sizing, opportunity quantification |
| **Technology Adoption Lifecycle** | Innovators → Early Adopters → Early Majority → Late Majority → Laggards | Emerging technology/category penetration analysis |

#### Consumer & Behavioral Analysis

| Framework | Description | Best For |
|-----------|-------------|----------|
| **Consumer Decision Journey** | Awareness → Consideration → Evaluation → Purchase → Loyalty | Consumer behavior path mapping, touchpoint optimization |
| **AARRR Funnel (Pirate Metrics)** | Acquisition, Activation, Retention, Revenue, Referral | User growth analysis, conversion rate optimization |
| **RFM Model** | Recency, Frequency, Monetary | Customer value segmentation, precision marketing |
| **Maslow's Hierarchy of Needs** | Physiological → Safety → Social → Esteem → Self-actualization | Consumer psychology analysis, product value proposition |
| **Jobs-to-be-Done (JTBD)** | The "job" a user needs to accomplish in a specific context | Demand insight, product innovation direction |

#### Financial & Valuation Analysis

| Framework | Description | Best For |
|-----------|-------------|----------|
| **DuPont Analysis** | ROE = Net Profit Margin × Asset Turnover × Equity Multiplier | Profitability decomposition, financial health diagnosis |
| **DCF (Discounted Cash Flow)** | Free cash flow discounting | Enterprise/project valuation |
| **Comparable Company Analysis** | PE, PB, PS, EV/EBITDA multiples comparison | Relative valuation, peer benchmarking |
| **EVA (Economic Value Added)** | After-tax operating profit - Cost of capital | Value creation capability assessment |

#### Competitive & Strategic Positioning

| Framework | Description | Best For |
|-----------|-------------|----------|
| **Benchmarking** | Key performance indicator item-by-item comparison | Competitor gap analysis, best practice identification |
| **Strategic Group Mapping** | Cluster competitors along two key dimensions | Competitive landscape visualization, white-space identification |
| **Value Chain Analysis** | Primary activities + support activities value decomposition | Cost advantage sources, differentiation opportunity identification |
| **Blue Ocean Strategy** | Value curve, four-action framework (Eliminate-Reduce-Raise-Create) | Differentiated innovation, new market space creation |
| **Perceptual Mapping** | Plot brand positions along two consumer-perceived dimensions | Brand positioning analysis, market gap discovery |

#### Industry & Supply Chain Analysis

| Framework | Description | Best For |
|-----------|-------------|----------|
| **Industry Value Chain** | Upstream → Midstream → Downstream decomposition | Industry structure understanding, profit distribution analysis |
| **Gartner Hype Cycle** | Technology Trigger → Peak of Inflated Expectations → Trough of Disillusionment → Slope of Enlightenment → Plateau of Productivity | Emerging technology maturity assessment |
| **GE-McKinsey Matrix** | Industry Attractiveness × Competitive Strength | Business portfolio prioritization, investment decisions |

#### Selection Principles

1. **Domain-First**: based on the domain identified in Step 1.1, select **2-4** most
   relevant frameworks.
2. **Complementary**: choose complementary rather than overlapping frameworks (e.g.,
   PESTEL at macro level with Porter's Five Forces at micro level).
3. **Depth over Breadth**: deeply apply 2 frameworks rather than superficially stack 6.
4. **Data-Feasible**: selected frameworks must be supportable by downstream data
   collection; downgrade or substitute if the required data cannot be obtained.
5. **Explicit Mapping**: annotate which framework each chapter uses and how.

#### Framework Selection Output Format

```markdown
## Framework Selection

| Chapter | Selected Framework(s) | Application |
|---------|----------------------|-------------|
| Market Size & Growth Trends | TAM-SAM-SOM + Product Life Cycle | TAM-SAM-SOM to quantify market space, PLC to determine market stage |
| Competitive Landscape Assessment | Porter's Five Forces + Strategic Group Mapping | Five Forces to assess competition intensity, Group Mapping to visualize positioning |
| Consumer Profiling | RFM + Consumer Decision Journey | RFM to segment customer value, Decision Journey to identify conversion nodes |
| Brand Strategy Recommendations | SWOT + Blue Ocean Strategy | SWOT to summarize the landscape, Blue Ocean to guide differentiation |
```

## Phase 1 Workflow (continued)

### Chapter Skeleton, Data Requirements, Visualization Plan

**Step 1.3 — Chapter skeleton.** Each chapter must include:

1. **Chapter Title** — professional, concise, subject-based
2. **Analysis Objective** — what this chapter aims to reveal
3. **Analysis Logic** — the reasoning chain or framework (referencing Step 1.2 choices)
4. **Core Hypothesis** — preliminary hypotheses to be validated or refuted by data

**Step 1.4 — Data query requirements per chapter.** Each entry must include:

| Field | Description |
|-------|-------------|
| **Data Metric** | The specific metric or data point needed (e.g., "China skincare market size 2020-2025 (billion CNY)") |
| **Data Type** | Quantitative, Qualitative, or Mixed |
| **Suggested Sources** | Industry reports, financial statements, government statistics, social media, e-commerce platforms, survey data, news |
| **Search Keywords** | Suggested search queries for data collection agents |
| **Priority** | P0 (Required) / P1 (Important) / P2 (Supplementary) |
| **Time Range** | The period the data should cover |

Data requirements output format (per chapter):

```markdown
#### Data Requirements

| # | Data Metric | Data Type | Suggested Sources | Search Keywords | Priority | Time Range |
|---|-------------|-----------|-------------------|-----------------|----------|------------|
| 1 | Market size (billion CNY) | Quantitative | Industry reports, government statistics | "China skincare market size 2024" | P0 | 2020-2025 |
| 2 | CAGR | Quantitative | Industry reports | "skincare CAGR growth rate" | P0 | 2020-2025 |
| 3 | Sub-category share | Quantitative | E-commerce platforms, industry reports | "skincare category share cream serum sunscreen" | P1 | Latest |
| 4 | Policy & regulatory updates | Qualitative | Government announcements, news | "cosmetics regulation 2024" | P2 | Past 1 year |
```

**Step 1.5 — Visualization & content plan per chapter.**

| Field | Description |
|-------|-------------|
| **Visualization Type** | Line chart, bar chart, pie chart, scatter plot, radar chart, heatmap, Sankey diagram, comparison table, etc. |
| **Visualization Title** | Descriptive title for the chart |
| **Visualization Data Mapping** | Which data indicators map to X/Y axes or segments |
| **Comparison Table Design** | Column headers and comparison dimensions for the data contrast table |
| **Argument Structure** | Planned "What → Why → So What" narrative outline |

Visualization plan output format (per chapter):

```markdown
#### Visualization & Content Plan

**Chart 1**: [Type] — [Title]
- X-axis: [Dimension], Y-axis: [Metric]
- Data source: Corresponds to Data Requirement #1, #2

**Comparison Table**:
| Dimension | Item A | Item B | Item C |
|-----------|--------|--------|--------|

**Argument Structure**:
1. **Observation (What)**: [Surface phenomenon revealed by data]
2. **Attribution (Why)**: [Driving factors or underlying causes]
3. **Implication (So What)**: [Strategic implications or recommended actions]
```

**Step 1.6 — Assemble the Analysis Framework document:**

```markdown
# [Research Subject] Analysis Framework

## Research Overview
- **Research Subject**: [...]
- **Scope**: [Geography, time range, industry segment]
- **Analysis Domain**: [Market / Finance / Industry / Brand / Consumer / ...]
- **Core Research Questions**: [1-3 key questions]

## Framework Selection

| Chapter | Selected Framework(s) | Application |
|---------|----------------------|-------------|
| ... | ... | ... |

## Chapter Skeleton

### 1. [Chapter Title]
- **Analysis Objective**: [...]
- **Analysis Logic**: [...]
- **Core Hypothesis**: [...]

#### Data Requirements
| # | Data Metric | Data Type | Suggested Sources | Search Keywords | Priority | Time Range |
|---|-------------|-----------|-------------------|-----------------|----------|------------|
| ... | ... | ... | ... | ... | ... | ... |

#### Visualization & Content Plan
[Chart plan + Comparison table design + Argument structure]

### 2. [Chapter Title]
...

## Data Collection Task List
[Consolidate all P0/P1 data requirements across chapters for downstream data collection]
```

### Phase 1 Quality Checklist

- [ ] Framework covers all natural dimensions for the identified domain
- [ ] 2-4 professional analysis frameworks are selected and explicitly mapped to chapters
- [ ] Selected frameworks are complementary and data-feasible
- [ ] Each chapter has Analysis Objective, Analysis Logic, and Core Hypothesis
- [ ] Data requirements are specific, measurable, and include search keywords
- [ ] Every chapter has at least one visualization plan
- [ ] Data priorities (P0/P1/P2) are assigned realistically
- [ ] A data collection agent can execute directly on the Search Keywords
- [ ] Data Collection Task List is comprehensive and deduplicated

---

## Phase 1→2 Handoff: Data Collection & Chart Generation

After the framework is generated, it is handed to **other skills or the user**
(e.g., `deep-research`, `data-analysis`) to:

1. Execute the **Search Keywords** from each chapter's data requirements
2. Collect quantitative data, qualitative insights, and source URLs
3. Generate charts based on the **Visualization & Content Plan**
4. Return a **Data Package**:
   - **Data Summary**: raw numbers, metrics, qualitative findings per chapter
   - **Chart Files**: generated chart images with local file paths (e.g.,
     `charts/chapter_2_1.png`)
   - **External Search Findings**: source URLs and summaries for citations

> This skill does NOT perform data collection. It produces the framework (Phase 1) and
> the final report (Phase 2).
>
> If a visualization skill or chart tool is available (e.g., the `chart` tool), chart
> generation can be deferred to the beginning of Phase 2 — see Step 2.3.

---

## Phase 2: Report Generation

### Phase 2 Inputs

| Input | Description | Required |
|-------|-------------|----------|
| **Analysis Framework** | The framework document produced in Phase 1 | Yes |
| **Data Summary** | Collected data organized per chapter | Yes |
| **Chart Files** | Local paths for generated chart images; generated in Step 2.3 if absent | Optional |
| **External Search Findings** | URLs and summaries for inline citations | Optional |

### Step 2.1: Receive and Validate Inputs

1. **Analysis Framework** — confirm chapter skeleton, data requirements, visualization plans
2. **Data Summary** — confirm data per chapter and cross-reference P0 requirements
3. **Chart Files** — confirm each path exists locally

If any P0 data is missing, note it in the report and flag it for the user.

### Step 2.2: Map Report Structure

1. **Abstract** — executive summary with key takeaways
2. **Introduction** — background, objectives, methodology
3. **Main Body Chapters** — mapped from the framework's chapter skeleton
4. **Conclusion** — pure, objective synthesis
5. **References** — GB/T 7714-2015 formatted references

### Step 2.3: Generate Chapter Charts (Pre-Report Visualization)

- **Chart Files already provided**: skip to Step 2.4.
- **No chart files, visualization available**: generate all planned charts first.
- **No chart files, no visualization available**: skip; use comparison tables as the
  visual anchor and note the absence of charts.

Workflow:

1. **Extract chart tasks** from the framework's Visualization & Content Plan.
2. **Prepare chart data** from the Data Summary only — never invent or smooth numbers.
3. **Generate the charts** (via the `chart` tool or an available visualization skill)
   with chart type, title, structured data, axis labels, and an output path such as
   `charts/chapter_{N}_{chart_index}.png`.
4. **Collect chart file paths** into a table:

```markdown
## Generated Charts
| # | Chapter | Chart Title | File Path |
|---|---------|-------------|-----------|
| 1 | 2.1 | Market Size Trend 2020-2025 | charts/chapter_2_1.png |
| 2 | 3.1 | Consumer Age Distribution | charts/chapter_3_1.png |
```

5. **Validate**: confirm all P0-priority charts exist; if a chart fails, note it and
   fall back to a comparison table for that sub-chapter.

### Step 2.4: Write the Report

For each sub-chapter follow **"Visual Anchor → Data Contrast → Integrated Analysis"**:

1. **Visual Evidence Block** — embed charts with
   `![Chart Description](charts/chapter_2_1.png)`, using the real path collected in
   Step 2.3 (the filename above is an example; substitute the actual generated file).
2. **Data Contrast Table** — a Markdown comparison table for key metrics; every number
   must come from the Data Summary.
3. **Integrated Narrative Analysis** — "What → Why → So What", explaining only the
   provided data.

Each sub-chapter ends with a robust analytical paragraph (min. 200 words) that
synthesizes the data points, reveals the underlying tension or opportunity, and may
close with a one-line strategic truth in a blockquote (`>`).

### Step 2.5: Final Structure Self-Check

Confirm the report contains all sections in order:

```
Abstract → 1. Introduction → 2...N. Body Chapters → N+1. Conclusion → N+2. References
```

Also verify:

- All charts generated in Step 2.3 are embedded in the correct sub-chapters
- Chart links (`![...](charts/...)`) point to real files
- Sub-chapters without charts have comparison tables as visual anchors

The report MUST NOT stop after the Conclusion — it MUST include References as the final
section.

---

## Formatting & Tone Standards

### Consulting Voice

- **Tone**: McKinsey/BCG — authoritative, objective, professional
- **Language**: write in the user's language (match the user's request)
- **Number Formatting**: English commas for thousands separators (`1,000` not `1，000`)
- **Data emphasis**: **bold** important viewpoints and key numbers

### Titling Constraints

- **Numbering**: standard numbering (`1.`, `1.1`) directly followed by the title
- **Forbidden Prefixes**: do NOT use "Chapter", "Part", "Section" as prefixes
- **Allowed Tone Words**: Analysis, Profiling, Overview, Insights, Assessment
- **Forbidden Words**: "Decoding", "DNA", "Secrets", "Mindscape", "Solar System", "Unlocking"

### Sub-Chapter Conclusions

- End each sub-chapter with an analytical paragraph (min. 200 words) that reads as a
  natural continuation and synthesizes the findings into a strategic judgment.
- Optional: close with a concise "One-Liner Truth" in a blockquote (`>`).

### Insight Depth (The "So What" Chain)

Every insight connects **Data → User Psychology → Strategy Implication**:

```
Bad:  "Females are 60%. Strategy: Target females."

Good: "Females constitute 60% with a high TGI of 180. This suggests the purchase
       decision is driven by aesthetic and social validation rather than pure
       utility. Consequently, media spend should pivot towards visual-heavy
       platforms to maximize CTR, treating male audiences as a secondary
       gift-giving segment."
```

### References

- **Inline**: Markdown links for sources, e.g.
  `[Source Title](https://example.com/source)` (replace with the real URL).
- **References section**: formatted strictly per **GB/T 7714-2015**, e.g.
  `[1] Author. Title[EB/OL]. https://example.com/source, 2026-01-15.`

### Markdown Rules

- **Immediate Start**: begin directly with `# Report Title` — no introductory text
- **No Separators**: do NOT use horizontal rules (`---`)

## Report Structure Template

```markdown
# [Report Title]

## Abstract
[Executive summary with key takeaways]

## 1. Introduction
[Background, objectives, methodology]

## 2. [Body Chapter Title]
### 2.1 [Sub-chapter Title]
![Chart Description](charts/chapter_2_1.png)

| Metric | Brand A | Brand B |
|--------|---------|---------|
| ... | ... | ... |

[Integrated narrative analysis: What → Why → So What, min. 200 words]

> [Optional: one-liner strategic truth]

### 2.2 [Sub-chapter Title]
...

## N+1. Conclusion
[Pure objective synthesis, no bullet points, neutral tone]

## N+2. References
[1] Author. Title[EB/OL]. https://example.com/source, 2026-01-15.
[2] ...
```

## Complete Example

### Phase 1 Example: Framework Generation

Subject: "Gen-Z Skincare Market Analysis".

```markdown
# Gen-Z Skincare Market Analysis Framework

## Research Overview
- **Research Subject**: Gen-Z Skincare Market Deep Analysis
- **Scope**: China market, 2020-2025, consumers aged 18-27
- **Analysis Domain**: Market Analysis + Consumer Insights
- **Core Research Questions**:
  1. What is the size and growth momentum of the Gen-Z skincare market?
  2. What is unique about Gen-Z consumer skincare behavior?
  3. How can brands effectively reach and convert Gen-Z consumers?

## Chapter Skeleton

### 1. Market Size & Growth Trends
- **Analysis Objective**: Quantify market size and identify growth drivers
- **Analysis Logic**: Total market → Segmentation → Growth rate → Driver decomposition
- **Core Hypothesis**: Gen-Z is becoming the core engine of skincare consumption growth

#### Data Requirements
| # | Data Metric | Data Type | Suggested Sources | Search Keywords | Priority | Time Range |
|---|-------------|-----------|-------------------|-----------------|----------|------------|
| 1 | China skincare market total size | Quantitative | Industry reports | "China skincare market size 2024 2025" | P0 | 2020-2025 |
| 2 | Gen-Z skincare spending share | Quantitative | Industry reports, e-commerce platforms | "Gen-Z skincare spending share youth" | P0 | Latest |

#### Visualization & Content Plan
**Chart 1**: Line chart — China Skincare Market Size Trend 2020-2025
**Argument Structure**:
1. What: Quantified status of market size and Gen-Z share
2. Why: Consumption upgrade, ingredient-conscious consumers, social-media driven
3. So What: Brands should prioritize youth-oriented product lines

### 2. Consumer Profiling & Behavioral Insights
...

## Data Collection Task List
[Consolidated P0/P1 tasks]
```

### Phase 2 Example: Report Generation

After data collection the user provides: Analysis Framework + Data Summary with brand
metrics + chart file paths.

1. Start with `# Gen-Z Skincare Market Deep Analysis Report`
2. Abstract — 3-5 key takeaways in executive summary form
3. 1. Introduction — market context, research scope, data sources
4. 2. Market Size & Growth Trend Analysis — embed trend charts, comparison tables, narrative
5. 3. Consumer Profiling & Behavioral Insights — demographics, purchase drivers, "So What"
6. 4. Brand Competitive Landscape Assessment — positioning, share, competitive dynamics
7. 5. Marketing Strategy & Channel Insights — channel effectiveness, content implications
8. 6. Conclusion — objective synthesis in flowing prose (no bullets)
9. 7. References — GB/T 7714-2015 formatted list

## Quality Checklists

### Phase 1 Quality Checklist (Analysis Framework)

- [ ] Framework covers all natural analytical dimensions for the identified domain
- [ ] Each chapter has Analysis Objective, Analysis Logic, and Core Hypothesis
- [ ] Data requirements are specific, measurable, and include actionable Search Keywords
- [ ] Every chapter has at least one visualization plan with chart type and data mapping
- [ ] Data priorities (P0/P1/P2) are assigned — P0 items are essential for core arguments
- [ ] Data Collection Task List is comprehensive, deduplicated, and ready to execute
- [ ] Framework adapts to the correct domain

### Phase 2 Quality Checklist (Final Report)

- [ ] **NO HALLUCINATION**: all numbers and charts verified against the Data Summary
- [ ] All planned charts generated before report writing (Step 2.3 completed first)
- [ ] All sections present in correct order (Abstract → Introduction → Body → Conclusion → References)
- [ ] Every sub-chapter follows "Visual Anchor → Data Contrast → Integrated Analysis"
- [ ] Every sub-chapter ends with a min. 200-word analytical paragraph
- [ ] All insights follow the "Data → User Psychology → Strategy Implication" chain
- [ ] All headings use proper numbering (no "Chapter/Part/Section" prefixes)
- [ ] Charts are embedded as `![Description](charts/...)` links to real files
- [ ] Numbers use English commas for thousands separators
- [ ] Inline references use Markdown links where applicable
- [ ] References section follows GB/T 7714-2015
- [ ] No horizontal rules (`---`) in the document
- [ ] Conclusion uses flowing prose — no bullet points
- [ ] Report starts directly with `#` title — no preamble
- [ ] Missing P0 data is explicitly flagged in the report

## Output Format

- **Phase 1**: the complete Analysis Framework in Markdown
- **Phase 2**: the complete Report in Markdown

## Notes

- Phase 1 produces the framework and data collection requirements; data collection is
  performed by other skills (`deep-research`, `data-analysis`, etc.); Phase 2 produces
  the final report.
- Rewrite topics from the framework into professional, concise subject-based headers.
- The Conclusion contains NO detailed recommendations — those belong in the body.
- **Zero Hallucination Policy**: every statement, chart, and number must be supported by
  the input Data Summary. If data is missing, admit it.
- **Traceability**: when requested, point to the exact Data Summary or External Search
  Findings entry that supports a claim.
- Adapt analytical dimensions and depth to the domain.
- When the research subject is ambiguous, default to the broadest reasonable scope and
  note assumptions.
