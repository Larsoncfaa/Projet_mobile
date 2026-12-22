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

stamp="$(date +%Y%m%d_%H%M%S)"
backup_dir="$ROOT_DIR/backups/$stamp"
mkdir -p "$backup_dir"

restart_services() {
    docker compose up -d
}
trap restart_services EXIT

docker compose stop dashboard airflow-webserver airflow-scheduler
docker compose exec -T postgres sh -ec \
    'PGPASSWORD="$POSTGRES_PASSWORD" psql -X -A -t -q -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /dev/stdin' \
    < "$ROOT_DIR/role1-mobilite/sql/verify.sql" > "$backup_dir/verify.txt"
docker compose exec -T postgres sh -ec \
    'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' \
    > "$backup_dir/mobility.dump"

docker compose stop postgres minio airflow-postgres

project="${COMPOSE_PROJECT_NAME:-mobility}"
for volume in "${project}_pgdata" "${project}_miniodata" "${project}_airflow_pgdata"; do
    docker volume inspect "$volume" >/dev/null
    docker run --rm \
        --mount "type=volume,source=$volume,target=/volume,readonly" \
        --mount "type=bind,source=$backup_dir,target=/backup" \
        alpine:3.20 tar -czf "/backup/${volume#${project}_}.tar.gz" -C /volume .
done

restart_services
trap - EXIT
printf 'Backup created: %s\n' "$backup_dir"
