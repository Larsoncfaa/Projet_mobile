-- Entrepôt partagé. Les clés garantissent l'unicité; les remplacements sont transactionnels.
CREATE SCHEMA IF NOT EXISTS mobility;
CREATE SCHEMA IF NOT EXISTS blue;
CREATE SCHEMA IF NOT EXISTS green;
CREATE TABLE IF NOT EXISTS mobility.zones (
    zone_id integer PRIMARY KEY,
    borough text,
    zone_name text,
    service_zone text
);
CREATE TABLE IF NOT EXISTS mobility.clean_trips (
    source_month date NOT NULL,
    source_row bigint NOT NULL,
    pickup_ts timestamp NOT NULL,
    dropoff_ts timestamp NOT NULL,
    pickup_zone integer NOT NULL REFERENCES mobility.zones(zone_id),
    dropoff_zone integer NOT NULL REFERENCES mobility.zones(zone_id),
    trip_distance double precision NOT NULL CHECK (trip_distance >= 0),
    fare_amount double precision NOT NULL CHECK (fare_amount >= 0),
    tip_amount double precision,
    duration_min double precision NOT NULL CHECK (duration_min > 0),
    PRIMARY KEY (source_month, source_row)
);
CREATE TABLE IF NOT EXISTS mobility.quality (
    source_month date PRIMARY KEY,
    rows_received bigint NOT NULL,
    rows_accepted bigint NOT NULL,
    rows_rejected bigint NOT NULL,
    rejection_rate double precision NOT NULL,
    reasons jsonb NOT NULL,
    source_sha256 text NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now(),
    CHECK (rows_received = rows_accepted + rows_rejected)
);
CREATE TABLE IF NOT EXISTS blue.hourly_indicators (
    hour timestamp NOT NULL,
    zone_id integer NOT NULL REFERENCES mobility.zones(zone_id),
    trip_count bigint NOT NULL,
    avg_duration_min double precision NOT NULL,
    avg_fare_amount double precision NOT NULL,
    PRIMARY KEY (hour, zone_id)
);
CREATE TABLE IF NOT EXISTS green.hourly_indicators (
    hour timestamp NOT NULL,
    zone_id integer NOT NULL REFERENCES mobility.zones(zone_id),
    trip_count bigint NOT NULL,
    avg_duration_min double precision NOT NULL,
    avg_fare_amount double precision NOT NULL,
    avg_tip_amount double precision,
    PRIMARY KEY (hour, zone_id)
);
CREATE TABLE IF NOT EXISTS mobility.forecasts (
    forecast_origin timestamp NOT NULL,
    hour timestamp NOT NULL,
    zone_id integer NOT NULL REFERENCES mobility.zones(zone_id),
    model_version text NOT NULL,
    prediction double precision NOT NULL CHECK (prediction >= 0),
    baseline_prediction double precision NOT NULL CHECK (baseline_prediction >= 0),
    PRIMARY KEY (forecast_origin, hour, zone_id, model_version)
);
CREATE TABLE IF NOT EXISTS mobility.model_evaluations (
    forecast_origin timestamp NOT NULL,
    model_version text NOT NULL,
    metrics jsonb NOT NULL,
    PRIMARY KEY (forecast_origin, model_version)
);
CREATE TABLE IF NOT EXISTS mobility.aggregate_runs (
    target_schema text NOT NULL,
    source_month date NOT NULL,
    source_sha256 text NOT NULL,
    row_count bigint NOT NULL,
    trip_count bigint NOT NULL,
    PRIMARY KEY (target_schema, source_month)
);
