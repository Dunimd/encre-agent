# `harness/encre/builtin_plugins/content_watch/providers.py`

**Purpose** — Builtin watch providers (`UrlDiffProvider` for `url_diff`, `RssProvider` for `rss`) implementing the shared `WatchProvider` contract, their ready-made `WatchTemplate`s, plus `ensure_builtin_watch_providers()` registering them as owner `builtin`.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.content_watch` |
| Size | 145 lines |
| Tag | — |
| `__all__` | — |
| Source | [providers.py](../../../../harness/encre/builtin_plugins/content_watch/providers.py) |

## Providers

- `url_diff`: fetch URL, normalise HTML text, fingerprint = SHA-256 of normalised text; summary `page content changed`. Template: `webpage-watch` (category `web`, needs user-supplied URL, 600s).
- `rss`: fetch/parse RSS 2.0 or Atom, track `seen_ids` + `fingerprint` in provider state; summary lists up to 3 new item titles. Invalid XML / HTTP ≥ 400 raise so the engine records `last_error`. Templates (all feed URLs verified reachable): `rss-huggingface-blog` (ai), `rss-openai-news` (ai), `rss-arxiv-cs-ai` (research), `rss-techcrunch` (tech), `rss-smashing-magazine` (design), `rss-dezeen` (design), `rss-designboom` (design), `rss-home-assistant` (automation), `rss-highsnobiety` (fashion), `rss-hypebeast` (fashion), `rss-gq` (fashion), `rss-elle` (fashion). Each template targets its feed URL, so users add them by `template_id` alone.

Plugin providers can publish more templates through their `WatchProvider.templates` tuple (e.g. `ea-tool-github` ships `github-releases` / `github-issues` / `github-pulls` in category `open-source`).
