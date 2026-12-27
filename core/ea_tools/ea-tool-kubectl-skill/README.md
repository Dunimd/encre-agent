# Kubectl

Operates Kubernetes clusters via `kubectl`.

## What it does

A `kubectl` skill covering the full range of cluster operations:

- **Query resources** — list/get pods, deployments, services, nodes.
- **Deploy & update** — create, apply, patch.
- **Debug & troubleshoot** — logs, exec, events.
- **Manage config** — kubeconfig, contexts, namespaces.
- **Monitor health** — resource usage, rollout status, pod conditions.
- **Operations** — scale, drain, taints, labels.

## How to use

Ensure `kubectl` v1.20+ is on `PATH` and a kubeconfig exists at `~/.kube/config` with an active connection. Then run the appropriate query or mutation command.

## Configuration

Requires `kubectl` on PATH and a valid kubeconfig with the target context selected.

## Requirements

Bundled with Encre Agent; requires `kubectl` v1.20+ and a reachable cluster.
