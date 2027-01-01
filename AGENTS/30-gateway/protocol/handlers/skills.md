# `core/encre_agent/protocol/handlers/skills.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 813 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [skills.py](../../../../core/encre_agent/protocol/handlers/skills.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SkillsHandlers` | class | `class SkillsHandlers` | Skill lifecycle handlers plus the encrypted skills index. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_resolve_skill`, `_resolve_installed_plugin_skill`, `_MAX_SKILL_FILE_BYTES`, `_list_skill_files`, `_read_skill_file`, `_find_skill_root`, `_AUTO_GENERATED_DIR`, `_is_auto_generated_skill`, `_active_plugin_skill_names`

## Module constants

| Name | Value |
|---|---|
| `_MAX_SKILL_FILE_BYTES` | `256 * 1024` |
| `_AUTO_GENERATED_DIR` | `'auto_generated'` |

## Classes

### `SkillsHandlers`

Visibility: **PUBLIC** · Skill lifecycle handlers plus the encrypted skills index.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_build_skills_list` | `@staticmethod async def _build_skills_list(info: Any) -> list[dict[str, Any]]` | Serialise the skill catalogue for one session; only skills declared in `provides.skills` by an installed, enabled and activated plugin are listed. | INTERNAL |
| `_looks_like_base64_zip` | `@staticmethod def _looks_like_base64_zip(content: str) -> bool` | Decide whether *content* is a base64-encoded zip rather than markdown. | INTERNAL |
| `_h_update_skills` | `async def _h_update_skills(ws: Any, msg: ClientUpdateSkills) -> None` | Replace the set of enabled skills. | INTERNAL |
| `_h_get_skill_detail` | `async def _h_get_skill_detail(ws: Any, msg: ClientGetSkillDetail) -> None` | Reply with one skill's own description and ``SKILL.md`` body. | INTERNAL |
| `_h_get_skill_file` | `async def _h_get_skill_file(ws: Any, msg: ClientGetSkillFile) -> None` | Read one file out of a skill's own directory. | INTERNAL |
| `_h_install_skill` | `async def _h_install_skill(ws: Any, msg: ClientInstallSkill) -> None` | Install or replace a skill *as a plugin* through the canonical pipeline via the shared bounded `run_plugin_operation` runner. | INTERNAL |
| `_find_skill_plugin` | `@staticmethod def _find_skill_plugin(registry: Any, skill_name: str) -> tuple[str, Any] \| None` | Resolve the registered plugin package whose ``provides_skills`` declares *skill_name* via the shared `encre.plugins.cli_readiness.manifest_for_skill` resolver. | INTERNAL |
| `_h_uninstall_skill` | `async def _h_uninstall_skill(ws: Any, msg: ClientUninstallSkill) -> None` | Remove a skill through the unified plugin pipeline. | INTERNAL |
| `_h_update_skill` | `async def _h_update_skill(ws: Any, msg: ClientUpdateSkill) -> None` | Rewrite an existing skill's ``SKILL.md``. | INTERNAL |

## Catalogue sync

- `_build_skills_list` always reconciles the shared skill registry through
  `shared_skill_registry()` when the session uses the shared registry, so
  plugins installed/enabled after startup appear on the next `get_config`
  without a process restart.
- `_active_plugin_skill_names` normalises manifest skill names the same way
  the skill registry does (lowercase, `_` → `-`), and the listing compares
  registry names in that spelling. Without this, installed plugins whose
  manifest advertises a raw file stem (for example `tool_x`) were dropped from
  `available_skills`, making Settings and the More menu show no skills.


- `_h_get_skill_detail` and `_h_get_skill_file` resolve from the shared skill
  registry first, then fall back through `_resolve_installed_plugin_skill`
  (`manifest_for_skill` + `load_manifest_skills`) so skills of an installed
  but disabled plugin remain readable from the market instead of returning
  "not registered" and rendering blank cards.

## Bounded lifecycle calls (2026-12-31)

Skill install, uninstall and update delegate to `encre.plugins.guard.run_plugin_operation` with the canonical `install_package` / `uninstall_package` / reload+discover operations, sharing `plugin_operation_timeout()` (default 180s, `ENCRE_PLUGIN_OP_TIMEOUT` override) and reporting timeouts through the existing error frame.
