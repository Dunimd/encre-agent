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

"""Plugin auth contract, encrypted storage, CLI materalisation and env injection."""


import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from encre.plugins import auth as plugin_auth
from encre_agent.server.protocol import (
    ClientPluginAuthClear,
    ClientPluginAuthGet,
    ClientPluginAuthSave,
    parse_client_message,
)


@pytest.fixture(autouse=True)
def _isolated_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("encre_agent.paths._INJECTED_ROOT", None)
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path / "data"))
    plugin_auth.clear_auth_status_cache()
    yield
    plugin_auth.clear_auth_status_cache()


def _cli_auth_manifest(tmp_path: Path, *, tier: str = "system-default", plugin: str = "ea-tool-demo"):
    cli_file = tmp_path / "cli-profile.txt"
    script_status = (
        "import pathlib,sys;"
        "p=pathlib.Path(sys.argv[1]);"
        "print('Logged in to github.com account octocat (keyring)') if p.exists() else sys.exit(1)"
    )
    script_apply = (
        "import pathlib,sys;pathlib.Path(sys.argv[1]).write_text(sys.stdin.read().strip())"
    )
    script_logout = "import pathlib,sys;pathlib.Path(sys.argv[1]).unlink(missing_ok=True)"
    manifest = SimpleNamespace(
        name=plugin,
        tier=tier,
        env={},
        requires_bins=["demo"],
        resources={"process_spawn": ["demo"], "environment": ["DEMO_TOKEN", "DEMO_PROFILE"]},
        auth={
            "kind": "cli",
            "title": "Demo",
            "description": "Sign in to demo.",
            "fields": [
                {
                    "key": "token",
                    "label": "Token",
                    "type": "password",
                    "required": True,
                    "env": "DEMO_TOKEN",
                },
                {
                    "key": "profile",
                    "label": "Profile",
                    "type": "text",
                },
            ],
            "env": {"DEMO_PROFILE": "{profile}"},
            "status": {
                "command": [sys.executable, "-c", script_status, str(cli_file)],
                "account_pattern": r"Logged in to .* account (\S+)",
            },
            "apply": [
                {
                    "command": [sys.executable, "-c", script_apply, str(cli_file)],
                    "input": "{token}\n",
                }
            ],
            "logout": [
                {"command": [sys.executable, "-c", script_logout, str(cli_file)]},
            ],
        },
    )
    return manifest, cli_file


def test_apply_steps_do_not_inherit_declared_auth_env(tmp_path: Path) -> None:
    """`gh auth login --with-token` refuses to store credentials while GH_TOKEN
    is set; apply/logout must run with manifest env only, while status probes
    still get the declared auth env."""
    marker = tmp_path / "apply-env.txt"
    script = (
        "import os,pathlib,sys,json;"
        "pathlib.Path(sys.argv[1]).write_text(json.dumps({"
        "'env': os.environ.get('DEMO_TOKEN'), 'stdin': sys.stdin.read().strip()}))"
    )
    manifest = SimpleNamespace(
        name="ea-tool-demo-env",
        tier="system-default",
        env={},
        requires_bins=["demo"],
        auth={
            "kind": "cli",
            "fields": [
                {"key": "token", "label": "Token", "type": "password", "required": True, "env": "DEMO_TOKEN"},
            ],
            "env": {"DEMO_TOKEN": "{token}"},
            "apply": [{"command": [sys.executable, "-c", script, str(marker)], "input": "{token}\n"}],
        },
    )
    plugin_auth.set_auth_config(manifest, {"token": "demo_secret_env_token"})
    data = json.loads(marker.read_text(encoding="utf-8"))
    assert data == {"env": None, "stdin": "demo_secret_env_token"}


