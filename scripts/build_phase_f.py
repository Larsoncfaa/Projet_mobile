"""Build complementary phase-F manifests without rewriting member-4 sources."""
import copy,json,pathlib,subprocess,shutil,hashlib
ROOT=pathlib.Path(__file__).resolve().parents[1];OUT=ROOT/'lab/phase-f';OUT.mkdir(parents=True,exist_ok=True)
BASE=ROOT/'.kind-lab/phase-f';runtime=json.loads((BASE/'baseline.json').read_text(encoding='utf-8'))
NODE=runtime['node_ip'];GATEWAY='192.168.65.254'
PY='python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34'
SDK='mobility-phase-f-runtime:sql-v1'
def save(path,obj):
 p=ROOT/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def resource(kind,name,ns='mobility',**kw):
 o={'apiVersion':'v1','kind':kind,'metadata':{'name':name,'namespace':ns,'labels':{'phase-f':'lab'}}};o.update(kw);return o
def lst(items):return {'apiVersion':'v1','kind':'List','items':items}
def secret_env(name):return {'secretRef':{'name':name}}
def sec():return {'allowPrivilegeEscalation':False,'readOnlyRootFilesystem':True,'capabilities':{'drop':['ALL']}}
def sa(name,ns='mobility',token=False):return resource('ServiceAccount',name,ns,automountServiceAccountToken=token)
def deployment(name,image,cmd,ns='mobility-monitoring',ports=[],env=[],mounts=[],volumes=[],account=None,token=False,mem='96Mi',uid=10001):
 c={'name':name,'image':image,'command':cmd,'ports':[{'containerPort':x} for x in ports],'env':env,'volumeMounts':mounts,'securityContext':sec(),'resources':{'requests':{'cpu':'10m','memory':'24Mi'},'limits':{'cpu':'250m','memory':mem}}}
 spec={'serviceAccountName':account or name,'automountServiceAccountToken':token,'securityContext':{'runAsNonRoot':True,'runAsUser':uid,'runAsGroup':0,'seccompProfile':{'type':'RuntimeDefault'}},'containers':[c],'volumes':volumes}
 return {'apiVersion':'apps/v1','kind':'Deployment','metadata':{'name':name,'namespace':ns,'labels':{'phase-f':'lab'}},'spec':{'replicas':1,'selector':{'matchLabels':{'app':name}},'template':{'metadata':{'labels':{'app':name,'role':'monitoring' if ns=='mobility-monitoring' else name}},'spec':spec}}}
def service(name,port,ns='mobility-monitoring'):
 return resource('Service',name,ns,spec={'selector':{'app':name},'ports':[{'name':'http','port':port,'targetPort':port}]})
def role(name,rules,ns='mobility'):
 return {'apiVersion':'rbac.authorization.k8s.io/v1','kind':'Role','metadata':{'name':name,'namespace':ns},'rules':rules}
def binding(name,rname,account,ns='mobility',sa_ns='mobility-monitoring',cluster=False):
 return {'apiVersion':'rbac.authorization.k8s.io/v1','kind':'ClusterRoleBinding' if cluster else 'RoleBinding','metadata':{'name':name,**({} if cluster else {'namespace':ns})},'subjects':[{'kind':'ServiceAccount','name':account,'namespace':sa_ns}],'roleRef':{'apiGroup':'rbac.authorization.k8s.io','kind':'ClusterRole' if cluster else 'Role','name':rname}}
