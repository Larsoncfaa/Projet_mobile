"""Generate a new private environment. Never overwrites an existing deployment."""
import argparse,secrets,base64
from foundation_lib import *
p=argparse.ArgumentParser();p.add_argument('--airflow-admin-email',required=True);p.add_argument('--output',type=pathlib.Path,default=ROOT/'.env');a=p.parse_args()
if a.output.exists():raise SystemExit('Environment already exists; preserved. Do not overwrite credentials of existing volumes.')
values={'POSTGRES_USER':'mobility_admin','POSTGRES_PASSWORD':secrets.token_urlsafe(32),'MINIO_ROOT_USER':'mobilityroot'+secrets.token_hex(5),'MINIO_ROOT_PASSWORD':secrets.token_urlsafe(32),'AIRFLOW_DB_PASSWORD':secrets.token_urlsafe(32),'AIRFLOW_ADMIN_USERNAME':'mobility_admin','AIRFLOW_ADMIN_PASSWORD':secrets.token_urlsafe(32),'AIRFLOW_ADMIN_EMAIL':a.airflow_admin_email,'AIRFLOW_WEBSERVER_SECRET_KEY':secrets.token_urlsafe(32),'AIRFLOW_FERNET_KEY':base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),'JUPYTER_TOKEN':secrets.token_urlsafe(32),'POSTGRES_EXPORTER_PASSWORD':secrets.token_urlsafe(32),'AIRFLOW_METRICS_DB_PASSWORD':secrets.token_urlsafe(32)}
values.update(MINIO_ACCESS_KEY=values['MINIO_ROOT_USER'],MINIO_SECRET_KEY=values['MINIO_ROOT_PASSWORD'])
lines=[]
for line in (ROOT/'.env.example').read_text().splitlines():
 if '=' in line and not line.lstrip().startswith('#'):
  name=line.split('=',1)[0];line=name+'='+values.get(name,line.split('=',1)[1])
 lines.append(line)
with a.output.open('x',encoding='utf-8',newline='\n') as f:f.write('\n'.join(lines)+'\n')
print('Private environment generated; no values displayed. Apply separated runtime identities before starting consumers.')
