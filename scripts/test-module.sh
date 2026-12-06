#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
module=${1:?Specify a Maven module}
case "$module" in
    gateway-service) ;;
    user_service|payment-service|ledger-service|statement_service)
        key_dir=$(mktemp -d)
        trap 'rm -rf -- "$key_dir"' EXIT
        sh scripts/prepare-jwt.sh "$key_dir"
        resource_dir=$key_dir
        if command -v cygpath >/dev/null; then
            resource_dir="/$(cygpath -am "$key_dir")"
        fi
        export JWT_PUBLIC_KEY_LOCATION="file:$resource_dir/jwt-public.pem"
        if [[ $module == user_service ]]; then
            export JWT_PRIVATE_KEY_LOCATION="file:$resource_dir/jwt-private.pem"
        else
            rm -- "$key_dir/jwt-private.pem"
        fi
        ;;
    *) printf 'Unknown module: %s\n' "$module" >&2; exit 2 ;;
esac
shift
cd "$module"
bash ./mvnw -s ../dockerfiles/maven-settings.xml -B -ntp test "$@"