security=[{'apiVersion':'v1','kind':'Namespace','metadata':{'name':n,'labels':{'environment':'lab','phase-f':'lab'}}} for n in ['mobility','mobility-monitoring']]
security += [sa(n) for n in ['default','pipeline','train','dashboard','jupyter','untrusted','postgres','minio','bootstrap','migration']]
security += [sa(n,'mobility-monitoring',True) for n in ['kube-state-metrics','alloy-k8s','kubelet-metrics']]+[sa('egress-proxy','mobility-monitoring'),sa('default','mobility-monitoring')]
security += [role('phase-f-state',[{'apiGroups':[''],'resources':['pods'],'verbs':['get','list','watch']},{'apiGroups':['batch'],'resources':['jobs','cronjobs'],'verbs':['get','list','watch']}]),binding('phase-f-state','phase-f-state','kube-state-metrics'),role('phase-f-logs',[{'apiGroups':[''],'resources':['pods'],'verbs':['get','list','watch']},{'apiGroups':[''],'resources':['pods/log'],'verbs':['get']}]),binding('phase-f-logs','phase-f-logs','alloy-k8s')]
security += [{'apiVersion':'rbac.authorization.k8s.io/v1','kind':'ClusterRole','metadata':{'name':'phase-f-node-metrics'},'rules':[{'apiGroups':[''],'resources':['nodes/metrics'],'resourceNames':['mobility-lab-control-plane'],'verbs':['get']}]},binding('phase-f-node-metrics','phase-f-node-metrics','kubelet-metrics',cluster=True)]
save('lab/phase-f/security.json',lst(security))
save('lab/phase-f/security-overlay.json',lst([x for x in security if not (x['kind']=='Namespace' and x['metadata']['name']=='mobility')]))
# Default deny ingress AND egress. Policies are additive, no broad internal allow.
def pol(name,selector,types,ns='mobility',ingress=None,egress=None):
 s={'podSelector':selector,'policyTypes':types}
 if ingress is not None:s['ingress']=ingress
 if egress is not None:s['egress']=egress
 return {'apiVersion':'networking.k8s.io/v1','kind':'NetworkPolicy','metadata':{'name':name,'namespace':ns},'spec':s}
def podpeer(labels,namespace=None):
 p={'podSelector':{'matchLabels':labels}}
 if namespace:p['namespaceSelector']={'matchLabels':{'kubernetes.io/metadata.name':namespace}}
 return p
def ports(*ps):return [{'protocol':'TCP','port':p} for p in ps]
def ippeer(ip):return {'ipBlock':{'cidr':ip+'/32'}}
dns={'to':[podpeer({'k8s-app':'kube-dns'},'kube-system')],'ports':[{'port':53,'protocol':p} for p in ['UDP','TCP']]}
np=[pol('default-deny',{},['Ingress','Egress'],n,ingress=[],egress=[]) for n in ['mobility','mobility-monitoring']]
np += [pol('dns',{},['Egress'],n,egress=[dns]) for n in ['mobility','mobility-monitoring']]
allowed_db={'matchExpressions':[{'key':'role','operator':'In','values':['pipeline','train','dashboard','migration']}]}
np += [pol('postgres-ingress',{'matchLabels':{'app':'postgres'}},['Ingress'],ingress=[{'from':[{'podSelector':allowed_db}],'ports':ports(5432)}]),pol('postgres-clients',allowed_db,['Egress'],egress=[{'to':[podpeer({'app':'postgres'})],'ports':ports(5432)}])]
s3clients={'matchLabels':{'access-minio':'true'},'matchExpressions':[{'key':'role','operator':'In','values':['pipeline','jupyter','bootstrap']}]}
np += [pol('minio-ingress',{'matchLabels':{'app':'minio'}},['Ingress'],ingress=[{'from':[{'podSelector':s3clients}],'ports':ports(9000)}]),pol('minio-clients',s3clients,['Egress'],egress=[{'to':[podpeer({'app':'minio'})],'ports':ports(9000)}])]
np += [pol('pipeline-tlc-proxy',{'matchLabels':{'role':'pipeline'}},['Egress'],egress=[{'to':[podpeer({'app':'egress-proxy'},'mobility-monitoring')],'ports':ports(3128)}]),pol('egress-proxy-input',{'matchLabels':{'app':'egress-proxy'}},['Ingress'],'mobility-monitoring',ingress=[{'from':[podpeer({'role':'pipeline'},'mobility')],'ports':ports(3128)}]),pol('egress-proxy-public-https',{'matchLabels':{'app':'egress-proxy'}},['Egress'],'mobility-monitoring',egress=[{'to':[{'ipBlock':{'cidr':'0.0.0.0/0','except':['10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','127.0.0.0/8','169.254.0.0/16','100.64.0.0/10']}}],'ports':ports(443)}])]
np += [pol('api-discovery',{'matchExpressions':[{'key':'app','operator':'In','values':['kube-state-metrics','alloy-k8s']}]},['Egress'],'mobility-monitoring',egress=[{'to':[ippeer(NODE),ippeer('10.96.0.1')],'ports':ports(443,6443)}]),pol('kubelet-scrape',{'matchLabels':{'app':'kubelet-metrics'}},['Egress'],'mobility-monitoring',egress=[{'to':[ippeer(NODE)],'ports':ports(10250)}]),pol('loki-write',{'matchLabels':{'app':'alloy-k8s'}},['Egress'],'mobility-monitoring',egress=[{'to':[ippeer(GATEWAY)],'ports':ports(3100)}]),pol('monitoring-internal',{'matchExpressions':[{'key':'app','operator':'In','values':['kube-state-metrics','kubelet-metrics','alloy-k8s']}]},['Ingress'],'mobility-monitoring',ingress=[{'from':[podpeer({'role':'monitoring'},'mobility-monitoring')],'ports':ports(8080,9399,12345)}]),pol('monitoring-probes',{'matchLabels':{'role':'monitoring'}},['Egress'],'mobility-monitoring',egress=[{'to':[{'podSelector':{'matchExpressions':[{'key':'app','operator':'In','values':['kube-state-metrics','kubelet-metrics','alloy-k8s']}]}}],'ports':ports(8080,9399,12345)}])]
save('lab/phase-f/networkpolicies.json',lst(np))
# S3 scopes: ingest raw bucket read/write, clean read-only, Jupyter separate read-only.
bucket={'Effect':'Allow','Action':['s3:GetBucketLocation','s3:ListBucket','s3:ListBucketMultipartUploads'],'Resource':['arn:aws:s3:::raw']}
policies={}
for name,actions in [('ingest',['s3:GetObject','s3:PutObject','s3:AbortMultipartUpload','s3:ListMultipartUploadParts']),('reader',['s3:GetObject']),('jupyter',['s3:GetObject'])]:
 st=[copy.deepcopy(bucket),{'Effect':'Allow','Action':actions,'Resource':['arn:aws:s3:::raw/*']}]
 if name=='jupyter':st += [{'Effect':'Deny','Action':['s3:PutObject','s3:DeleteObject','s3:AbortMultipartUpload'],'Resource':['arn:aws:s3:::raw/*']}]
 policies[name+'.json']=json.dumps({'Version':'2012-10-17','Statement':st})
