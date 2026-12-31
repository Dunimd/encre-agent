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

"""Core tests for plugin SDK guard convergence and plugin I/O seams.

Proves (SPEC D.2 / D.3 / I.4):
* ``sdk_guard`` blocks raw HTTP/mail/SSL clients, ``encre_agent`` internals and
  ``from urllib import request`` alias evasion without false positives on
  ``urllib.parse`` or local variables named ``requests``.
* All non-connector, non-``/skills/`` ``core/ea_tools`` sources pass
  ``sdk_guard.scan_source(..., strict=True)`` with zero violations.
* ``pluginapi.native_glob`` resolves via ``encre.native_api`` and exposes
  ``unified_diff`` (default diff tool path).
* Scoped ``use_egress_policy(..., allow_loopback=True)`` permits loopback HTTP
  while keeping link-local metadata addresses blocked and restoring defaults
  on exit.
* Migrated email, translation, notify and deploy plugins behave equivalently
  through ``pluginapi`` I/O seams.
"""


import importlib.util
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

from encre import native_api
from encre.capabilities import mail as mail_seam
from encre.capabilities.net import EgressDenied, check_url, use_egress_policy
from encre.plugins import sdk_guard
from encre.pluginapi import native_glob

try:  # Product layer registers its package namespace with the base guard.
    import encre_agent.gateway  # noqa: F401
except ImportError:  # pragma: no cover - harness-only test environment
    pass

ROOT = Path(__file__).resolve().parents[2]
EA_TOOLS = ROOT / "core" / "ea_tools"


def _load_plugin_tool(rel_path: str) -> Any:
    path = EA_TOOLS / rel_path
    spec = importlib.util.spec_from_file_location(f"_core_tool_{path.parent.name}", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------------------
# sdk_guard precision and coverage
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "code",
    [
        "import httpx\nhttpx.get('https://example.com')\n",
        "import requests\nrequests.post('https://example.com')\n",
        "import aiohttp\n",
        "import websockets\n",
        "import imaplib\n",
        "import ssl\n",
        "import encre_agent\n",
        "from encre_agent.gateway import config\n",
        "import urllib.request\nurllib.request.urlopen('https://example.com')\n",
        "from urllib import request as ur\nur.urlopen('https://example.com')\n",
        "from importlib import util\nutil.spec_from_file_location('m', 'x.py')\n",
        "getattr(obj, '__globals__')\n",
        "getattr(obj, '__class__')\n",
    ],
)
def test_sdk_guard_blocks_new_evasions_and_raw_clients(code: str) -> None:
    assert sdk_guard.scan_source("evil.py", code, strict=True), code


@pytest.mark.parametrize(
    "code",
    [
        "import urllib.parse\nurllib.parse.quote('a b')\nurllib.parse.urlencode({'a': 'b'})\n",
        "import urllib.parse\nurllib.parse.urlsplit('https://example.com')\nurllib.parse.unquote('a%20b')\n",
        "d = {'id': 1, '_id': 2}\na = d['id']\nb = d['_id']\n",
        "class Box:\n    modules = {}\nbox = Box()\nm = box.modules\n",
        "requests = []\nrequests.append({'id': 1})\n",
    ],
)
def test_sdk_guard_no_false_positives_on_benign_stdlib(code: str) -> None:
    assert sdk_guard.scan_source("good.py", code, strict=True) == []


@pytest.mark.parametrize(
    "code",
    [
        "a = getattr(obj, '__file__', '')\nb = getattr(exc, '__self__', None)\n",
        "c = getattr(exc, '__cause__', None)\nd = getattr(exc, '__context__', None)\n",
        "a = getattr(obj, '_private_cache', None)\n",
        "a = getattr(obj, field_name, None)\n",
    ],
)
def test_sdk_guard_strict_rejects_underscore_and_dynamic_getattr_only_in_strict(code: str) -> None:
    assert sdk_guard.scan_source("g.py", code, strict=True) != []
    assert sdk_guard.scan_source("g.py", code, strict=False) == []


