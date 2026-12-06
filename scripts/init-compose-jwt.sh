#!/bin/sh
set -eu

sh /usr/local/bin/prepare-jwt "$@" /keys/private /keys/public
chown 10001:10001 /keys/private /keys/private/jwt-private.pem
chmod 0700 /keys/private
chmod 0400 /keys/private/jwt-private.pem
chmod 0755 /keys/public