save('lab/phase-f/s3-policies.json',resource('ConfigMap','phase-f-s3-policies',data=policies))
# Member 4 is preserved; only a new Kustomize entrypoint and overlay are added.
original=['00-namespace.yaml','01-config.yaml','02-postgres.yaml','03-minio.yaml','04-pipeline.yaml','05-dashboard.yaml']
save('k8s/kustomization.yaml',{'apiVersion':'kustomize.config.k8s.io/v1beta1','kind':'Kustomization','resources':original})
args=['kubectl','--kubeconfig',str(ROOT/'.kind-lab/mobility-lab.kubeconfig'),'create','--dry-run=client','--validate=false','-o','json']
for f in original:args+=['-f',str(ROOT/'k8s'/f)]
r=subprocess.run(args,capture_output=True,text=True,encoding='utf-8',errors='replace');assert r.returncode==0,r.stderr
decoder=json.JSONDecoder();text=r.stdout.lstrip();items=[]
while text:
 obj,end=decoder.raw_decode(text);items.extend(obj.get('items',[obj]));text=text[end:].lstrip()
patched=[]
for o in items:
 kind=o['kind'];name=o['metadata']['name']
 if kind=='HorizontalPodAutoscaler':continue
 if kind=='StatefulSet':
  spec=o['spec']['template']['spec'];spec.update(serviceAccountName='postgres',automountServiceAccountToken=False)
  c=spec['containers'][0];c['args']=['-c','shared_buffers=32MB','-c','max_connections=30'];c['resources']={'requests':{'cpu':'50m','memory':'64Mi'},'limits':{'cpu':'500m','memory':'256Mi'}}
  for role_name in ['pipeline','dashboard','train']:c['env'].append({'name':role_name.upper()+'_PASSWORD','valueFrom':{'secretKeyRef':{'name':'db-'+role_name,'key':'POSTGRES_PASSWORD'}}})
  o['spec']['volumeClaimTemplates'][0]['spec']['resources']['requests']['storage']='2Gi'
 if kind=='PersistentVolumeClaim' and name=='minio-data':o['spec']['resources']['requests']['storage']='1Gi'
 if kind=='Deployment' and name=='minio':
  o['spec']['template']['spec'].update(serviceAccountName='minio',automountServiceAccountToken=False)
  o['spec']['template']['spec']['containers'][0]['resources']={'requests':{'cpu':'50m','memory':'64Mi'},'limits':{'cpu':'500m','memory':'384Mi'}}
 if kind=='CronJob':
  o['spec']['suspend']=True;job=o['spec']['jobTemplate']['spec']['template'];train=name=='train-weekly'
  job['metadata']['labels'].update({'role':'train' if train else 'pipeline',**({} if train else {'access-minio':'true'})})
  spec=job['spec'];spec.update(serviceAccountName='train' if train else 'pipeline',automountServiceAccountToken=False)
  for c in spec.get('containers',[])+spec.get('initContainers',[]):
   module={'ingest':'ingest','clean':'clean','aggregate-blue':'aggregate','aggregate-green':'aggregate','train':'train'}[c['name']]
   c['image']=SDK;c['imagePullPolicy']='IfNotPresent';c['command']=['python','-m','mobility.'+module]
   c['envFrom']=[{'configMapRef':{'name':'app-config'}},secret_env('db-train' if train else 'db-pipeline')]
   if c['name']=='ingest':c['envFrom']=[{'configMapRef':{'name':'app-config'}}] # download/upload only; no DB credential
   if c['name'] in ['ingest','clean']:c['envFrom'].append(secret_env('minio-ingest' if c['name']=='ingest' else 'minio-reader'))
  gate={'name':'schema-ready','image':SDK,'imagePullPolicy':'IfNotPresent','command':['python','-m','mobility.migrate','--check','--wait-seconds','120'],'envFrom':[{'configMapRef':{'name':'app-config'}},secret_env('db-train' if train else 'db-pipeline')],'resources':{'requests':{'cpu':'5m','memory':'16Mi'},'limits':{'cpu':'100m','memory':'64Mi'}},'securityContext':sec()}
  spec['initContainers']=[gate]+spec.get('initContainers',[])
 if kind=='Deployment' and name=='dashboard':
  o['spec']['replicas']=1;spec=o['spec']['template']['spec'];spec.update(serviceAccountName='dashboard',automountServiceAccountToken=False)
  o['spec']['template']['metadata']['labels']['role']='dashboard';spec['containers'][0]['envFrom']=[{'configMapRef':{'name':'app-config'}},secret_env('db-dashboard')]
 if kind=='Service' and name=='dashboard':o['spec']['type']='ClusterIP'
 if kind=='ConfigMap' and name=='app-config':o['data'].update(HTTPS_PROXY='http://egress-proxy.mobility-monitoring.svc:3128',NO_PROXY='postgres,minio,localhost,127.0.0.1,.svc,.cluster.local',MOBILITY_REQUIRE_MIGRATION='true')
 patched.append(o)
