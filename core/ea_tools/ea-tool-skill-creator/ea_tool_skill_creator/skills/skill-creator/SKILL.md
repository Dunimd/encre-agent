---
name: skill-creator
description: Create new Encre skills, update or improve existing skills, validate and package skill folders, and evaluate skill behavior with test prompts and local reports. Use when the user asks to turn a workflow into a skill, author or edit a SKILL.md, improve a skill's description or trigger accuracy, or build a skill evaluation/benchmark report.
---

# Skill Creator

Use this skill to create, refine, validate, package, and evaluate Encre skills.

## Workflow

1. **Capture intent** — clarify what the skill should enable, when it should trigger, the expected output, and whether test cases are needed.
2. **Interview and research** — ask about edge cases, input/output formats, examples, dependencies, and existing skills or files to reuse.
3. **Write `SKILL.md`** — draft the skill using the guide below.
4. **Validate** — run `scripts/quick_validate.py` and fix any errors.
5. **Optional evaluation** — build realistic test prompts, run them with and without the skill, grade the outputs, and review the results.
6. **Iterate** — revise instructions/descriptions based on failures and user feedback.
7. **Package** — run `scripts/package_skill.py` to produce a distributable `.skill` archive (a zip Encre can install as a skill package).

## When to Use

- The user wants a new skill from scratch or wants to convert a repeated workflow into a skill.
- The user wants an existing skill edited, simplified, or made easier to trigger.
- The user wants to validate/package a skill folder or produce an evaluation report.

## When NOT to Use

- The user wants a full Encre plugin or tool package instead of a skill; use the Encre plugin SDK workflow instead.
- The user only wants a one-off answer, not a reusable skill.

## Creating a skill

### Capture Intent

Extract answers from the conversation first when available: the user's goal, steps, corrections, inputs/outputs, and format requirements. Confirm gaps before writing.

1. What should the skill help the agent do?
2. When should it trigger (user phrases and situations)?
3. What is the expected output format?
4. Do objectively verifiable test cases make sense? Suggest them for file transforms, extraction, coding, and fixed workflows; skip for subjective writing/art unless requested.

### Interview and Research

Ask about edge cases, input/output formats, example files, success criteria, and dependencies. Use available search/MCP tools to check best practices and existing skills when useful.

### Write SKILL.md

Frontmatter fields:

- **name**: kebab-case identifier, e.g. `pdf-extract`.
- **description**: the primary trigger signal. State both what the skill does and when to use it, with concrete user intents and keywords. Keep it concise (under ~1024 characters); all "when to use" guidance belongs here.
- **compatibility** (optional): required tools or dependencies.
- Encre also recognizes optional registry fields such as `allowed-tools`, `metadata`, `aliases`, `when_to_use`, `model`, and `context`; include only what the skill actually needs.

#### Skill structure

```
skill-name/
├── SKILL.md              # required: YAML frontmatter + instructions
├── scripts/              # optional: deterministic runnable helpers
├── references/           # optional: detailed docs loaded on demand
├── assets/               # optional: templates/files used in output
└── agents/               # optional: subagent instructions for grading/analysis
```

#### Progressive disclosure

1. **Metadata** (name + description) is always visible to the agent when choosing skills.
2. **SKILL.md body** loads when the skill triggers — keep it focused, preferably under 500 lines.
3. **Bundled resources** load or execute only when needed.

Guidelines:

- Write instructions in the imperative form and explain *why* when behavior matters.
- Link references from `SKILL.md` and tell the agent when to read each one.
- For large reference files (>300 lines), include a short table of contents.
- Keep a single skill focused; split multi-domain workflows with per-domain reference files.
- Skills must never contain malware, exploit code, or deceptive instructions. Refuse requests for misleading or harmful skills.

#### Output format pattern

When a skill needs a fixed report shape, state it explicitly and include an example:

```markdown
## Report structure
ALWAYS use this exact template:
# [Title]
## Executive summary
## Key findings
## Recommendations
```

#### Example pattern

```markdown
## Commit message format
**Example 1:**
Input: Added user authentication with JWT tokens
Output: feat(auth): implement JWT-based authentication
```

### Test Cases

After drafting, propose 2–3 realistic prompts and confirm them with the user. Save them to `evals/evals.json`:

```json
{
  "skill_name": "example-skill",
  "evals": [
    {
      "id": 1,
      "prompt": "User's task prompt",
      "expected_output": "Description of expected result",
      "files": []
    }
  ]
}
```

See `references/schemas.md` for the full schema including optional assertions.

## Validation and packaging

Run these from the skill directory (`SKILL.md`'s parent, i.e. the `skill-creator` skill folder; pass the target skill folder path):

```bash
python scripts/quick_validate.py <path/to/my-skill>
python scripts/package_skill.py <path/to/my-skill> [output-dir]
```

- `quick_validate.py` checks frontmatter structure, required `name`/`description`, kebab-case naming, and length limits. It accepts baseline and Encre-specific frontmatter keys.
- `package_skill.py` validates first, then writes `<skill-name>.skill` (a zip archive) excluding caches, `node_modules`, `*.pyc`, `.DS_Store`, and root-level `evals/`. The resulting archive can be installed through Encre's skill/package upload flow.
- `scripts/utils.py` exposes `parse_skill_md` for parsing name/description/content.

## Evaluation and reporting (optional)

Encre does not shell out to another CLI to run the skill; the agent runs test prompts in separate Encre sessions (or asks the user to), then collects outputs into an iteration workspace:

```
iteration-1/
└── eval-1/
    ├── with_skill/run-1/{outputs/,grading.json,timing.json}
    └── without_skill/run-1/{outputs/,grading.json,timing.json}
```

- Use `agents/grader.md` to grade assertions from outputs into `grading.json` (fields: `text`, `passed`, `evidence`; summary: `passed`, `failed`, `total`, `pass_rate`).
- `agents/comparator.md` and `agents/analyzer.md` describe blind A/B comparison and benchmark analysis.
- `scripts/aggregate_benchmark.py <benchmark_dir>` produces `benchmark.json` and `benchmark.md` with per-configuration mean/stddev/min/max and deltas.
- `eval-viewer/generate_review.py <workspace>` serves a local review page (or use `--static <path>` for a standalone HTML file) that embeds run outputs and saves reviewer feedback to `feedback.json`.
- `scripts/generate_report.py <results.json> -o report.html` renders an HTML iteration/description-optimization report when description evaluation data is available.
- For deeper review, inspect failures yourself and update the skill instructions or description. Keep train/test splits when optimizing a description to reduce overfitting.
