#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

"""SSH settings/service tests."""


import asyncio
import json
import os
import sys
from pathlib import Path

_PLUGIN_ROOT = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-ssh"
if str(_PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(_PLUGIN_ROOT))

from encre import config_store
from encre.capabilities import ssh, ssh_config, ssh_session
from encre.plugins.sdk_guard import scan_tree


def test_ssh_keys_are_canonical_panel_settings():
    expected = {
        "ssh_default_user",
        "ssh_default_port",
        "ssh_connect_timeout",
        "ssh_command_timeout",
        "ssh_transfer_timeout",
        "ssh_host_key_policy",
        "ssh_known_hosts_path",
        "ssh_default_key_path",
        "ssh_hosts",
    }
    assert expected <= config_store.UI_SETTING_KEYS
    assert expected <= config_store.PANEL_SETTING_KEYS
    assert config_store.group_of("ssh_hosts") == "ui"


def test_ssh_settings_resolve_defaults_and_profiles(monkeypatch):
    raw = {
        "ssh_default_user": "deploy",
        "ssh_default_port": 2222,
        "ssh_connect_timeout": 9,
        "ssh_command_timeout": 44,
        "ssh_transfer_timeout": 88,
        "ssh_host_key_policy": "strict",
        "ssh_known_hosts_path": "~/kh",
        "ssh_default_key_path": "~/default_key",
        "ssh_hosts": {
            "prod": {
                "host": "10.0.0.5",
                "user": "ops",
                "port": 2022,
                "key_file": "~/prod_key",
                "password": "secret",
            }
        },
    }
    monkeypatch.setattr(ssh_session, "_settings", lambda: raw)
    target = ssh._resolve_target("prod", {"port": 2200})
    assert target["host"] == "10.0.0.5"
    assert target["user"] == "ops"
    assert target["port"] == 2200
    # The tool forwards its optional port as 0 when omitted; that must not
    # erase the saved profile/default port.
    assert ssh._resolve_target("prod", {"port": 0, "user": ""})["port"] == 2022
    assert target["key_file"].endswith("prod_key")
    assert target["password"] == "secret"
    assert target["host_key_policy"] == "strict"
    assert target["command_timeout"] == 44
    assert target["transfer_timeout"] == 88
    assert "password" not in ssh.ssh_host_profiles()["prod"]


def test_plugin_sdk_guard_accepts_ssh_plugin():
    findings = scan_tree("core/ea_tools/ea-tool-ssh/ea_tool_ssh")
    assert findings == []


def test_plugin_exports_and_tool_dispatch(monkeypatch):
    import ea_tool_ssh.tool as tool_mod
    from ea_tool_ssh import create_plugin

    plugin = create_plugin()
    assert plugin.manifest.provides_tools == ["ssh"]
    assert "process_spawn" not in plugin.manifest.resources
    assert plugin.manifest.resources["network"] == ["*"]

    async def fake_exec(host, command, **kwargs):
        return {"exit_code": 0, "stdout": f"{host}:{command}:{kwargs['user']}\n", "stderr": ""}

    monkeypatch.setattr(tool_mod, "ssh_exec", fake_exec)
    out = asyncio.run(
        tool_mod._ssh_execute(action="exec", host="prod", command="uptime", user="ops")
    )
    parsed = json.loads(out)
    assert parsed["exit_code"] == 0
    assert parsed["stdout"] == "prod:uptime:ops"


def test_plugin_tool_reports_service_errors(monkeypatch):
    import ea_tool_ssh.tool as tool_mod

    async def failing_ping(host, **kwargs):
        raise ssh.SSHError("connection refused")

    monkeypatch.setattr(tool_mod, "ssh_ping", failing_ping)
    out = asyncio.run(tool_mod._ssh_execute(action="ping", host="bad"))
    assert out == "Error: connection refused"