def test_auth_save_materialises_cli_profile_and_keeps_masked_status(tmp_path: Path) -> None:
    from encre import config_store

    manifest, cli_file = _cli_auth_manifest(tmp_path)
    initial = plugin_auth.auth_status(manifest, refresh=True)
    assert initial["declared"] is True
    assert initial["configured"] is False
    assert initial["authenticated"] is False
    assert [f["key"] for f in initial["fields"]] == ["token", "profile"]

    with pytest.raises(ValueError, match="missing required auth field: token"):
        plugin_auth.set_auth_config(manifest, {"profile": "work"})

    token_one = "demo_SECRET_token_11111"
    saved = plugin_auth.set_auth_config(manifest, {"token": token_one, "profile": "work"})
    assert cli_file.read_text(encoding="utf-8") == token_one
    assert saved["configured"] is True
    assert saved["authenticated"] is True
    assert saved["account"] == "octocat"
    assert saved["error"] == ""
    token_field = next(f for f in saved["fields"] if f["key"] == "token")
    profile_field = next(f for f in saved["fields"] if f["key"] == "profile")
    assert token_field["has_value"] is True
    assert "value" not in token_field
    assert profile_field["value"] == "work"
    assert token_one not in repr(saved)

    # The Encre copy is encrypted at rest and survives so the user can edit it.
    assert plugin_auth.stored_auth_values(manifest.name) == {
        "token": token_one,
        "profile": "work",
    }
    from encre.storage.io import local_path

    raw_group_path = local_path(config_store.group_path("plugin_config", ensure=False))
    assert raw_group_path is not None
    raw_group = Path(raw_group_path).read_text(encoding="utf-8", errors="ignore")
    assert token_one not in raw_group

    # A blank/omitted secret keeps the stored value and rewrites the CLI profile
    # only when a new secret is supplied.
    kept = plugin_auth.set_auth_config(manifest, {"token": "", "profile": "personal"})
    assert cli_file.read_text(encoding="utf-8") == token_one
    assert kept["configured"] is True
    assert plugin_auth.stored_auth_values(manifest.name)["profile"] == "personal"

    token_two = "demo_SECRET_token_22222"
    updated = plugin_auth.set_auth_config(manifest, {"token": token_two})
    assert cli_file.read_text(encoding="utf-8") == token_two
    assert updated["authenticated"] is True
    assert plugin_auth.stored_auth_values(manifest.name)["token"] == token_two

    cleared = plugin_auth.clear_auth_config(manifest)
    assert not cli_file.exists()
    assert plugin_auth.stored_auth_values(manifest.name) == {}
    assert cleared["configured"] is False
    assert cleared["authenticated"] is False


def test_blank_save_keeps_external_cli_login_and_exposes_i18n_keys(tmp_path: Path) -> None:
    """When the CLI is already logged in outside Encre, a blank save is a
    no-op keep (no required error, no empty-token apply) and declared
    translation keys ride the public field descriptors."""
    manifest, cli_file = _cli_auth_manifest(tmp_path)
    cli_file.write_text("already-logged-in", encoding="utf-8")
    manifest.auth["fields"][0].update({
        "label_key": "pluginAuth.githubTokenLabel",
        "placeholder_key": "pluginAuth.githubTokenPlaceholder",
    })
    status = plugin_auth.auth_status(manifest, refresh=True)
    assert status["authenticated"] is True
    token_field = next(f for f in status["fields"] if f["key"] == "token")
    assert token_field["has_value"] is False
    assert token_field["label_key"] == "pluginAuth.githubTokenLabel"
    assert token_field["placeholder_key"] == "pluginAuth.githubTokenPlaceholder"

    kept = plugin_auth.set_auth_config(manifest, {"token": ""})
    assert kept["authenticated"] is True
    assert cli_file.read_text(encoding="utf-8") == "already-logged-in"
    assert plugin_auth.stored_auth_values(manifest.name) == {}


def test_auth_status_hashes_cache_and_refresh(tmp_path: Path) -> None:
    manifest, cli_file = _cli_auth_manifest(tmp_path)
    plugin_auth.set_auth_config(manifest, {"token": "token_abc_12345"})
    cached = plugin_auth.auth_status(manifest)
    assert cached["authenticated"] is True
    # External logout is only observed when the cache expires or refresh is asked.
    cli_file.unlink()
    assert plugin_auth.auth_status(manifest)["authenticated"] is True
    assert plugin_auth.auth_status(manifest, refresh=True)["authenticated"] is False


def test_auth_env_injected_into_cli_process_only_when_granted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from encre.plugins import cli_grants

    manifest, _ = _cli_auth_manifest(tmp_path, plugin="ea-tool-demo-cli")
    manifest.requires_bins = ["demo"]
    plugin_auth.set_auth_config(manifest, {"token": "cli_env_token_98765", "profile": "prod"})

    class _FakeRegistry:
        def list_all(self):
            return [manifest]

        def is_plugin_disabled(self, name: str) -> bool:
            return False

    monkeypatch.setattr(
        "encre.plugins.registry.get_shared_plugin_registry_raw",
        lambda: _FakeRegistry(),
    )
    decision = cli_grants.resolve_cli_grants("demo status")
    assert decision is not None and decision.allowed is True
    assert decision.env["DEMO_TOKEN"] == "cli_env_token_98765"
    assert decision.env["DEMO_PROFILE"] == "prod"

    manifest.resources = {"process_spawn": ["demo"], "environment": []}
    denied_env = cli_grants.resolve_cli_grants("demo status")
    assert denied_env is not None and denied_env.allowed is True
    assert "DEMO_TOKEN" not in denied_env.env


