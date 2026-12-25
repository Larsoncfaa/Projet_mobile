FROM apache/airflow:2.10.5-python3.11
ARG AIRFLOW_VERSION=2.10.5
ARG PYTHON_VERSION=3.11
USER root
RUN apt-mark hold msodbcsql18 && apt-get update && DEBIAN_FRONTEND=noninteractive apt-get -y upgrade && apt-get clean && rm -rf /var/lib/apt/lists/*
USER airflow
RUN pip install --no-cache-dir \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-${PYTHON_VERSION}.txt" \
    "apache-airflow[statsd]==${AIRFLOW_VERSION}" \
    apache-airflow-providers-docker \
    apache-airflow-providers-postgres

# Compatible HTTP parser fix; pip check and isolated DAG/ingest tests gate promotion.
RUN pip install --no-cache-dir "httpcore==1.0.9" "h11==0.16.0" && pip check
