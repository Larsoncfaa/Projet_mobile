"""An isolated Airflow DAG waits for an actual Swarm worker failure/recovery.

The checkpoint workload is synthetic; production DAG metadata and data are untouched.
"""
from foundation_lib import *
import time

run_id=str(int(time.time()));work=WORK/('swarm-dag-'+run_id);work.mkdir()
name='mobility-defense-airflow-'+run_id
code='''import json,time,docker
from airflow import DAG
from airflow.operators.python import PythonOperator
from pendulum import datetime

def await_recovery():
 client=docker.from_env();manager=client.containers.get('mobility-defense-m1')
 observed_down=False
 print('DEMO_SENSOR_READY',flush=True)
 deadline=time.monotonic()+480
 while time.monotonic()<deadline:
  result=manager.exec_run(['docker','node','ls','--format','{{json .}}'])
  assert result.exit_code==0
  nodes=[json.loads(x) for x in result.output.decode().splitlines()]
  observed_down=observed_down or any(n['Status']=='Down' and '-w' in n['Hostname'] for n in nodes)
  cid=manager.exec_run(['docker','ps','-q','--filter','label=com.docker.swarm.service.name=mobility_postgres']).output.decode().strip()
  query="SELECT progress FROM defense_checkpoint WHERE run_id='RUN_ID_VALUE';"
  result=manager.exec_run(['docker','exec',cid,'sh','-c','psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -c "$1"','proof',query])
  if result.exit_code==0 and result.output.strip()==b'60':
   assert observed_down,'No worker Down state observed'
   return {'checkpoint':60,'worker_failure_observed':True}
  time.sleep(2)
 raise RuntimeError('Checkpoint did not recover after the worker failure')

with DAG('mobility_swarm_recovery_demo',start_date=datetime(2025,1,1,tz='UTC'),schedule=None,catchup=False) as dag:
 task=PythonOperator(task_id='await_swarm_checkpoint_recovery',python_callable=await_recovery)
run=dag.test()
assert run.state=='success'
print('DAG_DEMO_RESULT '+json.dumps({'dag_id':dag.dag_id,'state':run.state,'worker_failure_observed':True,'checkpoint':60,'production_metadata_untouched':True}),flush=True)
'''.replace('RUN_ID_VALUE',run_id)
(work/'driver.py').write_text(code)
try:
    docker('run','-d','--name',name,'--memory','768m','--cpus','1',
        '-e','AIRFLOW_HOME=/lab/home','-e','AIRFLOW__DATABASE__SQL_ALCHEMY_CONN=sqlite:////lab/airflow.db',
        '-e','AIRFLOW__CORE__EXECUTOR=SequentialExecutor','-e','AIRFLOW__CORE__LOAD_EXAMPLES=false',
        '-e','AIRFLOW__METRICS__STATSD_ON=false',
        '--mount','type=bind,source='+str(work)+',target=/lab',
        '--mount','type=bind,source=/var/run/docker.sock,target=/var/run/docker.sock',
        '--entrypoint','bash','localhost:5001/mobility-airflow:1.2.0','-ec',
        'airflow db migrate >/lab/migration-private.log 2>&1 && python /lab/driver.py >/lab/run-private.log 2>&1')
    deadline=time.monotonic()+120;log=work/'run-private.log'
    while time.monotonic()<deadline:
        if log.exists() and 'DEMO_SENSOR_READY' in log.read_text(errors='replace'):break
        if not inspect(name)['State']['Running']:raise RuntimeError('Isolated Airflow did not start; private diagnostic retained')
        time.sleep(2)
    else:raise RuntimeError('Isolated Airflow sensor did not start')
    print('Isolated Airflow DAG is monitoring the Swarm checkpoint',flush=True)
    result=run([sys.executable,'scripts/soutenance_swarm.py','failover'],env=dict(os.environ,MOBILITY_DEMO_RUN_ID=run_id),timeout=600,check=False)
    print(result.stdout,flush=True)
    if result.returncode:
        (work/'failover-private.log').write_text(result.stdout+result.stderr)
        raise RuntimeError('Swarm recovery failed; no production DAG was touched')
    docker('wait',name,timeout=120)
    assert inspect(name)['State']['ExitCode']==0,'Isolated Airflow DAG failed; private log retained'
    line=next(x for x in log.read_text(errors='replace').splitlines() if x.startswith('DAG_DEMO_RESULT '))
    report=json.loads(line[len('DAG_DEMO_RESULT '):]);report['run_id']=run_id
    report['workload']='synthetic durable PostgreSQL checkpoint, not the full NYC dataset'
    save('docs/soutenance-swarm-dag.json',report)
    print('Airflow DAG success after worker failure and durable checkpoint recovery',flush=True)
finally:
    docker('rm','-f',name,check=False)
