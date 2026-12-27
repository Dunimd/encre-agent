# Composition Patterns

Improves React component architecture by configuring behavior through composition rather than growing prop lists.

## What it does

This skill enforces the principle that **every boolean prop doubles a component's behavior matrix**, so configuration should come from composition instead. It provides 7 rule files under `rules/`, covering:

- **Compound components** — parent/child components sharing implicit state.
- **Lifted state** — hoisting state to where it can be shared without prop drilling.
- **Children instead of render props** — passing JSX as `children` to avoid render-prop chains.

Fix priority is explicitly ordered: **Component Architecture (HIGH)** first, then **State (MEDIUM)**, then **Implementation (MEDIUM)**.

## How to use

Trigger when refactoring or reviewing React components with growing prop lists or boolean flag explosions. Read the relevant rule file, apply the composition pattern, and re-check the behavior matrix.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; no extra setup.
