-- Contrôles à exploiter pour la démonstration (psql).
SELECT source_month, rows_received, rows_accepted, rows_rejected, rejection_rate,
       rejection_rate > 5 AS alert_quality
FROM mobility.quality ORDER BY source_month;

SELECT source_month, COUNT(*) AS clean_rows
FROM mobility.clean_trips GROUP BY source_month ORDER BY source_month;

-- Les 2 schémas doivent avoir les mêmes lignes et totaux.
SELECT 'blue' AS version, COUNT(*) AS rows, SUM(trip_count) AS trips FROM blue.hourly_indicators
UNION ALL
SELECT 'green', COUNT(*), SUM(trip_count) FROM green.hourly_indicators;

-- Doit retourner 0; contrôle de même granularité et mêmes indicateurs.
SELECT COUNT(*) AS different_keys_or_values
FROM blue.hourly_indicators b FULL OUTER JOIN green.hourly_indicators g USING(hour,zone_id)
WHERE b.trip_count IS DISTINCT FROM g.trip_count
   OR abs(b.avg_duration_min - g.avg_duration_min)>0.000001
   OR abs(b.avg_fare_amount - g.avg_fare_amount)>0.000001;

SELECT forecast_origin, model_version, COUNT(*) AS predictions,
       MIN(hour), MAX(hour) FROM mobility.forecasts
GROUP BY forecast_origin,model_version ORDER BY forecast_origin;

SELECT forecast_origin, model_version, metrics->'baseline' AS baseline,
       metrics->'selected_model' AS model, metrics->'beats_baseline' AS beats_baseline
FROM mobility.model_evaluations ORDER BY forecast_origin;