# Lab infrastructure uses only the database and object storage subset, never CronJobs/dashboard.
infra=[o for o in patched if o['kind'] in ['StatefulSet','PersistentVolumeClaim','Service','Deployment','ConfigMap'] and o['metadata']['name'] not in ['dashboard','train-results']]
save('lab/phase-f/infra.json',lst(infra))
# Full secure overlay uses strategic merge patches and retains member-4 definitions.
patches=[]
for o in patched:
 if o['kind']=='Namespace':continue
 patches.append({'patch':json.dumps(o)})
patches.append({'patch':json.dumps({'apiVersion':'autoscaling/v2','kind':'HorizontalPodAutoscaler','metadata':{'name':'dashboard','namespace':'mobility'},'$patch':'delete'})})
save('lab/phase-f/kustomization.yaml',{'apiVersion':'kustomize.config.k8s.io/v1beta1','kind':'Kustomization','resources':['../../k8s','security-overlay.json','networkpolicies.json','init-config.json','s3-policies.json','migration.json'],'patches':patches})
# Rendered database initialization, no passwords in SQL/config files.
schema=(ROOT/'role1-mobilite/sql/init.sql').read_text(encoding='utf-8-sig')
script='''#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set=pp="$PIPELINE_PASSWORD" --set=dp="$DASHBOARD_PASSWORD" --set=tp="$TRAIN_PASSWORD" <<'SQL'
CREATE ROLE mobility_pipeline LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'pp';
CREATE ROLE mobility_dashboard LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'dp';
CREATE ROLE mobility_train LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'tp';
REVOKE ALL ON DATABASE mobility FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE mobility TO mobility_pipeline,mobility_dashboard,mobility_train;
CREATE TABLE mobility.phase_f_probe (id integer primary key, note text not null);
INSERT INTO mobility.phase_f_probe VALUES (1,'synthetic phase F');
GRANT USAGE ON SCHEMA mobility,blue,green TO mobility_pipeline,mobility_dashboard,mobility_train;
GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA mobility,blue,green TO mobility_pipeline;
GRANT SELECT ON ALL TABLES IN SCHEMA mobility,blue,green TO mobility_dashboard,mobility_train;
GRANT INSERT,UPDATE,DELETE ON mobility.forecasts,mobility.model_evaluations TO mobility_train;
ALTER ROLE mobility_dashboard SET default_transaction_read_only=on;
ALTER DEFAULT PRIVILEGES IN SCHEMA mobility,blue,green GRANT SELECT ON TABLES TO mobility_dashboard;
ALTER DEFAULT PRIVILEGES FOR ROLE mobility_pipeline IN SCHEMA mobility,blue,green GRANT SELECT ON TABLES TO mobility_dashboard;
SQL
'''
save('lab/phase-f/init-config.json',resource('ConfigMap','db-init',data={'00-schema.sql':schema,'10-security.sh':script}))
# Minimal collectors, reusing existing Prometheus/Grafana/Loki through localhost tunnels.
mon=[]
mon += [resource('ConfigMap','phase-f-gateways','mobility-monitoring',data={n:(OUT/n).read_text(encoding='utf-8-sig') for n in ['metrics_proxy.py','egress_proxy.py']})]
mon += [resource('ConfigMap','phase-f-kubelet-ca','mobility-monitoring',data={'kubelet-ca.pem':(BASE/'kubelet-ca.pem').read_text(encoding='ascii')}),resource('ConfigMap','phase-f-alloy','mobility-monitoring',data={'config.alloy':(OUT/'alloy.alloy').read_text(encoding='utf-8-sig')})]
ksm=deployment('kube-state-metrics','registry.k8s.io/kube-state-metrics/kube-state-metrics:v2.20.0',['/kube-state-metrics','--namespaces=mobility','--resources=pods,jobs,cronjobs','--port=8080','--telemetry-port=8081'],ports=[8080],token=True,mem='128Mi',uid=65534)
mon += [ksm,service('kube-state-metrics',8080)]
for name,script,port,token in [('kubelet-metrics','metrics_proxy.py',9399,True),('egress-proxy','egress_proxy.py',3128,False)]:
 mounts=[{'name':'scripts','mountPath':'/app','readOnly':True}];vol=[{'name':'scripts','configMap':{'name':'phase-f-gateways'}}];env=[]
 if token:
  mounts += [{'name':'cert','mountPath':'/certs','readOnly':True}];vol += [{'name':'cert','configMap':{'name':'phase-f-kubelet-ca'}}]
  env=[{'name':'NODE_IP','value':NODE},{'name':'NODE_NAME','value':'mobility-lab-control-plane'}]
 mon += [deployment(name,PY,['python','-B','/app/'+script],ports=[port],env=env,mounts=mounts,volumes=vol,token=token,mem='96Mi'),service(name,port)]
