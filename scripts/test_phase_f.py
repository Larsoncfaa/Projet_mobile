"""Real synthetic access tests. No business entrypoint, no NYC data, explicit lab context.
Results contain statuses only. Temporary clients are removed even on failure.
"""
import json,time,datetime
from phase_f_lib import *
guard();results=[];made=[]
IMAGE='mobility-phase-f-runtime:sql-v1'
def record(name,ok,detail):
 results.append({'test':name,'passed':bool(ok),'detail':detail});print(name+': '+('PASS' if ok else 'FAIL'),flush=True)
 (WORK/'access-results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
def client(role,ns='mobility'):
 name='phase-f-test-'+role
 labels={'phase-f':'test','role':role}
 if role in ['pipeline','jupyter']:labels['access-minio']='true'
 refs=[]
 if ns=='mobility':refs=[{'configMapRef':{'name':'app-config'}}]
 if role in ['pipeline','dashboard','train']:refs.append({'secretRef':{'name':'db-'+role}})
 if role in ['pipeline','jupyter']:refs.append({'secretRef':{'name':'minio-'+('ingest' if role=='pipeline' else 'jupyter')}})
 p={'apiVersion':'v1','kind':'Pod','metadata':{'name':name,'namespace':ns,'labels':labels},'spec':{'serviceAccountName':role if ns=='mobility' else 'egress-proxy','automountServiceAccountToken':False,'restartPolicy':'Never','securityContext':{'runAsNonRoot':True,'runAsUser':10001,'seccompProfile':{'type':'RuntimeDefault'}},'containers':[{'name':'client','image':IMAGE,'imagePullPolicy':'IfNotPresent','command':['python','-B','-c','import time;time.sleep(1500)'],'envFrom':refs,'resources':{'requests':{'cpu':'5m','memory':'24Mi'},'limits':{'cpu':'200m','memory':'128Mi'}},'securityContext':{'allowPrivilegeEscalation':False,'readOnlyRootFilesystem':True,'capabilities':{'drop':['ALL']}}}]}}
 apply(obj=p);made.append((ns,name));kub('-n',ns,'wait','--for=condition=Ready','pod/'+name,'--timeout=120s',timeout=140);return name
def run(role,code,ns='mobility'):
 r=kub('-n',ns,'exec','phase-f-test-'+role,'--','python','-B','-c',code,check=False,timeout=60)
 # Never print library exception messages containing connection strings.
 if r.returncode:return {'error':'client exited '+str(r.returncode)}
 try:return json.loads(r.stdout)
 except ValueError:return {'error':'invalid test response'}
try:
 for role in ['pipeline','dashboard','jupyter','untrusted','train']:client(role)
 for role in ['pipeline','dashboard','jupyter','untrusted']:
  d=run(role,"import socket,json;print(json.dumps({'dns':bool(socket.getaddrinfo('postgres',5432))}))")
  record('DNS '+role,d.get('dns') is True,d)
 for role in ['pipeline','dashboard']:
  d=run(role,"""import psycopg,os,json
c=psycopg.connect(host='postgres',dbname='mobility',user=os.environ['POSTGRES_USER'],password=os.environ['POSTGRES_PASSWORD'],connect_timeout=5)
with c.cursor() as q:
 q.execute('select note from mobility.phase_f_probe where id=1');print(json.dumps({'select':q.fetchone()[0]=='synthetic phase F'}))
c.close()""")
  record('PostgreSQL '+role+' SELECT',d.get('select') is True,d)
 d=run('pipeline',"""import psycopg,os,json
with psycopg.connect(host='postgres',dbname='mobility',user=os.environ['POSTGRES_USER'],password=os.environ['POSTGRES_PASSWORD'],connect_timeout=5) as c:
 c.execute("insert into mobility.phase_f_probe values(2,'synthetic write') on conflict(id) do update set note=excluded.note")
 print(json.dumps({'write':True}))""")
 record('PostgreSQL pipeline WRITE',d.get('write') is True,d)
 d=run('dashboard',"""import psycopg,os,json
try:
 with psycopg.connect(host='postgres',dbname='mobility',user=os.environ['POSTGRES_USER'],password=os.environ['POSTGRES_PASSWORD'],connect_timeout=5) as c:c.execute("insert into mobility.phase_f_probe values(3,'must fail')")
 print(json.dumps({'denied':False}))
except psycopg.Error as e:print(json.dumps({'denied':e.sqlstate in ['25006','42501'],'sqlstate':e.sqlstate}))""")
 record('PostgreSQL dashboard WRITE denied',d.get('denied') is True,d)
 for role in ['pipeline','train']:
  d=run(role,"""import psycopg,os,json,pathlib
try:
 with psycopg.connect(host='postgres',dbname='mobility',user=os.environ['POSTGRES_USER'],password=os.environ['POSTGRES_PASSWORD'],connect_timeout=5) as c:
  from mobility.schema import require_schema
  require_schema(c,strict=True)
  denied=False
  try:
   with c.transaction():c.execute('CREATE SCHEMA phase_f_must_not_exist')
  except psycopg.Error as e:denied=e.sqlstate=='42501'
  if not denied:raise RuntimeError('DDL unexpectedly permitted')
 print(json.dumps({'schema_initialization':True}))
except psycopg.Error as e:print(json.dumps({'schema_initialization':False,'sqlstate':e.sqlstate}))""")
  record('Existing schema compatibility '+role,d.get('schema_initialization') is True,d)
 for role in ['jupyter','untrusted']:
  d=run(role,"""import socket,json
try:
 s=socket.create_connection(('postgres',5432),timeout=4);s.close();print(json.dumps({'blocked':False}))
except TimeoutError:print(json.dumps({'blocked':True,'reason':'network timeout'}))
except OSError as e:print(json.dumps({'blocked':True,'errno':e.errno}))""")
  record('PostgreSQL '+role+' network denied',d.get('blocked') is True,d)
 s3="""import boto3,os,json
from botocore.config import Config
from botocore.exceptions import ClientError
s=boto3.client('s3',endpoint_url='http://minio:9000',aws_access_key_id=os.environ['MINIO_ACCESS_KEY'],aws_secret_access_key=os.environ['MINIO_SECRET_KEY'],region_name='us-east-1',config=Config(connect_timeout=4,read_timeout=4,retries={'max_attempts':0}))
"""
 d=run('pipeline',s3+"s.put_object(Bucket='raw',Key='phase-f/fixture.txt',Body=b'synthetic phase F');print(json.dumps({'write':True,'read':s.get_object(Bucket='raw',Key='phase-f/fixture.txt')['Body'].read()==b'synthetic phase F'}))")
 record('MinIO pipeline PUT GET',d.get('write') and d.get('read'),d)
 d=run('jupyter',s3+"print(json.dumps({'read':s.get_object(Bucket='raw',Key='phase-f/fixture.txt')['Body'].read()==b'synthetic phase F'}))")
 record('MinIO Jupyter GET',d.get('read') is True,d)
 d=run('jupyter',s3+"""try:
 s.put_object(Bucket='raw',Key='phase-f/forbidden.txt',Body=b'must fail');print(json.dumps({'denied':False}))
except ClientError as e:print(json.dumps({'denied':e.response['Error']['Code']=='AccessDenied','code':e.response['Error']['Code']}))""")
 record('MinIO Jupyter PUT denied',d.get('denied') is True,d)
 d=run('pipeline',s3+"""try:
 s.delete_object(Bucket='raw',Key='phase-f/fixture.txt');print(json.dumps({'denied':False}))
except ClientError as e:print(json.dumps({'denied':e.response['Error']['Code']=='AccessDenied','code':e.response['Error']['Code']}))""")
 record('MinIO pipeline DELETE denied',d.get('denied') is True,d)
 d=run('pipeline',"""import urllib.request,urllib.error,json
opener=urllib.request.build_opener(urllib.request.ProxyHandler({'https':'http://egress-proxy.mobility-monitoring.svc:3128'}))
try:
 with opener.open(urllib.request.Request('https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv',method='HEAD'),timeout=20) as r:print(json.dumps({'allowed':r.status==200,'status':r.status}))
except Exception as e:print(json.dumps({'allowed':False,'error_type':type(e).__name__}))""")
 record('Pipeline TLC allowlisted HTTPS HEAD',d.get('allowed') is True,d)
 d=run('pipeline',"""import urllib.request,json
opener=urllib.request.build_opener(urllib.request.ProxyHandler({'https':'http://egress-proxy.mobility-monitoring.svc:3128'}))
try:
 opener.open('https://example.com/',timeout=8);print(json.dumps({'denied':False}))
except Exception as e:print(json.dumps({'denied':'403' in str(e)}))""")
 record('Pipeline other HTTPS domain denied',d.get('denied') is True,d)
 d=run('pipeline',"""import socket,json
try:
 s=socket.create_connection(('1.1.1.1',443),timeout=4);s.close();print(json.dumps({'blocked':False}))
except OSError:print(json.dumps({'blocked':True}))""")
 record('Pipeline direct public HTTPS denied',d.get('blocked') is True,d)
 client('monitoring','mobility-monitoring')
 d=run('monitoring',"""import urllib.request,json
r={}
for path in ['state','cadvisor','resource','alloy']:
 with urllib.request.urlopen('http://kubelet-metrics:9399/metrics/'+path,timeout=20) as x:r[path]=x.status
print(json.dumps(r))""",'mobility-monitoring')
 record('Monitoring internal NetworkPolicy',all(d.get(p)==200 for p in ['state','cadvisor','resource','alloy']),d)
 # RBAC is verified by the API, not by static manifest inspection.
 checks=[('pipeline','mobility','get','secrets',False),('pipeline','mobility','create','pods',False),('dashboard','mobility','get','pods',False),('jupyter','mobility','get','secrets',False),('alloy-k8s','mobility-monitoring','get','pods/log',True),('alloy-k8s','mobility-monitoring','get','secrets',False),('kube-state-metrics','mobility-monitoring','list','jobs.batch',True),('kubelet-metrics','mobility-monitoring','get','nodes/proxy',False)]
 for sa,sans,verb,res,expected in checks:
  r=kub('auth','can-i',verb,res,'-n','mobility','--as=system:serviceaccount:'+sans+':'+sa,check=False)
  answer=r.stdout.strip()=='yes';record('RBAC '+sa+' '+verb+' '+res,answer==expected,{'answer':answer,'expected':expected})
 r=kub('auth','can-i','get','nodes/mobility-lab-control-plane','--subresource=metrics','--as=system:serviceaccount:mobility-monitoring:kubelet-metrics',check=False)
 record('RBAC scoped node metrics',r.stdout.strip()=='yes',{'answer':r.stdout.strip()})
finally:
 for ns,name in made:kub('-n',ns,'delete','pod',name,'--wait=false',check=False)
 print('Temporary test clients deleted; synthetic storage retained.',flush=True)
if not all(r['passed'] for r in results):raise SystemExit(1)