def test_pluginapi_exposes_ssh_facade():
    import encre.pluginapi as api
    from encre.pluginapi import ssh as facade

    assert "ssh" in dir(api)
    assert hasattr(facade, "ssh_exec")
    assert hasattr(facade, "ssh_upload")
    assert hasattr(facade, "ssh_config_hosts")
    assert hasattr(facade, "ssh_scan")
    assert hasattr(facade, "ssh_ls")
    assert hasattr(facade, "ssh_stat")
    assert hasattr(facade, "ssh_mkdir")
    assert hasattr(facade, "ssh_remove")
    assert hasattr(facade, "ssh_rename")


def test_ssh_local_config_aliases_and_precedence(monkeypatch, tmp_path):
    config = tmp_path / "config"
    include_dir = tmp_path / "conf.d"
    include_dir.mkdir()
    (include_dir / "extra.conf").write_text(
        "Host db\n  HostName 10.2.3.4\n  User dba\n",
        encoding="utf-8",
    )
    config.write_text(
        "Host web\n"
        "  HostName 10.1.2.3\n"
        "  User alice\n"
        "  Port 2222\n"
        "  IdentityFile ~/.ssh/web_key\n"
        "  UserKnownHostsFile ~/.ssh/kh_web\n"
        f"Include {include_dir.as_posix()}/*.conf\n"
        "Host *\n"
        "  User fallback\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(ssh_config, "_local_ssh_config_path", lambda: config)
    monkeypatch.setattr(
        ssh_session,
        "_settings",
        lambda: {
            "ssh_hosts": {
                "web": {"user": "override"},
                "saved": {"host": "10.9.9.9", "user": "bob", "port": 2200},
            }
        },
    )

    local = ssh.ssh_config_hosts()
    assert local["web"]["host"] == "10.1.2.3"
    assert local["web"]["port"] == 2222
    assert local["web"]["key_file"] == os.path.normpath(os.path.expanduser("~/.ssh/web_key"))
    assert local["web"]["known_hosts_path"] == os.path.normpath(
        os.path.expanduser("~/.ssh/kh_web")
    )
    assert local["db"]["host"] == "10.2.3.4"
    assert local["db"]["user"] == "dba"

    # Saved Encre profile overrides local config fields; local config fills gaps.
    target = ssh._resolve_target("web", {})
    assert target["host"] == "10.1.2.3"
    assert target["user"] == "override"
    assert target["port"] == 2222
    assert target["key_file"].endswith("web_key")
    assert target["known_hosts_path"].endswith("kh_web")

    # Explicit options override both; zero/empty placeholders are ignored.
    target = ssh._resolve_target("web", {"port": 0, "user": "", "host": "10.8.8.8"})
    assert target["host"] == "10.8.8.8"
    assert target["user"] == "override"
    assert target["port"] == 2222

    # Wildcard Host * defaults apply when the alias has no literal profile.
    target = ssh._resolve_target("unknown-host", {})
    assert target["host"] == "unknown-host"
    assert target["user"] == "fallback"

    saved = ssh._resolve_target("saved", {})
    assert saved["host"] == "10.9.9.9"
    assert saved["user"] == "bob"
    assert saved["port"] == 2200


def test_plugin_hosts_action_lists_local_and_saved(monkeypatch):
    import ea_tool_ssh.tool as tool_mod

    monkeypatch.setattr(tool_mod, "ssh_host_profiles", lambda: {"prod": {"host": "10.0.0.1"}})
    monkeypatch.setattr(tool_mod, "ssh_config_hosts", lambda: {"web": {"host": "10.1.1.1"}})
    out = asyncio.run(tool_mod._ssh_execute(action="hosts"))
    parsed = json.loads(out)
    assert parsed["saved"]["prod"]["host"] == "10.0.0.1"
    assert parsed["local_config"]["web"]["host"] == "10.1.1.1"


def test_ssh_scan_detects_local_ssh_banner():
    import asyncssh

    async def run() -> None:
        class Server(asyncssh.SSHServer):
            def begin_auth(self, username):
                return False

        server = await asyncssh.create_server(
            Server,
            "127.0.0.1",
            0,
            server_host_keys=[asyncssh.generate_private_key("ssh-ed25519")],
        )
        try:
            port = server.sockets[0].getsockname()[1]
            result = await ssh.ssh_scan(
                "127.0.0.1",
                ports=str(port),
                timeout=2,
                concurrency=4,
            )
            assert result["ok"] is True
            assert result["scanned_hosts"] == 1
            assert result["scanned_endpoints"] == 1
            assert result["found"], result
            assert result["found"][0]["port"] == port
            assert result["found"][0]["ssh"] is True
            assert result["found"][0]["banner"].startswith("SSH-")
            cidr = await ssh.ssh_scan(
                "127.0.0.1/32",
                ports=str(port),
                timeout=2,
                concurrency=4,
            )
            assert cidr["scanned_hosts"] == 1
            assert cidr["found"][0]["ssh"] is True
        finally:
            server.close()
            await server.wait_closed()

    asyncio.run(run())


def test_ssh_sftp_operations_real_server(monkeypatch, tmp_path):
    import asyncssh
    from encre.config import EncreConfig

    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path / "data"))

    async def run() -> None:
        class Server(asyncssh.SSHServer):
            def begin_auth(self, username):
                return False

        root = tmp_path / "remote"
        root.mkdir()
        server = await asyncssh.create_server(
            Server,
            "127.0.0.1",
            0,
            server_host_keys=[asyncssh.generate_private_key("ssh-ed25519")],
            sftp_factory=lambda chan: asyncssh.SFTPServer(chan, chroot=str(root)),
        )
        try:
            port = server.sockets[0].getsockname()[1]
            cfg = EncreConfig()
            cfg.ssh_host_key_policy = "accept-new"
            cfg.ssh_known_hosts_path = str(tmp_path / "known_hosts")
            cfg.save()

            local = tmp_path / "local.txt"
            local.write_text("payload-123", encoding="utf-8")

            await ssh.ssh_mkdir(
                "127.0.0.1", "sub/dir", user="ops", port=port,
            )
            stat = await ssh.ssh_stat("127.0.0.1", "sub/dir", user="ops", port=port)
            assert stat["exists"] is True and stat["info"]["is_dir"] is True

            uploaded = await ssh.ssh_upload(
                "127.0.0.1", str(local), "sub/dir/local.txt", user="ops", port=port,
            )
            assert uploaded["bytes"] == len("payload-123")
            assert uploaded["is_dir"] is False

            listing = await ssh.ssh_ls("127.0.0.1", "sub/dir", user="ops", port=port)
            names = [entry["name"] for entry in listing["entries"]]
            assert "local.txt" in names

            await ssh.ssh_rename(
                "127.0.0.1", "sub/dir/local.txt", "sub/dir/moved.txt",
                user="ops", port=port,
            )
            downloaded = await ssh.ssh_download(
                "127.0.0.1", "sub/dir/moved.txt", str(tmp_path / "out.txt"),
                user="ops", port=port,
            )
            assert downloaded["bytes"] == len("payload-123")
            assert (tmp_path / "out.txt").read_text(encoding="utf-8") == "payload-123"

            missing = await ssh.ssh_stat("127.0.0.1", "nope", user="ops", port=port)
            assert missing["exists"] is False

            await ssh.ssh_remove("127.0.0.1", "sub", recursive=True, user="ops", port=port)
            after = await ssh.ssh_stat("127.0.0.1", "sub", user="ops", port=port)
            assert after["exists"] is False
        finally:
            server.close()
            await server.wait_closed()

    asyncio.run(run())


