"""Real NetworkPolicy allow/deny/restore test, restricted to kind-mobility-lab.
Creates a uniquely owned namespace; deletes only that namespace after diagnostics.
All kubectl calls use an explicit separate kubeconfig and verify the API endpoint.
"""
import argparse,datetime,json,pathlib,subprocess,time,uuid
ROOT=pathlib.Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--kubeconfig',type=pathlib.Path,default=ROOT/'.kind-lab/mobility-lab.kubeconfig');a=p.parse_args()
DIAG=ROOT/'.kind-lab/diagnostics';DIAG.mkdir(parents=True,exist_ok=True)
report={'timestamp_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'success':False,'checks':{}}
name='mobility-np-check-'+uuid.uuid4().hex[:8];owner=uuid.uuid4().hex
created=False;namespace_uid=None

def kub(*args,data=None,check=True,timeout=60):
 r=subprocess.run(['kubectl','--kubeconfig',str(a.kubeconfig.resolve()),*args],input=json.dumps(data) if data is not None else None,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout)
 if check and r.returncode:raise RuntimeError(r.stderr.strip() or r.stdout.strip())
 return r

def get(*args):return json.loads(kub(*args,'-o','json').stdout)
def apply(obj):return kub('apply','-f','-',data=obj)
def wait(fn,seconds=90):
 end=time.monotonic()+seconds;last=None
 while time.monotonic()<end:
  try:
   result=fn()
   if result:return result
  except Exception as e:last=e
  time.sleep(2)
 raise RuntimeError('Condition not met: '+str(last))
def request(ip):
 return kub('-n',name,'exec','client','--','wget','-T','3','-q','-O','-','http://'+ip+':8080/',check=False,timeout=12)
def successful(ip):
 r=request(ip);return r.returncode==0 and r.stdout.strip()=='mobility-networkpolicy-ok'
def pod(podname,role,server=False):
 container={'name':'main','image':'busybox:1.37.0','imagePullPolicy':'IfNotPresent','command':['httpd','-f','-p','8080','-h','/www'] if server else ['sleep','3600'],'resources':{'requests':{'cpu':'5m','memory':'8Mi'},'limits':{'cpu':'250m','memory':'64Mi'}},'securityContext':{'allowPrivilegeEscalation':False,'readOnlyRootFilesystem':True,'capabilities':{'drop':['ALL']}}}
 if server:
  container.update(volumeMounts=[{'name':'www','mountPath':'/www','readOnly':True}],readinessProbe={'httpGet':{'path':'/','port':8080},'periodSeconds':2,'timeoutSeconds':1})
 spec={'automountServiceAccountToken':False,'terminationGracePeriodSeconds':1,'restartPolicy':'Never','securityContext':{'runAsNonRoot':True,'runAsUser':10001,'runAsGroup':10001,'seccompProfile':{'type':'RuntimeDefault'}},'containers':[container]}
 if server:spec['volumes']=[{'name':'www','configMap':{'name':'http-content'}}]
 return {'apiVersion':'v1','kind':'Pod','metadata':{'name':podname,'namespace':name,'labels':{'app':role}},'spec':spec}

cfg=get('config','view','--minify')
assert cfg['current-context']=='kind-mobility-lab'
assert cfg['clusters'][0]['cluster']['server']=='https://127.0.0.1:16443'
assert json.loads(kub('get','nodes','-o','json').stdout)['items'][0]['metadata']['name']=='mobility-lab-control-plane'
try:
 ns={'apiVersion':'v1','kind':'Namespace','metadata':{'name':name,'labels':{'mobility-test-owner':owner}}}
 namespace_uid=json.loads(kub('create','-f','-','-o','json',data=ns).stdout)['metadata']['uid'];created=True
 report['test_namespace']=name
 apply({'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':'http-content','namespace':name},'data':{'index.html':'mobility-networkpolicy-ok\n'}})
 for obj in [pod('server','np-server',True),pod('control','np-control',True),pod('client','np-client')]:apply(obj)
 apply({'apiVersion':'v1','kind':'Service','metadata':{'name':'http-server','namespace':name},'spec':{'selector':{'app':'np-server'},'ports':[{'port':8080,'targetPort':8080}]}})
 kub('-n',name,'wait','--for=condition=Ready','pod','--all','--timeout=240s',timeout=260)
 ip=get('-n',name,'get','pod','server')['status']['podIP'];control=get('-n',name,'get','pod','control')['status']['podIP']
 wait(lambda:successful(ip));report['checks']['baseline_allowed']=True
 wait(lambda:successful('http-server.'+name+'.svc.cluster.local'));report['checks']['coredns_service_resolution']=True
 external=kub('-n',name,'exec','client','--','nslookup','example.com',check=False,timeout=40)
 report['checks']['external_dns_resolution']=external.returncode==0
 (DIAG/'networkpolicy-external-dns.log').write_text(external.stdout+external.stderr,encoding='utf-8')
 print('PASS: baseline HTTP and CoreDNS service lookup',flush=True)
 policy={'apiVersion':'networking.k8s.io/v1','kind':'NetworkPolicy','metadata':{'name':'deny-server-ingress','namespace':name},'spec':{'podSelector':{'matchLabels':{'app':'np-server'}},'policyTypes':['Ingress'],'ingress':[]}}
 apply(policy)
 consecutive=0;attempts=[]
 def denied():
  global consecutive
  target=successful(ip);unaffected=successful(control)
  attempts.append({'target_allowed':target,'control_allowed':unaffected})
  consecutive=consecutive+1 if not target and unaffected else 0
  return consecutive>=3
 wait(denied,90)
 ready=get('-n',name,'get','pod','server')
 assert any(c['type']=='Ready' and c['status']=='True' for c in ready['status']['conditions']), 'Server unhealthy; cannot attribute denial to policy'
 report['checks']['policy_denied']=True;report['checks']['unselected_control_still_allowed']=True;report['denial_attempts']=attempts
 print('PASS: policy blocks new connections, control endpoint still reachable',flush=True)
 kub('-n',name,'delete','networkpolicy','deny-server-ingress','--wait=true')
 for i in range(3):wait(lambda:successful(ip));time.sleep(1)
 report['checks']['communication_restored']=True
 report['success']=True
 print('PASS: communication restored after removing only test policy',flush=True)
except Exception as e:
 report['error']=str(e)
 raise
finally:
 if created:
  # Preserve pod states/events before cleanup, without extracting credentials.
  for resource in ['pods','events','networkpolicies']:
   r=kub('-n',name,'get',resource,'-o','json',check=False)
   (DIAG/('networkpolicy-'+resource+'.json')).write_text(r.stdout,encoding='utf-8')
  for podname in ['server','control','client']:
   r=kub('-n',name,'logs',podname,check=False)
   (DIAG/('networkpolicy-'+podname+'.log')).write_text(r.stdout+r.stderr,encoding='utf-8')
  live=get('get','namespace',name)
  assert live['metadata']['uid']==namespace_uid and live['metadata']['labels']['mobility-test-owner']==owner,'Refusing cleanup of namespace not owned by this invocation'
  result=kub('delete','namespace',name,'--wait=true','--timeout=120s',check=False,timeout=140)
  report['namespace_deleted']=result.returncode==0
  if result.returncode:report['cleanup_error']=result.stderr
 out=ROOT/'docs/kind-networkpolicy-results.json'
 out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
if not report.get('namespace_deleted'):raise SystemExit('Test namespace cleanup incomplete; inspect diagnostic log')
