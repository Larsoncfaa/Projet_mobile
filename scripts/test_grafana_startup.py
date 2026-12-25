"""Integration test: Grafana 13.4.1, temporary Docker volumes and private network.

Never mounts an existing Docker volume. Optional --snapshot is a LOCAL SQLite
copy obtained separately in read-only mode. Only resources created here are
removed, including the disposable volumes (never a Compose service volume).
"""
import argparse,datetime,json,shutil,sqlite3,subprocess,tempfile,time,uuid,urllib.request
from contextlib import closing
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
RUNTIME=ROOT/'monitoring/grafana/observability'
IMAGE='grafana/grafana:13.4.1'
parser=argparse.ArgumentParser();parser.add_argument('--snapshot',type=Path);args=parser.parse_args()
prefix='mobility-validation-'+uuid.uuid4().hex[:10]
network=prefix+'-net'; containers=[];volumes=[]
report={'image':IMAGE,'timestamp_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'success':False,'scenarios':[],'notifications':False}
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
def docker(*argv,check=True):
 p=subprocess.run(['docker',*map(str,argv)],capture_output=True,text=True,encoding='utf-8',errors='replace')
 if check and p.returncode:raise RuntimeError(p.stderr.strip() or p.stdout.strip())
 return p.stdout.strip()
def inspect(name):return json.loads(docker('inspect',name))[0]
def get(port,path):
 with opener.open(f'http://127.0.0.1:{port}'+path,timeout=3) as r:return json.load(r)
def wait(fn,timeout=120):
 end=time.monotonic()+timeout;last=None
 while time.monotonic()<end:
  try:
   result=fn()
   if result:return result
  except Exception as e:last=e
  time.sleep(1)
 raise RuntimeError(f'Condition not met after {timeout}s: {last}')
def run(name,image,options,command=()):
 containers.append(name)
 docker('run','-d','--name',name,'--network',network,*options,image,*command)
 return name
def port(name,container_port):return inspect(name)['NetworkSettings']['Ports'][f'{container_port}/tcp'][0]['HostPort']
def mount(source,target):return ['--mount',f'type=bind,source={source},target={target},readonly']
def volume():
 v=prefix+'-data-'+str(len(volumes));docker('volume','create',v);volumes.append(v);return v
try:
 docker('network','create',network)
 with tempfile.TemporaryDirectory(prefix=prefix) as temp:
  temp=Path(temp)
  # Production Prometheus/Alertmanager config, plus a disposable delivery probe.
  shutil.copytree(ROOT/'monitoring/prometheus/rules',temp/'rules')
  probe=temp/'rules/delivery-probe.yml';probe.write_text('groups:\n- name: isolated-delivery-check\n  rules:\n  - alert: IsolatedDeliveryProbe\n    expr: vector(1)\n    labels:\n      validation: isolated\n    annotations:\n      summary: Temporary integration test\n',encoding='utf-8')
  am=run(prefix+'-am','prom/alertmanager:v0.28.1',['--network-alias','alertmanager','-p','127.0.0.1::9093',*mount(ROOT/'monitoring/alertmanager/alertmanager.yml','/etc/alertmanager/alertmanager.yml')],['--config.file=/etc/alertmanager/alertmanager.yml','--cluster.listen-address='])
  prom=run(prefix+'-prom','prom/prometheus:v3.13.7',['--network-alias','prometheus','-p','127.0.0.1::9090',*mount(ROOT/'monitoring/prometheus/prometheus.yml','/etc/prometheus/prometheus.yml'),*mount(temp/'rules','/etc/prometheus/rules')],['--config.file=/etc/prometheus/prometheus.yml','--storage.tsdb.path=/prometheus'])
  pp=port(prom,9090);ap=port(am,9093)
  wait(lambda:get(pp,'/api/v1/alertmanagers')['data']['activeAlertmanagers'])
  loki=run(prefix+'-loki','grafana/loki:3.6.3',['--network-alias','loki',*mount(ROOT/'monitoring/loki/loki.yml','/etc/loki/loki.yml')],['-config.file=/etc/loki/loki.yml'])
  scenarios=[('fresh',None,None)]
  if args.snapshot:
   assert args.snapshot.is_file()
   # Use SQLite backup, not raw copying of an active WAL. Source is local copy.
   with closing(sqlite3.connect(f'file:{args.snapshot.resolve().as_posix()}?mode=ro',uri=True)) as src:
    original=src.execute('select uid from data_source where org_id=1 and name=?',('Prometheus',)).fetchone()[0]
    snapshot=temp/'snapshot';snapshot.mkdir()
    with closing(sqlite3.connect(snapshot/'grafana.db')) as dest:src.backup(dest)
    custom=temp/'custom';custom.mkdir()
    with closing(sqlite3.connect(custom/'grafana.db')) as dest:
     src.backup(dest);dest.execute('update data_source set uid=? where org_id=1 and name=?',('preexisting-custom-uid','Prometheus'));dest.commit()
   scenarios += [('existing-snapshot',snapshot,original),('custom-uid',custom,'preexisting-custom-uid')]
  for scenario,snapshot,expected_uid in scenarios:
   v=volume()
   if snapshot:
    docker('run','--rm','--network','none','--user','0','--entrypoint','sh',*mount(snapshot,'/snapshot'),'--mount',f'type=volume,source={v},target=/var/lib/grafana',IMAGE,'-c','cp /snapshot/grafana.db /var/lib/grafana/grafana.db; chown -R 472:0 /var/lib/grafana')
   passes=[];previous=None
   for n in range(2):
    name=prefix+'-'+scenario+'-'+str(n)
    run(name,IMAGE,['-p','127.0.0.1::3000','--mount',f'type=volume,source={v},target=/var/lib/grafana',*mount(RUNTIME/'provisioning','/etc/grafana/provisioning'),*mount(RUNTIME/'dashboards','/var/lib/grafana/dashboards'),'-e','GF_AUTH_ANONYMOUS_ENABLED=true','-e','GF_AUTH_ANONYMOUS_ORG_ROLE=Viewer','-e','GF_PLUGINS_PREINSTALL_DISABLED=true','-e','GF_ANALYTICS_REPORTING_ENABLED=false','-e','GF_ANALYTICS_CHECK_FOR_UPDATES=false','-e','GF_ANALYTICS_CHECK_FOR_PLUGIN_UPDATES=false'])
    gp=port(name,3000)
    def ready():
     state=inspect(name)['State']
     if state['Status']=='exited':raise RuntimeError('Grafana exited: '+docker('logs',name)[-1500:])
     return get(gp,'/api/health').get('database')=='ok'
    wait(ready)
    assert get(gp,'/api/health')['version']=='13.4.1'
    sources=wait(lambda:get(gp,'/api/datasources'))
    lookup={x['name']:x for x in sources}
    assert {'Prometheus','Alertmanager','Loki'} <= lookup.keys()
    assert lookup['Prometheus']['url']=='http://prometheus:9090'
    assert lookup['Alertmanager']['url']=='http://alertmanager:9093'
    assert lookup['Loki']['url']=='http://loki:3100'
    if expected_uid:assert lookup['Prometheus']['uid']==expected_uid
    mapping={k:v['uid'] for k,v in lookup.items()}
    if previous:assert previous==mapping, 'UID changed on second startup'
    previous=mapping
    found=wait(lambda:get(gp,'/api/search?type=dash-db'))
    expected={'mobility-quality','mobility-airflow','mobility-infrastructure','mobility-logs'}
    assert expected <= {x['uid'] for x in found}
    for uid in expected:
     doc=get(gp,'/api/dashboards/uid/'+uid)
     assert doc['meta']['provisioned'] is True
     variables=doc['dashboard']['templating']['list']
     var_name='DS_LOKI' if uid=='mobility-logs' else 'DS_PROMETHEUS'
     var=next(x for x in variables if x['name']==var_name)
     assert var['type']=='datasource' and var['regex']==('/^Loki$/' if uid=='mobility-logs' else '/^Prometheus$/')
     assert doc['meta']['folderTitle']=='Mobility Pipeline'
     def check_refs(value):
      if isinstance(value,dict):
       if 'datasource' in value:assert value['datasource']['uid']=='${'+var_name+'}'
       for x in value.values():check_refs(x)
      elif isinstance(value,list):
       for x in value:check_refs(x)
     check_refs(doc['dashboard'])
    # Real HTTP calls from Grafana through its provisioned datasource proxies.
    assert get(gp,'/api/datasources/proxy/uid/'+mapping['Prometheus']+'/api/v1/query?query=up')['status']=='success'
    assert isinstance(get(gp,'/api/datasources/proxy/uid/'+mapping['Alertmanager']+'/api/v2/status'),dict)
    assert get(gp,'/api/datasources/proxy/uid/'+mapping['Loki']+'/loki/api/v1/labels')['status']=='success'
    state=inspect(name)
    assert state['State']['Running'] and state['RestartCount']==0
    passes.append({'startup':n+1,'database':'ok','uids':mapping,'dashboards':sorted(expected),'proxy_checks':'Prometheus + Alertmanager + Loki OK','restart_count':0})
    docker('stop',name);docker('rm','-v',name);containers.remove(name)
   report['scenarios'].append({'name':scenario,'passes':passes})
   print(scenario+': two successful startups, 4 dashboards, stable UIDs',flush=True)
  def received():
   return any(x['labels'].get('alertname')=='IsolatedDeliveryProbe' for x in get(ap,'/api/v2/alerts'))
  wait(received,120);report['notifications']=True
  print('Prometheus -> Alertmanager: isolated alert received',flush=True)
 report['success']=True
finally:
 for c in reversed(containers):docker('rm','-f','-v',c,check=False)
 for v in volumes:docker('volume','rm',v,check=False)
 docker('network','rm',network,check=False)
 out=ROOT/'monitoring/validation/grafana-logging-startup.json'
 out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
