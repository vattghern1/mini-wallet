#!/bin/sh
set -eu

rotate=false
if [ "${1:-}" = "--rotate" ]; then
    rotate=true
    shift
fi

private_dir=${1:-.local/jwt}
public_dir=${2:-$private_dir}
private=$private_dir/jwt-private.pem
public=$public_dir/jwt-public.pem
umask 077
mkdir -p "$private_dir" "$public_dir"

if [ "$rotate" = false ] && { [ -e "$private" ] || [ -e "$public" ]; }; then
    if [ -f "$private" ] && [ -f "$public" ] &&
        openssl pkey -in "$private" -pubout | cmp -s "$public" -; then
        printf '%s\n' 'Existing JWT key pair is ready.'
        exit 0
    fi
    printf '%s\n' 'Incomplete or invalid JWT pair. Restore it or explicitly use --rotate.' >&2
    exit 1
fi

private_tmp=
public_tmp=
trap 'rm -f -- "${private_tmp:-}" "${public_tmp:-}"' EXIT
private_tmp=$(mktemp "$private_dir/.private.XXXXXX")
public_tmp=$(mktemp "$public_dir/.public.XXXXXX")
openssl genpkey -quiet -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$private_tmp"
openssl pkey -in "$private_tmp" -pubout -out "$public_tmp"
chmod 600 "$private_tmp"
chmod 644 "$public_tmp"
mv -f -- "$private_tmp" "$private"
mv -f -- "$public_tmp" "$public"
printf '%s\n' 'JWT key pair is ready.'
