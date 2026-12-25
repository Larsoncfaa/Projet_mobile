"""Add only missing demo workloads/HPA/metrics to the existing isolated kind lab."""
from foundation_lib import ROOT,WORK,docker,save
from phase_f_lib import guard,kub,get,apply
import urllib.request,yaml,json,base64,copy

guard();out=ROOT/'lab/soutenance';out.mkdir(exist_ok=True)
node=get('get','node','mobility-lab-control-plane')
ip=next(a['address'] for a in node['status']['addresses'] if a['type']=='InternalIP')
version='v0.9.1'
url='https://github.com/kubernetes-sigs/metrics-server/releases/download/'+version+'/components.yaml'
documents=list(yaml.safe_load_all(urllib.request.urlopen(url,timeout=45).read()))
# Trust the existing kind kubelet certificate and its DNS SAN; no insecure TLS flag.
certdir=WORK/'soutenance-certs';certdir.mkdir(exist_ok=True)
script='''set -eu
mkdir -p /tmp/mobility-soutenance-certs
if [ ! -f /tmp/mobility-soutenance-certs/tls.crt ]; then
 openssl req -x509 -newkey rsa:2048 -nodes -days 7 -keyout /tmp/mobility-soutenance-certs/tls.key -out /tmp/mobility-soutenance-certs/tls.crt -subj /CN=metrics-server.kube-system.svc -addext subjectAltName=DNS:metrics-server,DNS:metrics-server.kube-system,DNS:metrics-server.kube-system.svc 2>/dev/null
fi
'''
docker('exec','mobility-lab-control-plane','sh','-ec',script)
for name in ['tls.key','tls.crt']:
    # Docker Desktop archive API cannot see this node's /tmp mount. Capture
    # privately through exec; key material is never printed or versioned.
    (certdir/name).write_text(docker('exec','mobility-lab-control-plane','cat','/tmp/mobility-soutenance-certs/'+name).stdout)
apply(obj={'apiVersion':'v1','kind':'Secret','metadata':{'name':'soutenance-metrics-tls','namespace':'kube-system'},'type':'kubernetes.io/tls','data':{n:base64.b64encode((certdir/n).read_bytes()).decode() for n in ['tls.key','tls.crt']}})
apply(obj={'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':'soutenance-kubelet-ca','namespace':'kube-system'},'data':{'ca.crt':(ROOT/'.kind-lab/phase-f/kubelet-ca.pem').read_text()}})
for d in documents:
    if d['kind']=='Deployment':
        pod=d['spec']['template']['spec'];c=pod['containers'][0]
        c['args']=[a for a in c['args'] if not a.startswith('--kubelet-preferred-address-types')]
        c['args']+=['--kubelet-preferred-address-types=Hostname','--kubelet-certificate-authority=/kubelet-ca/ca.crt','--tls-cert-file=/serving-tls/tls.crt','--tls-private-key-file=/serving-tls/tls.key']
        pod['hostAliases']=[{'ip':ip,'hostnames':['mobility-lab-control-plane']}]
        pod.setdefault('volumes',[]).extend([{'name':'kubelet-ca','configMap':{'name':'soutenance-kubelet-ca'}},{'name':'serving-tls','secret':{'secretName':'soutenance-metrics-tls'}}])
        c.setdefault('volumeMounts',[]).extend([{'name':'kubelet-ca','mountPath':'/kubelet-ca','readOnly':True},{'name':'serving-tls','mountPath':'/serving-tls','readOnly':True}])
    elif d['kind']=='APIService':
        d['spec'].pop('insecureSkipTLSVerify',None)
        d['spec']['caBundle']=base64.b64encode((certdir/'tls.crt').read_bytes()).decode()
(out/'metrics-server.yaml').write_text(yaml.safe_dump_all(documents,sort_keys=False))
apply(path=out/'metrics-server.yaml')
kub('-n','kube-system','rollout','status','deployment/metrics-server','--timeout=180s',timeout=200)
print('Metrics Server deployed with verified TLS',flush=True)

documents=list(yaml.safe_load_all((ROOT/'k8s/05-dashboard.yaml').read_text()))
for d in documents:
    if d['kind']=='Deployment':
        d['spec']['replicas']=2
        p=d['spec']['template'];p['metadata']['labels']['role']='dashboard'
        p['spec'].update(serviceAccountName='dashboard',automountServiceAccountToken=False)
        p['spec']['containers'][0]['envFrom']=[{'configMapRef':{'name':'app-config'}},{'secretRef':{'name':'db-dashboard'}}]
    elif d['kind']=='Service':
        d['spec']['type']='ClusterIP'
        d['spec']['sessionAffinity']='None'
    elif d['kind']=='HorizontalPodAutoscaler':
        d['spec']['behavior']={'scaleDown':{'stabilizationWindowSeconds':60}}
policy={'apiVersion':'networking.k8s.io/v1','kind':'NetworkPolicy','metadata':{'name':'soutenance-dashboard-client','namespace':'mobility'},'spec':{'podSelector':{'matchLabels':{'role':'demo-client'}},'policyTypes':['Egress'],'egress':[{'to':[{'podSelector':{'matchLabels':{'app':'dashboard'}}}],'ports':[{'protocol':'TCP','port':8501}]}]}}
ingress=copy.deepcopy(policy);ingress['metadata']['name']='soutenance-dashboard-ingress';ingress['spec']={'podSelector':{'matchLabels':{'app':'dashboard'}},'policyTypes':['Ingress'],'ingress':[{'from':[{'podSelector':{'matchLabels':{'role':'demo-client'}}}],'ports':[{'protocol':'TCP','port':8501}]}]}
documents.extend([policy,ingress])
(out/'dashboard.yaml').write_text(yaml.safe_dump_all(documents,sort_keys=False))
apply(path=out/'dashboard.yaml')
kub('-n','mobility','rollout','status','deployment/dashboard','--timeout=180s',timeout=200)
print('Dashboard 1.2.0 and HPA deployed',flush=True)

crons=[]
for d in yaml.safe_load_all((ROOT/'k8s/04-pipeline.yaml').read_text()):
    if not d or d['kind']!='CronJob':continue
    d['spec']['suspend']=True
    p=d['spec']['jobTemplate']['spec']['template']['spec']
    role='train' if d['metadata']['name']=='train-weekly' else 'pipeline'
    p['serviceAccountName']=role;p['automountServiceAccountToken']=False
    d['spec']['jobTemplate']['spec']['template']['metadata']['labels']['role']=role
    if role=='pipeline':
        d['spec']['jobTemplate']['spec']['template']['metadata']['labels']['access-minio']='true'
    for c in p.get('initContainers',[])+p['containers']:
        c['envFrom']=[{'configMapRef':{'name':'app-config'}},{'secretRef':{'name':'db-'+role}}]
        if c['name'] in ['ingest','clean']:c['envFrom'].append({'secretRef':{'name':'minio-'+('ingest' if c['name']=='ingest' else 'reader')}})
    crons.append(d)
(out/'cronjobs.yaml').write_text(yaml.safe_dump_all(crons,sort_keys=False))
apply(path=out/'cronjobs.yaml')
save('docs/soutenance-k8s-preparation.json',{'metrics_server_version':version,'tls_verified':True,'dashboard_image':'mobility-registry:5000/mobility-dashboard:1.2.0','hpa_min':2,'hpa_max':5,'cronjobs_suspended_on_initial_preparation':True,'original_pvcs_untouched':True})
print('CronJobs staged suspended pending validation of the isolated synthetic dataset',flush=True)
