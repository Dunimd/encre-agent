# Harness Runtime Benchmarks

Reproducible micro-benchmarks for the runtime hot paths. CI runs these on
every push and records the machine-readable artifact; use them to catch
performance regressions before they ship.

## Run

```bash
python benchmarks/bench_runtime.py                # human-readable table
python benchmarks/bench_runtime.py --json out.json
python benchmarks/bench_runtime.py --compare A.json B.json
python benchmarks/bench_runtime.py --check     # CI threshold gate (exit 1 on regression)
```

The `--check` gate fails closed: a missing, skipped or errored benchmark is a
failure, and values must stay within the generous regression bounds in
`THRESHOLDS` (`import_cold`/`import_leaf` <= 2 s, `ledger_append` >= 1 000
ops/s, `tokens_est` >= 500 ops/s, `session_roundtrip` save/load <= 5 000 ms).
The JSON record includes a `gate` section (`enabled`, `passed`, `failures`,
`thresholds`).

## What is measured

| Benchmark | What it exercises |
|---|---|
| `import_cold` | Cold `import encre` in a fresh interpreter (lazy-loading table) |
| `import_leaf` | Import of one leaf module (submodule-table path) |
| `ledger_append` | Append throughput of the event ledger (Rust-accelerated, batch flush) |
| `tokens_est` | Token estimation throughput (Rust `token_batch`, char/4 fallback path) |
| `session_roundtrip` | Session save + load latency |

## Sample record

Machine: Windows 11, Python 3.13, 2026-12-25 (`bench_runtime.py` unmodified):

```
import_cold        0.0104 s
import_leaf        0.0587 s
ledger_append      203365.3 ops/s
tokens_est         30866.2 ops/s
session_roundtrip  {'save': 489.08, 'load': 0.39} ms
```

When quoting numbers publicly, always state Python version, OS, and the
commit hash, and prefer the `--json` record over copy-pasted console
output. The CI artifact (`bench-<run>.json`) is the canonical source.

---

# External Benchmark Pipelines (SWE-bench / Terminal-Bench) — SPEC J.5

External real-task benchmark rollouts for the Encre agent loop live in
`harness/benchmarks/swebench_runner.py` and
`harness/benchmarks/terminal_bench_agent.py`. Both run the **real**
`EncreSDK` loop and tool chain; `--fixture-mode` swaps only the model backend
for `ScriptedBackend` so CI can verify the end-to-end plumbing offline.

## Honesty / non-fabrication rules (non-negotiable)

* **Fixture output is never a benchmark score.** `--fixture-mode` (aliases
  `--offline`, `--scripted`) writes `execution_mode: "fixture"`,
  `fixture_mode: true`, and an explicit `note` in `manifest.json` stating the
  output is pipeline verification only. Console output says the same.
* **Fail-closed without isolation opt-in.** `swebench_runner` refuses to run
  (exit code `2`, no predictions written) unless at least one of `--docker`
  (with `docker` binary on PATH), `--local-allow`, or `--fixture-mode` is given.
  If `--docker` is passed but Docker is absent, it fails closed unless
  `--local-allow` is explicitly passed too.
* **Real API keys come only from environment variables** (`OPENAI_API_KEY`,
  `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY`/`GEMINI_API_KEY`, or `ENCRE_API_KEY`;
  optional `OPENAI_BASE_URL` / `ANTHROPIC_BASE_URL` / `ENCRE_BASE_URL`). Keys are
  never printed or placed on command lines; Docker receives them via `-e NAME`
  name-only forwarding. Missing keys in real mode fail closed with exit code
  `2` and point to `--fixture-mode` for explicit offline checks.
* **Gold patches are never applied.** Neither dataset `patch` (gold solution)
  nor `test_patch` is applied during agent rollout. Patches come only from
  `git diff` in the instance workspace after `EncreSDK` runs.
* **No cherry-picking failures.** A timed-out or crashed instance stays in
  `predictions.jsonl` (empty or partial `patch`) and in `manifest.json`
  `results` with `error` set. The runner never drops failed instances or
  invents `tokens_used` (`tokens_used` is `null` when the backend does not
  report token usage).

## SWE-bench rollout usage

