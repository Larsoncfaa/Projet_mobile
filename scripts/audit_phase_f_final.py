"""Read-only phase-F observability evidence; no raw application logs/secrets exported."""
import json,subprocess,datetime,urllib.request,urllib.parse,sqlite3
from phase_f_lib import *
guard();out={'timestamp_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'queries':[]}
def query(expr):
 d=json.load(urllib.request.urlopen('http://127.0.0.1:9090/api/v1/query?'+urllib.parse.urlencode({'query':expr}),timeout=25))
 assert d['status']=='success';out['queries'].append({'expr':expr,'status':d['status'],'result':d['data']['result']});return d['data']['result']
for expr in ['mobility_quality_rows_received','mobility_quality_rows_accepted','mobility_quality_rows_rejected','100 * mobility_quality_rejection_ratio','(time() - mobility_last_success_timestamp_seconds) / 3600 and mobility_last_success_timestamp_seconds > 0','sum by(dag_id,task_id) (airflow_task_duration_seconds_sum) / (sum by(dag_id,task_id) (airflow_task_duration_seconds_count) > 0)','airflow_last_dag_run_state','ALERTS{alertname=~"DataStale|HighRejectionRate|DAGFailure"}','up','prometheus_tsdb_head_series']:
 query(expr)
# The Airflow scheduler performs SELECT only under a read-only transaction.
code="""import json
from airflow.settings import Session
from sqlalchemy import text
s=Session();s.execute(text('SET TRANSACTION READ ONLY'))
r=s.execute(text("select task_id,state,duration,extract(epoch from (end_date-start_date)) as elapsed from task_instance where dag_id='mobility_q1_pipeline' and end_date is not null order by end_date desc limit 15")).mappings().all()
print('AUDIT_JSON='+json.dumps([dict(x) for x in r],default=float));s.rollback();s.close()
"""
r=subprocess.run(['docker','exec','mobility-airflow-scheduler-1','python','-c',code],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=60)
data=[l.split('AUDIT_JSON=',1)[1] for l in r.stdout.splitlines() if l.startswith('AUDIT_JSON=')]
out['airflow_readonly_task_instances']=json.loads(data[0]) if data else [];out['airflow_sql_readonly_success']=bool(data)
# Counts only; real potentially sensitive messages are never copied into reports.
out['loki_log_counts']=[]
for project in ['mobility','mobility-k8s']:
 expr='sum(count_over_time({project="'+project+'"}[1h]))'
 try:
  d=json.load(urllib.request.urlopen('http://127.0.0.1:3100/loki/api/v1/query?'+urllib.parse.urlencode({'query':expr}),timeout=30));out['loki_log_counts'].append({'project':project,'query':expr,'status':d['status'],'result':d['data']['result']})
 except Exception as e:out['loki_log_counts'].append({'project':project,'error_type':type(e).__name__})
names=['mobility-prometheus-1','mobility-grafana-1','mobility-loki-1','mobility-alloy-1','mobility-alertmanager-1']
out['persistence_mounts']=[]
for name in names:
 r=subprocess.run(['docker','inspect',name],capture_output=True,text=True)
 if r.returncode:continue
 d=json.loads(r.stdout)[0]
 out['persistence_mounts'].append({'container':name,'mounts':[{'type':m['Type'],'destination':m['Destination'],'name':m.get('Name'),'read_only':not m['RW']} for m in d['Mounts']]})
out['cronjobs_live']=[{'name':x['metadata']['name'],'suspend':x['spec'].get('suspend',False)} for x in get('get','cronjobs','-n','mobility')['items']]
assert all(x['suspend'] for x in out['cronjobs_live']), 'A business CronJob is active; no changes performed.'
out['migration']=get('get','job','mobility-schema-migration-v1','-n','mobility')['status']
out['global_kubeconfig_exists']=(ROOT.home()/'.kube/config').exists()
# Repeat all provisioned dashboard expressions on live APIs, retaining statuses/counts only.
out['dashboard_queries']=[]
for p in (ROOT/'monitoring/grafana/observability/dashboards').glob('*.json'):
 d=json.loads(p.read_text(encoding='utf-8'))
 variables={'namespace':'mobility','job_name':'.*','service':'.*','project':'mobility','environment':'.*','dag_id':'mobility_q1_pipeline','task_id':'.*','container':'.*','job':'.*','instance':'.*','__rate_interval':'2m','__interval':'1m','__range':'1h'}
 for panel in d['panels']:
  for target in panel.get('targets',[]):
   expr=target.get('expr','')
   if not expr:continue
   for key,value in variables.items():expr=expr.replace('${'+key+'}',value).replace('$'+key,value)
   loki=(target.get('datasource',panel.get('datasource',{})) or {}).get('type')=='loki'
   api='http://127.0.0.1:3100/loki/api/v1/query_range' if loki else 'http://127.0.0.1:9090/api/v1/query'
   try:
    response=json.load(urllib.request.urlopen(api+'?'+urllib.parse.urlencode({'query':expr}),timeout=30));status=response['status'];count=len(response['data']['result'])
   except Exception as e:status='error';count=None
   out['dashboard_queries'].append({'uid':d['uid'],'panel':panel['title'],'status':status,'series':count,'expr':expr})
(ROOT/'docs/phase-f-final-audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('Read-only audit saved, dashboard queries:',len(out['dashboard_queries']),'errors:',sum(x['status']!='success' for x in out['dashboard_queries']))
