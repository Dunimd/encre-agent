# Vue

Builds Vue 3 applications with the Composition API, correct reactivity patterns, and production-ready components.

## What it does

Composition-first structure with reactivity that actually tracks and performance that does not degrade as the app grows:

- **Composition API philosophy** — `<script setup>`, refs, and composables.
- **Reactivity traps** — `ref` vs `reactive`, shallow, readonly, raw; watch vs computed.
- **Props, emits, v-model** — correct component contracts.
- **Composables** — designing reusable logic.
- **Lifecycle traps** — side effects (fetch, log, scroll, persist) placed in `watch`/lifecycle correctly.

## How to use

Trigger for Vue component design, composables, state management, and performance tuning. Read the full reference set before deep work: `reactivity.md` (ref vs reactive, shallow, readonly, raw), `components.md` (props, emits, slots, dynamic/async components, Teleport), `composables.md` (reusable logic), `performance.md` (render, list, build).

## Configuration

None required; verification runs the project's own Node.js/Vite toolchain (`npm run build` via the `bash` tool).

## Requirements

Bundled with Encre Agent; no extra setup, no CLI bootstrap (`requires_bins`/`bootstrap` not declared). Node.js/npm are not bundled — build and dev-server checks use the project's existing toolchain.
