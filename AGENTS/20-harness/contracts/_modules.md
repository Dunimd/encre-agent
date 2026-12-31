# contracts — module index

| File | Purpose |
|---|---|
| [__init__.md](__init__.md) | Stable contracts shared by the kernel, features, and embedders. |
| [decisions.md](decisions.md) | Canonical policy decision contract -- the single permission decision model. |
| [delegation.md](delegation.md) | Delegation contracts: the data the kernel hands to the delegation engine. |
| [events.md](events.md) | Canonical, versioned event envelope. |
| [evolution.md](evolution.md) | Self-evolution contracts: signals, claims, budgets and reports. |
| [gateway.md](gateway.md) | Connector contract shared by the harness and the product layer. |
| [ports.md](ports.md) | Kernel ports: the only seam the turn engine may depend on. |
| [storage.md](storage.md) | Storage contract: the shape of one listed store entry. |
| [tools.md](tools.md) | Versioned tool specification (ToolSpec v1). |
| [version.md](version.md) | Version constants for the harness contracts. |
| [evolution_lookup.md](evolution_lookup.md) | Provider hook for locating the shared evolution engine without layering cycles. |
| [host_extensions.md](host_extensions.md) | Host extension registry shared by the host layer and plugin SDK. |
| [host_hooks.md](host_hooks.md) | Generic capability hook registry a host layer fills (session briefs, tool policy, self-run brief, control surface, manage actions). |
| [spans.md](spans.md) | Event-driven domain span handle (SPEC I.1). |
