# Encre Benchmarks

This directory contains a minimal benchmark harness for measuring real-agent task execution quality over time.

## Files

- `runner.py`: executes a JSON task suite against an `EncreAgent`
- `sample_tasks.json`: small starter suite for local validation

## Usage

```powershell
python backend/benchmarks/runner.py `
  --tasks backend/benchmarks/sample_tasks.json `
  --output backend/benchmarks/results.json `
  --model your-model-id `
  --backend openai `
  --workspace D:\encre
```

## Output

The runner writes a JSON report with:

- per-task duration
- finish reason
- final assistant text
- tool call count
- turn count
- final task stage
- stuck event count
- delegation count
- artifact count
- outcome verification result (`verification`: command, exit code, pass/fail)

### Outcome-based grading

Tasks are graded on real post-run evidence, not on how the answer is phrased:

```json
{
  "id": "example-fix-test",
  "prompt": "...",
  "verify": {
    "cmd": ["python", "-m", "pytest", "tests/test_fix.py", "-q"],
    "cwd": ".",
    "timeout_seconds": 120,
    "expected_exit_code": 0,
    "stdout_contains": ["1 passed"]
  }
}
```

`verify` is authoritative: `success` requires the command's exit code to match
`expected_exit_code` (default 0) and every `stdout_contains` token to appear in
stdout. `expected_files` (artifacts on disk) and `must_include` (text tokens,
secondary only) still work and compose as a conjunction with `verify`. A
malformed or unstartable verifier fails the task rather than passing silently.
