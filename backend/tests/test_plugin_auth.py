"""Plugin auth contract, encrypted storage, CLI materalisation and env injection."""

from __future__ import annotations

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
    monkeypatch.setattr("encre.paths._INJECTED_ROOT", None)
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
    raw_group = config_store.group_path("plugin_config", ensure=False).read_text(
        encoding="utf-8", errors="ignore"
    )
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