# `ea-tool-kubectl`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_kubectl.plugin:create_plugin` |
| Module dir | `ea_tool_kubectl` |
| Source | [ea-tool-kubectl/](../../../core/ea_tools/ea-tool-kubectl) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`, `_BOOTSTRAP`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `kubectl` -> `skills/kubectl/SKILL.md` (single user-facing skill; frontmatter `aliases: [k8s, kubernetes, kubectl-cli]`, `when_to_use` covering cluster inspection, deployments, logs, exec, rollouts and troubleshooting; `metadata.requires.bins: [kubectl]`, `cliHelp: "kubectl --help"`).
- Manifest `skill_name = "kubectl"` and `provides_skills = ["kubectl"]` match the shipped skill exactly; bundled upstream README, reference and script files are removed.

## Requirements

- `requires_bins = ["kubectl"]`; activation bootstraps the official kubectl CLI when missing (`winget install -e --id Kubernetes.kubectl` on `win32`, `brew install kubectl` on `darwin`, official `dl.k8s.io` stable binary installed to `/usr/local/bin/kubectl` on `linux`).
- Declarative `auth` (`kind: "cli"`): one optional `fields` method records a custom `KUBECONFIG` path (blank uses kubectl's default `~/.kube/config`); `status` probes `kubectl config current-context`. Kubernetes has no vendor login/logout command, so no device flow or logout step is declared.
- `bin_probes["kubectl"]` runs `kubectl version --client` and extracts `Client Version`.
- `resources`: `network` any Kubernetes API endpoint from the user's kubeconfig (`*`), loopback listeners for `port-forward`/`proxy` (`127.0.0.1:*`), `~/.kube/**` and `~/.minikube/**` read/write, `process_spawn: ["kubectl", "kubectl-*"]`, and the listed runtime/`KUBECONFIG` environment allow-list.
- `description` and `tags` (`kubectl`, `kubectl-cli`, `k8s`, `kubernetes`, `cli`, `cluster`, `containers`, `pods`, `deployments`, `devops`, `infrastructure`) are tuned for `manage` discover ranking.
