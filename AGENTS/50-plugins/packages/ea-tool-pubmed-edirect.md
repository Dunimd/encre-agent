# `ea-tool-pubmed-edirect`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_pubmed_edirect.plugin:create_plugin` |
| Module dir | `ea_tool_pubmed_edirect` |
| Source | [ea-tool-pubmed-edirect/](../../../core/ea_tools/ea-tool-pubmed-edirect) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`, `_COMMANDS`, `_BIN_PROBES`, `_PROCESS_SPAWN`, `_ENVIRONMENT`, `_bootstrap_steps`, `_BOOTSTRAP`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `scripts/`

- `bootstrap_windows.ps1`: locates Git Bash, runs the shared installer, verifies the `.cmd` launchers, and appends `%LOCALAPPDATA%\Programs\edirect\bin` to the persisted user PATH.
- `bootstrap.sh`: downloads and runs the official NCBI `install-edirect.sh` into `~/edirect` (declining profile edits) when `esearch`/`efetch` are not already present, then recreates launchers; it skips re-downloading if an installation exists and only refreshes `.cmd` launchers in `%LOCALAPPDATA%\Programs\edirect\bin` on Git Bash/MSYS/Cygwin or symlinks into `~/.local/bin` on POSIX. On Git Bash it uses `curl -4 --ssl-no-revoke` because Git's Schannel curl fails certificate revocation checks offline. The Windows launcher prepends a small `curl-shim` that filters `--http2`/`--http2-prior-knowledge`/`--http3` (Git for Windows' Schannel curl lacks HTTP/2) and forwards to the real curl with `-4 --ssl-no-revoke`, so official `nquire` calls work unchanged.

## Skills

- `pubmed-edirect` -> `skills/pubmed-edirect/SKILL.md` (single user-facing skill; frontmatter `aliases: [pubmed-edirect, pubmed, edirect, ncbi, entrez, eutils, e-utilities, pubmed-search, literature-search, biomedical-literature]`, `when_to_use` covering PubMed/PMC literature, abstracts, PMIDs, citation links, Entrez databases, sequences and `xtract` extraction; `metadata.requires.bins` lists all 11 EDirect commands, `cliHelp: "esearch -help"`).
- Manifest `skill_name = "pubmed-edirect"` and `provides_skills = ["pubmed-edirect"]` match the shipped skill exactly; the old hidden/inline skill, nonexistent `INSTALL.md`/`BASICS.md`/`ADVANCED.md`/`EXAMPLES.md`/`REFERENCE.md`/`OPENCLAW_INTEGRATION.md`/`scripts` pointers, manual install steps and security advisory were removed. Installation, API-key setup and trial checks live only in the host bootstrap/auth contract, not in the skill body.

## Requirements

- `requires_bins` lists the 11 official core EDirect commands: `esearch`, `efetch`, `elink`, `efilter`, `einfo`, `esummary`, `epost`, `xtract`, `transmute`, `rchive`, `nquire`. Every command has a `bin_missing:<command>` bootstrap step (win32 uses `bootstrap_windows.ps1`; linux/darwin use `bash bootstrap.sh`, timeout 1200s), so a missing wrapper self-heals. `bin_probes` uses the official `-version` option and parses a numeric version (current upstream EDirect versions report `27.0`).
- Official NCBI EDirect docs: <https://www.ncbi.nlm.nih.gov/books/NBK179288/>; download root <https://ftp.ncbi.nlm.nih.gov/entrez/entrezdirect/> (installer `install-edirect.sh`, archive `edirect.zip`/`edirect.tar.gz`, platform binaries `xtract/rchive/transmute.{Linux,Darwin,Silicon,ARM,ARM64,CYGWIN_NT}.gz`). EDirect is a Unix/Mac/Cygwin toolkit; on Windows the plugin runs it through Git Bash (the official installer supports the `MINGW*-*` branch).
- Declarative `auth` (`kind: "cli"`, fields-only): official EDirect reads `NCBI_API_KEY` from the environment and has no login/logout command or credential store. The manifest stores one required secret field `api_key` -> `NCBI_API_KEY`; the host injects it into sandboxed runs. The official key is optional but raises E-utilities from 3 to 10 requests/second; Encre requires it so every CLI tool has a uniform configured/ready state. Create keys in NCBI Account Settings.
- `resources`: `network` covers the official online endpoints (`eutils.ncbi.nlm.nih.gov`, `www.ncbi.nlm.nih.gov`, `pubmed.ncbi.nlm.nih.gov`, `pubchem.ncbi.nlm.nih.gov`, `api.ncbi.nlm.nih.gov`, `ftp.ncbi.nlm.nih.gov`, `icite.od.nih.gov`) plus `mygene.info` from the official `nquire` example; no inbound listener. `process_spawn` lists every EDirect command plus the shell/Perl/awk/sed/grep/gzip/tar/curl helpers and default Git-for-Windows runtime paths (`C:/Program Files/Git/bin/bash.exe`, `usr/bin/bash.exe`, `mingw64/bin/curl.exe`) so Windows AppContainer grants can load the MSYS runtime and helper binaries. `file_read` covers `~/edirect/**`, `~/AppData/Local/Programs/edirect/**`, `~/.local/bin/**` and `C:/Program Files/Git/**`; `file_write` covers `~/AppData/Local/Temp/**` and `/tmp/**`. `environment` allows `NCBI_API_KEY`, shell/Perl/Git Bash, proxy/TLS and locale variables.
- `description` and `tags` (`pubmed`, `pubmed-edirect`, `edirect`, `ncbi`, `entrez`, `eutils`, `e-utilities`, `literature`, `biomedical`, `pmid`, `pmc`, `gene`, `nuccore`, `protein`, `pubchem`, `taxonomy`, `clinical-trials`, `citation`, `search`, `cli`) are tuned for `manage` discover ranking; the existing `assets/icon.svg` is retained.
- Skill command coverage follows the official EDirect 27.0 `-help`/README: `esearch` (`-db`, `-query`, `-sort`, date limits, `ENTREZ_DIRECT` Count; no `-retmax`/`-retstart` in EDirect 27), `efetch` (`-format docsum|abstract|medline|xml`, `-mode json`, `-id`, `-input`, `-start`/`-stop` 1-based inclusive subset retrieval, sequence range flags; noting PubMed SOLR resolves the full UID set before fetching), `elink` (`-target`, `-related`, `-name`, `-cited`/`-cites`, `-cmd` choices), `efilter` (`-organism`, `-source`), `einfo`, `esummary`, `epost`, `xtract` (`-pattern`, `-element`, layout/selection flags), `transmute` (`-cds2prot`, `-gcode`, `-extract`, `-loc`, etc.), `nquire -get/-lst` and `rchive`.
