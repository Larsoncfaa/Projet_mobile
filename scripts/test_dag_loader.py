"""Read-only DAG loader regression tests, including legacy and wrong bind mounts."""
from foundation_lib import *
import datetime
import yaml


def query(container, statement):
    result = docker('exec', '-i', '-e', 'PGOPTIONS=-c default_transaction_read_only=on',
        container, 'sh', '-c',
        'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -v ON_ERROR_STOP=1',
        input=statement)
    return json.loads(result.stdout)


def snapshot():
    return {
        'dag_runs': query('mobility-airflow-postgres-1', """
            SELECT COALESCE(json_agg(t ORDER BY id),'[]'::json) FROM
            (SELECT id,dag_id,run_id,state,execution_date FROM dag_run
             WHERE dag_id IN ('mobility_q1_pipeline','mobility_weekly_train')) t;
        """),
        'task_instances': query('mobility-airflow-postgres-1', """
            SELECT json_build_object('count',count(*)) FROM task_instance
            WHERE dag_id IN ('mobility_q1_pipeline','mobility_weekly_train');
        """),
        'business': query('mobility-postgres-1', """
            SELECT json_build_object(
                'clean',(SELECT count(*) FROM mobility.clean_trips),
                'blue',(SELECT count(*) FROM blue.hourly_indicators),
                'green',(SELECT count(*) FROM green.hourly_indicators),
                'blue_trips',(SELECT sum(trip_count) FROM blue.hourly_indicators),
                'green_trips',(SELECT sum(trip_count) FROM green.hourly_indicators),
                'forecasts',(SELECT count(*) FROM mobility.forecasts));
        """),
        'stateful': {
            name: {'id': (info := inspect(name))['Id'],
                   'started': info['State']['StartedAt'],
                   'mounts': [{'source': m['Source'], 'target': m['Destination']}
                              for m in info['Mounts']]}
            for name in ['mobility-postgres-1','mobility-airflow-postgres-1','mobility-minio-1']
        },
    }


before = snapshot()
parse_code = """import json
from airflow.models import DagBag
b=DagBag('/opt/airflow/dags',include_examples=False)
assert not b.import_errors, str(b.import_errors)
assert set(b.dags)=={'mobility_q1_pipeline','mobility_weekly_train'}
print('LOADER_JSON '+json.dumps({k:{'fileloc':d.fileloc,'cron':d.schedule_interval} for k,d in b.dags.items()}))
"""
checks = {}
for mode in ['canonical','legacy','self_alias']:
    source = ROOT / 'airflow' / ('dags' if mode == 'canonical' else 'dags_next')
    canonical = ROOT / 'airflow' / ('dags_next' if mode == 'self_alias' else 'dags')
    result = docker('run', '--rm', '--network', 'none',
        '-e', 'AIRFLOW__CORE__LOAD_EXAMPLES=false',
        '-e', 'AIRFLOW__METRICS__STATSD_ON=false',
        '--mount', 'type=bind,source='+str(source)+',target=/opt/airflow/dags,readonly',
        '--mount', 'type=bind,source='+str(canonical)+',target=/opt/airflow/canonical,readonly',
        '--entrypoint', 'python', 'localhost:5001/mobility-airflow:1.2.0',
        '-c', parse_code, timeout=120, check=False)
    combined = result.stdout + result.stderr
    if mode == 'self_alias':
        assert result.returncode != 0
        assert 'Canonical DAG source missing or points to the compatibility loader' in combined
        assert 'RecursionError' not in combined
        checks[mode] = {'self_reference_rejected': True, 'recursion': False}
    else:
        assert result.returncode == 0, 'Isolated loader test failed: '+mode
        line = next(x for x in result.stdout.splitlines() if x.startswith('LOADER_JSON '))
        checks[mode] = {'dags': json.loads(line[len('LOADER_JSON '):]), 'import_errors': 0}
    print(mode+': PASS', flush=True)

active = {}
for service in ['airflow-scheduler','airflow-webserver']:
    result = docker('compose','exec','-T',service,'python','-c',parse_code,timeout=120)
    line = next(x for x in result.stdout.splitlines() if x.startswith('LOADER_JSON '))
    errors = docker('compose','exec','-T',service,'airflow','dags','list-import-errors',timeout=120)
    assert 'No data found' in errors.stdout
    active[service] = {'dags':json.loads(line[len('LOADER_JSON '):]),
        'list_import_errors_exit':errors.returncode, 'list_import_errors_output':errors.stdout.strip(),
        'mounts':[{'source':m['Source'],'target':m['Destination'],'read_only':not m['RW']}
                  for m in inspect('mobility-'+service+'-1')['Mounts']
                  if m['Destination'] in ['/opt/airflow/dags','/opt/airflow/canonical']]}
    print(service+': two DAGs imported, no import errors',flush=True)

compose = json.loads(docker('compose','config','--format','json').stdout)
swarm = yaml.safe_load((ROOT/'swarm/stack.yml').read_text())
kubernetes = list(yaml.safe_load_all(run(['kubectl','kustomize','k8s']).stdout))
assert not any('airflow' in n for n in swarm['services'])
assert not any('airflow' in d.get('metadata',{}).get('name','') for d in kubernetes if d)
paths = {'compose':{n:[{'source':v['source'],'target':v['target'],'read_only':v.get('read_only',False)}
                        for v in s.get('volumes',[]) if v.get('target') in ['/opt/airflow/dags','/opt/airflow/canonical']]
                    for n,s in compose['services'].items() if n.startswith('airflow-') and n!='airflow-postgres'},
         'swarm_airflow_service':False,'kubernetes_airflow_workload':False,
         'kubernetes_cronjobs':[d['metadata']['name'] for d in kubernetes if d and d['kind']=='CronJob']}
after = snapshot()
assert before == after, 'History, business totals or stateful containers changed during the read-only test'
save('docs/audit-dag-loader.json', {'timestamp_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'initial_live_cli_no_errors':True,'isolated':checks,'active':active,'deployment_paths':paths,
    'before':before,'after':after,'history_and_data_preserved':True})
print('History and data unchanged: '+str(len(after['dag_runs']))+' DAG runs; '+str(after['business']['clean'])+' clean trips',flush=True)
