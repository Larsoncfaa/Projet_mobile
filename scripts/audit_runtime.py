"""Read-only inventory and SQL evidence. Never serialize environment secrets."""
from foundation_lib import *

report = {}
for name in ['mobility-airflow-scheduler-1', 'mobility-airflow-webserver-1', 'mobility-dashboard-1']:
    info = inspect(name)
    env = dict(x.split('=', 1) for x in info['Config']['Env'] if '=' in x)
    report[name] = dict(image=info['Config']['Image'], image_id=info['Image'], mounts=[dict(source=x['Source'], target=x['Destination']) for x in info['Mounts']], config_files=info['Config']['Labels'].get('com.docker.compose.project.config_files'), settings={k:env.get(k) for k in ['REGISTRY','IMAGE_TAG','MOBILITY_ENABLE_SCHEDULES','MONTHS','FORECAST_ORIGIN','AGG_SCHEMA']})
queries = {
    'clean': 'SELECT count(*) AS rows, count(*)-count(DISTINCT (source_month,source_row)) AS duplicates FROM mobility.clean_trips',
    'blue_green': "SELECT 'blue' AS schema,count(*) AS rows,sum(trip_count) AS trips,min(hour),max(hour) FROM blue.hourly_indicators UNION ALL SELECT 'green',count(*),sum(trip_count),min(hour),max(hour) FROM green.hourly_indicators",
    'forecast': 'SELECT forecast_origin,count(*) AS rows,count(distinct hour) AS hours,count(distinct zone_id) AS zones,min(hour),max(hour) FROM mobility.forecasts GROUP BY forecast_origin ORDER BY forecast_origin',
    'quality': 'SELECT source_month,rows_received,rows_accepted,rows_rejected FROM mobility.quality ORDER BY source_month',
    'comparison': 'SELECT count(*) AS differences FROM blue.hourly_indicators b FULL JOIN green.hourly_indicators g USING(hour,zone_id) WHERE b.trip_count IS DISTINCT FROM g.trip_count OR b.avg_duration_min IS DISTINCT FROM g.avg_duration_min OR b.avg_fare_amount IS DISTINCT FROM g.avg_fare_amount',
}
report['sql'] = {}
for key, query in queries.items():
    r = docker('exec','-i','mobility-postgres-1','sh','-c','psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -v ON_ERROR_STOP=1',input='SELECT json_agg(t) FROM ('+query+') t;')
    report['sql'][key] = json.loads(r.stdout.strip() or 'null')
save('docs/audit-runtime.json', report)
print(json.dumps(report, indent=2))
