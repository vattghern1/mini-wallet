#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
context=kind-mini-wallet
namespace=${WALLET_NAMESPACE:-mini-wallet}
chart=deploy/helm/mini-wallet
values=$chart/values-kind.yaml
kubectl_kind() {
    kubectl --context "$context" -n "$namespace" "$@"
}

if ! kubectl_kind get namespace "$namespace" >/dev/null 2>&1; then
    kubectl_kind create namespace "$namespace"
fi

mkdir -p .local
work=$(mktemp -d .local/kind.XXXXXX)
trap 'rm -rf -- "$work"' EXIT
umask 077
if ! kubectl_kind get secret mini-wallet-db >/dev/null 2>&1; then
    printf '%s' wallet >"$work/username"
    openssl rand -hex 24 | tr -d '\r\n' >"$work/password"
    kubectl_kind create secret generic mini-wallet-db \
        --from-file="username=$work/username" --from-file="password=$work/password"
fi

has_private=$(kubectl_kind get secret mini-wallet-jwt-private --ignore-not-found -o name)
has_public=$(kubectl_kind get configmap mini-wallet-jwt-public --ignore-not-found -o name)
if [[ -z "$has_private" && -z "$has_public" ]]; then
    sh scripts/prepare-jwt.sh "$work"
    kubectl_kind create secret generic mini-wallet-jwt-private \
        --from-file="jwt-private.pem=$work/jwt-private.pem"
    if ! kubectl_kind create configmap mini-wallet-jwt-public \
        --from-file="jwt-public.pem=$work/jwt-public.pem"; then
        kubectl_kind delete secret mini-wallet-jwt-private --ignore-not-found
        exit 1
    fi
elif [[ -z "$has_private" || -z "$has_public" ]]; then
    printf 'JWT pair is incomplete in namespace %s. Restore both objects before deployment.\n' "$namespace" >&2
    exit 1
fi

kubectl_kind apply -f deploy/kind/postgres.yaml -f deploy/kind/kafka.yaml
kubectl_kind rollout status statefulset/postgres --timeout=180s
kubectl_kind rollout status statefulset/kafka --timeout=240s
kubectl_kind apply -f deploy/kind/topic.yaml
kubectl_kind wait --for=condition=complete job/kafka-init --timeout=130s

helm --kube-context "$context" --namespace "$namespace" upgrade --install mini-wallet "$chart" \
    -f "$values" --wait --timeout 6m "$@"
for service in gateway-service user-service payment-service ledger-service statement-service; do
    kubectl_kind rollout status "deployment/$service" --timeout=60s
done
