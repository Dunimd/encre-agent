# `harness/encre/improve/eval/benchmark_suite.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.improve.eval` |
| Size | 350 lines |
| Tag | — |
| `__all__` | — |
| Source | [benchmark_suite.py](../../../../harness/encre/improve/eval/benchmark_suite.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `normalize_task` | function | `def normalize_task(task: dict[str, Any]) -> dict[str, Any]` | Return a normalized benchmark task dictionary. | PUBLIC |
| `score_task_output` | function | `def score_task_output(task: dict[str, Any], text: str) -> dict[str, Any]` | Score output using simple token expectations. | PUBLIC |
| `classify_benchmark_result` | function | `def classify_benchmark_result(task: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]` | Assign a primary failure bucket to a benchmark result. | PUBLIC |
| `summarize_benchmark_results` | function | `def summarize_benchmark_results(results: list[dict[str, Any]]) -> dict[str, Any]` | Aggregate benchmark results into a report-friendly summary. | PUBLIC |
| `analyze_benchmark_results` | function | `def analyze_benchmark_results(results: list[dict[str, Any]], top_n: int=5) -> dict[str, Any]` | Generate actionable analysis from benchmark results. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `normalize_task` | `def normalize_task(task: dict[str, Any]) -> dict[str, Any]` | Return a normalized benchmark task dictionary. | PUBLIC |
| `score_task_output` | `def score_task_output(task: dict[str, Any], text: str) -> dict[str, Any]` | Score output using simple token expectations. | PUBLIC |
| `classify_benchmark_result` | `def classify_benchmark_result(task: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]` | Assign a primary failure bucket to a benchmark result. | PUBLIC |
| `summarize_benchmark_results` | `def summarize_benchmark_results(results: list[dict[str, Any]]) -> dict[str, Any]` | Aggregate benchmark results into a report-friendly summary. | PUBLIC |
| `analyze_benchmark_results` | `def analyze_benchmark_results(results: list[dict[str, Any]], top_n: int=5) -> dict[str, Any]` | Generate actionable analysis from benchmark results. | PUBLIC |
