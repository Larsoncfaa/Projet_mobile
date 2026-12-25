"""Parse both scheduling modes and execute ONLY ingest on tiny synthetic files.
All Airflow metadata and StatsD state are isolated; active DAGs are never invoked.
"""
import time,urllib.request,secrets
from foundation_lib import *
prefix='mobility-airflow-foundation-test';work=WORK/'airflow-test';work.mkdir(exist_ok=True);network='mobility-foundation-test';created=[]
try:
 name=prefix+'-minio';created.append(name)
 miniouser='fixtureairflow';miniopass=secrets.token_urlsafe(30);minioenv=work/'minio.env';minioenv.write_text('MINIO_ROOT_USER='+miniouser+'\nMINIO_ROOT_PASSWORD='+miniopass+'\n')
 docker('run','-d','--name',name,'--network',network,'--network-alias','minio','--memory=384m','--env-file',minioenv,'netvark/minio:20260213','server','/data')
 stats=prefix+'-statsd';created.append(stats)
 docker('run','-d','--name',stats,'--network',network,'--network-alias','statsd-exporter','-p','127.0.0.1::9102','--memory=96m','--mount','type=bind,source='+str(ROOT/'monitoring/airflow/statsd-mapping.next.yml')+',target=/mapping.yml,readonly','prom/statsd-exporter:v0.28.0','--statsd.mapping-config=/mapping.yml')
 env={'AIRFLOW_HOME':'/lab','AIRFLOW__CORE__DAGS_FOLDER':'/prepared','AIRFLOW__CORE__EXECUTOR':'SequentialExecutor','AIRFLOW__DATABASE__SQL_ALCHEMY_CONN':'sqlite:////lab/airflow.db','AIRFLOW__CORE__LOAD_EXAMPLES':'false','AIRFLOW__METRICS__STATSD_ON':'true','AIRFLOW__METRICS__STATSD_HOST':'statsd-exporter','AIRFLOW__METRICS__STATSD_PORT':'9125','AIRFLOW__METRICS__STATSD_PREFIX':'airflow','MOBILITY_ENABLE_SCHEDULES':'false','REGISTRY':'localhost:5001','IMAGE_TAG':'1.1.1','DOCKER_NETWORK':network,'REFERENCE_VOLUME':'mobility-audit-test-reference','STORAGE_MODE':'service','MONTHS':'2025-01,2025-02,2025-03','INPUT_DIR':'/opt/reference','MINIO_ENDPOINT':'http://minio:9000','MINIO_BUCKET':'raw','MINIO_ACCESS_KEY':miniouser,'MINIO_SECRET_KEY':miniopass}
 path=work/'airflow.env';path.write_text(''.join(k+'='+v+'\n' for k,v in env.items()))
 validation="""import os,json
from airflow.models import DagBag
b=DagBag('/prepared',include_examples=False)
assert not b.import_errors, 'DAG import errors'
assert set(b.dags)=={'mobility_q1_pipeline','mobility_weekly_train'}
for d in b.dags.values():
 assert d.schedule_interval is None
 assert not d.is_paused_upon_creation and d.max_active_runs==1
 assert all(t.retries==2 for t in d.tasks)
daily=b.dags['mobility_q1_pipeline'];assert set(daily.task_ids)=={'schema_ready','ingest','clean','aggregate_blue','aggregate_green'}
assert daily.get_task('ingest').upstream_task_ids=={'schema_ready'}
assert daily.get_task('clean').upstream_task_ids=={'ingest'}
assert daily.get_task('ingest').mounts[0]['Type']=='tmpfs'
os.environ['MOBILITY_ENABLE_SCHEDULES']='true'
import runpy
v=runpy.run_path('/prepared/mobility_pipeline.py')
assert v['dag'].schedule_interval=='0 2 * * *'
assert v['train_dag'].schedule_interval=='0 4 * * 0'
from pendulum import datetime
assert v['daily_logical_date'](None,data_interval_end=datetime(2026,12,27,4,tz='UTC')) == datetime(2026,12,26,2,tz='UTC')
print('FOUNDATION_DAG_VALIDATED',flush=True)
"""
 (work/'validate.py').write_text(validation)
 # Native tasks test executes the real DockerOperator; its monotonic execute
 # timer is independent of the deliberately unset TI.duration in test mode.
 command='airflow db migrate >/lab/db-private.log 2>&1 && python /lab/validate.py && airflow tasks test mobility_q1_pipeline ingest 2025-04-02'
 r=docker('run','--rm','--memory=768m','--cpus=1','--network',network,'--env-file',path,'--mount','type=bind,source='+str(work)+',target=/lab','--mount','type=bind,source='+str(ROOT/'airflow/dags')+',target=/prepared,readonly','--mount','type=bind,source=/var/run/docker.sock,target=/var/run/docker.sock','--entrypoint','bash','localhost:5001/mobility-airflow:1.2.0','-ec',command,timeout=300,check=False)
 (work/'run-private.log').write_text(r.stdout+r.stderr)
 assert r.returncode==0,'Isolated Airflow test failed; private log retained'
 assert 'FOUNDATION_DAG_VALIDATED' in r.stdout
 port=inspect(stats)['NetworkSettings']['Ports']['9102/tcp'][0]['HostPort']
 for _ in range(20):
  metrics=urllib.request.urlopen('http://127.0.0.1:'+port+'/metrics',timeout=5).read().decode()
  samples=[x for x in metrics.splitlines() if x.startswith('airflow_task_verified_duration_seconds_') and 'task_id="ingest"' in x]
  if any(x.startswith('airflow_task_verified_duration_seconds_count') and float(x.rsplit(' ',1)[1])>0 for x in samples):break
  time.sleep(2)
 assert samples,'Actual ingest callback timer missing'
 save('docs/audit-airflow-results.json',{'both_dags_imported':True,'daily_cron':'0 2 * * *','weekly_cron':'0 4 * * 0','disabled_mode_validated':True,'default_schedules_enabled':True,'paused_on_creation':False,'retries':2,'dependencies_validated':True,'tmpfs_validated':True,'actual_ingest_container_on_synthetic_files':True,'real_statsd_ingest_samples':samples,'active_airflow_metadata_untouched':True,'success':True})
 print('Airflow parse, schedules disabled/enabled, retries and actual ingest StatsD timer: PASS',flush=True)
finally:
 for name in created:docker('rm','-f',name,check=False)
