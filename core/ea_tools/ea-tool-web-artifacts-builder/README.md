# Web Artifacts Builder

Builds complex interactive HTML artifacts as a single self-contained bundle using React 18 + TypeScript + Vite + Tailwind + shadcn/ui on Radix.

## What it does

A skill that scaffolds and bundles stateful single-file web artifacts. It sets up the toolchain, then bundles the project with Parcel + `html-inline` into one self-contained `bundle.html`:

- **`init-artifact.sh`** — extracts the bundled shadcn components archive and installs the toolchain.
- **`bundle-artifact.sh`** — installs Parcel, builds without a source map, and inlines everything into a single HTML file.
- The project must have an `index.html` at its root, or bundling fails.

## How to use

Trigger it for stateful apps, multi-view dashboards, editors, calculators, planners, and data viewers that need to ship as one portable HTML file. For a plain static page or a single chart, write the HTML directly — no build needed. Both scripts require a terminal with Node 18+ and npm.

## Configuration

None required beyond Node 18+ and npm.

## Requirements

Bundled with Encre Agent; requires Node 18+ and npm available via the terminal tool.
