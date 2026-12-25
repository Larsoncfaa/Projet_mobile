"""Canonical daily processing and independent weekly training DAGs."""
import os
import time
from datetime import timedelta
from airflow import DAG
from airflow.providers.docker.operators.docker import DockerOperator
from airflow.sensors.external_task import ExternalTaskSensor
from airflow.stats import Stats
from docker.types import Mount
from pendulum import datetime

registry=os.getenv('REGISTRY','localhost:5001');tag=os.getenv('IMAGE_TAG','1.2.0')
network=os.getenv('DOCKER_NETWORK','mobility_processing')
enabled=os.getenv('MOBILITY_ENABLE_SCHEDULES','true').lower()=='true'
environment={n:os.environ[n] for n in ('STORAGE_MODE','MONTHS','MINIO_ENDPOINT','MINIO_BUCKET','POSTGRES_HOST','POSTGRES_PORT','POSTGRES_DB','MIN_FARE','MAX_FARE','MAX_DURATION_MIN','BATCH_SIZE','MODEL_THREADS','MODEL_VERSION','FORECAST_ORIGIN','INPUT_DIR','DATA_DIR','RESULTS_DIR','MOBILITY_REQUIRE_MIGRATION') if n in os.environ}
def credentials(role):
    result={}
    for field in ['POSTGRES_USER','POSTGRES_PASSWORD']:
        value=os.getenv(role.upper()+'_'+field,os.getenv(field,''))
        if value:result[field]=value
    return result
class RuntimeDockerOperator(DockerOperator):
    """Measure the actual execute span, also when TI test mode has no duration.
    Separate metric family avoids counting native and instrumented timers twice.
    Only successful executions are observed; no fake value for a missing duration.
    """
    def execute(self,context):
        started=time.monotonic()
        result=super().execute(context)
        Stats.timing('mobility.task_runtime.'+self.dag_id+'.'+self.task_id,(time.monotonic()-started)*1000)
        return result
def mounts():
    out=[Mount(target='/tmp/mobility',source=None,type='tmpfs',tmpfs_size=2**31,tmpfs_mode=0o1777)]
    if os.getenv('REFERENCE_VOLUME'):out.append(Mount(source=os.environ['REFERENCE_VOLUME'],target='/opt/reference',type='volume',read_only=True))
    if os.getenv('REFERENCE_HOST_PATH'):out.append(Mount(source=os.environ['REFERENCE_HOST_PATH'],target='/opt/reference',type='bind',read_only=True))
    if os.getenv('RESULTS_VOLUME'):out.append(Mount(source=os.environ['RESULTS_VOLUME'],target='/opt/mobility/results',type='volume'))
    return out
def task(task_id,module,role='pipeline',**extra):
    env={**environment,**credentials(role),**extra}
    if module in ['ingest','clean']:
        prefix='INGEST' if module=='ingest' else 'READER'
        for field in ['MINIO_ACCESS_KEY','MINIO_SECRET_KEY']:
            value=os.getenv(prefix+'_'+field,os.getenv(field,''))
            if value:env[field]=value
    private={k:env.pop(k) for k in list(env) if k in ['POSTGRES_USER','POSTGRES_PASSWORD','MINIO_ACCESS_KEY','MINIO_SECRET_KEY']}
    return RuntimeDockerOperator(task_id=task_id,image=registry+'/mobility-'+module+':'+tag,command=['python','-m','mobility.'+module],docker_url='unix://var/run/docker.sock',network_mode=network,environment=env,private_environment=private,mounts=mounts(),mount_tmp_dir=False,auto_remove='success')
defaults={'retries':2,'retry_delay':timedelta(minutes=5),'retry_exponential_backoff':True}
with DAG('mobility_q1_pipeline',start_date=datetime(2025,1,1,tz='UTC'),schedule='0 2 * * *' if enabled else None,catchup=False,max_active_runs=1,is_paused_upon_creation=False,default_args=defaults,tags=['mobility','daily']) as dag:
    schema_ready=RuntimeDockerOperator(task_id='schema_ready',image=registry+'/mobility-ingest:'+tag,command=['python','-m','mobility.migrate','--check','--wait-seconds','120'],docker_url='unix://var/run/docker.sock',network_mode=network,environment=environment,private_environment=credentials('pipeline'),mount_tmp_dir=False,auto_remove='success')
    ingest=task('ingest','ingest');clean=task('clean','clean')
    blue=task('aggregate_blue','aggregate',AGG_SCHEMA='blue');green=task('aggregate_green','aggregate',AGG_SCHEMA='green')
    schema_ready >> ingest >> clean >> [blue,green]
def daily_logical_date(logical_date,**context):
    # Follow the newest eligible daily run, including queued/running runs, so
    # training cannot race an ongoing refresh or use a stale successful run.
    # On first activation catchup=False may create an old weekly interval: a
    # more recent daily run is valid for this refresh of the current warehouse.
    run = context.get('dag_run')
    if run is not None:
        from airflow.models import DagRun
        from airflow.utils.session import create_session
        with create_session() as session:
            query = session.query(DagRun).filter(DagRun.dag_id == 'mobility_q1_pipeline')
            if run.run_type != 'manual':
                boundary = context['data_interval_end'].start_of('day').add(hours=2)
                query = query.filter(DagRun.data_interval_end >= boundary)
            latest = query.order_by(DagRun.execution_date.desc()).first()
            if latest is not None:
                return latest.execution_date
    # Sunday 04:00 depends on the daily interval ending Sunday 02:00.
    return context['data_interval_end'].start_of('day').subtract(days=1).add(hours=2)
with DAG('mobility_weekly_train',start_date=datetime(2025,1,1,tz='UTC'),schedule='0 4 * * 0' if enabled else None,catchup=False,max_active_runs=1,is_paused_upon_creation=False,default_args=defaults,tags=['mobility','weekly']) as train_dag:
    ready=ExternalTaskSensor(task_id='wait_daily_success',external_dag_id='mobility_q1_pipeline',external_task_id=None,allowed_states=['success'],failed_states=['failed'],execution_date_fn=daily_logical_date,mode='reschedule',poke_interval=60,timeout=6*3600)
    train=task('train','train',role='train',AGG_SCHEMA='blue');ready >> train
