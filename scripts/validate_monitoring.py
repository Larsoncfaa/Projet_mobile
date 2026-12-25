"""Read-only audit of PromQL, dashboard JSON and active metric availability."""
import argparse,datetime,json,re,urllib.request,urllib.parse
from pathlib import Path
parser=argparse.ArgumentParser();parser.add_argument('--url',default='http://localhost:9090');parser.add_argument('--output',default='monitoring/validation/latest-audit.json');args=parser.parse_args()
def api(path,params=None):
 url=args.url+'/api/v1/'+path
 if params:url+='?'+urllib.parse.urlencode(params)
 with urllib.request.urlopen(url,timeout=30) as r: data=json.load(r)
 if data['status']!='success':raise RuntimeError(data)
 return data['data']
report={'timestamp_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'queries':[],'metrics':api('label/__name__/values')}
expressions=[]
for p in Path('monitoring/grafana/observability/dashboards').glob('*.json'):
 d=json.loads(p.read_text(encoding='utf-8'));assert len({x['id'] for x in d['panels']})==len(d['panels'])
 for panel in d['panels']:
  if panel['datasource'].get('type') != 'prometheus': continue
  for t in panel['targets']:
   expr=t['expr'].replace('$__rate_interval','5m').replace('$dag','mobility_q1_pipeline').replace('$project','mobility').replace('$service','.+')
   expressions.append((d['uid']+': '+panel['title'],expr))
for p in Path('monitoring/prometheus/rules').glob('*.yml'):
 expressions += [(p.name,expr) for expr in re.findall(r'^\s+expr: (.+)$',p.read_text(encoding="utf-8"),re.M)]
expressions += [('duration history 7d','max_over_time(airflow_task_duration_seconds_count[7d])'),('duration active','airflow_task_duration_seconds_count'),('targets','up'),('cadvisor project/service labels','count by(container_label_com_docker_compose_project,container_label_com_docker_compose_service) (container_memory_working_set_bytes{job="cadvisor",image!=""})')]
for source,expr in expressions:
 result=api('query',{'query':expr});report['queries'].append({'source':source,'expr':expr,'result':result})
# Validate variable expressions with their equivalent Prometheus label-series selector.
for selector in ['airflow_last_dag_run_state','container_memory_working_set_bytes{container_label_com_docker_compose_project="mobility"}']:
 assert isinstance(api('series',{'match[]':selector}),list)
p=Path(args.output);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(f'{len(expressions)} expressions validées ; dashboards JSON valides ; rapport : {p}')
for q in report['queries']:
 if q['source'].startswith('duration'):print(q['source'],json.dumps(q['result']))