def test_sdk_guard_urllib_parse_after_urllib_request_only_flags_line1() -> None:
    src = "import urllib.request\nimport urllib.parse\nurllib.parse.quote('a b')\n"
    violations = sdk_guard.scan_source("p.py", src, strict=True)
    assert [(v.line, v.rule) for v in violations] == [(1, "raw-module")]


def test_all_non_connector_root_plugin_sources_pass_strict_sdk_guard() -> None:
    if not EA_TOOLS.is_dir():
        pytest.skip("core/ea_tools checkout not present")
    offenders: list[str] = []
    checked = 0
    for path in sorted(EA_TOOLS.rglob("*.py")):
        pos = path.as_posix()
        if "__pycache__" in pos or "ea-connector-" in pos or "/skills/" in pos:
            continue
        checked += 1
        for v in sdk_guard.scan_source(path, strict=True):
            offenders.append(str(v))
    assert checked > 50
    assert offenders == []


def test_all_bundled_skills_scripts_pass_unified_standalone_script_rule() -> None:
    """Bundled skill CLI scripts go through the single sdk_guard bundled scanner."""
    if not EA_TOOLS.is_dir():
        pytest.skip("core/ea_tools checkout not present")
    checked = sum(
        1
        for path in EA_TOOLS.rglob("*.py")
        if "__pycache__" not in path.parts and sdk_guard.is_bundled_skill_cli_script(path, EA_TOOLS)
    )
    offenders = [str(v) for v in sdk_guard.scan_bundled_skill_scripts(EA_TOOLS, strict=True)]
    assert checked > 50
    assert offenders == []


def test_native_glob_uses_native_api_and_exposes_unified_diff() -> None:
    import types

    exports = types.ModuleType.__getattribute__(native_glob, "_EXPORTS")
    assert set(exports) == set(native_glob.__all__)
    assert set(exports.values()) == {"encre.native_api"}
    assert "unified_diff" in exports
    diff = native_glob.unified_diff("a\n", "b\n")
    assert diff == native_api.unified_diff("a\n", "b\n")
    assert "-a" in diff and "+b" in diff


# ---------------------------------------------------------------------------
# Loopback scoped egress policy
# ---------------------------------------------------------------------------


@pytest.fixture
def local_http_server() -> Any:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            body = b'{"ok": true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            body = json.dumps({"echo": json.loads(raw or b"{}")}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args: Any) -> None:
            return None

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield srv.server_address[1]
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5)


def test_scoped_allow_loopback_permits_loopback_only_and_restores(local_http_server: int) -> None:
    port = local_http_server
    with pytest.raises(EgressDenied):
        check_url(f"http://127.0.0.1:{port}/")

    with use_egress_policy({"localhost": "allow"}, "allow", allow_loopback=True):
        from encre.capabilities.net import request_sync

        r1 = request_sync("GET", f"http://127.0.0.1:{port}/", timeout=5)
        assert r1.status == 200 and r1.json()["ok"] is True
        r2 = request_sync("GET", f"http://localhost:{port}/", timeout=5)
        assert r2.status == 200
        with pytest.raises(EgressDenied):
            check_url("http://169.254.169.254/latest/meta-data/")
        with pytest.raises(EgressDenied):
            check_url("http://192.168.0.1/")

    with pytest.raises(EgressDenied):
        check_url(f"http://127.0.0.1:{port}/")


# ---------------------------------------------------------------------------
# capabilities.mail seam
# ---------------------------------------------------------------------------


class _FakeSMTP:
    last: dict[str, Any] = {}

    def __init__(self, host: str, port: int, timeout: float = 30.0) -> None:
        self.host, self.port = host, port
        _FakeSMTP.last = {"host": host, "port": port, "tls": False, "login": None}

    def __enter__(self) -> "_FakeSMTP":
        return self

    def __exit__(self, *exc: Any) -> None:
        return None

    def starttls(self) -> None:
        _FakeSMTP.last["tls"] = True

    def login(self, user: str, password: str) -> None:
        _FakeSMTP.last["login"] = (user, password)

    def sendmail(self, sender: str, recipients: list[str], msg: str) -> None:
        _FakeSMTP.last.update(sender=sender, recipients=recipients, msg=msg)


