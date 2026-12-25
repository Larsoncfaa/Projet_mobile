"""Real isolated Grafana startup, fresh and read-only snapshot-derived DBs.
Existing Grafana is never stopped or written. Only our disposable containers removed.
"""
import subprocess,json,time,sqlite3,uuid,urllib.request
from phase_f_lib import ROOT,WORK
RUNTIME=ROOT/'monitoring/grafana/observability';prefix='phase-f-grafana-'+uuid.uuid4().hex[:8]
def docker(*a):
 r=subprocess.run(['docker',*map(str,a)],capture_output=True,text=True,encoding='utf-8',errors='replace')
 if r.returncode:raise RuntimeError('Docker operation failed: '+r.stderr[:400])
 return r.stdout
def mount(src,dest,ro=True):return ['--mount','type=bind,src='+str(src)+',dst='+dest+(',readonly' if ro else '')]
live=json.loads(docker('inspect','mobility-grafana-1'))[0]
volume=next(m['Name'] for m in live['Mounts'] if m['Destination']=='/var/lib/grafana')
# SQLite backup sees a consistent live snapshot, including WAL. Input volume is read-only.
code="import sqlite3; s=sqlite3.connect('file:/source/grafana.db?mode=ro',uri=True); d=sqlite3.connect('/out/grafana-snapshot.db'); s.backup(d)"
docker('run','--rm','--pull=never','--network','none','--mount','type=volume,source='+volume+',target=/source,readonly',*mount(WORK,'/out',False),'python:3.11-slim','python','-B','-c',code)
report=[]
for scenario in ['fresh','existing-copy']:
 data=WORK/(prefix+'-'+scenario);data.mkdir()
 expected=None
 if scenario=='existing-copy':
  src=sqlite3.connect('file:'+str((WORK/'grafana-snapshot.db').resolve()).replace('\\','/')+'?mode=ro',uri=True)
  expected=dict(src.execute('select name,uid from data_source where org_id=1').fetchall())
  with sqlite3.connect(data/'grafana.db') as dst:src.backup(dst)
  src.close()
 previous=None
 for attempt in range(2):
  name=prefix+'-'+scenario+'-'+str(attempt)
  try:
   docker('run','-d','--name',name,'--pull=never','--memory=384m','--cpus=0.5','-p','127.0.0.1::3000',*mount(data,'/var/lib/grafana',False),*mount(RUNTIME/'provisioning','/etc/grafana/provisioning'),*mount(RUNTIME/'dashboards','/var/lib/grafana/dashboards'),'-e','GF_AUTH_ANONYMOUS_ENABLED=true','-e','GF_AUTH_ANONYMOUS_ORG_ROLE=Viewer','-e','GF_PLUGINS_PREINSTALL_DISABLED=true','-e','GF_ANALYTICS_REPORTING_ENABLED=false','-e','GF_ANALYTICS_CHECK_FOR_UPDATES=false','-e','GF_ANALYTICS_CHECK_FOR_PLUGIN_UPDATES=false','grafana/grafana:13.4.1')
   state=json.loads(docker('inspect',name))[0];port=state['NetworkSettings']['Ports']['3000/tcp'][0]['HostPort']
   def api(path):return json.load(urllib.request.urlopen('http://127.0.0.1:'+port+path,timeout=8))
   deadline=time.monotonic()+150
   while True:
    try:
     assert api('/api/health')['database']=='ok';doc=api('/api/dashboards/uid/mobility-kubernetes');assert doc['meta']['provisioned'];break
    except Exception:
     if time.monotonic()>deadline:raise RuntimeError('Isolated Grafana provisioning failed (logs retained privately).')
     time.sleep(3)
   sources=api('/api/datasources');uids={x['name']:x['uid'] for x in sources}
   assert {'Prometheus','Loki','Alertmanager'}<=uids.keys()
   if expected:assert all(uids.get(k)==v for k,v in expected.items()),'Existing datasource UID changed'
   if previous:assert uids==previous,'Datasource UID changed on repeated startup'
   previous=uids
   assert len(doc['dashboard']['panels'])==10
   dashboards=api('/api/search?type=dash-db')
   assert {'mobility-quality','mobility-airflow','mobility-infrastructure','mobility-logs','mobility-kubernetes'} <= {x['uid'] for x in dashboards}
   report.append({'scenario':scenario,'startup':attempt+1,'provisioned':True,'uid':'mobility-kubernetes','panels':10,'datasource_uids_stable':True})
   print(scenario+' startup '+str(attempt+1)+': PASS',flush=True)
  finally:
   logs=docker('logs',name);(WORK/(name+'.log')).write_text(logs,encoding='utf-8')
   docker('rm','-f',name) # ONLY the disposable container created in this iteration
(WORK/'grafana-results.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
