# `ea-tool-bibigpt`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_bibigpt.plugin:create_plugin` |
| Module dir | `ea_tool_bibigpt` |
| Source | [ea-tool-bibigpt/](../../../core/ea_tools/ea-tool-bibigpt) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`, `_BOOTSTRAP`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `bibigpt` -> `skills/bibigpt/SKILL.md` (single user-facing skill; frontmatter `aliases: [bibi, bibi-cli, bibigpt-cli, video-summarizer]`, `when_to_use` covering video/audio/podcast summarization, transcripts/subtitles, chapter summaries and JSON output; `metadata.requires.bins: [bibi]`, `cliHelp: "bibi --help"`).
- Manifest `skill_name = "bibigpt"` and `provides_skills = ["bibigpt"]` match the shipped skill exactly; no `-skill` suffix or hidden tool guide remains.

## Requirements

- `requires_bins = ["bibi"]`; activation bootstraps BibiGPT Desktop (which ships `bibi`) when missing (`winget install BibiGPT --source winget` on `win32`, `brew install --cask bibigpt` on `darwin`, `curl -fsSL https://bibigpt.co/install.sh | bash` on `linux`).
- Declarative `auth` (`kind: "cli"`): browser device login `bibi auth login` or API-token login `bibi auth set-token {token}` (encrypted copy injected as `BIBI_API_TOKEN`); status probe `bibi auth check` (`ok_codes: [0]`). Official docs document no `auth logout` subcommand, so no logout step is declared.
- `resources`: `network` BibiGPT/mirror hosts (`bibigpt.co`, `*.bibigpt.co`, `*.chatvid.ai`), local OAuth callback listener `127.0.0.1:*`, BibiGPT CLI/desktop config roots on Windows/macOS/Linux, `process_spawn: ["bibi"]`, and the listed runtime/`BIBI_API_TOKEN` environment allow-list.
- `description` and `tags` (`bibigpt`, `bibi`, `bibi-cli`, `cli`, `video`, `audio`, `podcast`, `summarizer`, `transcript`, `subtitle`, `chapters`, `youtube`, `bilibili`, `xiaohongshu`, `douyin`, `tiktok`) are tuned for `manage` discover ranking.
