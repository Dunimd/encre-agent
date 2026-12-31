# `harness/encre/capabilities/ssh_scan.py`

**Purpose** - Bounded TCP endpoint and SSH banner scanning for the SSH capability.

| Field | Value |
|---|---|
| Package | `encre.capabilities` |
| Source | [ssh_scan.py](../../../harness/encre/capabilities/ssh_scan.py) |
| Visibility | `ssh_scan` is PUBLIC via re-export from `encre.capabilities.ssh`; helpers are INTERNAL |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ssh_scan` | function | `async def ssh_scan(host, *, port=22, ports="", timeout=0, concurrency=64, max_hosts=1024, **_unused) -> dict[str, Any]` | Probe hosts, CIDR ranges, IP ranges and ports for open TCP endpoints and SSH banners. | PUBLIC (re-exported) |
| `_expand_scan_targets` | function | `def _expand_scan_targets(raw: str, max_hosts: int) -> list[str]` | Expand comma-separated hosts/CIDR/IP ranges with deduplication and host limit. | INTERNAL |
| `_parse_scan_ports` | function | `def _parse_scan_ports(port: int, ports: str) -> list[int]` | Parse a default port or comma-separated ports/ranges into at most 64 unique ports. | INTERNAL |

## Behaviour

- Target and port limits: at most 4096 hosts and 64 ports; concurrency 1-256 workers and probe timeout 0.2-10 seconds.
- Work is consumed by a fixed pool of up to `concurrency` workers rather than one task per endpoint, so memory stays bounded for large scans.
- Returns sorted `found` entries with `host`, `port`, `banner`, and `ssh` (banner starts with `SSH-`); banner reads are capped at 512 bytes.
- Socket close/wait errors are suppressed only during cleanup; any per-endpoint connection, timeout, or protocol error omits that endpoint from results without aborting the scan.