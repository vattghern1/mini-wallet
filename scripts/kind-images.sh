#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

tag=${1:-dev}
images=()
for service in gateway-service user-service payment-service ledger-service statement-service; do
    image="mini-wallet/$service:$tag"
    docker build -f "dockerfiles/$service.Dockerfile" --provenance=false -t "$image" .
    images+=("$image")
done
kind load docker-image --name mini-wallet "${images[@]}"
