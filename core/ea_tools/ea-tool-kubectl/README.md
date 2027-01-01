# Kubectl

Kubernetes cluster operations through the official `kubectl` CLI.

## What it does

- **Inspect resources** — pods, deployments, services, nodes, namespaces, jobs, events and API resources.
- **Deploy and update** — create, apply, diff, patch, scale, set images and manage rollouts.
- **Debug workloads** — logs, exec, debug containers, port-forwarding and cluster events.
- **Manage configuration** — contexts, namespaces, kubeconfig view/use-context, labels, annotations and taints.
- **Operate nodes** — cordon, drain and uncordon with confirmation guidance.

## How it works

- Declares `kubectl` in `requires_bins`; activation installs it through the official channel when missing (`winget install -e --id Kubernetes.kubectl` on Windows, `brew install kubectl` on macOS, the official `dl.k8s.io` binary on Linux).
- Declares the shared CLI auth contract (`kind: "cli"`): an optional `KUBECONFIG` path field and `kubectl config current-context` status probe, so a missing or unconfigured kubeconfig is reported by the host before the model calls `kubectl`.
- Ships the single user-facing `kubectl` skill (`skills/kubectl/SKILL.md`) with aliases `k8s`, `kubernetes`, `kubectl-cli`, covering cluster inspection, workload deployment, debugging, output filtering, safety rules and common errors. No installation or login checks live in the skill body.
- Package/plugin/module/skill names are `ea-tool-kubectl` / `ea_tool_kubectl` / `kubectl` for direct `manage` discovery.

## Configuration

Put a valid kubeconfig at the default `~/.kube/config`, or set a custom path in the plugin configuration card (`KUBECONFIG`). Official docs: <https://kubernetes.io/docs/concepts/configuration/organize-cluster-access-kubeconfig/>.
