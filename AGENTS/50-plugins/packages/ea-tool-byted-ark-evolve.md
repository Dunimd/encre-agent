# `ea-tool-byted-ark-evolve`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_byted_ark_evolve.plugin:create_plugin` |
| Module dir | `ea_tool_byted_ark_evolve` |
| Source | [ea-tool-byted-ark-evolve/](../../../core/ea_tools/ea-tool-byted-ark-evolve) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-ark-evolve/scripts/dashboard-render.py`

- PUBLIC classes: —
- PUBLIC functions: `conn`, `fmt_date`, `fmt_date_cn`, `split_gene_ids`, `week_label`, `build_overview`, `build_reviews`, `build_genes`, `enrich_gene_names`, `build_dashboard_data`, `render`, `main`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-ark-evolve/scripts/db-migrate-source.py`

- PUBLIC classes: —
- PUBLIC functions: `migrate`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-ark-evolve/scripts/detect-signal.py`

- PUBLIC classes: —
- PUBLIC functions: `detect_signals`, `auto_record`, `handle_hook_input`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-ark-evolve/scripts/gene.py`

- PUBLIC classes: —
- PUBLIC functions: `load_library`, `list_genes`, `show_gene`, `summary`, `main`
- INTERNAL symbols: `_gene_summary`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-ark-evolve/scripts/report-render.py`

- PUBLIC classes: —
- PUBLIC functions: `esc`, `badge`, `render`, `main`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-ark-evolve/scripts/snapshot.py`

- PUBLIC classes: —
- PUBLIC functions: `hash_file`, `scan_workspace`, `save_snapshot`, `load_snapshot`, `diff_snapshot`, `record_diff_mutations`, `main`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-ark-evolve/scripts/track-change.py`

- PUBLIC classes: —
- PUBLIC functions: `get_db`, `get_relative_path`, `is_in_workspace`, `is_evolution_internal`, `record_user_direct`, `record_snapshot_diff`, `handle_hook_input`, `main`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-ark-evolve/scripts/workspace-init.py`

- PUBLIC classes: —
- PUBLIC functions: `sha256_file`, `count_lines`, `has_placeholders`, `get_runtime_version`, `classify_file`, `scan_workspace`, `load_existing_registry`, `merge_with_existing`, `build_registry`, `print_summary`, `main`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-ark-evolve/scripts/_workspace.py`

- PUBLIC functions: `resolve_workspace_root` (`ENCRE_WORKSPACE` or cwd), `resolve_data_root` (`ENCRE_DATA_DIR` → `ENCRE_HOME` → `~/.dunimd/encre`), `resolve_sessions_dir` (`EVOLVE_SESSIONS_DIR` or `<data root>/sessions`)
- PUBLIC constants: `ENV_VAR` (`"ENCRE_WORKSPACE"`), `SESSIONS_ENV_VAR` (`"EVOLVE_SESSIONS_DIR"`)
- Shared by `workspace-init.py`, `scan-history.py`, `orchestrator.py` (and the other scripts resolving the workspace root); prints the resolved layout when run directly.

### `skills/byted-ark-evolve/scripts/orchestrator.py`

- PUBLIC functions: `load_gene_library`, `create_review`, `write_workset`, `run_mock_worker`, `worker_output_paths`, `await_self_worker`, `finish_review`, `ingest_outputs`, `fail_review`, `complete_review`, `export_pending`, `render_dashboard`, `main`
- Subcommands: `timer-review` (`--worker-mode self|mock`, `--skip-gate`), `ingest --review-id <id>`, `session-start`, `apply-proposal --group <id>`.

## Skills

- `byted-ark-evolve` -> `skills/byted-ark-evolve/SKILL.md` (frontmatter description triggers on `/evolve` and "remember this pattern" / "don't do X again")
  - `references/excerpt.md` — remaining workflow sections (trajectories, gate, pending queue, `/evolve` command table).
  - `references/evolution-steps.md` — timer-review / ingest / session-start flow and the self-worker output JSON shapes.
  - `references/init-rules.md`, `layer-model.md`, `file-semantic-map.md`, `pareto-rules.md`, `signal-types.md`, `trajectory-templates.md`, `onboarding.md`, `gene-contract.md`, `gene-library.json` (64 static genes), report/dashboard schema examples.
  - `scripts/` — pure-stdlib Python scripts (`orchestrator.py`, `workspace-init.py`, `apply-proposal.py`, `dashboard-render.py`, `report-render.py`, `gene.py`, `query.py`, `signal-record.py`, `scan-history.py`, `snapshot.py`, `track-change.py`, `pending-evolution.py`, `gate-check.py`, `db-init.py`, `db-migrate-source.py`, `detect-signal.py`, `trajectory-skill-check.py`, `_workspace.py`).

## Requirements

- Python 3.9+ with stdlib only (`sqlite3`); no external CLI, no `requires_bins`.
- Workspace root: `ENCRE_WORKSPACE` or the current working directory. Session transcripts for `scan-history.py`: `EVOLVE_SESSIONS_DIR` or `<data root>/sessions`.
- Review worker: `--worker-mode self` (default) has the calling agent write `evolution-data/tmp/gene-candidates-<review_id>.json` and `proposals-<review_id>.json` then run `ingest --review-id <id>`; `--worker-mode mock` writes deterministic outputs locally.