def test_configured_ssh_profile_drives_real_tool_call(monkeypatch, tmp_path):
    import asyncssh
    import ea_tool_ssh.tool as tool_mod
    from encre.config import EncreConfig

    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))

    async def run() -> None:
        class Server(asyncssh.SSHServer):
            def begin_auth(self, username):
                return False

        async def handle(process):
            process.stdout.write("hello-from-ssh\n")
            process.exit(0)

        host_key = asyncssh.generate_private_key("ssh-ed25519")
        server = await asyncssh.create_server(
            Server,
            "127.0.0.1",
            0,
            server_host_keys=[host_key],
            process_factory=handle,
        )
        try:
            port = server.sockets[0].getsockname()[1]
            cfg = EncreConfig()
            cfg.ssh_default_user = "deploy"
            cfg.ssh_default_port = 2200
            cfg.ssh_connect_timeout = 7
            cfg.ssh_command_timeout = 33
            cfg.ssh_transfer_timeout = 77
            cfg.ssh_host_key_policy = "accept-new"
            cfg.ssh_known_hosts_path = str(tmp_path / "known_hosts")
            cfg.ssh_hosts = {
                "prod": {
                    "host": "127.0.0.1",
                    "port": port,
                    "user": "ops",
                }
            }
            cfg.save()

            loaded = EncreConfig.from_file()
            assert loaded.ssh_default_user == "deploy"
            assert loaded.ssh_default_port == 2200
            assert loaded.ssh_command_timeout == 33
            assert loaded.ssh_hosts["prod"]["port"] == port

            settings = ssh.ssh_settings()
            assert settings["default_user"] == "deploy"
            assert settings["command_timeout"] == 33
            assert settings["hosts"]["prod"]["port"] == port

            target = ssh._resolve_target("prod", {})
            assert target["user"] == "ops"
            assert target["port"] == port
            assert target["command_timeout"] == 33
            assert target["transfer_timeout"] == 77

            out = await tool_mod._ssh_execute(action="exec", host="prod", command="echo hi")
            parsed = json.loads(out)
            assert parsed["exit_code"] == 0, parsed
            assert "hello-from-ssh" in parsed["stdout"], parsed
            assert (tmp_path / "known_hosts").is_file()
        finally:
            server.close()
            await server.wait_closed()

    asyncio.run(run())


