# React Composition Patterns

Composition rules for React components that grow without breaking. Each rule
file under `rules/` has the same shape: why the rule matters, an incorrect
example with an explanation, a correct example with an explanation, and extra
context.

## Layout

- `SKILL.md` - Entry point: when to apply, rule summary, workflow, pitfalls.
- `rules/` - One file per rule, grouped by filename prefix:
  - `architecture-*` - Component architecture (HIGH priority)
    - `architecture-avoid-boolean-props.md`
    - `architecture-compound-components.md`
  - `state-*` - State management (MEDIUM priority)
    - `state-decouple-implementation.md`
    - `state-context-interface.md`
    - `state-lift-state.md`
  - `patterns-*` - Implementation patterns (MEDIUM priority)
    - `patterns-explicit-variants.md`
    - `patterns-children-over-render-props.md`

## Core Principles

1. **Composition over configuration** — Instead of adding props, let consumers
   compose
2. **Lift your state** — State in providers, not trapped in components
3. **Compose your internals** — Subcomponents access context, not props
4. **Explicit variants** — Create ThreadComposer, EditComposer, not Composer
   with isThread

## Impact Levels

- `CRITICAL` - Foundational patterns, prevents unmaintainable code
- `HIGH` - Significant maintainability improvements
- `MEDIUM` - Good practices for cleaner code
