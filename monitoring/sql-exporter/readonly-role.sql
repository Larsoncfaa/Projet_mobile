DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'mobility_metrics'
  ) THEN
    CREATE ROLE mobility_metrics LOGIN;
  END IF;
END
$$;

ALTER ROLE mobility_metrics
  LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;

GRANT CONNECT ON DATABASE mobility TO mobility_metrics;
GRANT USAGE ON SCHEMA mobility TO mobility_metrics;
GRANT SELECT ON TABLE mobility.quality TO mobility_metrics;
