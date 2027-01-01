---
name: kubectl
description: "Kubernetes CLI (kubectl) for cluster inspection, workloads, deployments, logs, exec, events, rollouts, configuration, nodes and troubleshooting."
aliases:
  - k8s
  - kubernetes
  - kubectl-cli
when_to_use: "Kubernetes cluster tasks with kubectl: pods, deployments, services, logs, exec, events, rollouts, namespaces, contexts, nodes, manifests and troubleshooting."
metadata:
  requires:
    bins:
      - kubectl
  cliHelp: "kubectl --help"
---

# Kubernetes (kubectl)

Run cluster operations through the installed `kubectl` CLI with the `terminal` tool. Use `kubectl <command> --help` for authoritative flags of the installed version, and prefer `-o json`, `-o yaml`, `-o jsonpath` or `-o custom-columns` for machine-readable output.

## Contexts and configuration

kubectl reads kubeconfig from `~/.kube/config` by default, or from the file pointed to by `KUBECONFIG` (multiple files: `:` on Linux/macOS, `;` on Windows). A context groups cluster, user and namespace.

```shell
kubectl config current-context
kubectl config get-contexts
kubectl config use-context CONTEXT
kubectl config view --minify
```

Prefer `--context CONTEXT` and `-n NAMESPACE` (or `-A`) on commands instead of changing the user's current context, unless they ask you to switch it. Use `kubectl cluster-info` to check connectivity to the API server.

## Inspect resources

```shell
kubectl get pods -A -o wide
kubectl get deployments,services,ingress -n NAMESPACE
kubectl get nodes -o wide
kubectl get pods -l app=myapp -o wide
kubectl get pods --field-selector=status.phase!=Running -A
kubectl describe pod POD -n NAMESPACE
kubectl get events -n NAMESPACE --sort-by=.lastTimestamp
kubectl top pods -n NAMESPACE
kubectl top nodes
kubectl api-resources
kubectl explain deployment.spec
```

## Logs and debugging

```shell
kubectl logs POD -n NAMESPACE --tail=200
kubectl logs -f POD -n NAMESPACE
kubectl logs POD -n NAMESPACE -c CONTAINER --previous
kubectl logs deployment/APP -n NAMESPACE --all-containers=true --timestamps=true
kubectl exec -it POD -n NAMESPACE -- /bin/sh
kubectl exec POD -n NAMESPACE -- COMMAND
kubectl debug POD -it --image=busybox --target=CONTAINER
kubectl port-forward pod/POD 8080:8080
kubectl port-forward svc/SERVICE 8080:80
```

Use `/bin/sh` as the portable shell; use `/bin/bash` only when the image is known to include it. For `kubectl exec -it`, note that an interactive TTY may not work in a non-interactive terminal—run non-interactive commands when possible.

## Deploy and update

```shell
kubectl apply -f manifest.yaml --dry-run=client -o yaml
kubectl diff -f manifest.yaml
kubectl apply -f manifest.yaml
kubectl create deployment APP --image=IMAGE:TAG --replicas=2
kubectl set image deployment/APP CONTAINER=IMAGE:TAG -n NAMESPACE
kubectl scale deployment/APP --replicas=3 -n NAMESPACE
kubectl rollout status deployment/APP -n NAMESPACE
kubectl rollout history deployment/APP -n NAMESPACE
kubectl rollout undo deployment/APP -n NAMESPACE
kubectl rollout restart deployment/APP -n NAMESPACE
kubectl patch deployment APP --type=json -p '[{"op":"replace","path":"/spec/replicas","value":3}]'
kubectl delete -f manifest.yaml
```

Validate manifests with `--dry-run=client` before applying; use `--dry-run=server` when admission controllers matter. Prefer `kubectl apply` for declarative changes and `kubectl diff` before mutating existing resources.

## Nodes and maintenance

```shell
kubectl cordon NODE
kubectl drain NODE --ignore-daemonsets --delete-emptydir-data
kubectl uncordon NODE
kubectl taint nodes NODE key=value:NoSchedule
kubectl label node NODE role=worker
```

`drain` evicts pods and can be disruptive; explain the impact and get explicit confirmation unless the user already requested it. Use `--dry-run=client` first when possible.

## Output and filtering

```shell
kubectl get pods -o jsonpath='{.items[*].metadata.name}'
kubectl get pods -o custom-columns=NAME:.metadata.name,STATUS:.status.phase
kubectl get pods --sort-by=.metadata.creationTimestamp
kubectl get pods -w
kubectl get pods -o yaml
```

## Safety rules

- Confirm destructive or disruptive actions (`delete`, `drain`, `scale` down, `rollout undo`, `--force`) unless the user explicitly asked for them.
- Never print Secret values. Inspect Secret metadata or keys only; avoid `kubectl get secret ... -o yaml` output containing `data`.
- Use explicit `--context` and `-n` in multi-cluster or shared environments; verify the target before writes.
- Report real command output and exit status; never fabricate cluster state.

## Common errors

- **The connection to the server ... was refused / timeout**: kubeconfig points at an unreachable cluster, VPN/proxy is down, or the cluster is stopped. Check `kubectl cluster-info` and `kubectl config view --minify`.
- **no current-context**: select one with `--context` or `kubectl config use-context`.
- **Forbidden**: RBAC denies the action; inspect with `kubectl auth can-i VERB RESOURCE -n NAMESPACE`.
- **No Auth Provider Found**: managed clusters (EKS/GKE/AKS) require their exec credential plugin (`aws-iam-authenticator`, `gke-gcloud-auth-plugin`, `kubelogin`); follow the provider's kubeconfig setup.
- **unknown flag / unknown command**: check `kubectl <command> --help`; cluster and kubectl minor versions should be within one minor version.

## References

- kubectl reference: <https://kubernetes.io/docs/reference/kubectl/>
- Cheat sheet: <https://kubernetes.io/docs/reference/kubectl/cheatsheet/>
- kubeconfig guide: <https://kubernetes.io/docs/concepts/configuration/organize-cluster-access-kubeconfig/>
