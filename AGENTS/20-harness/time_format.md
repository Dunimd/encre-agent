# `harness/encre/time_format.py`

Shared backend formatting helpers for the user's time-display preferences
(`timezone`, `date_format`, `time_format`). The desktop renderer mirrors the
same formats in `desktop/renderer/src/core/format.ts`.

| Field | Value |
|---|---|
| Size | Configurable timezone, date and clock formatting helpers |
| Source | [time_format.py](../../harness/encre/time_format.py) |

## Constants

| Symbol | Value |
|---|---|
| `DATE_FORMATS` | `('YYYY-MM-DD', 'MM/DD/YYYY', 'DD/MM/YYYY', 'YYYY/MM/DD', 'DD.MM.YYYY')` |
| `TIME_FORMATS` | `('24h', '12h')` |
| `LOCALE_TIME_DEFAULTS` | best-fit `{timezone, date_format, time_format}` per supported UI locale |

## Exports

| Symbol | Declaration | Visibility |
|---|---|---|
| `configured_timezone_name` | `def configured_timezone_name() -> str` | PUBLIC |
| `configured_date_format` | `def configured_date_format() -> str` | PUBLIC |
| `configured_time_format` | `def configured_time_format() -> str` | PUBLIC |
| `resolve_timezone` | `def resolve_timezone(name: str \| None = None) -> tzinfo` | PUBLIC |
| `to_configured_datetime` | `def to_configured_datetime(ts: float \| None = None, tz: tzinfo \| None = None) -> datetime` | PUBLIC |
| `format_date` | `def format_date(ts: float \| None=None, *, date_format: str \| None=None, timezone_name: str \| None=None, tz: tzinfo \| None=None) -> str` | PUBLIC |
| `format_time` | `def format_time(ts: float \| None=None, *, seconds: bool=False, time_format: str \| None=None, timezone_name: str \| None=None, tz: tzinfo \| None=None) -> str` | PUBLIC |
| `format_datetime` | `def format_datetime(ts: float \| None=None, *, seconds: bool=False, date_format: str \| None=None, time_format: str \| None=None, timezone_name: str \| None=None, tz: tzinfo \| None=None, include_year: bool=True) -> str` | PUBLIC |
| `format_prompt_date` | `def format_prompt_date(ts: float \| None = None) -> str` | PUBLIC |
| `local_day_key` | `def local_day_key(ts: float \| None=None, tz: tzinfo \| None=None) -> str` | PUBLIC |
| `local_month_key` | `def local_month_key(ts: float \| None=None, tz: tzinfo \| None=None) -> str` | PUBLIC |
| `local_hour` | `def local_hour(ts: float \| None=None, tz: tzinfo \| None=None) -> int` | PUBLIC |
| `locale_time_defaults` | `def locale_time_defaults(locale: str) -> dict[str, str] \| None` | PUBLIC |

## Notes

- Preferences are read on demand from `config_store.load_settings_file()`;
  invalid timezone/format values fall back to system timezone, `YYYY-MM-DD`,
  and `24h`.
- `LOCALE_TIME_DEFAULTS` / `locale_time_defaults` map each supported UI locale
  to its best-fit timezone, date format and clock format. The settings handler
  applies those defaults when a `language` change omits those keys (the
  renderer sends them explicitly on language change as well).
- `format_prompt_date` keeps the English weekday name for the model while the
  numeric date follows the configured format; `_current_datetime_block` in
  `encre.prompts.blocks` uses it and also injects the configured timezone,
  date format and time format (the system-prompt cache key in
  `loop/phases/prompt_build.py` includes those values and the configured day).
- `CronSchedule.next_fire` evaluates cron fields in the configured timezone and
  the cron tool formats its timestamps with `format_datetime` (via the
  `encre.pluginapi.system` facade).
- `local_day_key` / `local_month_key` / `local_hour` are timezone-aware day
  buckets for memory observation, consolidation, distillation, governance and
  usage charts. ISO/file-name machine stamps intentionally remain unchanged.

## Related

- [config.md](config.md) — `EncreConfig` fields.
- [config_store.md](config_store.md) — UI overlay persistence.
- [prompts/blocks.md](../prompts/blocks.md) — temporal-awareness prompt block.
