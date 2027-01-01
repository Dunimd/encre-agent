# `ea-tool-goplaces`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_goplaces.plugin:create_plugin` |
| Module dir | `ea_tool_goplaces` |
| Source | [ea-tool-goplaces/](../../../core/ea_tools/ea-tool-goplaces) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`, `_BOOTSTRAP`, `_WIN_INSTALL_PS`, `_LINUX_INSTALL_SH`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `goplaces` -> `skills/goplaces/SKILL.md` (single user-facing skill; frontmatter `aliases: [goplaces, google-places, google-places-cli, places]`, `when_to_use` covering places lookup, nearby, details/reviews/photos, coordinates/place IDs and routes/directions; `metadata.requires.bins: [goplaces]`, `cliHelp: "goplaces --help"`).
- Manifest `skill_name = "goplaces"` and `provides_skills = ["goplaces"]` match the shipped skill exactly; installation and login/API-key setup checks were removed from the skill body and replaced by the host auth contract.

## Requirements

- `requires_bins = ["goplaces"]`; activation bootstraps the official CLI when missing:
  - Windows: downloads the latest official GitHub release `*_windows_{arch}.zip` from `openclaw/goplaces`, verifies the official SHA-256 checksums file, installs `goplaces.exe` to `%LOCALAPPDATA%\Programs\goplaces`, and adds it to the persisted user PATH.
  - macOS: `brew install openclaw/tap/goplaces` (official Homebrew tap).
  - Linux: downloads the latest official `goplaces_<version>_linux_<arch>.tar.gz`, verifies the official SHA-256 checksums file, and installs the binary to `~/.local/bin/goplaces`.
- Declarative `auth` (`kind: "cli"`, fields-only): the official CLI reads `GOOGLE_PLACES_API_KEY` and has no login/logout command or credential store. The manifest stores the Google Maps Platform API key as an encrypted auth field (`api_key`, secret) and injects `GOOGLE_PLACES_API_KEY`; there are no `apply`/`status`/`logout` steps (the host reports authenticated from the saved encrypted field). Place and Routes APIs must be enabled on the key; `route`/`directions` need Routes API.
- `resources`: `network` limited to official endpoints `places.googleapis.com` and `routes.googleapis.com`, no inbound listener, no config/credential file grants, `process_spawn: ["goplaces"]`, and the documented environment allow-list (`GOOGLE_PLACES_API_KEY`, endpoint overrides, `NO_COLOR`, proxy/TLS and runtime variables).
- `description` and `tags` (`goplaces`, `google-places`, `google-maps`, `places`, `maps`, `nearby`, `local-search`, `directions`, `routes`, `poi`, `restaurant`, `cafe`, `hotel`, `cli`) are tuned for `manage` discover ranking; `assets/icon.svg` is retained.