```bash
# 1. Offline pipeline verification (no network, no API key, NOT a score)
python harness/benchmarks/swebench_runner.py \
  --fixture-mode \
  --output out/swe-fixture/predictions.jsonl \
  --manifest out/swe-fixture/manifest.json

# 2. Real rollout in Docker containers (requires docker on PATH + API key env)
export OPENAI_API_KEY=...   # or ANTHROPIC_API_KEY
python harness/benchmarks/swebench_runner.py \
  --dataset swebench_verified.jsonl \
  --model gpt-4o \
  --docker \
  --limit 25 \
  --timeout 1200 \
  --output out/swe/predictions.jsonl \
  --manifest out/swe/manifest.json

# 3. Explicit non-Docker local run (labelled local-temp-no-docker)
python harness/benchmarks/swebench_runner.py \
  --dataset swebench_verified.jsonl --model claude-sonnet-4-5 \
  --local-allow --limit 5 --output out/swe-local/predictions.jsonl
```

Dataset input accepts JSONL (`instance_id`, `repo`, `base_commit`,
`problem_statement`, optional `hints_text`) or JSON arrays / datasets-server
`rows` payloads, from a local path or `http(s)://` URL. With `--fixture-mode`,
`--dataset` is optional (defaults to two built-in `calc.py` fixture instances).

Each `predictions.jsonl` line has exactly the SWE-bench schema:

```json
{"instance_id": "...", "model_name_or_path": "<--model>", "patch": "diff --git ..."}
```

`manifest.json` records: `benchmark`, `model`, `backend_type`, `git_sha`,
`budget` (`max_turns`, `max_tokens`, `timeout_s`, `temperature`), `seed`,
`timestamp`, `instance_count`, `instance_ids` (complete selected subset
list), `selected_count`, `dataset`, `execution_mode`, `fixture_mode`,
`isolation`, `elapsed_s`, and `results` (`instance_id`, `duration_s`,
`patch_nonempty`, `tokens_used`, `error`).

Official resolve-rate evaluation must use the **official SWE-bench harness**
in Docker against our `predictions.jsonl` — never `patch_nonempty` counts:

```bash
python -m swebench.harness.run_evaluation \
  --dataset_name princeton-nlp/SWE-bench_Verified \
  --predictions_path out/swe/predictions.jsonl \
  --max_workers 4 --run_id encre-<git_sha>-<seed>
```

## Terminal-Bench / Harbor external agent usage

```bash
# Offline fixture mode: writes answer.txt ("42") in --workdir + trajectory
python harness/benchmarks/terminal_bench_agent.py \
  --fixture-mode \
  --workdir out/tb-fixture/work \
  --output out/tb-fixture/trajectory.json

# Real run inside a container with Encre installed (see module docstring)
python /opt/encre/harness/benchmarks/terminal_bench_agent.py \
  --instruction "<task instruction>" \
  --workdir /app \
  --output /logs/encre-trajectory.json \
  --model "$ENCRE_BENCHMARK_MODEL" \
  --timeout 900
```

Class interface (`benchmarks.terminal_bench_agent.EncreTerminalBenchAgent`):
`name()` -> `"encre"`, `version()` -> `"0.5.1"`, async `run(instruction, *,
workdir=..., output=..., timeout=...)` -> exit code `0` (loop finished normally)
/ non-zero (crash, timeout, or fail-closed refusal), and async
`perform_task(instruction, session=None, logging_dir=None)` for Terminal-Bench's
`BaseAgent` calling convention. Trajectories contain every message text delta,
tool call start/delta/end, tool result, finish reason, usage and final summary.

For **official Terminal-Bench leaderboard submissions**, run through the
official Harbor / Terminal-Bench evaluator (`tb run` / Harbor CLI) with a
pinned `tb_version` and Docker-isolated task environments, where Harbor
evaluates the container post-run state with the task's own tests. A standalone
rollout of `terminal_bench_agent.py` produces trajectories, not leaderboard
points.

## GitHub Actions workflow

`.github/workflows/benchmark-core.yml` (`workflow_dispatch` only,
`permissions: contents: read`) runs on `ubuntu-latest`:

* `fixture_mode=true`: offline fixture pipeline for the chosen `benchmark`
  (`swebench` or `terminal-bench`), zero secrets required.
* `fixture_mode=false`: real runner with `OPENAI_API_KEY` /
  `ANTHROPIC_API_KEY` injected only into step `env` from GitHub secrets
  (never echoed); SWE-bench uses `--docker` (Docker is preinstalled on
  `ubuntu-latest`), honoring `model`, `swe_limit`, and `instance_ids`.
* Uploads `predictions.jsonl`, `manifest.json`, `trajectory.json`, and
  `run-info.json` via `actions/upload-artifact@v4` with `if: always()`.

## 同模型对照协议（Same-Model Controlled Comparison Protocol）