def test_config_snapshot_exposes_local_ssh_hosts(monkeypatch):
    from encre.capabilities import ssh_config
    from encre.config import EncreConfig
    from encre_agent.protocol.handlers.base import HandlerBase

    local = {"web": {"host": "10.1.2.3", "user": "alice", "port": 2222}}
    monkeypatch.setattr(ssh_config, "ssh_config_hosts", lambda *args, **kwargs: local)
    cfg = EncreConfig()
    cfg.ssh_hosts = {"saved": {"host": "10.9.9.9", "user": "bob"}}

    cd: dict = {}
    HandlerBase._apply_panel_settings(cd, cfg)

    assert cd["ssh_local_hosts"] == local
    assert cd["ui_settings"]["ssh_local_hosts"] == local
    assert cd["ssh_hosts"] == {"saved": {"host": "10.9.9.9", "user": "bob"}}
    assert cd["ui_settings"]["ssh_hosts"] == cd["ssh_hosts"]


def test_ssh_config_remove_host_and_protocol_message(tmp_path):
    from encre.capabilities import ssh_config
    from encre_agent.server.protocol import parse_client_message

    config = tmp_path / "config"
    config.write_text(
        "Host web db\n"
        "  HostName 10.1.2.3\n"
        "\n"
        "Host only\n"
        "  HostName 10.2.3.4\n"
        "Host *\n"
        "  User fallback\n",
        encoding="utf-8",
    )
    assert ssh_config.ssh_config_remove_host("web", config) is True
    text = config.read_text(encoding="utf-8")
    assert "Host db" in text
    assert "HostName 10.1.2.3" in text
    assert "web" not in text

    assert ssh_config.ssh_config_remove_host("only", config) is True
    text = config.read_text(encoding="utf-8")
    assert "only" not in text
    assert "HostName 10.2.3.4" not in text
    assert "Host *" in text

    assert ssh_config.ssh_config_remove_host("missing", config) is False
    assert ssh_config.ssh_config_remove_host("*", config) is False

    msg = parse_client_message(json.dumps({"type": "delete_ssh_host", "alias": "web"}))
    assert msg.type == "delete_ssh_host"
    assert msg.alias == "web"