class _FakeIMAP:
    calls: list[str] = []

    def __init__(self, host: str, timeout: float = 30.0) -> None:
        _FakeIMAP.calls = ["init"]

    def login(self, u: str, p: str) -> None:
        _FakeIMAP.calls.append("login")

    def select(self, folder: str, readonly: bool = False) -> None:
        _FakeIMAP.calls.append(f"select:{folder}:{readonly}")

    def search(self, charset: Any, criteria: str) -> tuple[str, list[bytes]]:
        return ("OK", [b""])

    def list(self) -> tuple[str, list[bytes]]:
        return ("OK", [rb'(\HasNoChildren) "/" "INBOX"', rb'(\HasNoChildren) "/" "Sent"'])

    def logout(self) -> None:
        _FakeIMAP.calls.append("logout")


def test_mail_smtp_and_imap_seam(monkeypatch: pytest.MonkeyPatch) -> None:
    from encre.pluginapi import system as psystem

    monkeypatch.setattr(mail_seam.smtplib, "SMTP", _FakeSMTP)
    psystem.smtp_send_message("smtp.example.com", 587, "u", "p", ["a@b"], "body", use_tls=True)
    assert _FakeSMTP.last["tls"] is True
    assert _FakeSMTP.last["recipients"] == ["a@b"]
    assert _FakeSMTP.last["sender"] == "u"

    monkeypatch.setattr(mail_seam.imaplib, "IMAP4_SSL", _FakeIMAP)
    assert mail_seam.imap_fetch_messages("imap.example.com", "u", "p") is None
    assert _FakeIMAP.calls == ["init", "login", "select:INBOX:True", "logout"]

    folders = mail_seam.imap_list_folders("imap.example.com", "u", "p")
    assert folders == ["INBOX", "Sent"]


