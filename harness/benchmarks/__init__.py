"""External benchmark runners for Encre (SWE-bench and Terminal-Bench).

This package is intentionally independent of the core loop.  Submodules are
imported lazily (e.g. ``python -m benchmarks.swebench_runner`` or directly via
``python harness/benchmarks/swebench_runner.py``).
"""

__all__ = ["swebench_runner", "terminal_bench_agent"]
