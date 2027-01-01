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

import asyncio
from types import SimpleNamespace

import pytest

from encre.plugins import cli_readiness
from encre.plugins.cli_readiness import (
    CliReadiness,
    ensure_cli_ready,
    manifest_for_plugin,
    manifest_for_skill,
    read_cli_readiness,
)


def _manifest(**overrides):
    data = {
        "name": "ea-tool-demo",
        "display_name": "Demo",
        "requires_bins": ["demo"],
        "auth": {"kind": "cli", "status": {"command": ["demo", "status"]}},
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def test_readiness_missing_bin_then_login(monkeypatch):
    manifest = _manifest()
    monkeypatch.setattr(cli_readiness, "bin_status_map", lambda m: {"demo": {"installed": False}})
    state = read_cli_readiness(manifest)
    assert state.stage == "install"
    assert state.missing_bins == ["demo"]
    assert not state.ready

    monkeypatch.setattr(cli_readiness, "bin_status_map", lambda m: {"demo": {"installed": True}})
    monkeypatch.setattr(
        cli_readiness,
        "auth_status",
        lambda m, refresh=False: {"authenticated": False, "configured": False, "error": "no login"},
    )
    state = read_cli_readiness(manifest)
    assert state.stage == "login"
    assert state.auth_declared
    assert not state.ready

    monkeypatch.setattr(
        cli_readiness,
        "auth_status",
        lambda m, refresh=False: {"authenticated": True, "configured": True},
    )
    state = read_cli_readiness(manifest)
    assert state.ready
    assert state.stage == ""


def test_ensure_installs_then_prompts_login_and_resumes(monkeypatch):
    manifest = _manifest()
    calls = {"install": 0, "notify": 0}
    states = iter(
        [
            CliReadiness(plugin="ea-tool-demo", display_name="Demo", missing_bins=["demo"], stage="install", ready=False),
            CliReadiness(plugin="ea-tool-demo", display_name="Demo", stage="login", ready=False),
            CliReadiness(plugin="ea-tool-demo", display_name="Demo", ready=True),
        ]
    )

    def fake_read(m, *, refresh=False):
        return next(states)

    def fake_install(m):
        calls["install"] += 1
        return SimpleNamespace(errors=[])

    async def fake_notify(m, state):
        calls["notify"] += 1
        return True

    monkeypatch.setattr(cli_readiness, "read_cli_readiness", fake_read)
    monkeypatch.setattr(cli_readiness, "ensure_plugin_requirements", fake_install)
    monkeypatch.setattr(cli_readiness, "clear_bin_status_cache", lambda: None)
    monkeypatch.setattr(cli_readiness, "notify_auth_required", fake_notify)

    result = asyncio.run(ensure_cli_ready(manifest, login_timeout=1.0, poll_interval=0.01))
    assert result.ready
    assert calls == {"install": 1, "notify": 1}


def test_ensure_reports_install_failure_to_agent(monkeypatch):
    manifest = _manifest()
    missing = CliReadiness(
        plugin="ea-tool-demo",
        display_name="Demo",
        missing_bins=["demo"],
        stage="install",
        ready=False,
    )
    monkeypatch.setattr(cli_readiness, "read_cli_readiness", lambda m, *, refresh=False: missing)
    monkeypatch.setattr(
        cli_readiness,
        "ensure_plugin_requirements",
        lambda m: SimpleNamespace(errors=["winget unavailable"]),
    )
    monkeypatch.setattr(cli_readiness, "clear_bin_status_cache", lambda: None)

    result = asyncio.run(ensure_cli_ready(manifest, login_timeout=0.01))
    assert not result.ready
    assert result.stage == "install"
    assert result.install_errors == ["winget unavailable"]
    assert "automatic install failed" in result.message


def test_ensure_login_timeout_returns_not_ready(monkeypatch):
    manifest = _manifest()
    login = CliReadiness(plugin="ea-tool-demo", display_name="Demo", stage="login", ready=False)
    monkeypatch.setattr(cli_readiness, "read_cli_readiness", lambda m, *, refresh=False: login)

    async def noop_notify(m, state):
        return True

    monkeypatch.setattr(cli_readiness, "notify_auth_required", noop_notify)
    result = asyncio.run(ensure_cli_ready(manifest, login_timeout=0.05, poll_interval=0.01))
    assert not result.ready
    assert result.stage == "login"
    assert "login not completed" in result.message


def test_manifest_resolvers_use_explicit_registry():
    manifest = SimpleNamespace(name="ea-tool-demo", provides_skills=["Demo_Skill"])
    registry = SimpleNamespace(list_all=lambda: [manifest])
    assert manifest_for_skill("demo-skill", registry=registry) is manifest
    assert manifest_for_plugin("ea-tool-demo", registry=registry) is manifest
    assert manifest_for_skill("missing", registry=registry) is None


def _load_docker_modules():
    import importlib
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-docker"
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    return importlib.import_module("ea_tool_docker.tool"), importlib.import_module("ea_tool_docker.plugin")


def test_docker_plugin_manifest_uses_manual_install_and_official_resources() -> None:
    tool_mod, plugin_mod = _load_docker_modules()
    manifest = plugin_mod.create_plugin().manifest
    assert manifest.version == "0.5.1"
    assert manifest.docs == "https://docs.docker.com/get-started/get-docker/"
    assert manifest.requires_bins == ["docker"]
    assert manifest.bootstrap == []
    assert manifest.auth == {}
    assert manifest.provides_skills == ["docker"]
    assert manifest.resources["network"] == ["*"]
    assert manifest.resources["file_read"] == ["~/.docker/**"]
    assert manifest.resources["file_write"] == ["~/.docker/**"]
    assert manifest.resources["process_spawn"] == ["docker", "docker-*"]
    env = set(manifest.resources["environment"])
    for name in (
        "DOCKER_CONFIG",
        "DOCKER_CONTEXT",
        "DOCKER_HOST",
        "DOCKER_TLS_VERIFY",
        "HTTP_PROXY",
        "COMPOSE_PROJECT_NAME",
        "COMPOSE_FILE",
        "COMPOSE_PROFILES",
        "PATH",
        "HOME",
        "USERPROFILE",
    ):
        assert name in env
    assert tool_mod.docker_tool.name == "docker"
    assert "docker cli" in manifest.description.lower()
    assert {"docker", "docker-cli", "cli", "containers", "compose", "devops"} <= set(manifest.tags)

    from pathlib import Path

    from encre.skills.registry import parse_yaml_frontmatter

    root = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-docker"
    skill_text = (root / "ea_tool_docker" / "skills" / "docker" / "SKILL.md").read_text(encoding="utf-8")
    meta, _body = parse_yaml_frontmatter(skill_text)
    assert meta["name"] == "docker"
    assert "docker-cli" in meta["aliases"]
    assert "when_to_use" in meta
    assert "`terminal` tool" in skill_text
    assert not meta.get("hidden")
    assert not (root / "ea_tool_docker" / "skills" / "tool-docker.md").exists()
    assert "## Using the `docker` Tool" in skill_text


def test_docker_tool_options_preserve_quotes_and_windows_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    tool_mod, _ = _load_docker_modules()
    captured: dict[str, tuple] = {}

    class _Proc:
        returncode = 0

        async def communicate(self):
            return b"ok", b""

    async def fake_exec(*args, **kwargs):
        captured["args"] = args
        return _Proc()

    monkeypatch.setattr(tool_mod.asyncio, "create_subprocess_exec", fake_exec)

    out = asyncio.run(
        tool_mod._docker_execute(
            command="ps",
            options="-a --format 'table {{.Names}}\\t{{.Status}}'",
        )
    )
    assert out.strip() == "ok"
    assert captured["args"] == (
        "docker",
        "ps",
        "-a",
        "--format",
        "table {{.Names}}\\t{{.Status}}",
    )

    captured.clear()
    asyncio.run(
        tool_mod._docker_execute(
            command="run",
            options=r'-v C:\data:/data -d --name "my container"',
            image_or_container="redis:7",
        )
    )
    assert captured["args"] == (
        "docker",
        "run",
        "-v",
        r"C:\data:/data",
        "-d",
        "--name",
        "my container",
        "redis:7",
    )

    assert asyncio.run(tool_mod._docker_execute(command="prune")) == ("Error: unsupported docker command: prune")


def _load_discord_voice_plugin():
    import importlib
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-discord-voice"
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    return importlib.import_module("ea_tool_discord_voice.plugin"), root


def test_discord_voice_plugin_manifest_uses_official_voice_contract() -> None:
    from encre.skills.registry import parse_yaml_frontmatter

    plugin_mod, root = _load_discord_voice_plugin()
    manifest = plugin_mod.create_plugin().manifest
    assert manifest.name == "ea-tool-discord-voice"
    assert manifest.version == "0.5.1"
    assert manifest.display_name == "Discord Voice"
    assert manifest.author == "Discord"
    assert manifest.co_authors == ["Dunimd Team <dunimd@outlook.com>"]
    assert manifest.homepage == "https://discord.com"
    assert manifest.docs == "https://discord.dev/topics/voice-connections"
    assert manifest.requires_bins == ["ffmpeg"]
    assert manifest.bootstrap == []
    assert manifest.auth == {}
    assert manifest.resources["process_spawn"] == ["ffmpeg"]
    assert "network" not in manifest.resources
    env = set(manifest.resources["environment"])
    for name in ("PATH", "HOME", "USERPROFILE", "TEMP", "TMP", "SYSTEMROOT", "COMSPEC"):
        assert name in env
    assert "discord" in manifest.description.lower()
    assert {"discord", "discord-voice", "voice", "tts", "ffmpeg", "audio"} <= set(manifest.tags)
    assert manifest.provides_skills == ["discord-voice"]

    skill_text = (root / "ea_tool_discord_voice" / "skills" / "discord-voice" / "SKILL.md").read_text(encoding="utf-8")
    meta, _body = parse_yaml_frontmatter(skill_text)
    assert meta["name"] == "discord-voice"
    assert "discord-tts" in meta["aliases"]
    assert "when_to_use" in meta
    assert meta["user_invocable"] is True
    assert not meta.get("hidden")
    assert meta["metadata"]["requires"]["bins"] == ["ffmpeg"]
    for permission in ("View Channel", "Connect", "Speak", "Use Voice Activity"):
        assert permission in skill_text
    for command in ("/voice join", "/voice leave", "/voice on", "/voice tts", "/voice off", "/voice status"):
        assert command in skill_text
    assert "discord.voice_fx" in skill_text
    for stale in ("VoiceReceiver", "FFmpegPCMAudio", "davey", "host readiness gate", "all` extra"):
        assert stale not in skill_text


def test_aws_plugin_manifest_and_skill_metadata_are_discover_ready() -> None:
    import importlib
    import sys
    from pathlib import Path

    from encre.skills.registry import parse_yaml_frontmatter

    root = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-aws-infra"
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    plugin_mod = importlib.import_module("ea_tool_aws_infra.plugin")
    manifest = plugin_mod.create_plugin().manifest
    assert manifest.name == "ea-tool-aws-infra"
    assert manifest.version == "0.5.1"
    assert manifest.requires_bins == ["aws"]
    assert manifest.author == "Amazon Web Services"
    assert "aws cli" in manifest.description.lower()
    assert {"aws", "aws-cli", "cli", "ec2", "s3", "iam", "cloudwatch", "devops"} <= set(manifest.tags)
    assert manifest.auth.get("kind") == "cli"

    skill_text = (root / "ea_tool_aws_infra" / "skills" / "aws-infra" / "SKILL.md").read_text(encoding="utf-8")
    meta, _body = parse_yaml_frontmatter(skill_text)
    assert meta["name"] == "aws-infra"
    assert "aws-cli" in meta["aliases"]
    assert "when_to_use" in meta
    assert meta["metadata"]["requires"]["bins"] == ["aws"]
    assert "Prerequisites" not in skill_text


def test_bibigpt_plugin_manifest_and_skill_are_discover_ready() -> None:
    import importlib
    import sys
    from pathlib import Path

    from encre.skills.registry import parse_yaml_frontmatter

    root = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-bibigpt"
    assert sorted(p.name for p in root.parent.glob("ea-tool-bibigpt*")) == ["ea-tool-bibigpt"]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    plugin_mod = importlib.import_module("ea_tool_bibigpt.plugin")
    manifest = plugin_mod.create_plugin().manifest
    assert manifest.name == "ea-tool-bibigpt"
    assert manifest.display_name == "BibiGPT"
    assert manifest.version == "0.5.1"
    assert manifest.requires_bins == ["bibi"]
    assert manifest.provides_skills == ["bibigpt"]
    assert "bibi" in manifest.description.lower()
    assert "bibigpt" in manifest.description.lower()
    assert {
        "bibigpt",
        "bibi",
        "bibi-cli",
        "cli",
        "video",
        "audio",
        "podcast",
        "summarizer",
        "transcript",
        "subtitle",
        "chapters",
    } <= set(manifest.tags)
    auth = manifest.auth
    assert auth.get("kind") == "cli"
    methods = {m["id"]: m for m in auth["methods"]}
    assert methods["browser"]["kind"] == "device"
    assert methods["browser"]["command"] == ["bibi", "auth", "login"]
    assert methods["token"]["kind"] == "fields"
    token_field = methods["token"]["fields"][0]
    assert token_field["env"] == "BIBI_API_TOKEN"
    assert token_field["secret"] is True
    assert methods["token"]["apply"][0]["command"] == ["bibi", "auth", "set-token", "{token}"]
    assert auth["status"]["command"] == ["bibi", "auth", "check"]
    assert auth["status"]["ok_codes"] == [0]
    platforms = {tuple(step.get("platforms", [])): step["command"] for step in manifest.bootstrap}
    assert platforms[("win32",)] == [
        "winget",
        "install",
        "BibiGPT",
        "--source",
        "winget",
        "--silent",
        "--accept-package-agreements",
        "--accept-source-agreements",
    ]
    assert platforms[("darwin",)] == ["brew", "install", "--cask", "bibigpt"]
    assert platforms[("linux",)] == ["sh", "-c", "curl -fsSL https://bibigpt.co/install.sh | bash"]
    assert manifest.resources["process_spawn"] == ["bibi"]
    assert "BIBI_API_TOKEN" in manifest.resources["environment"]
    assert "bibigpt.co" in manifest.resources["network"]
    assert "127.0.0.1:*" in manifest.resources["network_listen"]
    skill_files = list((root / "ea_tool_bibigpt" / "skills").rglob("SKILL.md"))
    assert len(skill_files) == 1
    skill_text = skill_files[0].read_text(encoding="utf-8")
    meta, _body = parse_yaml_frontmatter(skill_text)
    assert meta["name"] == "bibigpt"
    assert not meta.get("hidden")
    assert "bibi" in meta["aliases"]
    assert "bibigpt-cli" in meta["aliases"]
    assert "when_to_use" in meta
    assert meta["metadata"]["requires"]["bins"] == ["bibi"]
    for command in ("bibi summarize", "--chapter", "--subtitle", "--json", "--async", "bibi me", "bibi commands"):
        assert command in skill_text
    assert "bibi auth check" not in skill_text
    assert "Prerequisites" not in skill_text


def test_kubectl_plugin_manifest_and_skill_are_discover_ready() -> None:
    import importlib
    import sys
    import tomllib
    from pathlib import Path

    from encre.skills.registry import parse_yaml_frontmatter

    root = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-kubectl"
    assert sorted(p.name for p in root.parent.glob("ea-tool-kubectl*")) == ["ea-tool-kubectl"]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["name"] == "ea-tool-kubectl"
    assert project["project"]["version"] == "0.5.1"
    assert project["project"]["entry-points"]["ea.plugins"] == {"kubectl": "ea_tool_kubectl.plugin:create_plugin"}
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    plugin_mod = importlib.import_module("ea_tool_kubectl.plugin")
    manifest = plugin_mod.create_plugin().manifest
    assert manifest.name == "ea-tool-kubectl"
    assert manifest.display_name == "Kubectl"
    assert manifest.version == "0.5.1"
    assert manifest.requires_bins == ["kubectl"]
    assert manifest.provides_skills == ["kubectl"]
    assert "kubectl" in manifest.description.lower()
    assert "kubernetes" in manifest.description.lower()
    assert {
        "kubectl",
        "kubectl-cli",
        "k8s",
        "kubernetes",
        "cli",
        "cluster",
        "containers",
        "pods",
        "deployments",
        "devops",
        "infrastructure",
    } <= set(manifest.tags)
    assert manifest.bin_probes["kubectl"]["command"] == ["kubectl", "version", "--client"]
    auth = manifest.auth
    assert auth.get("kind") == "cli"
    methods = {m["id"]: m for m in auth["methods"]}
    field = methods["kubeconfig"]["fields"][0]
    assert field["key"] == "kubeconfig"
    assert field["env"] == "KUBECONFIG"
    assert field["required"] is False
    assert auth["status"]["command"] == ["kubectl", "config", "current-context"]
    assert auth["status"]["ok_codes"] == [0]
    assert "logout" not in auth
    steps = {tuple(step.get("platforms", [])): step["command"] for step in manifest.bootstrap}
    assert steps[("win32",)] == [
        "winget",
        "install",
        "-e",
        "--id",
        "Kubernetes.kubectl",
        "--silent",
        "--accept-package-agreements",
        "--accept-source-agreements",
    ]
    assert steps[("darwin",)] == ["brew", "install", "kubectl"]
    linux_script = steps[("linux",)][2]
    for needle in (
        "dl.k8s.io/release/stable.txt",
        "/bin/linux/${arch}/kubectl",
        "/usr/local/bin/kubectl",
        "x86_64|amd64) arch=amd64",
        "arm64|aarch64) arch=arm64",
    ):
        assert needle in linux_script
    assert manifest.resources["process_spawn"] == ["kubectl", "kubectl-*"]
    assert manifest.resources["network_listen"] == ["127.0.0.1:*"]
    assert "~/.kube/**" in manifest.resources["file_read"]
    assert "~/.kube/**" in manifest.resources["file_write"]
    assert "KUBECONFIG" in manifest.resources["environment"]
    skill_dir = root / "ea_tool_kubectl" / "skills" / "kubectl"
    assert list((root / "ea_tool_kubectl" / "skills").rglob("SKILL.md")) == [skill_dir / "SKILL.md"]
    assert sorted(p.name for p in skill_dir.iterdir()) == ["SKILL.md"]
    skill_text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    meta, _body = parse_yaml_frontmatter(skill_text)
    assert meta["name"] == "kubectl"
    assert not meta.get("hidden")
    assert "k8s" in meta["aliases"]
    assert "kubernetes" in meta["aliases"]
    assert "kubectl-cli" in meta["aliases"]
    assert "when_to_use" in meta
    assert meta["metadata"]["requires"]["bins"] == ["kubectl"]
    assert meta["metadata"]["cliHelp"] == "kubectl --help"
    for command in (
        "kubectl config current-context",
        "kubectl get pods",
        "kubectl logs",
        "kubectl exec -it",
        "kubectl apply -f",
        "kubectl rollout status",
        "kubectl drain",
    ):
        assert command in skill_text
    for stale in ("/bin/terminal", "Prerequisites", "clawdhub", "Agent Skills Specification"):
        assert stale not in skill_text


def test_todoist_plugin_manifest_and_skill_are_discover_ready() -> None:
    import importlib
    import sys
    import tomllib
    from pathlib import Path

    from encre.skills.registry import parse_yaml_frontmatter

    root = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-todoist-api"
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["name"] == "ea-tool-todoist-api"
    assert project["project"]["version"] == "0.5.1"
    assert project["project"]["entry-points"]["ea.plugins"] == {"todoist-api": "ea_tool_todoist_api.plugin:create_plugin"}
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    plugin_mod = importlib.import_module("ea_tool_todoist_api.plugin")
    manifest = plugin_mod.create_plugin().manifest
    assert manifest.name == "ea-tool-todoist-api"
    assert manifest.display_name == "Todoist"
    assert manifest.version == "0.5.1"
    assert manifest.requires_bins == ["td"]
    assert manifest.provides_skills == ["todoist-api"]
    assert "td" in manifest.description
    assert "todoist" in manifest.description.lower()
    assert {
        "todoist",
        "todoist-api",
        "todoist-cli",
        "td",
        "cli",
        "tasks",
        "projects",
        "productivity",
        "task-management",
        "gtd",
    } <= set(manifest.tags)
    steps = manifest.bootstrap
    assert len(steps) == 1
    assert steps[0]["when"] == "bin_missing:td"
    assert steps[0]["command"] == ["npm", "install", "-g", "@todoist/cli"]
    auth = manifest.auth
    assert auth.get("kind") == "cli"
    methods = {m["id"]: m for m in auth["methods"]}
    assert methods["browser"]["kind"] == "device"
    assert methods["browser"]["command"] == ["td", "auth", "login"]
    token_field = methods["token"]["fields"][0]
    assert token_field["key"] == "token"
    assert token_field["secret"] is True
    assert token_field["env"] == "TODOIST_API_TOKEN"
    assert methods["token"]["apply"][0]["command"] == ["td", "auth", "token", "{token}"]
    assert auth["env"] == {"TODOIST_API_TOKEN": "{token}"}
    assert auth["status"]["command"] == ["td", "auth", "status"]
    assert auth["status"]["ok_codes"] == [0]
    assert auth["logout"] == [{"command": ["td", "auth", "logout"], "timeout": 60}]
    assert manifest.resources["process_spawn"] == ["td", "td-*", "node"]
    assert manifest.resources["network_listen"] == ["127.0.0.1:*"]
    assert "todoist.com" in manifest.resources["network"]
    assert "*.todoist.com" in manifest.resources["network"]
    assert "~/.config/todoist-cli/**" in manifest.resources["file_read"]
    assert "~/.config/todoist-cli/**" in manifest.resources["file_write"]
    assert "TODOIST_API_TOKEN" in manifest.resources["environment"]
    assert "TD_ACCESSIBLE" in manifest.resources["environment"]
    skill_dir = root / "ea_tool_todoist_api" / "skills" / "todoist-api"
    assert list((root / "ea_tool_todoist_api" / "skills").rglob("SKILL.md")) == [skill_dir / "SKILL.md"]
    skill_text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    meta, _body = parse_yaml_frontmatter(skill_text)
    assert meta["name"] == "todoist-api"
    assert not meta.get("hidden")
    assert "todoist" in meta["aliases"]
    assert "td" in meta["aliases"]
    assert "todoist-cli" in meta["aliases"]
    assert "when_to_use" in meta
    assert meta["metadata"]["requires"]["bins"] == ["td"]
    assert meta["metadata"]["cliHelp"] == "td --help"
    for command in (
        "td add",
        "td today",
        "td task list",
        "td task view",
        "td project list",
        "td section create",
        "td label list",
        "td comment add",
        "td reminder add",
        "td filter create",
        "td completed",
    ):
        assert command in skill_text
    for stale in (
        "## Prerequisites",
        "td auth status",
        "@doist/todoist-cli",
        "AskUserQuestion",
        "npm install -g",
    ):
        assert stale not in skill_text
    assert "curl" not in (skill_dir / "references" / "completed-tasks.md").read_text(encoding="utf-8")
    for ref in ("completed-tasks.md", "filters.md"):
        ref_path = skill_dir / "references" / ref
        assert ref_path.is_file()
        assert ref_path.read_text(encoding="utf-8").strip()


def test_iga_pages_plugin_manifest_and_skill_are_discover_ready() -> None:
    import importlib
    import sys
    import tomllib
    from pathlib import Path

    from encre.skills.registry import parse_yaml_frontmatter

    root = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-iga-pages"
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["name"] == "ea-tool-iga-pages"
    assert project["project"]["version"] == "0.5.1"
    assert project["project"]["entry-points"]["ea.plugins"] == {"iga-pages": "ea_tool_iga_pages.plugin:create_plugin"}
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    plugin_mod = importlib.import_module("ea_tool_iga_pages.plugin")
    manifest = plugin_mod.create_plugin().manifest
    assert manifest.name == "ea-tool-iga-pages"
    assert manifest.display_name == "IGA Pages"
    assert manifest.version == "0.5.1"
    assert manifest.requires_bins == ["iga"]
    assert manifest.provides_skills == ["iga-pages"]
    assert "iga" in manifest.description
    assert "volcengine" in manifest.description.lower()
    assert {
        "iga",
        "iga-pages",
        "iga-pages-cli",
        "iga-cli",
        "volcengine",
        "volcengine-iga",
        "dcdn",
        "pages",
        "agents",
        "cli",
        "deploy",
        "deployment",
        "hosting",
        "frontend",
        "full-stack",
    } <= set(manifest.tags)
    steps = manifest.bootstrap
    assert len(steps) == 1
    assert steps[0]["when"] == "bin_missing:iga"
    assert steps[0]["command"] == ["npm", "install", "-g", "@iga-pages/cli"]
    auth = manifest.auth
    assert auth.get("kind") == "cli"
    methods = {m["id"]: m for m in auth["methods"]}
    assert methods["browser"]["kind"] == "device"
    assert methods["browser"]["command"] == ["iga", "login"]
    assert methods["device"]["kind"] == "device"
    assert methods["device"]["command"] == ["iga", "login", "--remote"]
    assert "Code:" in methods["device"]["code_pattern"]
    assert "URL:" in methods["device"]["url_pattern"]
    fields = {f["key"]: f for f in methods["access_key"]["fields"]}
    assert fields["access_key"]["required"] is True
    assert fields["secret_key"]["secret"] is True
    assert methods["access_key"]["apply"][0]["command"] == [
        "iga",
        "login",
        "--accessKey",
        "{access_key}",
        "--secretKey",
        "{secret_key}",
    ]
    assert auth["status"]["command"] == ["iga", "whoami"]
    assert auth["status"]["local_files"] == ["~/.iga/auth.json"]
    assert auth["logout"] == [{"command": ["iga", "logout"], "timeout": 30}]
    assert manifest.resources["process_spawn"] == [
        "iga",
        "node",
        "npm",
        "npx",
        "pnpm",
        "yarn",
        "git",
    ]
    assert manifest.resources["network_listen"] == ["127.0.0.1:*"]
    assert {
        "console.volcengine.com",
        "signin.volcengine.com",
        "open.volcengineapi.com",
        "iam.volcengineapi.com",
        "sts.volcengineapi.com",
    } <= set(manifest.resources["network"])
    assert "~/.iga/**" in manifest.resources["file_read"]
    assert "~/.iga/**" in manifest.resources["file_write"]
    assert "IGA_PAGES_TELEMETRY_DISABLED" in manifest.resources["environment"]
    assert "IGA_AUTH_KEY" in manifest.resources["environment"]
    skill_dir = root / "ea_tool_iga_pages" / "skills" / "iga-pages"
    assert list((root / "ea_tool_iga_pages" / "skills").rglob("SKILL.md")) == [skill_dir / "SKILL.md"]
    skill_text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    meta, _body = parse_yaml_frontmatter(skill_text)
    assert meta["name"] == "iga-pages"
    assert not meta.get("hidden")
    assert {"iga", "iga-pages-cli", "iga-cli", "volcengine-pages"} <= set(meta["aliases"])
    assert "when_to_use" in meta
    assert meta["metadata"]["requires"]["bins"] == ["iga"]
    assert meta["metadata"]["cliHelp"] == "iga --help"
    for command in (
        "iga pages deploy",
        "iga pages link",
        "iga pages dev",
        "iga pages build",
        "iga pages env list",
        "iga pages env pull",
        "iga agents deploy",
        "iga agents link",
        "iga agents dev",
        "iga agents build",
        "iga pages deploy --prebuilt",
    ):
        assert command in skill_text
    for supported in ("Astro", "Nuxt", "@iga-pages/astro", "@iga-pages/nuxt", "Next.js"):
        assert supported in skill_text
    for stale in (
        "## Critical Prerequisites",
        "npm i -g",
        "iga login",
        "iga whoami",
        "iga --version",
        "Unsupported (inform user before proceeding): Nuxt, Remix, Astro",
    ):
        assert stale not in skill_text


def test_porteden_email_plugin_manifest_and_skill_are_discover_ready() -> None:
    import importlib
    import re
    import sys
    import tomllib
    from pathlib import Path

    from encre.skills.registry import parse_yaml_frontmatter

    root = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-porteden-email"
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["name"] == "ea-tool-porteden-email"
    assert project["project"]["version"] == "0.5.1"
    assert project["project"]["entry-points"]["ea.plugins"] == {"porteden-email": "ea_tool_porteden_email.plugin:create_plugin"}
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    plugin_mod = importlib.import_module("ea_tool_porteden_email.plugin")
    manifest = plugin_mod.create_plugin().manifest
    assert manifest.name == "ea-tool-porteden-email"
    assert manifest.display_name == "PortEden Email"
    assert manifest.version == "0.5.1"
    assert manifest.requires_bins == ["porteden"]
    assert manifest.provides_skills == ["porteden-email"]
    assert "porteden" in manifest.description.lower()
    assert "gmail" in manifest.description.lower()
    assert {
        "porteden",
        "porteden-email",
        "porteden-cli",
        "email",
        "mail",
        "gmail",
        "outlook",
        "microsoft-365",
        "exchange",
        "cli",
        "inbox",
        "triage",
    } <= set(manifest.tags)
    steps = manifest.bootstrap
    assert len(steps) == 3
    assert [s["platforms"] for s in steps] == [["win32"], ["darwin"], ["linux"]]
    assert all(s["when"] == "bin_missing:porteden" for s in steps)
    win_cmd = steps[0]["command"]
    assert win_cmd[:4] == ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass"]
    assert "api.github.com/repos/porteden/cli/releases/latest" in win_cmd[-1]
    assert "porteden.exe" in win_cmd[-1]
    assert steps[1]["command"] == ["brew", "install", "porteden/tap/porteden"]
    assert steps[2]["command"][:2] == ["sh", "-c"]
    assert "install.sh" in steps[2]["command"][2]
    auth = manifest.auth
    assert auth.get("kind") == "cli"
    methods = {m["id"]: m for m in auth["methods"]}
    assert methods["browser"]["kind"] == "device"
    assert methods["browser"]["command"] == ["porteden", "auth", "login"]
    assert "visit:" in methods["browser"]["url_pattern"]
    assert re.search(methods["browser"]["code_pattern"], "      ABCD-EFGH")
    assert not re.search(methods["browser"]["code_pattern"], "  Let's connect your PortEden account.")
    token_field = methods["token"]["fields"][0]
    assert token_field["key"] == "token"
    assert token_field["secret"] is True
    assert token_field["env"] == "PE_API_KEY"
    assert methods["token"]["apply"][0]["command"] == [
        "porteden",
        "auth",
        "login",
        "--token",
        "{token}",
    ]
    assert auth["env"] == {"PE_API_KEY": "{token}"}
    status = auth["status"]
    assert status["command"] == ["porteden", "email", "messages", "--limit", "1", "-jc"]
    assert status["command"][1:3] != ["auth", "status"]
    assert status["local_files"] == ["~/.config/porteden/credentials.json"]
    pattern = status["local_account_pattern"]
    assert re.search(pattern, '{\n  "active_profile": "default",\n  "profiles": {\n    "default": "pe_abc"\n  }\n}')
    assert not re.search(pattern, '{\n  "active_profile": "default",\n  "profiles": {}\n}')
    assert auth["logout"] == [{"command": ["porteden", "auth", "logout"], "timeout": 60}]
    assert manifest.resources["process_spawn"] == ["porteden"]
    assert manifest.resources["network_listen"] == []
    assert {"porteden.com", "*.porteden.com"} <= set(manifest.resources["network"])
    assert "~/.config/porteden/**" in manifest.resources["file_read"]
    assert "~/.config/porteden/**" in manifest.resources["file_write"]
    assert {"PE_API_KEY", "PE_PROFILE", "PE_TIMEZONE", "PE_FORMAT"} <= set(manifest.resources["environment"])
    skill_dir = root / "ea_tool_porteden_email" / "skills" / "porteden-email"
    assert list((root / "ea_tool_porteden_email" / "skills").rglob("SKILL.md")) == [skill_dir / "SKILL.md"]
    skill_text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    meta, _body = parse_yaml_frontmatter(skill_text)
    assert meta["name"] == "porteden-email"
    assert not meta.get("hidden")
    assert not meta.get("context")
    assert {"porteden", "porteden-cli", "porteden-email", "porteden-mail", "mail"} <= set(meta["aliases"])
    assert "when_to_use" in meta
    assert meta["metadata"]["requires"]["bins"] == ["porteden"]
    assert meta["metadata"]["cliHelp"] == "porteden --help"
    for command in (
        "porteden email messages -jc",
        "porteden email messages --week --all -jc",
        "porteden email message EMAIL_ID -jc",
        "porteden email thread THREAD_ID -jc",
        "porteden email send",
        "porteden email reply",
        "porteden email forward",
        "porteden email modify",
        "porteden email delete",
    ):
        assert command in skill_text
    for term in ("Confirm before mutating", "--send-from", "--connection-id", "hasMoreEmailsInNextResultPage", "--include-body", "-jc"):
        assert term in skill_text
    for stale in (
        "hidden: true",
        "context: inline",
        "## Setup (once)",
        "system keyring",
        "If `porteden` is not installed",
        "brew install",
        "go install",
        "porteden auth login",
        "porteden auth status",
    ):
        assert stale not in skill_text


def test_goplaces_plugin_manifest_and_skill_are_discover_ready() -> None:
    import importlib
    import sys
    import tomllib
    from pathlib import Path

    from encre.skills.registry import parse_yaml_frontmatter

    root = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-goplaces"
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["name"] == "ea-tool-goplaces"
    assert project["project"]["version"] == "0.5.1"
    assert project["project"]["entry-points"]["ea.plugins"] == {"goplaces": "ea_tool_goplaces.plugin:create_plugin"}
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    plugin_mod = importlib.import_module("ea_tool_goplaces.plugin")
    manifest = plugin_mod.create_plugin().manifest
    assert manifest.name == "ea-tool-goplaces"
    assert manifest.display_name == "Goplaces"
    assert manifest.version == "0.5.1"
    assert manifest.requires_bins == ["goplaces"]
    assert manifest.provides_skills == ["goplaces"]
    assert "goplaces" in manifest.description.lower()
    assert "google places" in manifest.description.lower()
    assert {
        "goplaces",
        "google-places",
        "google-maps",
        "places",
        "maps",
        "nearby",
        "local-search",
        "directions",
        "routes",
        "poi",
        "restaurant",
        "cafe",
        "hotel",
        "cli",
    } <= set(manifest.tags)
    steps = manifest.bootstrap
    assert len(steps) == 3
    assert [s["platforms"] for s in steps] == [["win32"], ["darwin"], ["linux"]]
    assert all(s["when"] == "bin_missing:goplaces" for s in steps)
    win_cmd = steps[0]["command"]
    assert win_cmd[:4] == ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass"]
    assert "api.github.com/repos/openclaw/goplaces/releases/latest" in win_cmd[-1]
    assert "goplaces_checksums.txt" in win_cmd[-1]
    assert "goplaces.exe" in win_cmd[-1]
    assert "goplaces checksum mismatch" in win_cmd[-1]
    assert "goplaces checksum entry not found" in win_cmd[-1]
    assert "'User'" in win_cmd[-1]
    assert steps[1]["command"] == ["brew", "install", "openclaw/tap/goplaces"]
    linux_cmd = steps[2]["command"]
    assert linux_cmd[:2] == ["sh", "-c"]
    assert "goplaces_checksums.txt" in linux_cmd[2]
    assert "linux_${arch}.tar.gz" in linux_cmd[2]
    assert "$HOME/.local/bin" in linux_cmd[2]
    assert "goplaces checksum mismatch" in linux_cmd[2]
    assert "goplaces checksum entry not found" in linux_cmd[2]
    auth = manifest.auth
    assert auth.get("kind") == "cli"
    methods = auth["methods"]
    assert len(methods) == 1
    method = methods[0]
    assert method["id"] == "api_key"
    assert method["kind"] == "fields"
    assert "apply" not in method
    assert auth.get("status") is None
    assert auth.get("logout") is None
    field = method["fields"][0]
    assert field["key"] == "api_key"
    assert field["required"] is True
    assert field["secret"] is True
    assert field["env"] == "GOOGLE_PLACES_API_KEY"
    assert auth["env"] == {"GOOGLE_PLACES_API_KEY": "{api_key}"}
    resources = manifest.resources
    assert resources["network"] == ["places.googleapis.com", "routes.googleapis.com"]
    assert resources["network_listen"] == []
    assert resources["process_spawn"] == ["goplaces"]
    assert not resources.get("file_read")
    assert not resources.get("file_write")
    assert {
        "GOOGLE_PLACES_API_KEY",
        "GOOGLE_PLACES_BASE_URL",
        "GOOGLE_ROUTES_BASE_URL",
        "GOOGLE_DIRECTIONS_BASE_URL",
        "NO_COLOR",
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
    } <= set(resources["environment"])
    skill_dir = root / "ea_tool_goplaces" / "skills" / "goplaces"
    assert list((root / "ea_tool_goplaces" / "skills").rglob("SKILL.md")) == [skill_dir / "SKILL.md"]
    skill_text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    meta, _body = parse_yaml_frontmatter(skill_text)
    assert meta["name"] == "goplaces"
    assert not meta.get("hidden")
    assert not meta.get("context")
    assert {"goplaces", "google-places", "google-places-cli", "places"} <= set(meta["aliases"])
    assert "when_to_use" in meta
    assert meta["metadata"]["requires"]["bins"] == ["goplaces"]
    assert meta["metadata"]["cliHelp"] == "goplaces --help"
    for command in (
        "goplaces search",
        "goplaces nearby",
        "goplaces autocomplete",
        "goplaces resolve",
        "goplaces details",
        "goplaces photo",
        "goplaces route",
        "goplaces directions",
    ):
        assert command in skill_text
    for term in (
        "--exclude-type",
        "--session-token",
        "--reviews",
        "--photos",
        "--max-width",
        "--compare",
        "--avoid-tolls",
        "--page-token",
        "--json",
        "next_page_token",
    ):
        assert term in skill_text
    for stale in (
        "## Prerequisites",
        "GOOGLE_PLACES_API_KEY must be exported",
        "If it is missing, say so and stop",
        "brew install",
        "hidden: true",
        "## When NOT to Use",
    ):
        assert stale not in skill_text


def test_flyai_plugin_manifest_and_skill_are_discover_ready() -> None:
    import importlib
    import sys
    import tomllib
    from pathlib import Path

    from encre.skills.registry import parse_yaml_frontmatter

    root = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-flyai"
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["name"] == "ea-tool-flyai"
    assert project["project"]["version"] == "0.5.1"
    assert project["project"]["entry-points"]["ea.plugins"] == {"flyai": "ea_tool_flyai.plugin:create_plugin"}
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    plugin_mod = importlib.import_module("ea_tool_flyai.plugin")
    manifest = plugin_mod.create_plugin().manifest
    assert manifest.name == "ea-tool-flyai"
    assert manifest.display_name == "FlyAI"
    assert manifest.version == "0.5.1"
    assert manifest.requires_bins == ["flyai"]
    assert manifest.provides_skills == ["flyai"]
    assert manifest.auth.get("kind") == "cli"
    assert "flyai" in manifest.description.lower()
    assert "fliggy" in manifest.description.lower()
    assert {
        "flyai",
        "flyai-cli",
        "fliggy",
        "feizhu",
        "flights",
        "flight-search",
        "hotels",
        "hotel-search",
        "trains",
        "train-tickets",
        "attractions",
        "poi",
        "marriott",
        "trip-planning",
        "itinerary",
        "travel-search",
        "booking",
        "cli",
    } <= set(manifest.tags)
    steps = manifest.bootstrap
    assert len(steps) == 1
    step = steps[0]
    assert step["when"] == "bin_missing:flyai"
    assert step["command"] == ["npm", "install", "-g", "@fly-ai/flyai-cli"]
    assert step["timeout"] == 600
    assert "platforms" not in step
    auth = manifest.auth
    methods = auth["methods"]
    assert len(methods) == 1
    method = methods[0]
    assert method["id"] == "api_key"
    assert method["kind"] == "fields"
    assert "apply" not in method
    assert auth.get("status") is None
    assert auth.get("logout") is None
    field = method["fields"][0]
    assert field["key"] == "api_key"
    assert field["required"] is True
    assert field["secret"] is True
    assert field["env"] == "FLYAI_API_KEY"
    assert auth["env"] == {"FLYAI_API_KEY": "{api_key}"}
    resources = manifest.resources
    assert resources["network"] == ["flyai.open.fliggy.com"]
    assert resources["network_listen"] == []
    assert resources["process_spawn"] == ["flyai", "node"]
    assert "~/.flyai/**" in resources["file_read"]
    assert "~/.flyai/**" in resources["file_write"]
    assert {
        "FLYAI_API_KEY",
        "PATH",
        "USERPROFILE",
        "APPDATA",
        "LOCALAPPDATA",
        "TEMP",
        "TMP",
        "HTTPS_PROXY",
        "NO_PROXY",
        "SSL_CERT_FILE",
        "NODE_EXTRA_CA_CERTS",
    } <= set(resources["environment"])
    skill_dir = root / "ea_tool_flyai" / "skills" / "flyai"
    assert list((root / "ea_tool_flyai" / "skills").rglob("SKILL.md")) == [skill_dir / "SKILL.md"]
    skill_text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    meta, _body = parse_yaml_frontmatter(skill_text)
    assert meta["name"] == "flyai"
    assert not meta.get("hidden")
    assert not meta.get("context")
    assert {
        "flyai",
        "flyai-cli",
        "fliggy",
        "feizhu",
        "travel-search",
        "flight-search",
        "hotel-search",
    } <= set(meta["aliases"])
    assert "when_to_use" in meta
    assert meta["metadata"]["requires"]["bins"] == ["flyai"]
    assert meta["metadata"]["cliHelp"] == "flyai --help"
    for command in (
        "flyai keyword-search",
        "flyai ai-search",
        "flyai search-flight",
        "flyai search-train",
        "flyai search-hotel",
        "flyai search-poi",
        "flyai search-marriott-hotel",
        "flyai search-marriott-package",
    ):
        assert command in skill_text
    for term in (
        "fliggy-fast-search",
        "--query",
        "--origin",
        "--destination",
        "--dep-date",
        "--journey-type",
        "--seat-class-name",
        "--dest-name",
        "--hotel-types",
        "--hotel-bed-types",
        "--city-name",
        "--poi-level",
        "--category",
        "--key-words",
        "--hotel-name",
        "--province-or-city",
        "--sort-type",
        "自然风光",
        "山湖田园",
        "温泉",
        "酒店",
        "大床房",
        "jumpUrl",
        "detailUrl",
        "mainPic",
        "picUrl",
        "systemMessage",
    ):
        assert term in skill_text
    for stale in (
        "hidden: true",
        "context: inline",
        "references/",
        "## Configuration",
        "npm i -g",
        "flyai config set",
        "trial without any API keys",
        "--hotel-brands",
        "Search flights, hotels, attractions, concerts, and travel deals with natural language.",
    ):
        assert stale not in skill_text


def test_pubmed_edirect_plugin_manifest_and_skill_are_discover_ready() -> None:
    import importlib
    import sys
    import tomllib
    from pathlib import Path

    from encre.skills.registry import parse_yaml_frontmatter

    root = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-pubmed-edirect"
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["name"] == "ea-tool-pubmed-edirect"
    assert project["project"]["version"] == "0.5.1"
    assert project["project"]["entry-points"]["ea.plugins"] == {"pubmed-edirect": "ea_tool_pubmed_edirect.plugin:create_plugin"}
    assert "scripts/*" in project["tool"]["setuptools"]["package-data"]["ea_tool_pubmed_edirect"]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    plugin_mod = importlib.import_module("ea_tool_pubmed_edirect.plugin")
    manifest = plugin_mod.create_plugin().manifest
    commands = list(plugin_mod._COMMANDS)
    assert commands == ["esearch", "efetch", "elink", "efilter", "einfo", "esummary", "epost", "xtract", "transmute", "rchive", "nquire"]
    assert manifest.name == "ea-tool-pubmed-edirect"
    assert manifest.display_name == "PubMed EDirect"
    assert manifest.version == "0.5.1"
    assert manifest.requires_bins == commands
    assert manifest.provides_skills == ["pubmed-edirect"]
    assert manifest.icon == "assets/icon.svg" and (root / "assets" / "icon.svg").is_file()
    assert "pubmed" in manifest.description.lower() and "entrez" in manifest.description.lower()
    assert {
        "pubmed",
        "pubmed-edirect",
        "edirect",
        "ncbi",
        "entrez",
        "eutils",
        "literature",
        "biomedical",
        "pmid",
        "pmc",
        "gene",
        "nuccore",
        "protein",
        "pubchem",
        "taxonomy",
        "citation",
        "cli",
    } <= set(manifest.tags)
    assert manifest.bin_probes
    assert set(manifest.bin_probes) == set(commands)
    for spec in manifest.bin_probes.values():
        assert spec["command"] == ["{bin}", "-version"]
        assert spec["pattern"] == r"(\d+(?:\.\d+)+)"
    steps = manifest.bootstrap
    assert len(steps) == 22
    for index, command in enumerate(commands):
        win_step = steps[index * 2]
        unix_step = steps[index * 2 + 1]
        assert win_step["when"] == f"bin_missing:{command}"
        assert win_step["platforms"] == ["win32"]
        assert win_step["timeout"] == 1200
        assert win_step["command"][:4] == ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass"]
        assert win_step["command"][-1].endswith("bootstrap_windows.ps1")
        assert unix_step["when"] == f"bin_missing:{command}"
        assert unix_step["platforms"] == ["linux", "darwin"]
        assert unix_step["timeout"] == 1200
        assert unix_step["command"][0] == "bash"
        assert unix_step["command"][1].endswith("bootstrap.sh")
    sh_script = (root / "ea_tool_pubmed_edirect" / "scripts" / "bootstrap.sh").read_text(encoding="utf-8")
    ps_script = (root / "ea_tool_pubmed_edirect" / "scripts" / "bootstrap_windows.ps1").read_text(encoding="utf-8")
    assert "https://ftp.ncbi.nlm.nih.gov/entrez/entrezdirect/install-edirect.sh" in sh_script
    assert "MINGW*|MSYS*|CYGWIN_NT-*" in sh_script
    assert "--ssl-no-revoke" in sh_script
    assert "--http2" in sh_script and "curl-shim" in sh_script
    assert "EDIRECT_CURL_SHIM" in sh_script
    assert "-k " not in sh_script
    assert "printf 'n\\n'" in sh_script
    assert "EDirect already installed" in sh_script
    assert "$HOME/edirect" in sh_script
    assert "bootstrap.sh" in ps_script and "esearch.cmd" in ps_script
    assert "SetEnvironmentVariable('Path'" in ps_script
    auth = manifest.auth
    assert auth.get("kind") == "cli"
    methods = {m["id"]: m for m in auth["methods"]}
    assert set(methods) == {"api_key"}
    assert methods["api_key"]["kind"] == "fields"
    fields = methods["api_key"]["fields"]
    assert len(fields) == 1
    key_field = fields[0]
    assert key_field["key"] == "api_key"
    assert key_field["required"] is True
    assert key_field["secret"] is True
    assert key_field["env"] == "NCBI_API_KEY"
    assert auth["env"] == {"NCBI_API_KEY": "{api_key}"}
    assert not auth.get("apply") and not auth.get("logout") and not auth.get("status")
    resources = manifest.resources
    assert {"eutils.ncbi.nlm.nih.gov", "www.ncbi.nlm.nih.gov", "ftp.ncbi.nlm.nih.gov", "icite.od.nih.gov"} <= set(resources["network"])
    assert resources["network_listen"] == []
    assert set(commands) <= set(resources["process_spawn"])
    assert {
        "C:/Program Files/Git/bin/bash.exe",
        "C:/Program Files/Git/usr/bin/bash.exe",
        "C:/Program Files/Git/mingw64/bin/curl.exe",
    } <= set(resources["process_spawn"])
    assert "~/edirect/**" in resources["file_read"]
    assert "~/AppData/Local/Programs/edirect/**" in resources["file_read"]
    assert "C:/Program Files/Git/**" in resources["file_read"]
    assert "~/AppData/Local/Temp/**" in resources["file_write"] and "/tmp/**" in resources["file_write"]
    assert {"NCBI_API_KEY", "PATH", "HOME", "USERPROFILE", "LOCALAPPDATA", "HTTPS_PROXY", "SSL_CERT_FILE"} <= set(resources["environment"])
    skill_dir = root / "ea_tool_pubmed_edirect" / "skills" / "pubmed-edirect"
    assert list((root / "ea_tool_pubmed_edirect" / "skills").rglob("SKILL.md")) == [skill_dir / "SKILL.md"]
    skill_text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    meta, _body = parse_yaml_frontmatter(skill_text)
    assert meta["name"] == "pubmed-edirect"
    assert not meta.get("hidden")
    assert not meta.get("context")
    assert {"pubmed-edirect", "pubmed", "edirect", "ncbi", "entrez", "eutils", "literature-search"} <= set(meta["aliases"])
    assert "when_to_use" in meta
    assert meta["metadata"]["requires"]["bins"] == commands
    assert meta["metadata"]["cliHelp"] == "esearch -help"
    for command in (
        "esearch -db pubmed",
        "efetch -db pubmed",
        "esearch -db nuccore",
        "efetch -db protein",
        "esearch -db gene",
        "efetch -db taxonomy",
        "elink -target gene",
        "elink -target protein",
        "efilter -organism rodents -source refseq",
        "einfo -db pubmed",
        "esummary -db",
        "epost -db pubmed",
        "xtract -pattern DocumentSummary",
        "xtract -pattern PubmedArticle",
        "transmute -cds2prot",
        "nquire -get",
        "rchive -help",
    ):
        assert command in skill_text
    for term in (
        "does not accept `-retmax` or `-retstart`",
        "efetch -format docsum -start 1 -stop 20",
        "-start",
        "-stop",
        "-sort",
        "-mindate",
        "-maxdate",
        "-datetype",
        "-format docsum",
        "-format xml",
        "-format abstract",
        "-format medline",
        "-format fasta",
        "-format gbc",
        "-related",
        "-cited",
        "-cites",
        "-cmd",
        "-element",
        "-pattern",
        "NCBI_API_KEY",
        "ENTREZ_DIRECT",
        "PMID",
        "PMCID",
    ):
        assert term in skill_text
    for stale in (
        "hidden: true",
        "context: inline",
        "INSTALL.md",
        "BASICS.md",
        "ADVANCED.md",
        "EXAMPLES.md",
        "REFERENCE.md",
        "OPENCLAW_INTEGRATION.md",
        "Security Advisory",
        "manually install",
        "exec capability",
        "json2xml",
        "-copy",
    ):
        assert stale not in skill_text
    readme = (root / "README.md").read_text(encoding="utf-8")
    for stale in ("Security advisory", "manual install", "reviewed before execution"):
        assert stale not in readme
