#!/usr/bin/env bash
set -euo pipefail

image=${1:?Specify the local image}
output=${2:?Specify the report directory}
image_archive=${3:?Specify the image archive path}
trivy=ghcr.io/aquasecurity/trivy:0.76.1
mkdir -p "$output" "$(dirname "$image_archive")"
output=$(cd "$output" && pwd)
archive_dir=$(cd "$(dirname "$image_archive")" && pwd)
image_archive=$archive_dir/$(basename "$image_archive")
cache=${TRIVY_CACHE_DIR:-${RUNNER_TEMP:-/tmp}/mini-wallet-trivy}
mkdir -p "$cache"

docker save --output "$image_archive" "$image"
trivy_image() {
    local archive_src=$image_archive report_src=$output cache_src=$cache
    if command -v cygpath >/dev/null; then
        archive_src=$(cygpath -am "$archive_src")
        report_src=$(cygpath -am "$report_src")
        cache_src=$(cygpath -am "$cache_src")
    fi
    MSYS_NO_PATHCONV=1 docker run --rm \
        --mount "type=bind,source=$archive_src,target=/image.tar,readonly" \
        --mount "type=bind,source=$report_src,target=/reports" \
        --mount "type=bind,source=$cache_src,target=/cache" \
        "$trivy" --cache-dir /cache image --cache-backend memory --input /image.tar \
        --timeout 15m --no-progress --skip-version-check "$@"
}
trivy_image --scanners vuln --format json --output /reports/trivy.json
trivy_image --format cyclonedx --output /reports/sbom.cdx.json
"${PYTHON:-python3}" scripts/ci/check-trivy.py "$output/trivy.json"
