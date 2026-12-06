#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

kubectl_kind() {
    kubectl --context kind-mini-wallet -n "${WALLET_NAMESPACE:-mini-wallet}" "$@"
}

config=deploy/monitoring
kubectl_kind create configmap mini-wallet-prometheus \
    --from-file="$config/prometheus.yaml" --from-file="$config/mini-wallet-alerts.yaml" \
    --dry-run=client -o yaml | kubectl_kind apply -f -
kubectl_kind create configmap mini-wallet-grafana \
    --from-file="datasource.yaml=$config/grafana-datasource.yaml" \
    --from-file="provider.yaml=$config/grafana-dashboard-provider.yaml" \
    --dry-run=client -o yaml | kubectl_kind apply -f -
kubectl_kind create configmap mini-wallet-dashboard \
    --from-file="mini-wallet.json=$config/grafana-dashboard.json" \
    --dry-run=client -o yaml | kubectl_kind apply -f -
kubectl_kind apply -f "$config/workloads.yaml"
kubectl_kind rollout restart deployment/prometheus deployment/grafana
kubectl_kind rollout status deployment/prometheus --timeout=180s
kubectl_kind rollout status deployment/grafana --timeout=180s
