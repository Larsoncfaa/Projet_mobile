#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
if [[ -f .env ]]; then
    set -a
    # shellcheck disable=SC1091
    source .env
    set +a
fi

registry="${REGISTRY:-registry.local:5000}"
tag="${IMAGE_TAG:-1.0.0}"
push=true
if [[ "${1:-}" == "--no-push" ]]; then
    push=false
elif [[ $# -gt 0 ]]; then
    echo "Usage: $0 [--no-push]" >&2
    exit 2
fi

declare -A files=(
    [ingest]=docker/Dockerfile.ingest
    [clean]=docker/Dockerfile.clean
    [aggregate]=docker/Dockerfile.aggregate
    [train]=docker/Dockerfile.train
    [dashboard]=docker/Dockerfile.dashboard
)
for name in ingest clean aggregate train dashboard; do
    image="$registry/mobility-$name:$tag"
    docker build --file "${files[$name]}" --tag "$image" .
    docker image ls "$image" --format 'Built {{.Repository}}:{{.Tag}} ({{.Size}})'
    if [[ "$push" == true ]]; then
        docker push "$image"
    fi
done