Any benchmark number claimed for Encre — internal comparison or external
publication — must follow **all** of the following controls and publish its
raw artifacts.

### 1. Fixed underlying model and sampling parameters

* Pin **exact provider + exact model id / dated snapshot** (e.g.
  `openai/gpt-4o-2024-08-06`, not a moving alias when comparing across time)
  and the same `backend_type` / wire protocol.
* Pin sampling parameters: runners set `temperature = 0.0` via
  `backend.sampling_overrides` (recorded in `manifest.json` `budget` /
  trajectory `budget`). Record `max_tokens` and any provider-side defaults
  explicitly; do not mix reasoning-effort/thinking settings across arms.
* Never mix models, providers, API relays, or fallback models within one
  reported aggregate.

### 2. Fixed harness and evaluator version

* Pin the Encre repository **`git_sha`** (recorded automatically as `git_sha`
  in `manifest.json` via `git rev-parse HEAD`); working tree must be clean or
  the uncommitted diff hash must be attached.
* Pin benchmark version / dataset split: exact SWE-bench split + commit/tag
  (e.g. `SWE-bench Verified` with dataset revision hash), exact Terminal-Bench
  `tb_version`, and pinned Docker base images / evaluator versions.
* Record prompt templates / system instructions and tool surface (any change
  to prompts, tools, or context budget is a different harness arm and must be
  labelled as such).

### 3. Fixed budget, subset, and seed

* Identical **budget** across compared arms: `max_turns`, `max_tokens` per
  response, per-instance `--timeout`, per-tool timeouts, and total token
  budget. Report the budget block verbatim from `manifest.json`.
* Identical **benchmark subset** and **selection rule**:
  * Full-suite runs report the complete split.
  * Any `--limit N` run must state `N` and the deterministic ordering rule.
  * Any `--instance-ids` run is a **subset run**: it must be labelled as a
    subset and **must publish the complete subset instance ID list**
    (automatically recorded in `manifest.json` `instance_ids` and `results`).
  * Never compare a subset number against a full-suite leaderboard number.
* Pin and record **`seed`** (in `manifest.json` `seed` and `run-info.json`).

### 4. Mandatory artifacts per report

Every reported number must be accompanied by downloadable artifacts:

* `manifest.json` — harness `git_sha`, `model`, `backend_type`, `budget`,
  `seed`, `timestamp`, `execution_mode` / `isolation` / `fixture_mode`,
  complete `instance_ids` subset list, and per-instance `duration_s`,
  `patch_nonempty`, `tokens_used`, `error`.
* Raw `predictions.jsonl` (SWE-bench) and/or raw trajectories
  (`trajectory.json` / `.jsonl`) (Terminal-Bench), plus the **official
  evaluator's raw output logs / JSON** when claiming resolve/pass rates.
* Never report only summary numbers without raw predictions/trajectories.

### 5. Failure inclusion, statistics, variance, and cost

* **No selective exclusion of failed instances.** Timeouts, API errors, empty
  patches, and agent crashes remain in the denominator of resolve/pass rates
  (or are reported both ways with the strict all-attempted rate first and the
  exact exclusion list disclosed).
* **Multi-seed variance:** run **at least 3 seeds** (e.g. `seed = 0, 1, 2`) on
  identical model/budget/subset; report **mean resolve/pass rate + sample
  variance (or std) across seeds**, plus min/max, rather than a single best
  run. Do not pick the best seed.
* **Token cost and wall-clock:** report total tokens consumed and total
  wall-clock time (sum of `duration_s` and parallelized real elapsed time),
  alongside mean per-instance `duration_s` and per-instance token cost. When
  `tokens_used` is `null` for some instances, report **how many instances
  lacked token telemetry** — never estimate missing tokens and present them
  as measured.

### 6. Online leaderboard claims

* External online scores (**SWE-bench Verified official leaderboard** and
  **Terminal-Bench official leaderboard**) require real paid model API calls,
  official Docker-isolated environments, and official evaluators:
  SWE-bench's `run_evaluation` on `predictions.jsonl` for Verified, and
  Harbor / `tb` evaluation in official task containers for Terminal-Bench.
* **Local `--local-allow` runs, `--fixture-mode` runs, and non-empty patch
  counts are NOT online leaderboard scores.**
* Until an online rollout **and** its official evaluation have actually been
  executed and verified with artifacts on disk, **no online leaderboard
  score may be stated or implied**. Currently this repository's pipeline has
  produced offline fixture / local verification results only, and claims no
  SWE-bench or Terminal-Bench online leaderboard score.
