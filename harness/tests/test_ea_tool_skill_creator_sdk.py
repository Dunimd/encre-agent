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

"""SDK-only checks and CLI smoke tests for the bundled ``ea-tool-skill-creator`` plugin."""


import json
import subprocess
import sys
import zipfile
from pathlib import Path

from encre.plugins import sdk_guard

_PLUGIN_DIR = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-skill-creator"
_PACKAGE_DIR = _PLUGIN_DIR / "ea_tool_skill_creator"
_SKILL_DIR = _PACKAGE_DIR / "skills" / "skill-creator"
_SCRIPTS_DIR = _SKILL_DIR / "scripts"


def _run(script: Path, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=str(cwd or _SKILL_DIR),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )


def _load_plugin():
    if str(_PLUGIN_DIR) not in sys.path:
        sys.path.insert(0, str(_PLUGIN_DIR))
    import ea_tool_skill_creator.plugin as plugin

    return plugin


def test_skill_creator_is_sdk_only() -> None:
    modules = sorted(_PACKAGE_DIR.rglob("*.py"))
    assert modules
    for path in modules:
        assert sdk_guard.scan_source(path, strict=True) == [], path
    assert not (_SCRIPTS_DIR / "run_eval.py").exists()
    assert not (_SCRIPTS_DIR / "run_loop.py").exists()
    assert not (_SCRIPTS_DIR / "improve_description.py").exists()
    assert not (_SKILL_DIR / "references" / "excerpt.md").exists()
    skill_text = (_SKILL_DIR / "SKILL.md").read_text(encoding="utf-8").lower()
    assert "claude" not in skill_text
    assert "cowork" not in skill_text


def test_skill_creator_manifest_and_skill() -> None:
    plugin = _load_plugin()
    plugin_obj = plugin.create_plugin()
    manifest = plugin_obj.manifest
    assert manifest.name == "ea-tool-skill-creator"
    assert manifest.version == "0.5.1"
    assert manifest.tier == "system-default"
    assert list(manifest.provides_skills) == ["skill-creator"]
    assert list(manifest.provides_tools) == []
    # The bundled skill itself must pass the package validator.
    proc = _run(_SCRIPTS_DIR / "quick_validate.py", str(_SKILL_DIR))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "valid" in proc.stdout.lower()


def test_quick_validate_accepts_encre_fields_and_rejects_bad_name(tmp_path: Path) -> None:
    good = tmp_path / "good-skill"
    good.mkdir()
    (good / "SKILL.md").write_text(
        "---\nname: good-skill\ndescription: Does good things.\n"
        "when_to_use: When the user asks for good things.\n"
        "allowed-tools: Read Write\n---\n\n# Good\n",
        encoding="utf-8",
    )
    proc = _run(_SCRIPTS_DIR / "quick_validate.py", str(good))
    assert proc.returncode == 0, proc.stdout + proc.stderr

    bad = tmp_path / "Bad_Skill"
    bad.mkdir()
    (bad / "SKILL.md").write_text("---\nname: Bad_Skill\ndescription: no\n---\n", encoding="utf-8")
    proc = _run(_SCRIPTS_DIR / "quick_validate.py", str(bad))
    assert proc.returncode == 1
    assert "kebab-case" in proc.stdout


def test_package_skill_creates_installable_zip(tmp_path: Path) -> None:
    skill = tmp_path / "demo-skill"
    (skill / "evals").mkdir(parents=True)
    (skill / "scripts").mkdir()
    (skill / "SKILL.md").write_text(
        "---\nname: demo-skill\ndescription: Demo skill for tests.\n---\n\n# Demo\n",
        encoding="utf-8",
    )
    (skill / "evals" / "evals.json").write_text("{}", encoding="utf-8")
    (skill / "scripts" / "helper.py").write_text("print('ok')\n", encoding="utf-8")
    out = tmp_path / "dist"
    proc = _run(_SCRIPTS_DIR / "package_skill.py", str(skill), str(out))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    archive = out / "demo-skill.skill"
    assert archive.is_file()
    with zipfile.ZipFile(archive) as zf:
        names = set(zf.namelist())
    assert "demo-skill/SKILL.md" in names
    assert "demo-skill/scripts/helper.py" in names
    assert not any(n.startswith("demo-skill/evals/") for n in names)


def test_eval_viewer_review_and_benchmark_scripts(tmp_path: Path) -> None:
    workspace = tmp_path / "iteration-1"
    run_dir = workspace / "eval-1" / "with_skill" / "run-1"
    (run_dir / "outputs").mkdir(parents=True)
    (run_dir / "eval_metadata.json").write_text(
        json.dumps({"eval_id": 1, "prompt": "make a report"}),
        encoding="utf-8",
    )
    (run_dir / "outputs" / "result.md").write_text("# Result\nAll good.\n", encoding="utf-8")
    (run_dir / "grading.json").write_text(
        json.dumps(
            {
                "summary": {"pass_rate": 1.0, "passed": 1, "failed": 0, "total": 1},
                "expectations": [{"text": "report exists", "passed": True, "evidence": "result.md"}],
            }
        ),
        encoding="utf-8",
    )

    static_html = tmp_path / "review.html"
    proc = _run(
        _SKILL_DIR / "eval-viewer" / "generate_review.py",
        str(workspace),
        "--static",
        str(static_html),
        "--skill-name",
        "demo-skill",
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    html = static_html.read_text(encoding="utf-8")
    assert "EMBEDDED_DATA" in html and "make a report" in html

    proc = _run(_SCRIPTS_DIR / "aggregate_benchmark.py", str(workspace))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    bench_md = (workspace / "benchmark.md").read_text(encoding="utf-8")
    assert "Skill Benchmark" in bench_md
    assert "±" in bench_md
    assert "卤" not in bench_md


def test_generate_report_renders_iteration_html(tmp_path: Path) -> None:
    results = {
        "original_description": "old desc",
        "best_description": "new desc",
        "best_score": "1/1",
        "iterations_run": 1,
        "holdout": 0.0,
        "train_size": 1,
        "test_size": 0,
        "history": [
            {
                "iteration": 1,
                "description": "new desc",
                "train_passed": 1,
                "train_total": 1,
                "train_results": [
                    {
                        "query": "make a report",
                        "should_trigger": True,
                        "triggers": 1,
                        "runs": 1,
                        "pass": True,
                    }
                ],
            }
        ],
    }
    inp = tmp_path / "results.json"
    inp.write_text(json.dumps(results), encoding="utf-8")
    out = tmp_path / "report.html"
    proc = _run(_SCRIPTS_DIR / "generate_report.py", str(inp), "-o", str(out))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    html = out.read_text(encoding="utf-8")
    assert "new desc" in html and "make a report" in html
