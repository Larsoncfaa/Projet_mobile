"""Bounded synthetic Jobs and actual Prometheus/Loki evidence, no business code."""
import json,time,urllib.request,urllib.parse,datetime,subprocess
from phase_f_lib import *
guard();out={'executed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'tests':[]}
def query(expr):
 u='http://127.0.0.1:9090/api/v1/query?'+urllib.parse.urlencode({'query':expr})
 d=json.load(urllib.request.urlopen(u,timeout=25));assert d['status']=='success';return d['data']['result']
def record(name,ok,detail):
 out['tests'].append({'test':name,'passed':bool(ok),'detail':detail});print(name+': '+('PASS' if ok else 'FAIL'),flush=True)
 (WORK/'observability-results.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
marker='PHASE_F_PROOF_'+str(int(time.time()));out['marker']=marker
def job(name,code):
 old=get('get','jobs','-n','mobility')['items']
 assert name not in [x['metadata']['name'] for x in old],'Proof Job exists; retain evidence, use a new run name.'
 obj={'apiVersion':'batch/v1','kind':'Job','metadata':{'name':name,'namespace':'mobility','labels':{'phase-f':'proof'}},'spec':{'backoffLimit':0,'activeDeadlineSeconds':420,'ttlSecondsAfterFinished':86400,'template':{'metadata':{'labels':{'role':'pipeline','app':'phase-f-proof'}},'spec':{'serviceAccountName':'pipeline','automountServiceAccountToken':False,'restartPolicy':'Never','securityContext':{'runAsNonRoot':True,'runAsUser':10001,'seccompProfile':{'type':'RuntimeDefault'}},'containers':[{'name':'proof','image':'registry.local:5000/mobility-ingest:1.0.0','imagePullPolicy':'IfNotPresent','command':['python','-u','-B','-c',code],'securityContext':{'allowPrivilegeEscalation':False,'readOnlyRootFilesystem':True,'capabilities':{'drop':['ALL']}},'resources':{'requests':{'cpu':'50m','memory':'32Mi'},'limits':{'cpu':'200m','memory':'128Mi'}}}]}}}}
 apply(obj=obj)
suffix=str(int(time.time()));cpu='phase-f-cpu-'+suffix;fail='phase-f-fail-'+suffix;out['jobs']=[cpu,fail]
job(cpu,"import time\na=bytearray(16*1024*1024)\nprint('INFO "+marker+" started',flush=True)\nprint('password=PHASE_F_DROP_CANARY',flush=True)\nend=time.monotonic()+200\nn=0\nwhile time.monotonic()<end:n=(n+1)%1000003\nprint('INFO "+marker+" completed',flush=True)")
job(fail,"print('ERROR "+marker+" deliberate synthetic failure',flush=True);raise SystemExit(1)")
pod=kub('-n','mobility','wait','--for=condition=Ready','pod','-l','job-name='+cpu,'--timeout=90s',check=False,timeout=100)
# Owner joins depend only on real kube-state-metrics; no synthetic zero fallback.
owner='max by(namespace,pod,owner_name) (kube_pod_owner{namespace="mobility",owner_kind="Job",cluster="mobility-lab"})'
cpu_expr='sum by(namespace,owner_name) (rate(container_cpu_usage_seconds_total{job="kubernetes-resource",namespace="mobility",container!="",cluster="mobility-lab"}[2m]) * on(namespace,pod) group_left(owner_name) '+owner+')'
ram_expr='sum by(namespace,owner_name) (container_memory_working_set_bytes{job="kubernetes-resource",namespace="mobility",container!="",cluster="mobility-lab"} * on(namespace,pod) group_left(owner_name) '+owner+')'
for _ in range(18):
 c=query(cpu_expr);m=query(ram_expr)
 cv=[v for v in c if v['metric'].get('owner_name')==cpu and float(v['value'][1])>0]
 mv=[v for v in m if v['metric'].get('owner_name')==cpu and float(v['value'][1])>0]
 if cv and mv:break
 time.sleep(10)
record('Job CPU collected',bool(cv),cv);record('Job RAM collected',bool(mv),mv)
record('Collector targets UP',len([v for v in query('up{job=~"kubernetes-.*"}') if v['value'][1]=='1'])==4,query('up{job=~"kubernetes-.*"}'))
for _ in range(12):
 alerts=query('ALERTS{alertname="KubernetesJobFailed",alertstate="firing",job_name="'+fail+'"}')
 if alerts:break
 time.sleep(10)
record('Synthetic failure alert firing',bool(alerts),alerts)
delivery={'job':fail,'received':False}
for _ in range(12):
 r=subprocess.run(['docker','exec','mobility-prometheus-1','wget','-qO-','http://alertmanager:9093/api/v2/alerts'],capture_output=True,text=True)
 try:a=json.loads(r.stdout)
 except ValueError:a=[]
 matching=[{'name':x['labels'].get('alertname'),'job_name':x['labels'].get('job_name'),'state':x['status']['state']} for x in a if x['labels'].get('job_name')==fail]
 if matching:delivery.update(received=True,alerts=matching);break
 time.sleep(5)
(WORK/'alertmanager-results.json').write_text(json.dumps(delivery,indent=2),encoding='utf-8')
for _ in range(15):
 params={'query':'{project="mobility-k8s",namespace="mobility"} |= "'+marker+'"','limit':100,'start':str((int(time.time())-900)*10**9),'end':str(time.time_ns())}
 try:logs=json.load(urllib.request.urlopen('http://127.0.0.1:3100/loki/api/v1/query_range?'+urllib.parse.urlencode(params),timeout=20))['data']['result']
 except Exception:logs=[]
 if logs:break
 time.sleep(8)
record('Kubernetes logs in existing Loki',bool(logs),{'streams':len(logs),'lines':sum(len(x['values']) for x in logs),'labels':[x['stream'] for x in logs]})
params['query']='{project="mobility-k8s",namespace="mobility"} |= "PHASE_F_DROP_CANARY"'
drop=json.load(urllib.request.urlopen('http://127.0.0.1:3100/loki/api/v1/query_range?'+urllib.parse.urlencode(params),timeout=20))['data']['result']
record('Credential-key log dropped',bool(logs) and not drop,{'matching_streams':len(drop)})
r=kub('-n','mobility','wait','--for=condition=complete','job/'+cpu,'--timeout=240s',check=False,timeout=250)
record('Synthetic CPU Job completed',r.returncode==0,{'job':cpu})
for _ in range(6):
 durations=query('kube_job_status_completion_time{namespace="mobility",job_name="'+cpu+'"} - kube_job_status_start_time{namespace="mobility",job_name="'+cpu+'"}')
 if durations:break
 time.sleep(10)
record('Completed Job duration measured',bool(durations),durations)
# Keep completed CPU proof for dashboard until its TTL. Remove only deliberate failed fixture.
kub('-n','mobility','delete','job',fail,'--wait=false')
out['failed_fixture_removed']=True
(WORK/'observability-results.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
(ROOT/'docs/soutenance-observability.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
(ROOT/'docs/soutenance-alertmanager.json').write_text(json.dumps(delivery,indent=2)+'\n',encoding='utf-8')
if not delivery['received']:raise SystemExit('Synthetic alert was not received by Alertmanager')
if not all(x['passed'] for x in out['tests']):raise SystemExit(1)
