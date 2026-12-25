"""Real container pipeline on tiny synthetic 3-month fixtures, never NYC downloads."""
import time,secrets,datetime,urllib.request,urllib.parse
from foundation_lib import *
from runtime_identities import apply_identities
import pandas as pd,pyarrow as pa,pyarrow.parquet as pq
prefix='mobility-audit-test';network='mobility-foundation-test';work=WORK/'fixture';work.mkdir(exist_ok=True);containers=[]
def execute(*a,**kw):return docker(*a,**kw)
def sql(query):
 return docker('exec',prefix+'-postgres','sh','-c','psql -U "$POSTGRES_USER" -d mobility -At -v ON_ERROR_STOP=1 -c "$1"','test',query)
try:
 if docker('network','inspect',network,check=False).returncode:docker('network','create','--subnet','10.240.90.0/24',network)
 for role,env in [('postgres','POSTGRES_USER=fixture_admin\nPOSTGRES_DB=mobility\nPOSTGRES_PASSWORD='+secrets.token_urlsafe(30)+'\n'),('minio','MINIO_ROOT_USER=fixtureadmin\nMINIO_ROOT_PASSWORD='+secrets.token_urlsafe(30)+'\n')]:
  path=work/(role+'.env');path.write_text(env);name=prefix+'-'+role;containers.append(name)
  command=[] if role=='postgres' else ['server','/data']
  docker('run','-d','--name',name,'--network',network,'--network-alias',role,'--memory','384m' if role=='minio' else '512m','--cpus','1','--env-file',path,{'postgres':'postgres:16-alpine','minio':'netvark/minio:20260213'}[role],*command)
 for _ in range(60):
  if docker('exec',prefix+'-postgres','pg_isready','-U','fixture_admin','-d','mobility',check=False).returncode==0:break
  time.sleep(2)
 docker('exec','-i',prefix+'-postgres','psql','-U','fixture_admin','-d','mobility','-v','ON_ERROR_STOP=1',input=(ROOT/'role1-mobilite/sql/init.sql').read_text())
 identities=apply_identities(prefix+'-postgres',prefix+'-minio',network,work/'identities')
 fixture=work/'input';fixture.mkdir(exist_ok=True)
 pd.DataFrame({'LocationID':[1,2],'Borough':['Synthetic','Synthetic'],'Zone':['Lab A','Lab B'],'service_zone':['Lab','Lab']}).to_csv(fixture/'taxi_zone_lookup.csv',index=False)
 for month in ['2025-01','2025-02','2025-03']:
  start=pd.Timestamp(month+'-01');end=start+pd.offsets.MonthBegin(1);hours=pd.date_range(start,end,freq='h',inclusive='left');rows=[]
  for h in hours:
   for zone in [1,2]:rows.append({'tpep_pickup_datetime':h,'tpep_dropoff_datetime':h+pd.Timedelta(minutes=12),'PULocationID':zone,'DOLocationID':3-zone,'trip_distance':2.,'fare_amount':12.,'tip_amount':2.})
  # One known reject per month; stable row indices and no production data.
  bad=dict(rows[0]);bad['fare_amount']=-1;rows.append(bad);pq.write_table(pa.Table.from_pandas(pd.DataFrame(rows)),fixture/('yellow_tripdata_'+month+'.parquet'))
 reference=prefix+'-reference';results=prefix+'-results';docker('volume','create',reference);docker('volume','create',results)
 seed=prefix+'-seed';docker('create','--name',seed,'--mount','type=volume,source='+reference+',target=/reference','--entrypoint','sh','postgres:16-alpine','-c','true');docker('cp',str(fixture)+'/.',seed+':/reference');docker('rm',seed)
 # Fix result volume ownership once, on a newly created test volume only.
 docker('run','--rm','--mount','type=volume,source='+results+',target=/out','--entrypoint','sh','postgres:16-alpine','-c','chown 10001:10001 /out')
 base={'STORAGE_MODE':'service','MONTHS':'2025-01,2025-02,2025-03','MINIO_ENDPOINT':'http://minio:9000','MINIO_BUCKET':'raw','POSTGRES_HOST':'postgres','POSTGRES_DB':'mobility','INPUT_DIR':'/opt/reference','RESULTS_DIR':'/opt/mobility/results','MODEL_THREADS':'1','FORECAST_ORIGIN':'2025-04-01','TMPDIR':'/tmp/mobility'}
 def step(module,role='pipeline',extra=None):
  env={**base,**identities[role],**(extra or {})}
  if module in ['ingest','clean']:env.update(identities['ingest' if module=='ingest' else 'reader'])
  if module=='migrate':env['MOBILITY_GRANT_LAB_ROLES']='true'
  path=work/(module+'-'+role+'.env');path.write_text(''.join(k+'='+v+'\n' for k,v in env.items()))
  image='localhost:5001/mobility-'+('ingest' if module=='migrate' else module)+':1.2.0'
  r=docker('run','--rm','--memory=512m','--cpus=1','--network',network,'--env-file',path,'--mount','type=volume,source='+reference+',target=/opt/reference,readonly','--mount','type=volume,source='+results+',target=/opt/mobility/results','--tmpfs','/tmp/mobility:rw,size=128m','--entrypoint','python',image,'-m','mobility.'+module,timeout=240)
  (work/(module+'.log')).write_text(r.stdout+r.stderr)
 step('migrate','migrator');snapshots=[];objects=[]
 for iteration in range(2):
  step('ingest');step('clean');step('aggregate',extra={'AGG_SCHEMA':'blue'});step('aggregate',extra={'AGG_SCHEMA':'green'});step('train','train')
  object_code="import json; from mobility.common import *; print(json.dumps([{k:str(o[k]) for k in ['Key','ETag','LastModified','Size']} for o in s3_client().list_objects_v2(Bucket=BUCKET)['Contents']],sort_keys=True))"
  objects.append(json.loads(docker('run','--rm','--network',network,'--env-file',work/'ingest-pipeline.env','--entrypoint','python','localhost:5001/mobility-ingest:1.2.0','-c',object_code).stdout))
  signature=json.loads(sql("SELECT json_build_object('clean',(select count(*) from mobility.clean_trips),'blue',(select count(*) from blue.hourly_indicators),'green',(select count(*) from green.hourly_indicators),'forecasts',(select count(*) from mobility.forecasts),'rejected',(select sum(rows_rejected) from mobility.quality),'forecast_hash',(select md5(string_agg(row(f.*)::text,'' order by hour,zone_id)) from mobility.forecasts f),'blue_hash',(select md5(string_agg(row(b.*)::text,'' order by hour,zone_id)) from blue.hourly_indicators b));").stdout);snapshots.append(signature);print('Synthetic pipeline pass '+str(iteration+1)+': '+json.dumps(signature),flush=True)
 assert snapshots[0]==snapshots[1]
 assert objects[0]==objects[1]
 assert 'unchanged; skipped' in (work/'clean.log').read_text()
 assert 'unchanged; skipped' in (work/'aggregate.log').read_text()
 coverage=json.loads(sql("SELECT json_build_object('hours',count(distinct hour),'zones',count(distinct zone_id),'rows',count(*),'min',min(hour),'max',max(hour)) FROM mobility.forecasts;").stdout)
 assert coverage['hours']==168 and coverage['rows']==168*coverage['zones']
 print('Forecast coverage: '+json.dumps(coverage),flush=True)
 # Verify DDL denial for both real runtime logins.
 for role in ['pipeline','train']:
  result=docker('exec',prefix+'-postgres','psql','-U','mobility_'+role,'-d','mobility','-v','ON_ERROR_STOP=1','-c','CREATE SCHEMA must_not_exist;',check=False)
  assert result.returncode!=0
 # Verify PostgreSQL enforcement with a real separate login, not SET ROLE alone.
 r=docker('exec',prefix+'-postgres','psql','-U','mobility_dashboard','-d','mobility','-v','ON_ERROR_STOP=1','-c','DELETE FROM mobility.forecasts;',check=False);assert r.returncode!=0
 save('docs/audit-pipeline-results.json',{'release':'1.2.0','fixture':'Synthetic 2 zones, 3 months hourly grid plus 3 invalid rows; no NYC file downloaded','first':snapshots[0],'second':snapshots[1],'minio_objects_unchanged':objects[0]==objects[1],'forecast_coverage':coverage,'incremental_skips_verified':True,'idempotent':True,'runtime_roles_without_ddl':True,'dashboard_write_denied':True,'migration_before_business':True,'success':True})
 # Unit tests mount current sources into the retained development-dependency
 # image. The two complete passes above exercise the optimized 1.2.0 runtimes.
 r=docker('run','--rm','--network','none','--mount','type=bind,source='+str(ROOT/'role1-mobilite/mobility')+',target=/opt/mobility/mobility,readonly','--mount','type=bind,source='+str(ROOT/'role1-mobilite/tests')+',target=/tests,readonly','--entrypoint','python','localhost:5001/mobility-train:1.1.1','-m','pytest','-q','-p','no:cacheprovider','/tests/test_pipeline.py',timeout=120)
 print('Pipeline unit tests: '+r.stdout.strip(),flush=True)
 docker('run','--rm','--network','none','--entrypoint','python','localhost:5001/mobility-ingest:1.2.0','-m','pip','check')
finally:
 for name in containers:docker('rm','-f',name,check=False)
 # Test volumes retained; no existing volume deletion.
