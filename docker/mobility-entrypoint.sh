#!/bin/sh
set -eu

if [ -n "${POSTGRES_PASSWORD_FILE:-}" ]; then
    POSTGRES_PASSWORD="$(cat "$POSTGRES_PASSWORD_FILE")"
    export POSTGRES_PASSWORD
fi
if [ -n "${MINIO_ACCESS_KEY_FILE:-}" ]; then
    MINIO_ACCESS_KEY="$(cat "$MINIO_ACCESS_KEY_FILE")"
    export MINIO_ACCESS_KEY
fi
if [ -n "${MINIO_SECRET_KEY_FILE:-}" ]; then
    MINIO_SECRET_KEY="$(cat "$MINIO_SECRET_KEY_FILE")"
    export MINIO_SECRET_KEY
fi

exec "$@"