def test_untrusted_tier_skips_apply_command_but_keeps_encrypted_copy(tmp_path: Path) -> None:
    manifest, cli_file = _cli_auth_manifest(tmp_path, tier="user", plugin="ea-tool-user-demo")
    manifest.auth["status"] = {
        "command": [
            sys.executable,
            "-c",
            "import os,sys; print('Logged in to demo account envuser') if os.environ.get('DEMO_TOKEN') else sys.exit(1)",
        ],
        "account_pattern": r"account (\S+)",
    }
    saved = plugin_auth.set_auth_config(manifest, {"token": "user_secret_token_111"})
    assert not cli_file.exists()
    assert plugin_auth.stored_auth_values(manifest.name)["token"] == "user_secret_token_111"
    assert saved["configured"] is True
    # The probe receives the saved env value and succeeds even without materialisation.
    assert saved["authenticated"] is True
    assert saved["account"] == "envuser"


def test_connector_delegated_auth_is_read_only(tmp_path: Path) -> None:
    manifest = SimpleNamespace(
        name="ea-tool-mcp-demo",
        tier="system-default",
        env={},
        auth={"kind": "connector", "connector": {"kind": "mcp", "name": "demo-mcp"}},
    )
    status = plugin_auth.auth_status(manifest, refresh=True)
    assert status["declared"] is True
    assert status["delegated"] is True
    assert status["connector"] == {"kind": "mcp", "name": "demo-mcp"}
    assert status["authenticated"] is None
    assert status["configured"] is False
    with pytest.raises(ValueError, match="managed by connector"):
        plugin_auth.set_auth_config(manifest, {"token": "x"})


