"""Fast read-only readiness check; security findings remain separate and visible."""
from foundation_lib import *
from phase_f_lib import kub
import urllib.request,datetime

checks=[]
def check(name,passed,detail=None):
    checks.append({'check':name,'passed':bool(passed),'detail':detail})
    print(name+': '+('PASS' if passed else 'FAIL'),flush=True)
for name,url in [('dashboard','http://127.0.0.1:8501/_stcore/health'),('Grafana','http://127.0.0.1:3000/api/health'),('Prometheus','http://127.0.0.1:9090/-/ready'),('Loki','http://127.0.0.1:3100/ready'),('MinIO','http://127.0.0.1:9000/minio/health/live'),('Airflow','http://127.0.0.1:8089/health'),('metrics tunnel','http://127.0.0.1:19341/healthz')]:
    try:
        with urllib.request.urlopen(url,timeout=8) as response:check(name,response.status==200)
    except Exception as e:check(name,False,type(e).__name__)
try:
    targets=json.load(urllib.request.urlopen('http://127.0.0.1:9090/api/v1/targets',timeout=10))['data']['activeTargets']
    check('Prometheus targets',all(t['health']=='up' for t in targets),{'up':sum(t['health']=='up' for t in targets),'total':len(targets)})
except Exception as e:check('Prometheus targets',False,type(e).__name__)
try:
    nodes=[json.loads(x) for x in docker('exec','mobility-defense-m1','docker','node','ls','--format','{{json .}}',timeout=20).stdout.splitlines()]
    check('Swarm 3 managers + 2 workers',len(nodes)==5 and all(n['Status']=='Ready' for n in nodes) and sum(bool(n.get('ManagerStatus')) for n in nodes)==3)
    services=docker('exec','mobility-defense-m1','docker','service','ls','--format','{{.Name}} {{.Replicas}}',timeout=20).stdout
    check('Swarm storage and global exporters',all(s in services for s in ['mobility_postgres 1/1','mobility_minio 1/1','mobility_node-exporter 5/5']))
except Exception as e:check('Swarm',False,type(e).__name__)
try:
    deployment=json.loads(kub('-n','mobility','get','deployment','dashboard','-o','json').stdout)
    check('Kubernetes dashboard',deployment['status'].get('availableReplicas',0)>=2)
    hpa=json.loads(kub('-n','mobility','get','hpa','dashboard','-o','json').stdout)
    check('Kubernetes HPA metrics',bool(hpa['status'].get('currentMetrics')),{'replicas':hpa['status'].get('currentReplicas')})
    claims=json.loads(kub('-n','mobility','get','pvc','-o','json').stdout)['items']
    check('Kubernetes PVC',all(x['status']['phase']=='Bound' for x in claims),len(claims))
    crons=json.loads(kub('-n','mobility','get','cronjobs','-o','json').stdout)['items']
    check('Isolated synthetic CronJobs active',len(crons)==2 and all(not x['spec'].get('suspend',False) and x['metadata'].get('labels',{}).get('soutenance-dataset')=='synthetic' for x in crons))
except Exception as e:check('Kubernetes',False,type(e).__name__)
scan=json.loads((ROOT/'security/reports/soutenance-1.2.0-summary.json').read_text())
check('Six Trivy scans complete',scan['all_scans_complete'])
report={'timestamp':datetime.datetime.now(datetime.timezone.utc).isoformat(),'functional_ready':all(x['passed'] for x in checks),'checks':checks,'security_policy_pass':scan['policy_pass'],'security_findings_not_suppressed':True,'report_pdf_exists':(ROOT/'docs/rapport.pdf').exists()}
save('docs/soutenance-preflight.json',report)
print('Functional readiness:',report['functional_ready'],'Security policy:',report['security_policy_pass'])
if not report['functional_ready']:raise SystemExit(1)
