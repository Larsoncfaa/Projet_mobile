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

if [[ "$(docker info --format '{{.Swarm.LocalNodeState}}')" != "active" ]]; then
    echo "Initializing this Docker host as the first Swarm manager."
    docker swarm init
fi

label_nodes() {
    local label="$1"
    local nodes="$2"
    [[ -n "$nodes" ]] || { echo "Set $3 to comma-separated Swarm node names in .env." >&2; exit 2; }
    IFS=',' read -r -a node_list <<< "$nodes"
    for node in "${node_list[@]}"; do
        node="${node//[[:space:]]/}"
        [[ -n "$node" ]] && docker node update --label-add "$label=true" "$node"
    done
}

label_nodes storage "${STORAGE_NODES:-}" STORAGE_NODES
label_nodes compute "${COMPUTE_NODES:-}" COMPUTE_NODES

create_secret() {
    local name="$1"
    local variable="$2"
    local file_variable="${variable}_FILE"
    if docker secret inspect "$name" >/dev/null 2>&1; then
        printf 'Secret already exists: %s (rotate by removing it before rerunning)\n' "$name"
        return
    fi
    if [[ -n "${!file_variable:-}" ]]; then
        [[ -r "${!file_variable}" ]] || { echo "Cannot read $file_variable." >&2; exit 2; }
        docker secret create "$name" "${!file_variable}" >/dev/null
    elif [[ -n "${!variable:-}" ]]; then
        printf '%s' "${!variable}" | docker secret create "$name" - >/dev/null
    else
        echo "Provide $variable or $file_variable without committing credentials." >&2
        exit 2
    fi
    printf 'Created Swarm secret: %s\n' "$name"
}

create_secret postgres_password POSTGRES_PASSWORD
create_secret minio_access_key MINIO_ACCESS_KEY
create_secret minio_secret_key MINIO_SECRET_KEY

for entry in "cleaning_bounds:swarm/configs/cleaning_bounds.env" \
             "taxi_zones_config:swarm/configs/taxi_zones_config.env" \
             "mobility_schema:role1-mobilite/sql/init.sql"; do
    name="${entry%%:*}"
    path="${entry#*:}"
    if ! docker config inspect "$name" >/dev/null 2>&1; then
        docker config create "$name" "$path" >/dev/null
        printf 'Created Swarm config: %s\n' "$name"
    else
        printf 'Swarm config already exists: %s\n' "$name"
    fi
done

docker node ls
echo "Join other machines with the manager/worker tokens, then set STORAGE_NODES and COMPUTE_NODES in .env."