def test_registry_snapshot_carries_declared_auth_and_masked_status(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from encre.plugins.registry import PluginRegistry
    from encre.plugins.types import EncrePlugin, PluginManifest, PluginSource

    ledger = tmp_path / "installed.json"
    monkeypatch.setattr(PluginRegistry, "_installed_ledger_path", staticmethod(lambda: ledger))
    registry = PluginRegistry()
    manifest = PluginManifest(
        name="ea-tool-auth-snap",
        version="0.5.1",
        source=PluginSource.BUNDLED,
        tier="system-default",
        auth={
            "kind": "token",
            "fields": [{"key": "api_key", "type": "password"}],
            "env": {"API_KEY": "{api_key}"},
        },
    )

    class _P(EncrePlugin):
        pass

    _P.manifest = manifest
    registry.register(_P())
    entry = next(e for e in registry.snapshot_states() if e["name"] == "ea-tool-auth-snap")
    assert entry["auth"]["kind"] == "token"
    status = entry["auth_status"]
    assert status["declared"] is True
    assert status["authenticated"] is False
    assert status["fields"][0]["key"] == "api_key"
    assert "value" not in status["fields"][0]


def test_protocol_parses_plugin_auth_frames() -> None:
    get_msg = parse_client_message(
        json.dumps({"type": "plugin_auth_get", "name": "ea-tool-github", "refresh": True})
    )
    assert isinstance(get_msg, ClientPluginAuthGet)
    assert get_msg.name == "ea-tool-github" and get_msg.refresh is True
    save_msg = parse_client_message(
        json.dumps({"type": "plugin_auth_save", "name": "ea-tool-github", "values": {"token": "t"}})
    )
    assert isinstance(save_msg, ClientPluginAuthSave)
    assert save_msg.values == {"token": "t"}
    clear_msg = parse_client_message(
        json.dumps({"type": "plugin_auth_clear", "name": "ea-tool-github"})
    )
    assert isinstance(clear_msg, ClientPluginAuthClear)
    assert clear_msg.name == "ea-tool-github"
def _device_auth_manifest(script: str, marker_path: Path | None = None):
    command = [sys.executable, "-c", script]
    if marker_path is not None:
        command.append(str(marker_path))
    command.append("{host}")
    return SimpleNamespace(
        name="ea-tool-device-demo",
        tier="system-default",
        env={},
        auth={
            "kind": "cli",
            "title": "Demo Device",
            "methods": [
                {
                    "id": "browser",
                    "kind": "device",
                    "label": "Browser login",
                    "command": command,
                    "timeout": 10,
                    "code_pattern": r"one-time code:\s*([A-Z0-9]{4}-[A-Z0-9]{4})",
                    "url_pattern": r"(https://example\.test/device)",
                    "options": [
                        {
                            "key": "host",
                            "type": "text",
                            "required": True,
                            "default": "github.com",
                        }
                    ],
                }
            ],
            "logout": [
                {"command": [sys.executable, "-c", "print('logged out')"]},
            ],
        },
    )


def test_device_login_session_streams_code_url_and_persists_options(tmp_path: Path) -> None:
    import asyncio

    marker = tmp_path / "device-option.txt"
    script = (
        "import pathlib,sys,time;"
        "pathlib.Path(sys.argv[1]).write_text(sys.argv[2]);"
        "print('! First copy your one-time code: ABCD-1234', flush=True);"
        "print('Open this URL to continue in your web browser: https://example.test/device', flush=True);"
        "time.sleep(0.05);"
        "print('signed in')"
    )
    manifest = _device_auth_manifest(script, marker)

    async def _run():
        session = await plugin_auth.start_login_session(manifest, "browser", {"host": "enterprise.example"})
        seen = []
        for _ in range(100):
            snapshot = plugin_auth.poll_login_session(manifest.name, session["session_id"])
            assert snapshot is not None
            seen.append(snapshot)
            if snapshot["state"] in {"success", "failed", "cancelled"}:
                return snapshot, seen
            await asyncio.sleep(0.05)
        raise AssertionError("device login session did not finish")

    try:
        final, seen = asyncio.run(_run())
        assert final["state"] == "success", final
        assert final["status"]["declared"] is True
        assert final["status"]["methods"][0]["kind"] == "device"
        assert marker.read_text(encoding="utf-8") == "enterprise.example"
        assert any(s.get("code") == "ABCD-1234" for s in seen)
        assert any(s.get("url") == "https://example.test/device" for s in seen)
        assert plugin_auth.stored_auth_values(manifest.name) == {"host": "enterprise.example"}
    finally:
        marker.unlink(missing_ok=True)


def test_device_login_session_can_be_cancelled() -> None:
    import asyncio

    script = "import time; print('starting', flush=True); time.sleep(30)"
    manifest = _device_auth_manifest(script)

    async def _run():
        session = await plugin_auth.start_login_session(manifest, "browser", {})
        await asyncio.sleep(0.2)
        cancelled = await plugin_auth.cancel_login_session(manifest.name, session["session_id"])
        assert cancelled is not None
        assert cancelled["state"] == "cancelled"
        await asyncio.sleep(0.05)
        return plugin_auth.poll_login_session(manifest.name, session["session_id"])

    after = asyncio.run(_run())
    assert after is not None and after["state"] == "cancelled"


def test_methods_schema_saves_fields_method_by_id() -> None:
    manifest = SimpleNamespace(
        name="ea-tool-methods-fields",
        tier="system-default",
        env={},
        auth={
            "kind": "cli",
            "methods": [
                {
                    "id": "browser",
                    "kind": "device",
                    "command": ["demo", "login"],
                    "options": [{"key": "host", "type": "text", "default": "github.com"}],
                },
                {
                    "id": "token",
                    "kind": "fields",
                    "fields": [
                        {"key": "token", "type": "password", "required": True, "env": "DEMO_TOKEN"},
                        {"key": "host", "type": "text", "required": True, "default": "github.com"},
                    ],
                },
            ],
            "env": {"DEMO_TOKEN": "{token}", "DEMO_HOST": "{host}"},
        },
    )
    status = plugin_auth.auth_status(manifest, refresh=True)
    assert [m["id"] for m in status["methods"]] == ["browser", "token"]
    token_method = next(m for m in status["methods"] if m["id"] == "token")
    host_field = next(f for f in token_method["fields"] if f["key"] == "host")
    assert host_field["value"] == "github.com"
    saved = plugin_auth.set_auth_config(manifest, {"token": "secret_token", "host": "enterprise.example"}, method_id="token")
    assert saved["configured"] is True
    assert plugin_auth.stored_auth_values(manifest.name) == {
        "token": "secret_token",
        "host": "enterprise.example",
    }
    with pytest.raises(ValueError, match="not a credential form"):
        plugin_auth.set_auth_config(manifest, {"host": "x"}, method_id="browser")


def test_protocol_parses_plugin_auth_login_frames() -> None:
    from encre_agent.server.protocol import (
        ClientPluginAuthLoginCancel,
        ClientPluginAuthLoginPoll,
        ClientPluginAuthLoginStart,
    )

    start = parse_client_message(json.dumps({
        "type": "plugin_auth_login_start",
        "name": "ea-tool-github",
        "method_id": "browser",
        "options": {"host": "github.com"},
    }))
    assert isinstance(start, ClientPluginAuthLoginStart)
    assert start.method_id == "browser" and start.options == {"host": "github.com"}
    poll = parse_client_message(json.dumps({
        "type": "plugin_auth_login_poll",
        "name": "ea-tool-github",
        "session_id": "s1",
    }))
    assert isinstance(poll, ClientPluginAuthLoginPoll) and poll.session_id == "s1"
    cancel = parse_client_message(json.dumps({
        "type": "plugin_auth_login_cancel",
        "name": "ea-tool-github",
        "session_id": "s1",
    }))
    assert isinstance(cancel, ClientPluginAuthLoginCancel) and cancel.session_id == "s1"
    save = parse_client_message(json.dumps({
        "type": "plugin_auth_save",
        "name": "ea-tool-github",
        "values": {"token": "t"},
        "method_id": "token",
    }))
    assert isinstance(save, ClientPluginAuthSave) and save.method_id == "token"

def test_trusted_status_falls_back_to_local_credential_file(tmp_path: Path) -> None:
    manifest, _ = _cli_auth_manifest(tmp_path, tier="system-default")
    local_file = tmp_path / "hosts.yml"
    local_file.write_text(
        "github.com:\n    git_protocol: https\n    users:\n        mf2023:\n    user: mf2023\n",
        encoding="utf-8",
    )
    manifest.auth["status"] = {
        "command": [sys.executable, "-c", "import sys; sys.exit(1)"],
        "timeout": 10,
        "ok_codes": [0],
        "local_files": [str(local_file)],
        "local_account_pattern": r"^\s*user:\s*['\"]?([^\s'\"]+)",
    }
    status = plugin_auth.auth_status(manifest, refresh=True)
    assert status["authenticated"] is True
    assert status["account"] == "mf2023"


def test_status_local_fallback_is_limited_to_trusted_tiers(tmp_path: Path) -> None:
    manifest, _ = _cli_auth_manifest(tmp_path, tier="user")
    local_file = tmp_path / "hosts.yml"
    local_file.write_text("github.com:\n    user: mf2023\n", encoding="utf-8")
    manifest.auth["status"] = {
        "command": [sys.executable, "-c", "import sys; sys.exit(1)"],
        "timeout": 10,
        "ok_codes": [0],
        "local_files": [str(local_file)],
        "local_account_pattern": r"^\s*user:\s*['\"]?([^\s'\"]+)",
    }
    status = plugin_auth.auth_status(manifest, refresh=True)
    assert status["authenticated"] is False


def test_status_local_fallback_ignores_missing_or_empty_files(tmp_path: Path) -> None:
    manifest, _ = _cli_auth_manifest(tmp_path, tier="system-default")
    empty_file = tmp_path / "empty.yml"
    empty_file.write_text("  \n", encoding="utf-8")
    manifest.auth["status"] = {
        "command": [sys.executable, "-c", "import sys; sys.exit(1)"],
        "timeout": 10,
        "ok_codes": [0],
        "local_files": [str(tmp_path / "missing.yml"), str(empty_file)],
        "local_account_pattern": r"^\s*user:\s*['\"]?([^\s'\"]+)",
    }
    status = plugin_auth.auth_status(manifest, refresh=True)
    assert status["authenticated"] is False

def test_status_local_credential_takes_precedence_over_command(tmp_path: Path) -> None:
    manifest, _ = _cli_auth_manifest(tmp_path, tier="system-default")
    marker = tmp_path / "command-ran"
    local_file = tmp_path / "hosts.yml"
    local_file.write_text("github.com:\n    user: mf2023\n", encoding="utf-8")
    manifest.auth["status"] = {
        "command": [
            sys.executable,
            "-c",
            "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text('ran'); sys.exit(5)",
            str(marker),
        ],
        "timeout": 10,
        "ok_codes": [0],
        "local_files": [str(local_file)],
        "local_account_pattern": r"^\s*user:\s*['\"]?([^\s'\"]+)",
    }
    status = plugin_auth.auth_status(manifest, refresh=True)
    assert status["authenticated"] is True
    assert status["account"] == "mf2023"
    assert not marker.exists()
