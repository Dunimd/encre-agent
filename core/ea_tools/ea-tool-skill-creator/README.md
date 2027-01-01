# Skill Creator

Create, update, validate, package, and evaluate Encre skills.

## What it does

- **Authoring workflow** — capture intent, research, write `SKILL.md` with a trigger-focused description, and iterate using progressive disclosure.
- **Validation** — `scripts/quick_validate.py` checks frontmatter structure, naming, required fields, and Encre-specific frontmatter keys.
- **Packaging** — `scripts/package_skill.py` validates and archives a skill folder into a distributable `.skill` zip.
- **Evaluation support** — local scripts and a browser review page for grading outputs, aggregating benchmark results, and rendering evaluation reports. Encre does not depend on any external agent CLI.

## How to use

Trigger when the user wants to create a new skill, edit or improve an existing skill, validate/package a skill folder, or build a skill evaluation report. Follow the bundled `skill-creator` skill for the workflow and commands.

## Requirements

Bundled with Encre Agent. Requires `PyYAML` for frontmatter validation (declared in `pyproject.toml` and installed automatically by the plugin system).
