#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 || ! -d "$1" ]]; then
    echo "Usage: $0 backups/YYYYMMDD_HHMMSS" >&2
    exit 2
fi
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
if [[ -f .env ]]; then
    set -a
    # shellcheck disable=SC1091
    source .env
    set +a
fi
backup_dir="$(cd "$1" && pwd)"
for file in mobility.dump verify.txt pgdata.tar.gz miniodata.tar.gz airflow_pgdata.tar.gz; do
    [[ -s "$backup_dir/$file" ]] || { echo "Missing backup file: $file" >&2; exit 2; }
done

docker compose stop postgres minio airflow-postgres
docker compose create postgres minio airflow-postgres
project="${COMPOSE_PROJECT_NAME:-mobility}"
for volume in pgdata miniodata airflow_pgdata; do
    name="${project}_${volume}"
    docker volume inspect "$name" >/dev/null
    docker run --rm \
        --mount "type=volume,source=$name,target=/volume" \
        --mount "type=bind,source=$backup_dir,target=/backup,readonly" \
        alpine:3.20 sh -ec "find /volume -mindepth 1 -maxdepth 1 -exec rm -rf -- {} +; tar -xzf /backup/$volume.tar.gz -C /volume"
done

docker compose up -d postgres airflow-postgres minio
docker compose exec -T postgres sh -ec \
    'until PGPASSWORD="$POSTGRES_PASSWORD" pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"; do sleep 2; done'
docker compose exec -T postgres sh -ec \
    'PGPASSWORD="$POSTGRES_PASSWORD" pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner /dev/stdin' \
    < "$backup_dir/mobility.dump"

docker compose exec -T postgres sh -ec \
    'PGPASSWORD="$POSTGRES_PASSWORD" psql -X -A -t -q -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /dev/stdin' \
    < "$ROOT_DIR/role1-mobilite/sql/verify.sql" | tee "$backup_dir/restored-verify.txt"
diff -u "$backup_dir/verify.txt" "$backup_dir/restored-verify.txt"
echo "Restoration verification matches the pre-backup table counts and checks."
