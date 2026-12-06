#!/usr/bin/env bash
set -euo pipefail

[[ $(uname -s) == Linux && $(uname -m) == x86_64 ]] || {
    printf 'This installer is for Linux x86_64. On Windows use scripts/install-kind-tools.ps1.\n' >&2
    exit 2
}
cd "$(dirname "$0")/../.."
mkdir -p .local/bin
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

download() {
    local url=$1 file=$2 checksum
    curl --fail --silent --show-error --location --retry 3 "$url" -o "$work/$file"
    checksum=$(curl --fail --silent --show-error --location --retry 3 "$3" | awk 'NR == 1 {print $1}')
    [[ $checksum =~ ^[a-fA-F0-9]{64}$ ]]
    printf '%s  %s\n' "$checksum" "$work/$file" | sha256sum --check
}

if [[ $# == 0 ]]; then
    set -- helm kind kubectl
fi
for tool in "$@"; do
    case "$tool" in
        helm)
            archive=helm-v3.19.0-linux-amd64.tar.gz
            url=https://get.helm.sh/$archive
            download "$url" "$archive" "$url.sha256sum"
            tar -xzf "$work/$archive" -C "$work" linux-amd64/helm
            install -m 0755 "$work/linux-amd64/helm" .local/bin/helm
            ;;
        kind)
            url=https://github.com/kubernetes-sigs/kind/releases/download/v0.30.0/kind-linux-amd64
            download "$url" kind "$url.sha256sum"
            install -m 0755 "$work/kind" .local/bin/kind
            ;;
        kubectl)
            url=https://dl.k8s.io/release/v1.34.1/bin/linux/amd64/kubectl
            download "$url" kubectl "$url.sha256"
            install -m 0755 "$work/kubectl" .local/bin/kubectl
            ;;
        *) printf 'Unknown tool: %s\n' "$tool" >&2; exit 2 ;;
    esac
done