# ---------------------------------------------------------------------------
# Migrated plugin tools behavior parity
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_email_plugin_uses_pluginapi_mail(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _load_plugin_tool("ea-tool-email/ea_tool_email/tool.py")
    sent: dict[str, Any] = {}

    def fake_smtp(host: str, port: int, user: str, pwd: str, recipients: list[str], text: str, **kw: Any) -> None:
        sent.update(host=host, port=port, recipients=recipients, text=text, kw=kw)

    monkeypatch.setattr(mod, "smtp_send_message", fake_smtp)
    out = await mod._email_execute(
        action="send", host="h", username="u@x", password="p", to="a@x",
        cc="b@x", bcc="c@x", subject="Hi", body="Hello", use_tls=False,
    )
    assert out == "Email sent successfully"
    assert sent["recipients"] == ["a@x", "b@x", "c@x"]
    assert sent["kw"]["use_tls"] is False

    monkeypatch.setattr(mod, "imap_fetch_messages", lambda *a, **kw: None)
    assert await mod._email_execute(action="read", host="h", username="u", password="p") == "No emails found"
    assert await mod._email_execute(action="search", host="h", username="u", password="p") == "No emails matching criteria"
    monkeypatch.setattr(mod, "imap_fetch_messages", lambda *a, **kw: [{"subject": "S", "from": "f", "date": "d"}])
    data = json.loads(await mod._email_execute(action="read", host="h", username="u", password="p"))
    assert data == [{"subject": "S", "from": "f", "date": "d"}]


def test_translation_libre_detects_via_loopback_seam(local_http_server: int, monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _load_plugin_tool("ea-tool-translation/ea_tool_translation/tool.py")
    monkeypatch.setattr(mod, "_GOOGLE_DETECT_URL", f"http://127.0.0.1:{local_http_server}/detect")

    class _Resp:
        status = 200
        body = json.dumps({"translatedText": "ok"}).encode()

    seen: dict[str, Any] = {}

    def fake_request(method: str, url: str, **kw: Any) -> _Resp:
        check_url(url)
        seen["url"] = url
        return _Resp()

    monkeypatch.setattr(mod, "request_sync", fake_request)
    with pytest.raises(EgressDenied):
        mod._libre_translate("hi", "en", "zh", "http://169.254.169.254", False)
    out = mod._libre_translate("hi", "en", "zh", f"http://localhost:{local_http_server}", False)
    assert out == "ok"
    assert seen["url"] == f"http://localhost:{local_http_server}/translate"


@pytest.mark.asyncio
async def test_notify_and_deploy_via_seams(monkeypatch: pytest.MonkeyPatch) -> None:
    notify_root = EA_TOOLS / "ea-tool-notify"
    if str(notify_root) not in sys.path:
        sys.path.insert(0, str(notify_root))
    from ea_tool_notify import handlers as notify_handlers
    from ea_tool_notify.backends import webhook as webhook_backend

    class _Resp:
        status = 500
        body = b"boom"

    monkeypatch.setattr(webhook_backend, "request_sync", lambda *a, **kw: _Resp())
    webhook_out = await notify_handlers.execute_notify(
        action="webhook", url="https://example.com/hook", message="m", body="{}"
    )
    assert webhook_out.startswith("Webhook failed. Status: 500")

    dmod = _load_plugin_tool("ea-tool-deploy/ea_tool_deploy/tool.py")

    class _Done:
        stdout = "built"
        stderr = ""
        returncode = 0

    monkeypatch.setattr(dmod, "create_subprocess_run", lambda *a, **kw: _Done())
    res = json.loads(await dmod._deploy_execute(target="docker", action="build"))
    assert res["command"] == "docker build" and "built" in res["output"]


def test_registry_prunes_dead_receiver_before_matching_key() -> None:
    from encre.events.ledger import EventSourcedBus
    from encre.triggers.model import Action, Subscription, TriggerSource
    from encre.triggers.registry import SubscriptionRegistry

    class Receiver:
        def __init__(self) -> None:
            self.seen: list[Any] = []

        def on_event(self, event: Any) -> None:
            self.seen.append(event)

    reg = SubscriptionRegistry()
    bus1 = EventSourcedBus("reg-prune-1")
    r1 = Receiver()
    key_name = f"fixed:{id(r1):x}"
    sub1 = Subscription(owner="t", source=TriggerSource.EVENT, kinds=("*",), action=Action.OBSERVE, name=key_name)
    reg.register(sub1, r1.on_event, bus=bus1)
    r1_ref = r1.on_event
    del r1_ref
    import gc

    del r1
    gc.collect()
    bus1.publish("ping", session_id="s", payload={})

    r2 = Receiver()
    sub2 = Subscription(owner="t", source=TriggerSource.EVENT, kinds=("*",), action=Action.OBSERVE, name=sub1.name)
    bus2 = EventSourcedBus("reg-prune-2")
    reg.register(sub2, r2.on_event, bus=bus2)
    bus2.publish("ping", session_id="s", payload={})
    assert len(r2.seen) == 1
    assert len(reg.describe()) == 1
    assert sub2 is not None


def test_discovery_entry_points_cache_lives_in_discovery_module() -> None:
    from encre.plugins import _discovery_ea_part
    from encre.plugins import discovery as dmod

    dmod._ENTRY_POINTS_CACHE = None
    eps1 = dmod._entry_points_in("ea.plugins")
    assert isinstance(eps1, list)
    assert dmod._ENTRY_POINTS_CACHE is not None
    cache_ref = dmod._ENTRY_POINTS_CACHE
    dmod._entry_points_in("ea.plugins")
    assert dmod._ENTRY_POINTS_CACHE is cache_ref

    # A real discovery pass resets the cache on discovery itself (shared global).
    from encre.plugins.registry import PluginRegistry

    reg = PluginRegistry()
    reg.discover_all()
    assert isinstance(dmod._ENTRY_POINTS_CACHE, list)
    assert "_ENTRY_POINTS_CACHE" not in vars(_discovery_ea_part)
    assert isinstance(dmod._entry_points_in("ea.plugins"), list)
