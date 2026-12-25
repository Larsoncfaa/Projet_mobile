"""Inspect active Airflow configuration; optionally trigger explicit audit runs."""
from foundation_lib import *
import argparse

p=argparse.ArgumentParser();p.add_argument('--trigger',choices=['daily','weekly']);args=p.parse_args()
if args.trigger:
    dag='mobility_q1_pipeline' if args.trigger=='daily' else 'mobility_weekly_train'
    run_id='audit_1_2_0_'+args.trigger
    code="""from airflow.models import DagRun
from airflow.utils.session import create_session
with create_session() as s:
 print('EXISTS' if s.query(DagRun).filter(DagRun.dag_id==%r,DagRun.run_id==%r).first() else 'ABSENT')
""" % (dag,run_id)
    found=docker('exec','mobility-airflow-scheduler-1','python','-c',code).stdout
    if 'ABSENT' in found:
        docker('exec','mobility-airflow-scheduler-1','airflow','dags','trigger','--run-id',run_id,dag)
    print('Audit run submitted: '+run_id)
code="""import json,hashlib,pathlib
from airflow.models import DagBag,DagRun,DagModel,TaskInstance
from airflow.utils.session import create_session
b=DagBag('/opt/airflow/dags',include_examples=False)
r={'import_errors':b.import_errors,'dags':{},'runs':[],'tasks':[],'dag_sha256':hashlib.sha256(pathlib.Path('/opt/airflow/dags/mobility_pipeline.py').read_bytes()).hexdigest()}
with create_session() as s:
 for name,d in b.dags.items():
  m=s.query(DagModel).filter(DagModel.dag_id==name).one()
  r['dags'][name]={'cron':d.schedule_interval,'paused':m.is_paused,'max_active_runs':d.max_active_runs,'tasks':d.task_ids,'next_run':str(m.next_dagrun),'next_create_after':str(m.next_dagrun_create_after)}
 for x in s.query(DagRun).filter(DagRun.dag_id.in_(list(b.dags))).order_by(DagRun.execution_date.desc()).limit(10):
  r['runs'].append({'dag':x.dag_id,'run_id':x.run_id,'state':x.state,'logical_date':str(x.execution_date)})
 for t in s.query(TaskInstance).filter(TaskInstance.run_id.in_([x['run_id'] for x in r['runs'] if x['run_id'].startswith(('audit_1_2_0_','scheduled__'))])).all():
  r['tasks'].append({'dag':t.dag_id,'run_id':t.run_id,'task':t.task_id,'state':t.state,'duration':t.duration})
print('AUDIT_JSON '+json.dumps(r,default=str))
"""
r=docker('exec','mobility-airflow-scheduler-1','python','-c',code,timeout=120)
line=next(x for x in r.stdout.splitlines() if x.startswith('AUDIT_JSON '))
report=json.loads(line[len('AUDIT_JSON '):])
save('docs/audit-active-dags.json',report)
print(json.dumps(report,indent=2))
