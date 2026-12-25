DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'airflow_metrics'
  ) THEN
    CREATE ROLE airflow_metrics LOGIN;
  END IF;
END
$$;

ALTER ROLE airflow_metrics
  LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;

GRANT CONNECT ON DATABASE airflow TO airflow_metrics;
GRANT USAGE ON SCHEMA public TO airflow_metrics;
GRANT SELECT ON TABLE public.dag_run TO airflow_metrics;
