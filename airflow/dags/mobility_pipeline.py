import os

from airflow import DAG
from airflow.providers.docker.operators.docker import DockerOperator
from docker.types import Mount
from pendulum import datetime


registry = os.environ.get("REGISTRY", "registry.local:5000")
tag = os.environ.get("IMAGE_TAG", "1.0.0")
network = os.environ.get("DOCKER_NETWORK", "mobility_processing")
common_environment = {
    name: os.environ[name]
    for name in (
        "STORAGE_MODE", "MONTHS", "MINIO_ENDPOINT", "MINIO_ACCESS_KEY",
        "MINIO_SECRET_KEY", "MINIO_BUCKET", "POSTGRES_HOST", "POSTGRES_PORT",
        "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD", "DATABASE_URL",
        "MIN_FARE", "MAX_FARE", "MAX_DURATION_MIN", "BATCH_SIZE",
        "MODEL_THREADS", "MODEL_VERSION", "FORECAST_ORIGIN", "INPUT_DIR",
        "DATA_DIR", "RESULTS_DIR",
    )
    if name in os.environ
}

with DAG(
    dag_id="mobility_q1_pipeline",
    start_date=datetime(2025, 1, 1),
    schedule=None,
    catchup=False,
    tags=["mobility", "yellow-taxi"],
) as dag:
    ingest = DockerOperator(
        task_id="ingest",
        image=f"{registry}/mobility-ingest:{tag}",
        command=["python", "-m", "mobility.ingest"],
        docker_url="unix://var/run/docker.sock",
        network_mode=network,
        environment=common_environment,
        mount_tmp_dir=False,
        auto_remove="success",
    )
    clean = DockerOperator(
        task_id="clean",
        image=f"{registry}/mobility-clean:{tag}",
        command=["python", "-m", "mobility.clean"],
        docker_url="unix://var/run/docker.sock",
        network_mode=network,
        environment=common_environment,
        mount_tmp_dir=False,
        auto_remove="success",
    )
    aggregate_blue = DockerOperator(
        task_id="aggregate_blue",
        image=f"{registry}/mobility-aggregate:{tag}",
        command=["python", "-m", "mobility.aggregate"],
        docker_url="unix://var/run/docker.sock",
        network_mode=network,
        environment={**common_environment, "AGG_SCHEMA": "blue"},
        mount_tmp_dir=False,
        auto_remove="success",
    )
    aggregate_green = DockerOperator(
        task_id="aggregate_green",
        image=f"{registry}/mobility-aggregate:{tag}",
        command=["python", "-m", "mobility.aggregate"],
        docker_url="unix://var/run/docker.sock",
        network_mode=network,
        environment={**common_environment, "AGG_SCHEMA": "green"},
        mount_tmp_dir=False,
        auto_remove="success",
    )
    train = DockerOperator(
        task_id="train",
        image=f"{registry}/mobility-train:{tag}",
        command=["python", "-m", "mobility.train"],
        docker_url="unix://var/run/docker.sock",
        network_mode=network,
        environment={**common_environment, "AGG_SCHEMA": "blue"},
        mount_tmp_dir=False,
        auto_remove="success",
    )
    ingest >> clean >> [aggregate_blue, aggregate_green] >> train
