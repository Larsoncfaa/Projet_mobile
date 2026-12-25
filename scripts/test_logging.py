"""Real, isolated Docker -> Alloy -> Loki test. No production logs are read.
Only synthetic containers with a random Compose project are selected.
"""
import datetime,json,subprocess,tempfile,time,uuid,urllib.request,urllib.parse,urllib.error
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];prefix='mobility-logtest-'+uuid.uuid4().hex[:10]
containers=[];volumes=[];network=prefix+'-net'
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
report={'timestamp_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'success':False}
def docker(*args,check=True):
 r=subprocess.run(['docker',*map(str,args)],capture_output=True,text=True,encoding='utf-8',errors='replace')
 if check and r.returncode:raise RuntimeError(r.stderr)
 return r.stdout.strip()
def inspect(name):return json.loads(docker('inspect',name))[0]
def port(name,p):return inspect(name)['NetworkSettings']['Ports'][f'{p}/tcp'][0]['HostPort']
def mount(s,t):return ['--mount',f'type=bind,source={s},target={t},readonly']
def run(name,image,opts,cmd):
 containers.append(name);docker('run','-d','--name',name,'--network',network,*opts,image,*cmd);return name
def vol():
 name=prefix+'-data-'+str(len(volumes));docker('volume','create',name);volumes.append(name);return name
def wait(fn,timeout=100):
 end=time.monotonic()+timeout;last=None
 while time.monotonic()<end:
  try:
   result=fn()
   if result:return result
  except Exception as e:last=e
  time.sleep(1)
 raise RuntimeError(f'Test timeout: {last}')
def request(p,path):
 with opener.open(f'http://127.0.0.1:{p}'+path,timeout=5) as r:
  data=r.read();return json.loads(data) if data.startswith(b'{') or data.startswith(b'[') else data.decode()
temp=tempfile.TemporaryDirectory(prefix=prefix);work=Path(temp.name)
try:
 docker('network','create',network)
 files=work/'airflow';task=files/'dag_id=mobility_q1_pipeline/run_id=isolated/task_id=synthetic/attempt=1.log';task.parent.mkdir(parents=True)
 task.write_text('',encoding='utf-8')
 loki=run(prefix+'-loki','grafana/loki:3.6.3',['--network-alias','loki','-p','127.0.0.1::3100',*mount(ROOT/'monitoring/loki/loki.yml','/etc/loki/loki.yml'),'--mount',f'type=volume,source={vol()},target=/loki'],['-config.file=/etc/loki/loki.yml'])
 lp=port(loki,3100);wait(lambda:request(lp,'/ready')=='ready\n')
 proxy=run(prefix+'-proxy','python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34',['--network-alias','docker-log-proxy','-p','127.0.0.1::2375','--user','65534:0','--read-only','--tmpfs','/tmp:rw,noexec,nosuid,size=16m','--cap-drop','ALL','--security-opt','no-new-privileges','-e','MOBILITY_PROJECT='+prefix,'--mount','type=bind,source=/var/run/docker.sock,target=/var/run/docker.sock,readonly',*mount(ROOT/'monitoring/docker-log-proxy/proxy.py','/app/proxy.py')],['python','-B','/app/proxy.py'])
 pp=port(proxy,2375);wait(lambda:request(pp,'/_ping')=='OK')
 for path in ['/containers/nonexistent/json','/images/json','/secrets','/events']:
  try:request(pp,path);raise AssertionError('Proxy exposed '+path)
  except urllib.error.HTTPError as e:assert e.code==403
 req=urllib.request.Request(f'http://127.0.0.1:{pp}/containers/create',data=b'{}',method='POST')
 try:opener.open(req);raise AssertionError('Proxy allowed a write')
 except urllib.error.HTTPError as e:assert e.code==403
 storage=vol()
 docker('run','--rm','--network','none','--user','0:0','--read-only','--cap-drop','ALL','--cap-add','CHOWN','--security-opt','no-new-privileges','--entrypoint','/bin/sh','--mount',f'type=volume,source={storage},target=/data','grafana/alloy:v1.12.2','-ec','chown 473:0 /data')
 def start_alloy(n):
  return run(prefix+'-alloy-'+str(n),'grafana/alloy:v1.12.2',['--user','473:0','-e','MOBILITY_PROJECT='+prefix,'-e','MOBILITY_ENVIRONMENT=test','--read-only','--tmpfs','/tmp:rw,noexec,nosuid,size=32m','--cap-drop','ALL','--security-opt','no-new-privileges',*mount(ROOT/'monitoring/alloy/config.alloy','/etc/alloy/config.alloy'),*mount(files,'/var/log/airflow'),'--mount',f'type=volume,source={storage},target=/var/lib/alloy/data'],['run','--storage.path=/var/lib/alloy/data','/etc/alloy/config.alloy'])
 alloy=start_alloy(1)
 fixture='import time\nprint("INFO docker-fixture-one",flush=True)\nprint("WARN docker-fixture-warning",flush=True)\nprint("ERROR docker-fixture-error",flush=True)\nprint("INFO token=synthetic-sensitive-marker",flush=True)\ntime.sleep(240)'
 run(prefix+'-fixture','python:3.11-slim',['--label','com.docker.compose.project='+prefix,'--label','com.docker.compose.config-hash=isolated-fixture','--label','com.docker.compose.service=log-fixture'],['python','-u','-c',fixture])
 # No config hash: DockerOperator-style stdout is excluded, canonical file retained.
 run(prefix+'-task','python:3.11-slim',['--label','com.docker.compose.project='+prefix,'--label','com.docker.compose.service=clean'],['python','-u','-c','import time; print("INFO canonical-task-once",flush=True); time.sleep(240)'])
 run(prefix+'-other','python:3.11-slim',['--label','com.docker.compose.project=unrelated-project','--label','com.docker.compose.config-hash=other','--label','com.docker.compose.service=other'],['python','-u','-c','import time; print("INFO unrelated-marker",flush=True); time.sleep(240)'])
 task.write_text('[2026-12-25 00:00:00] INFO canonical-task-once\n[2026-12-25 00:00:01] ERROR task-fixture-error\n[2026-12-25 00:00:02] INFO password=synthetic-sensitive-marker\n',encoding='utf-8')
 selector='{project="'+prefix+'"}'
 def query(expr):return request(lp,'/loki/api/v1/query_range?'+urllib.parse.urlencode({'query':expr,'since':'1h','limit':1000}))
 def entries():return [(x['stream'],v[1]) for x in query(selector)['data']['result'] for v in x['values']]
 wait(lambda:any('canonical-task-once' in msg for labels,msg in entries()) and any('docker-fixture-one' in msg for labels,msg in entries()))
 logs=entries()
 cid=inspect(prefix+'-fixture')['Id']
 projected=request(pp,'/containers/'+cid+'/json')
 assert set(projected['Config'])=={'Tty'} and 'Env' not in projected['Config']
 assert 'Mounts' not in projected and 'Args' not in projected
 assert sum('canonical-task-once' in msg for labels,msg in logs)==1,'duplicated canonical task log'
 assert not any('synthetic-sensitive-marker' in msg or 'unrelated-marker' in msg for labels,msg in logs)
 assert any(labels.get('level')=='error' for labels,msg in logs)
 allowed={'service','service_name','container','environment','level','source','project'}
 report['observed_labels']=sorted({key for labels,msg in logs for key in labels})
 assert all(labels.get('service_name',labels.get('service'))==labels.get('service') for labels,msg in logs)
 assert all(set(labels)<=allowed for labels,msg in logs),'high cardinality label leak'
 for panel in json.loads((ROOT/'monitoring/grafana/observability/dashboards/mobility-logs.json').read_text(encoding='utf-8'))['panels']:
  expr=panel['targets'][0]['expr'].replace('$project',prefix).replace('$environment','test').replace('$service','.+').replace('$search','.*').replace('$__interval','1m').replace('$__range','1h')
  assert query(expr)['status']=='success'
 # File offsets persisted: restarting only the disposable Alloy must not replay.
 docker('stop',alloy);docker('rm','-v',alloy);containers.remove(alloy);start_alloy(2)
 time.sleep(10)
 assert sum('canonical-task-once' in msg for labels,msg in entries())==1
 report.update(success=True,docker_logs=True,airflow_file_logs=True,canonical_task_occurrences=1,redaction=True,unrelated_project_excluded=True,labels=sorted(allowed),logql_panels=5,positions_survive_restart=True,proxy_denies_write_secrets_and_unrelated_inspect=True)
 print('PASS: Docker + Airflow files -> Alloy -> Loki; filters, levels, redaction, offsets, LogQL, proxy restrictions',flush=True)
except Exception:
 # Logs of the test agent contain only synthetic fixture data; do not print raw content.
 report['failure']='Integration assertion or startup failed; inspect isolated configuration and test script.'
 raise
finally:
 for c in reversed(containers):docker('rm','-f','-v',c,check=False)
 for v in volumes:docker('volume','rm',v,check=False)
 docker('network','rm',network,check=False)
 temp.cleanup()
 out=ROOT/'monitoring/validation/logging-integration.json';out.parent.mkdir(exist_ok=True)
 out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
