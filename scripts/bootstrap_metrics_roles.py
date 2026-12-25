"""Explicit operator bootstrap, never automatic against active databases."""
import argparse
from foundation_lib import *
p=argparse.ArgumentParser();p.add_argument('--apply',action='store_true');a=p.parse_args()
if not a.apply:print('Plan only: create read-only SQL exporter roles in warehouse and Airflow DB. No database changed.');raise SystemExit()
r=run(['docker','compose','--env-file','.env','--env-file','config/release.env','config','--format','json']);cfg=json.loads(r.stdout)['services']
for service,container,tables in [('sql-exporter','mobility-postgres-1',['mobility.quality']),('airflow-sql-exporter','mobility-airflow-postgres-1',['public.dag_run'])]:
 env=cfg[service]['environment']
 user=env.get('POSTGRES_EXPORTER_USER',env.get('AIRFLOW_METRICS_DB_USER'));password=env.get('POSTGRES_EXPORTER_PASSWORD',env.get('AIRFLOW_METRICS_DB_PASSWORD'))
 assert user and password
 ident='"'+user.replace('"','""')+'"';literal=password.replace("'","''")
 sql=f"DO $$ BEGIN IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='{user.replace(chr(39),chr(39)*2)}') THEN CREATE ROLE {ident}; END IF; END $$;\nALTER ROLE {ident} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '{literal}';\n"
 db='mobility' if service=='sql-exporter' else 'airflow';schema='mobility' if service=='sql-exporter' else 'public'
 sql+=f'GRANT CONNECT ON DATABASE {db} TO {ident}; GRANT USAGE ON SCHEMA {schema} TO {ident}; GRANT SELECT ON '+','.join(tables)+f' TO {ident};'
 docker('exec','-i',container,'sh','-c','psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1',input=sql)
print('Read-only exporter roles prepared; credentials suppressed.')
