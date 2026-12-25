"""Final non-destructive checks and a filtered, shareable phase-F evidence report."""
import subprocess,json,hashlib,datetime,sqlite3,urllib.request
from phase_f_lib import *
guard();checks=[]
def check(name,ok,detail=None):
 checks.append({'test':name,'passed':bool(ok),'detail':detail});print(name+': '+('PASS' if ok else 'FAIL'),flush=True)
def cmd(*args):return subprocess.run(list(map(str,args)),cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace')
for path in (ROOT/'lab/phase-f').glob('*.json'):json.loads(path.read_text(encoding='utf-8'))
json.loads((ROOT/'monitoring/grafana/observability/dashboards/mobility-kubernetes.json').read_text(encoding='utf-8'))
check('JSON manifests and dashboard',True)
r=kub('apply','--dry-run=server','-k',ROOT/'lab/phase-f',timeout=180);check('Full overlay server dry-run',r.returncode==0)
r=kub('-n','mobility-monitoring','exec','deployment/alloy-k8s','--','alloy','validate','/etc/alloy/config.alloy');check('Alloy native validate',r.returncode==0)
r=cmd('docker','exec','mobility-prometheus-1','promtool','check','config','/etc/prometheus/prometheus.yml');check('Prometheus config and rules',r.returncode==0)
for test in ['alerts.test.yml','kubernetes.test.yml']:
 r=cmd('docker','run','--rm','--pull=never','--network','none','--entrypoint','promtool','--mount','type=bind,src='+str(ROOT/'monitoring/prometheus')+',dst=/work,readonly','--workdir','/work/tests','prom/prometheus:v3.13.7','test','rules',test)
 check('promtool '+test,r.returncode==0,r.stdout.strip() if r.returncode==0 else r.stderr[:500])
r=cmd('docker','compose','config','-q');check('docker compose config -q',r.returncode==0)
r=cmd('git','diff','--check');check('git diff --check',r.returncode==0,r.stdout.strip())
b=json.loads((WORK/'baseline.json').read_text(encoding='utf-8'));hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in b['source_hashes'].items()};check('Member 4 and SQL sources unchanged',all(hashes.values()),hashes)
ids=[x['id'] for x in b['containers']];r=cmd('docker','inspect',*ids)
states=json.loads(r.stdout) if r.returncode==0 else []
preserved=[]
for x in b['containers']:
 now=next((s for s in states if s['Id']==x['id']),None)
 preserved.append({'name':x['name'],'same_container_and_started_at':bool(now and now['State']['StartedAt']==x['started'] and now['RestartCount']==x['restarts']),'running':bool(now and now['State']['Running'])})
check('Existing Compose containers preserved',all(x['same_container_and_started_at'] and x['running'] for x in preserved),preserved)
# API queries validated during real Jobs, not just syntactically parsed.
proof={}
for name in ['access-results','observability-results','grafana-results','alertmanager-results','dashboard-queries']:
 p=WORK/(name+'.json')
 if p.exists():proof[name]=json.loads(p.read_text(encoding='utf-8'))
 else:check('Evidence '+name,False,'Missing executed test result')
for row in proof.get('access-results',[]):check(row['test'],row['passed'],row['detail'])
for row in proof.get('observability-results',{}).get('tests',[]):check(row['test'],row['passed'],row['detail'])
if 'alertmanager-results' in proof:check('Alertmanager received synthetic failure',proof['alertmanager-results']['received'])
if 'grafana-results' in proof:check('Grafana fresh and copied DB repeated startups',len(proof['grafana-results'])==4 and all(x['provisioned'] for x in proof['grafana-results']))
if 'dashboard-queries' in proof:check('All dashboard queries executed',len(proof['dashboard-queries'])==10 and all(x['status']=='success' for x in proof['dashboard-queries']))
report={'timestamp_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'cluster':'mobility-lab','business_workloads_started':False,'checks':checks,'evidence':proof,'success':all(x['passed'] for x in checks)}
(ROOT/'docs/phase-f-results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
if not report['success']:raise SystemExit(1)