alloy=deployment('alloy-k8s','grafana/alloy:v1.12.2',['alloy','run','--server.http.listen-addr=0.0.0.0:12345','--storage.path=/var/lib/alloy','/etc/alloy/config.alloy'],ports=[12345],env=[{'name':'LOKI_URL','value':'http://host.docker.internal:3100/loki/api/v1/push'}],mounts=[{'name':'config','mountPath':'/etc/alloy','readOnly':True},{'name':'state','mountPath':'/var/lib/alloy'}],volumes=[{'name':'config','configMap':{'name':'phase-f-alloy'}},{'name':'state','emptyDir':{'sizeLimit':'64Mi'}}],token=True,mem='160Mi',uid=473)
alloy['spec']['template']['spec']['securityContext']['fsGroup']=0
mon += [alloy,service('alloy-k8s',12345)]
for o in mon:
 if o['kind']=='Deployment' and o['metadata']['name'] in ['kubelet-metrics','egress-proxy','alloy-k8s']:
  fn={'kubelet-metrics':'metrics_proxy.py','egress-proxy':'egress_proxy.py','alloy-k8s':'alloy.alloy'}[o['metadata']['name']]
  o['spec']['template']['metadata']['annotations']={'phase-f/config-sha256':hashlib.sha256((OUT/fn).read_bytes()).hexdigest()}
