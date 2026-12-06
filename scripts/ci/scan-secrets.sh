#!/usr/bin/env bash
set -euo pipefail

root=$(git rev-parse --show-toplevel)
image=ghcr.io/gitleaks/gitleaks:v8.30.0
log_option=()
case $# in
    0) ;;
    1)
        case "$1" in
            --history) log_option=(--log-opts=--all) ;;
            --worktree) ;;
            *) exit 2 ;;
        esac
        ;;
    2)
        for revision in "$@"; do
            [[ $revision =~ ^[0-9a-f]{40}$ ]]
            git cat-file -e "$revision^{commit}"
        done
        log_option=(--log-opts="$1..$2")
        ;;
    *) printf 'Usage: scan-secrets.sh [--history | --worktree | BASE_SHA HEAD_SHA]\n' >&2; exit 2 ;;
esac

scan() {
    local source=$1
    if command -v cygpath >/dev/null; then
        source=$(cygpath -am "$source")
    fi
    MSYS_NO_PATHCONV=1 docker run --rm --network none \
        -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory -e GIT_CONFIG_VALUE_0=/repo \
        --mount "type=bind,source=$source,target=/repo,readonly" "$image" \
        "$2" --no-banner --redact=100 --log-level=error --exit-code 3 "${@:3}" /repo
}

scan_or_exit() {
    local status
    if scan "$@"; then
        return
    else
        status=$?
    fi
    if [[ $status == 3 ]]; then
        printf 'Gitleaks found a secret in the requested scope. Review locally with redaction.\n' >&2
    else
        printf 'Gitleaks could not complete the scan (exit %s).\n' "$status" >&2
    fi
    exit "$status"
}

if [[ ${1:-} != --history ]]; then
    snapshot=$(mktemp -d)
    trap 'rm -rf -- "$snapshot"' EXIT
    if [[ ${1:-} == --worktree ]]; then
        cd "$root"
        while IFS= read -r -d '' path; do
            if [[ -f $path && ! -L $path ]]; then
                mkdir -p "$snapshot/$(dirname "$path")"
                cp -- "$path" "$snapshot/$path"
            fi
        done < <(git ls-files -z --cached --others --exclude-standard)
    else
        git archive HEAD | tar -xf - -C "$snapshot"
    fi
    scan_or_exit "$snapshot" dir
fi

if (( ${#log_option[@]} > 0 )); then
    scan_or_exit "$root" git "${log_option[@]}"
fi
