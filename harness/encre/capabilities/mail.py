# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

from __future__ import annotations

__doc__ = """Mail capability seam (SMTP send / IMAP fetch) for plugins and tools.

Plugins never import ``smtplib`` or ``imaplib`` directly; they call these
functions through ``encre.pluginapi.system``.  All functions are synchronous
and raise on transport/protocol errors so the caller controls fallback and
error-message formatting (callers must offload them to a worker thread).
"""


import email
import imaplib
import smtplib
from email.header import decode_header
from email.utils import parsedate_to_datetime

__all__ = [
    "imap_fetch_messages",
    "imap_list_folders",
    "smtp_send_message",
]


def _decode_mime(value: str | None) -> str:
    """Decode an RFC 2047 MIME header value into plain text."""
    if not value:
        return ""
    parts = decode_header(value)
    return "".join(
        part.decode(charset or "utf-8", errors="replace") if isinstance(part, bytes) else part
        for part, charset in parts
    )


def smtp_send_message(
    host: str,
    port: int,
    username: str,
    password: str,
    recipients: list[str],
    message_text: str,
    *,
    use_tls: bool = True,
    timeout: float = 30.0,
) -> None:
    """Send a pre-built MIME message via SMTP, optionally upgrading via STARTTLS."""
    with smtplib.SMTP(host, port, timeout=timeout) as server:
        if use_tls:
            server.starttls()
        server.login(username, password)
        server.sendmail(username, recipients, message_text)


def imap_fetch_messages(
    host: str,
    username: str,
    password: str,
    folder: str = "INBOX",
    max_count: int = 10,
    mark_seen: bool = False,
    criteria: str = "ALL",
    include_body: bool = True,
    timeout: float = 30.0,
) -> list[dict[str, str]] | None:
    """Fetch the newest matching IMAP messages (newest first).

    Returns ``None`` when the search matches no messages.  Each result carries
    ``subject``, ``from`` and ``date``; ``body_preview`` (first 500 chars of the
    first plain-text part) is included when ``include_body`` is true.
    """
    conn = imaplib.IMAP4_SSL(host, timeout=timeout)
    conn.login(username, password)
    conn.select(folder, readonly=not mark_seen)
    _, data = conn.search(None, criteria)
    if not data or not data[0]:
        conn.logout()
        return None
    msg_ids = data[0].split()[-max_count:]
    results: list[dict[str, str]] = []
    for mid in reversed(msg_ids):
        _, msg_data = conn.fetch(mid, "(RFC822)")
        if not msg_data or msg_data[0] is None:
            continue
        raw_email = msg_data[0][1]
        em = email.message_from_bytes(raw_email)
        subject = _decode_mime(em["Subject"])
        sender = _decode_mime(em["From"])
        date = str(parsedate_to_datetime(em["Date"]) if em["Date"] else "")
        if include_body:
            body_text = ""
            if em.is_multipart():
                for part in em.walk():
                    if part.get_content_type() == "text/plain":
                        payload = part.get_payload(decode=True)
                        if payload:
                            body_text = payload.decode("utf-8", errors="replace")[:2000]
                            break
            else:
                payload = em.get_payload(decode=True)
                if payload:
                    body_text = payload.decode("utf-8", errors="replace")[:2000]
            results.append({
                "subject": subject,
                "from": sender,
                "date": date,
                "body_preview": body_text[:500],
            })
        else:
            results.append({
                "subject": subject,
                "from": sender,
                "date": date,
            })
    conn.logout()
    return results


def imap_list_folders(
    host: str,
    username: str,
    password: str,
    *,
    timeout: float = 30.0,
) -> list[str]:
    """List IMAP mailbox folder names via LIST."""
    conn = imaplib.IMAP4_SSL(host, timeout=timeout)
    conn.login(username, password)
    _, folders = conn.list()
    conn.logout()
    names: list[str] = []
    for folder_data in (folders or []):
        parts = folder_data.decode().split(' "/" ')
        if len(parts) == 2:
            names.append(parts[1].strip('"'))
    return names
