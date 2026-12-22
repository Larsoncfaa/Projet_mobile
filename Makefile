IMAGE_TAG ?= 1.0.0
BACKUP_DIR ?=

.PHONY: build push up down pipeline backup restore verify swarm-init swarm-deploy swarm-rm clean

build:
	docker compose --profile pipeline build

push:
	./scripts/build_and_push.sh

up:
	docker compose up -d --build

down:
	docker compose down --remove-orphans

pipeline:
	docker compose --profile pipeline run --rm ingest
	docker compose --profile pipeline run --rm clean
	docker compose --profile pipeline run --rm aggregate-blue
	docker compose --profile pipeline run --rm aggregate-green
	docker compose --profile pipeline run --rm train

backup:
	./scripts/backup.sh

restore:
	@test -n "$(BACKUP_DIR)" || (echo "Usage: make restore BACKUP_DIR=backups/YYYYMMDD_HHMMSS"; exit 2)
	./scripts/restore.sh "$(BACKUP_DIR)"

verify:
	docker compose exec -T postgres sh -ec 'psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" -f /dev/stdin' < role1-mobilite/sql/verify.sql

swarm-init:
	./swarm/init_cluster.sh

swarm-deploy:
	set -a; . ./.env; set +a; docker stack deploy -c swarm/stack.yml mobility

swarm-rm:
	docker stack rm mobility

clean:
	docker compose down --remove-orphans
