"""Prepare separated runtime identities; --apply is an explicit operator action.
Production data is never changed by the default planning command.
"""
import argparse,secrets
from foundation_lib import *
MC='netvark/mc@sha256:e3f00efe7528001269aec430d74809b57123d8f280afaa8a31d5cc95000c8803'
def plan(directory):
 directory.mkdir(parents=True,exist_ok=True);p=directory/'identities.json'
 if p.exists():d=json.loads(p.read_text())
 else:
  d={}
  for role in ['pipeline','train','dashboard','migrator']:d[role]={'POSTGRES_USER':'mobility_'+role,'POSTGRES_PASSWORD':secrets.token_urlsafe(30)}
  for role in ['ingest','reader','jupyter']:d[role]={'MINIO_ACCESS_KEY':'mobility'+role+secrets.token_hex(5),'MINIO_SECRET_KEY':secrets.token_urlsafe(30)}
 p.write_text(json.dumps(d,indent=2));lines=[]
 for role,fields in d.items():
  for key,value in fields.items():lines.append(role.upper()+'_'+key+'='+value)
 (directory/'identities.env').write_text('\n'.join(lines)+'\n')
 for role in ['pipeline','train','dashboard','migrator']:
  values={**d[role],'POSTGRES_HOST':'postgres','POSTGRES_DB':'mobility','MOBILITY_REQUIRE_MIGRATION':'true'}
  if role=='migrator':values['MOBILITY_GRANT_LAB_ROLES']='true'
  (directory/('db-'+role+'.env')).write_text(''.join(k+'='+v+'\n' for k,v in values.items()))
 return d
def apply_identities(pg,mio,network,directory):
 d=plan(directory);sql=''
 for role in ['pipeline','train','dashboard','migrator']:
  name=d[role]['POSTGRES_USER'];password=d[role]['POSTGRES_PASSWORD']
  sql+=f"DO $$ BEGIN IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='{name}') THEN CREATE ROLE {name}; END IF; END $$;\nALTER ROLE {name} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD '{password}';\n"
 sql+='''REVOKE ALL ON DATABASE mobility FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE mobility TO mobility_pipeline,mobility_train,mobility_dashboard,mobility_migrator;
GRANT CREATE ON DATABASE mobility TO mobility_migrator;
GRANT USAGE,CREATE ON SCHEMA mobility,blue,green TO mobility_migrator;
REVOKE CREATE ON SCHEMA mobility,blue,green FROM mobility_pipeline,mobility_train,mobility_dashboard;
ALTER SCHEMA mobility OWNER TO mobility_migrator;
ALTER SCHEMA blue OWNER TO mobility_migrator;
ALTER SCHEMA green OWNER TO mobility_migrator;
DO $$ DECLARE t record; BEGIN FOR t IN SELECT schemaname,tablename FROM pg_tables WHERE schemaname IN ('mobility','blue','green') LOOP EXECUTE format('ALTER TABLE %I.%I OWNER TO mobility_migrator',t.schemaname,t.tablename); END LOOP; END $$;
GRANT USAGE ON SCHEMA mobility,blue,green TO mobility_pipeline,mobility_train,mobility_dashboard;
GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA mobility,blue,green TO mobility_pipeline;
GRANT SELECT ON ALL TABLES IN SCHEMA mobility,blue,green TO mobility_train,mobility_dashboard;
GRANT INSERT,UPDATE,DELETE ON mobility.forecasts,mobility.model_evaluations TO mobility_train;
ALTER ROLE mobility_dashboard SET default_transaction_read_only=on;
'''
 docker('exec','-i',pg,'sh','-c','psql -U "$POSTGRES_USER" -d mobility -v ON_ERROR_STOP=1',input=sql)
 root=dict(v.split('=',1) for v in inspect(mio)['Config']['Env'] if '=' in v)
 ip=inspect(mio)['NetworkSettings']['Networks'][network]['IPAddress']
 envfile=directory/'minio-bootstrap.env';envfile.write_text('MINIO_ROOT_USER='+root['MINIO_ROOT_USER']+'\nMINIO_ROOT_PASSWORD='+root['MINIO_ROOT_PASSWORD']+'\n'+(directory/'identities.env').read_text())
 policies=json.loads((ROOT/'lab/phase-f/s3-policies.json').read_text())['data']
 for name,data in policies.items():(directory/name).write_text(data)
 script='set -eu\nmc alias set target http://'+ip+':9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null\nmc mb --ignore-existing target/raw >/dev/null\n'
 for role in ['ingest','reader','jupyter']:
  key=d[role]['MINIO_ACCESS_KEY'];script+='mc admin policy create target mobility-'+role+' /setup/'+role+'.json >/dev/null\nmc admin user add target "$'+role.upper()+'_MINIO_ACCESS_KEY" "$'+role.upper()+'_MINIO_SECRET_KEY" >/dev/null\nmc admin policy attach target mobility-'+role+' --user "$'+role.upper()+'_MINIO_ACCESS_KEY" >/dev/null\n'
 (directory/'bootstrap.sh').write_text(script,newline='\n')
 r=docker('run','--rm','--memory=384m','--network',network,'--env-file',envfile,'--mount','type=bind,source='+str(directory)+',target=/setup,readonly','--entrypoint','/bin/sh',MC,'/setup/bootstrap.sh',timeout=180,check=False)
 if r.returncode:
  (directory/'bootstrap-private.log').write_text(r.stdout+r.stderr)
  raise RuntimeError('MinIO identity bootstrap failed; private diagnostic retained')
 return d
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--apply',action='store_true');p.add_argument('--postgres',default='mobility-postgres-1');p.add_argument('--minio',default='mobility-minio-1');p.add_argument('--network',default='mobility_storage');a=p.parse_args();directory=WORK/'runtime-identities';plan(directory)
 if a.apply:apply_identities(a.postgres,a.minio,a.network,directory);print('Runtime identities applied explicitly; application containers unchanged.')
 else:print('Private identity plan prepared only. Existing PostgreSQL/MinIO unchanged.')
