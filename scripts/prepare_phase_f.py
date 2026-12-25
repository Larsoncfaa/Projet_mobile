"""Prepare only the authorized kind lab: local image import and public TLS pin.
No Compose service lifecycle operations, no global kubeconfig, no registry login.
"""
import subprocess,json,re,hashlib
from phase_f_lib import *
guard()
def docker(*args):
 r=subprocess.run(['docker',*map(str,args)],capture_output=True,text=True,encoding='utf-8',errors='replace')
 if r.returncode:raise RuntimeError('Docker preparation failed: '+redact(r.stderr[:500]))
 return r.stdout
node=get('get','node','mobility-lab-control-plane')
ip=next(a['address'] for a in node['status']['addresses'] if a['type']=='InternalIP')
assert ip.startswith('172.'),'Review lab network ranges before provisioning.'
baseline=WORK/'baseline.json'
if not baseline.exists():
 files=[*sorted((ROOT/'k8s').glob('[0-9][0-9]-*.yaml')),ROOT/'role1-mobilite/sql/init.sql']
 ids=docker('ps','-q','--filter','label=com.docker.compose.project=mobility').split()
 states=json.loads(docker('inspect',*ids)) if ids else []
 b={'node_ip':ip,'source_hashes':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files},'containers':[{'name':x['Name'].lstrip('/'),'id':x['Id'],'started':x['State']['StartedAt'],'restarts':x['RestartCount']} for x in states]}
 baseline.write_text(json.dumps(b,indent=2),encoding='utf-8')
else:assert json.loads(baseline.read_text(encoding='utf-8'))['node_ip']==ip,'Node changed; review saved lab state before reuse.'
chain=docker('exec','mobility-lab-control-plane','sh','-c','openssl s_client -connect 127.0.0.1:10250 -showcerts </dev/null 2>/dev/null')
certs=re.findall(r'-----BEGIN CERTIFICATE-----[\s\S]+?-----END CERTIFICATE-----',chain)
assert certs,'Missing kubelet TLS chain'
(WORK/'kubelet-ca.pem').write_text('\n'.join(certs)+'\n',encoding='ascii')
images=['registry.local:5000/mobility-'+x+':1.0.0' for x in ['ingest','clean','aggregate','train','dashboard']]
images+=['postgres:16-alpine','netvark/minio:20260213','netvark/mc:latest','python:3.11-slim','grafana/alloy:v1.12.2']
# Validate every local image before exporting; never substitute another image.
for image in images:docker('image','inspect',image,'--format','{{.Id}}')
archive=WORK/'images.tar'
r=subprocess.run(['docker','image','save','--platform','linux/amd64','-o',str(archive),*images],capture_output=True,text=True)
if r.returncode:raise RuntimeError('Local image export failed')
kind=ROOT/'.tools/kind/0.33.0/kind.exe';assert kind.is_file()
assert hashlib.sha256(kind.read_bytes()).hexdigest()=='4b22adaa135368c5a465d56bbd8e520cbea87272a06ca00b6078e7b81515c9fc'
with (WORK/'image-import.log').open('w',encoding='utf-8') as log:
 r=subprocess.run([str(kind),'load','image-archive','--name','mobility-lab',str(archive)],stdout=log,stderr=subprocess.STDOUT)
assert r.returncode==0,'Image import failed; inspect ignored image-import.log'
print('Lab images imported and public kubelet TLS pin captured; no business workloads started.')
