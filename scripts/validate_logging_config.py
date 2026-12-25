"""Native configuration checks, without starting existing services."""
import datetime,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
checks=[('loki',['docker','run','--rm','--network','none','--mount',f'type=bind,source={ROOT / "monitoring/loki"},target=/etc/loki,readonly','grafana/loki:3.6.3','-config.file=/etc/loki/loki.yml','-verify-config=true']),('alloy',['docker','run','--rm','--network','none','-e','MOBILITY_PROJECT=mobility','-e','MOBILITY_ENVIRONMENT=local','--mount',f'type=bind,source={ROOT / "monitoring/alloy"},target=/etc/alloy,readonly','grafana/alloy:v1.12.2','validate','/etc/alloy/config.alloy']),('proxy-python',['docker','run','--rm','--network','none','--read-only','--user','65534:0','--cap-drop','ALL','--mount',f'type=bind,source={ROOT / "monitoring/docker-log-proxy/proxy.py"},target=/app/proxy.py,readonly','python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34','python','-B','-c',"compile(open('/app/proxy.py').read(),'/app/proxy.py','exec')"])]
report={'timestamp_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'checks':[],'images':[]}
for name,argv in checks:
 r=subprocess.run(argv,capture_output=True,text=True,encoding='utf-8',errors='replace');report['checks'].append({'name':name,'exit_code':r.returncode});print(name+': '+('PASS' if r.returncode==0 else 'FAIL'))
for image in ['grafana/loki:3.6.3','grafana/alloy:v1.12.2','aquasec/trivy:0.68.2','python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34']:
 r=subprocess.run(['docker','image','inspect',image],capture_output=True,text=True)
 if r.returncode:report['images'].append({'image':image,'available':False});continue
 d=json.loads(r.stdout)[0];report['images'].append({'image':image,'available':True,'id':d['Id'],'repo_digests':d['RepoDigests']})
report['success']=all(x['exit_code']==0 for x in report['checks']) and all(x['available'] for x in report['images'])
(ROOT/'monitoring/validation/logging-native.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
if not report['success']:raise SystemExit(1)