save('lab/phase-f/monitoring.json',lst(mon))
# Bootstrap administrator credentials exist only on MinIO and this job, never apps.
bootstrap='''set -eu
mc alias set lab http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null
mc mb --ignore-existing lab/raw >/dev/null
for identity in ingest reader jupyter; do
 mc admin policy create lab "phase-f-$identity" "/policies/$identity.json" >/dev/null
done
mc admin user add lab "$INGEST_USER" "$INGEST_PASSWORD" >/dev/null
mc admin policy attach lab phase-f-ingest --user "$INGEST_USER" >/dev/null
mc admin user add lab "$READER_USER" "$READER_PASSWORD" >/dev/null
mc admin policy attach lab phase-f-reader --user "$READER_USER" >/dev/null
mc admin user add lab "$JUPYTER_USER" "$JUPYTER_PASSWORD" >/dev/null
mc admin policy attach lab phase-f-jupyter --user "$JUPYTER_USER" >/dev/null
printf 'INFO phase-f MinIO least-privilege identities ready\\n'
'''
env=[]
for role_name in ['ingest','reader','jupyter']:
 for field,key in [('USER','MINIO_ACCESS_KEY'),('PASSWORD','MINIO_SECRET_KEY')]:env.append({'name':role_name.upper()+'_'+field,'valueFrom':{'secretKeyRef':{'name':'minio-'+role_name,'key':key}}})
job={'apiVersion':'batch/v1','kind':'Job','metadata':{'name':'phase-f-minio-bootstrap','namespace':'mobility','labels':{'phase-f':'lab'}},'spec':{'backoffLimit':0,'ttlSecondsAfterFinished':86400,'template':{'metadata':{'labels':{'app':'minio-bootstrap','role':'bootstrap','access-minio':'true'}},'spec':{'serviceAccountName':'bootstrap','automountServiceAccountToken':False,'restartPolicy':'Never','securityContext':{'runAsNonRoot':True,'runAsUser':10001,'runAsGroup':10001,'fsGroup':10001},'containers':[{'name':'bootstrap','image':'netvark/mc@sha256:e3f00efe7528001269aec430d74809b57123d8f280afaa8a31d5cc95000c8803','command':['/bin/sh','-ec',bootstrap],'envFrom':[secret_env('minio-root')],'env':env+[{'name':'MC_CONFIG_DIR','value':'/tmp/mc'},{'name':'GOMEMLIMIT','value':'128MiB'}],'volumeMounts':[{'name':'policies','mountPath':'/policies','readOnly':True},{'name':'tmp','mountPath':'/tmp'}],'securityContext':sec(),'resources':{'requests':{'cpu':'10m','memory':'32Mi'},'limits':{'cpu':'500m','memory':'384Mi'}}}],'volumes':[{'name':'policies','configMap':{'name':'phase-f-s3-policies'}},{'name':'tmp','emptyDir':{'sizeLimit':'16Mi'}}]}}}}
save('lab/phase-f/bootstrap.json',job)
print('Built complementary manifests and suspended secure overlay; member-4 source files preserved.')
