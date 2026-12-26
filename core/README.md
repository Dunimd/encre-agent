# Encre Agent

Flagship product layer built on the [`encre-harness`](../harness) agent
base: wire protocol, transports, and gateway platform adapters.

- **Wire protocol** — versioned agent event stream between the runtime and
  any UI (version handshake on session start).
- **Transports** — headless JSONL, desktop, and gateway surfaces.
- **Gateway** — adapters for 10+ chat platforms (WeCom, DingTalk, Feishu,
  Telegram, Discord, Slack, Google Chat, and more).

Package: `encre-agent` (depends on `encre-harness==0.5.1`).

```bash
pip install encre-agent
```

License: Apache-2.0. See the harness repository for the agent runtime,
memory system, and documentation.
