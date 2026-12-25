COMPOSE = docker compose --env-file .env --env-file config/release.env
IMAGE_TAG ?= 1.1.1
BACKUP_DIR ?=

.PHONY: build push up down pipeline backup restore verify swarm-init swarm-deploy swarm-rm clean

build:
	$(COMPOSE) --profile pipeline build

push:
	./scripts/build_and_push.sh

up:
	$(COMPOSE) up -d

down:
	$(COMPOSE) down --remove-orphans

pipeline:
	$(COMPOSE) --profile pipeline run --rm ingest
	$(COMPOSE) --profile pipeline run --rm clean
	$(COMPOSE) --profile pipeline run --rm aggregate-blue
	$(COMPOSE) --profile pipeline run --rm aggregate-green
	$(COMPOSE) --profile pipeline run --rm train

backup:
	./scripts/backup.sh

restore:
	@test -n "$(BACKUP_DIR)" || (echo "Usage: make restore BACKUP_DIR=backups/YYYYMMDD_HHMMSS"; exit 2)
	./scripts/restore.sh "$(BACKUP_DIR)"

verify:
	$(COMPOSE) exec -T postgres sh -ec 'psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" -f /dev/stdin' < role1-mobilite/sql/verify.sql

swarm-init:
	./swarm/init_cluster.sh

swarm-deploy:
	set -a; . ./.env; set +a; docker stack deploy -c swarm/stack.yml mobility

swarm-rm:
	docker stack rm mobility

clean:
	$(COMPOSE) down --remove-orphans

.PHONY: registry test foundations-test k8s-validate
registry:
	.venv/Scripts/python.exe scripts/setup_registry.py

test:
	.venv/Scripts/python.exe scripts/validate_foundations.py

foundations-test:
	.venv/Scripts/python.exe scripts/test_foundations.py
	.venv/Scripts/python.exe scripts/test_airflow_foundations.py

k8s-validate:
	kubectl --kubeconfig .kind-lab/mobility-lab.kubeconfig apply --dry-run=server -k lab/phase-f
