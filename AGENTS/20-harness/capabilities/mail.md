# `harness/encre/capabilities/mail.py`

**Purpose** — Mail capability seam (SMTP send / IMAP fetch) for plugins and tools.

| Field | Value |
|---|---|
| Package | `harness.encre.capabilities` |
| Size | 156 lines |
| Tag | — |
| `__all__` | imap_fetch_messages, imap_list_folders, smtp_send_message |
| Source | [mail.py](../../../harness/encre/capabilities/mail.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `smtp_send_message` | function | `def smtp_send_message(host: str, port: int, username: str, password: str, recipients: list[str], message_text: str, *, use_tls: bool=True, timeout: float=30.0) -> None` | Send a pre-built MIME message via SMTP, optionally upgrading via STARTTLS. | PUBLIC |
| `imap_fetch_messages` | function | `def imap_fetch_messages(host: str, username: str, password: str, folder: str='INBOX', max_count: int=10, mark_seen: bool=False, criteria: str='ALL', include_body: bool=True, timeout: float=30.0) -> list[dict[str, str]] \| None` | Fetch the newest matching IMAP messages (newest first). | PUBLIC |
| `imap_list_folders` | function | `def imap_list_folders(host: str, username: str, password: str, *, timeout: float=30.0) -> list[str]` | List IMAP mailbox folder names via LIST. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_decode_mime`

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_decode_mime` | `def _decode_mime(value: str \| None) -> str` | Decode an RFC 2047 MIME header value into plain text. | INTERNAL |
| `smtp_send_message` | `def smtp_send_message(host: str, port: int, username: str, password: str, recipients: list[str], message_text: str, *, use_tls: bool=True, timeout: float=30.0) -> None` | Send a pre-built MIME message via SMTP, optionally upgrading via STARTTLS. | PUBLIC |
| `imap_fetch_messages` | `def imap_fetch_messages(host: str, username: str, password: str, folder: str='INBOX', max_count: int=10, mark_seen: bool=False, criteria: str='ALL', include_body: bool=True, timeout: float=30.0) -> list[dict[str, str]] \| None` | Fetch the newest matching IMAP messages (newest first). | PUBLIC |
| `imap_list_folders` | `def imap_list_folders(host: str, username: str, password: str, *, timeout: float=30.0) -> list[str]` | List IMAP mailbox folder names via LIST. | PUBLIC |
