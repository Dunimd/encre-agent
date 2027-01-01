# delegation — module index

| File | Purpose |
|---|---|
| [__init__.md](__init__.md) | Delegation package: the single engine behind ``DelegationPort``. |
| [engine.md](engine.md) | 1 classes, 1 functions |
| [bundle.md](bundle.md) | External agent CLI mechanism (argv spawn, minimal environment, process-tree kill) driven by `DelegationEngine` for `DelegationKind.EXTERNAL_CLI` requests. |
| [a2a_provider.md](a2a_provider.md) | A2A subagent provider for `DelegationKind.PROVIDER` requests. |
| [acp_provider.md](acp_provider.md) | ACP subagent provider over stdio JSON-RPC for `DelegationKind.PROVIDER` requests. |
| [orchestration.md](orchestration.md) | Composition bridge from loop/agent to team orchestration helpers. |
| [dialogue.md](dialogue.md) | Peer dialogue runtime. |
| [dialogue_consts.md](dialogue_consts.md) | Peer dialogue shared constants. |
| [dialogue_tools.md](dialogue_tools.md) | Peer dialogue tool definitions. |
