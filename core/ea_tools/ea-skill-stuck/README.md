# Stuck

Self-diagnosis for stuck or looping agents — detect patterns, identify the root cause, and apply recovery strategies.

## What it does

A four-step self-diagnosis for an agent stuck in an unproductive cycle:

1. **Pattern detection** — classify the loop: repetitive action loop, fix-revert cycle, escalating scope, error-silence-error, analysis paralysis, or dependency deadlock.
2. **Root cause diagnosis** — identify what is actually driving the cycle (missing information, wrong mental model, tool limitation, ambiguous instructions, environment issue, algorithmic stuck, attention drift).
3. **Recovery strategy** — apply a concrete escape strategy: pivot approach, narrow scope, seek clarification, brute-force simplification, or external reference.
4. **Self-correction commitment** — set explicit success criteria and escalate if the strategy has not worked after 5 iterations.

## How to use

Trigger when the agent appears to be looping, repeating itself, or failing to make progress. If no context is provided, assume the current conversation. Detect the pattern, diagnose the cause, recommend the escape strategy, and commit to measurable success criteria.

## Configuration

None required. Pairs with the agent's `memory_search`, `grep`, `file_read`, `terminal`, and `agent` tools.

## Requirements

Bundled with Encre Agent; no extra setup, no CLI, no package install.
