# AGENTS — Component Reference (one directory per topic, one file per source file)

Agent-facing reference for **Encre Agent**. Every source file has its own Markdown page under
the matching category directory, listing its classes, fields, methods, signatures, functions,
constants, and whether each symbol is **EXPOSED**, **PUBLIC**, or **INTERNAL**.

> Source of truth is the code. If a page disagrees with the tree, fix the page in the same
> change (matrix: [`70-conventions/README.md`](70-conventions/README.md)).

## Reading order

1. `00-overview/README.md` — product, boundaries, entry points, commands, versions.
2. The category directory for your component.
3. Inside it: `README.md` (overview) -> `_modules.md` (file index) -> `<module>.md` (the file).
4. Confirm against the source link at the top of each page.

## Directory map

```text
AGENTS/
├── README.md                  # this file
├── 00-overview/               # repo map, data/config, entry points
├── 10-native/                 # Rust crates + PyO3 bindings
│   ├── README.md
│   ├── encre-core/            # one .md per .rs module (+ _modules.md)
│   └── encre-py/
├── 20-harness/                # harness/encre (one .md per .py)
│   ├── README.md
│   ├── _root/                 # harness/encre/*.py
│   ├── loop/, backends/, tools/, plugins/, memdir/, modes/, ...
├── 30-gateway/                # core/encre_agent (one .md per .py)
│   ├── README.md
│   ├── _root/                 # core/encre_agent/*.py
│   ├── server/, protocol/, transport/, gateway/, channels/, settings_manager/
├── 40-desktop/                # desktop (one .md per .ts)
│   ├── README.md
│   ├── main/                  # main.ts, preload.ts, build.js
│   └── renderer/              # mirrors renderer/src/<folder>/<file>.md
├── 50-plugins/                # SDK, CLI, registry, 182 bundled packages
│   ├── README.md
│   ├── cli/, sdk/, registry/
│   └── packages/              # one .md per ea-* package
├── 60-build-ci/README.md      # build.py pipeline, CI, release
└── 70-conventions/            # conventions, doc-sync matrix, visibility, governance
```

Every directory that holds generated pages also has `_modules.md`, a table of its files with a
one-line purpose. Start there when you do not know a file name.

## Visibility legend

| Label | Meaning | May be used by |
|---|---|---|
| **EXPOSED** | Cross-boundary contract: `encre.pluginapi`, `_native` pyfunctions, WS `Client*`/`encode_*` messages, IPC channels, `preload` API, plugin SDK exports, `create_plugin` | Third parties, other processes, plugins |
| **PUBLIC** | Importable by other components; stable enough to depend on | Other Encre components |
| **INTERNAL** | Leading `_`, or package-private helper; implementation detail | Same module/package only |

Full rules and per-category exceptions: [`70-conventions/visibility.md`](70-conventions/visibility.md).

## Find something fast

```powershell
# Which file defines symbol X?
rg -l "class X|def X|export (class|function|const) X" harness core desktop sdk cli

# Look up the generated page for a file
ls AGENTS/20-harness/loop/runner.md

# List files in a package
Get-Content AGENTS/20-harness/backends/_modules.md

# All exposed plugin API surfaces
Get-ChildItem AGENTS/20-harness/pluginapi -Filter *.md
```

## Stats

| Category | Pages |
|---|---|
| `10-native` | per Rust module + crate index |
| `20-harness` | per Python module (root + 41 packages) |
| `30-gateway` | per Python module (root + 9 packages) |
| `40-desktop` | per TypeScript file in main/preload/renderer |
| `50-plugins` | per SDK/CLI/registry file + 182 plugin packages |
| `60-build-ci`, `70-conventions`, `00-overview` | curated (hand-written) |

## Non-negotiable

Any change that adds, removes, renames, or changes the purpose/parameters of a class, module,
function, IPC channel, route, WS message, event, config key, CLI command, or plugin field must
update the matching page here in the same change. Matrix:
[`70-conventions/README.md`](70-conventions/README.md).

**Never stack features.** A better implementation must fully replace the old one: migrate every
call site, delete the old code/route/flag/alias/shim, and leave zero residue. Protocol:
[`70-conventions/migration.md`](70-conventions/migration.md).
