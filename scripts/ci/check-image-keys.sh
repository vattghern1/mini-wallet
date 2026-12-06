#!/usr/bin/env bash
set -euo pipefail

work=$(mktemp -d)
container=
cleanup() {
    if [[ -n $container ]]; then docker rm "$container" >/dev/null; fi
    rm -rf -- "$work"
}
trap cleanup EXIT
container=$(docker create "${1:?Specify the local image}")
jar=$work/app.jar
if command -v cygpath >/dev/null; then jar=$(cygpath -am "$jar"); fi
MSYS_NO_PATHCONV=1 docker cp "$container:/app/app.jar" "$jar"
"${PYTHON:-python3}" - "$jar" <<'PY'
import sys
from pathlib import PurePosixPath
from zipfile import ZipFile

with ZipFile(sys.argv[1]) as jar:
    if any(PurePosixPath(name).name in {"jwt-private.pem", "jwt-public.pem"} for name in jar.namelist()):
        sys.exit("JWT key file found in the application JAR")
PY
docker export "$container" | tar -tf - | awk '
    /(^|\/)jwt-(private|public)\.pem$/ { found = 1 }
    END { if (found) { print "JWT key file found in the image filesystem"; exit 1 } }
'