def test_ssh_host_key_policy_strict_accept_new_and_mismatch(monkeypatch, tmp_path):
    import asyncssh
    import pytest
    from encre.config import EncreConfig

    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path / "data"))

    async def run() -> None:
        class Server(asyncssh.SSHServer):
            def begin_auth(self, username):
                return False

        async def handle(process):
            process.stdout.write("pong\n")
            process.exit(0)

        server = await asyncssh.create_server(
            Server,
            "127.0.0.1",
            0,
            server_host_keys=[asyncssh.generate_private_key("ssh-ed25519")],
            process_factory=handle,
        )
        try:
            port = server.sockets[0].getsockname()[1]
            cfg = EncreConfig()
            cfg.ssh_host_key_policy = "strict"
            cfg.ssh_known_hosts_path = str(tmp_path / "kh_strict")
            cfg.save()
            with pytest.raises(ssh.SSHError, match="not in"):
                await ssh.ssh_ping("127.0.0.1", user="ops", port=port)

            cfg.ssh_host_key_policy = "accept-new"
            cfg.ssh_known_hosts_path = str(tmp_path / "kh_accept")
            cfg.save()
            await ssh.ssh_ping("127.0.0.1", user="ops", port=port)
            pinned = (tmp_path / "kh_accept").read_text(encoding="utf-8")
            host_id = ssh._known_host_id("127.0.0.1", port)
            assert host_id in pinned

            wrong = asyncssh.generate_private_key("ssh-ed25519")
            wrong_pub = wrong.export_public_key().decode("utf-8").strip()
            (tmp_path / "kh_accept").write_text(
                f"{host_id} {wrong_pub}\n", encoding="utf-8"
            )
            with pytest.raises(ssh.SSHError, match="does not match"):
                await ssh.ssh_ping("127.0.0.1", user="ops", port=port)

            # Authentication failure must not pin an accept-new host key.
            class RejectServer(asyncssh.SSHServer):
                def begin_auth(self, username):
                    return True

                def password_auth_supported(self):
                    return True

                def validate_password(self, username, password):
                    return False

            rejecting = await asyncssh.create_server(
                RejectServer,
                "127.0.0.1",
                0,
                server_host_keys=[asyncssh.generate_private_key("ssh-ed25519")],
            )
            try:
                reject_port = rejecting.sockets[0].getsockname()[1]
                cfg.ssh_known_hosts_path = str(tmp_path / "kh_reject")
                cfg.save()
                with pytest.raises(ssh.SSHError):
                    await ssh.ssh_ping("127.0.0.1", user="ops", port=reject_port, password="bad")
                assert not (tmp_path / "kh_reject").exists() or not (tmp_path / "kh_reject").read_text(
                    encoding="utf-8"
                ).strip()
            finally:
                rejecting.close()
                await rejecting.wait_closed()
        finally:
            server.close()
            await server.wait_closed()

    asyncio.run(run())


def test_ssh_config_match_and_relative_include(monkeypatch, tmp_path):
    from encre.capabilities import ssh_config

    conf_dir = tmp_path / "conf.d"
    conf_dir.mkdir()
    (conf_dir / "nested.conf").write_text(
        "Host nested\n  HostName 10.5.5.5\n  User nested_user\n",
        encoding="utf-8",
    )
    config = tmp_path / "config"
    config.write_text(
        "Host web\n"
        "  HostName 10.1.1.1\n"
        "  User web_user\n"
        "Include conf.d/*.conf\n"
        "Match host web\n"
        "  User match_user\n"
        "  Port 2201\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(ssh_config, "_local_ssh_config_path", lambda: config)
    hosts = ssh_config.ssh_config_hosts()
    assert hosts["web"]["host"] == "10.1.1.1"
    assert hosts["web"]["user"] == "web_user"
    # Match blocks are conditional and must not leak options into Host web.
    assert "port" not in hosts["web"]
    assert hosts["nested"]["host"] == "10.5.5.5"
    assert hosts["nested"]["user"] == "nested_user"
    # Options after Match must not leak into an unrelated Host block.
    other = ssh_config._resolve_local_alias("unrelated", ssh_config._local_ssh_config_blocks())
    assert "user" not in other or other["user"] != "match_user"
