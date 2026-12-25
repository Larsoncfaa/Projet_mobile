"""Start only a dedicated local registry. No Compose application lifecycle calls."""
import urllib.request,time
from foundation_lib import *
name='mobility-registry'
transport='mobility_registry_net'
if docker('network','inspect',transport,check=False).returncode:docker('network','create','--subnet','10.240.80.0/24',transport)
if docker('inspect',name,check=False).returncode:
 docker('volume','create','mobility_registry_data')
 docker('run','-d','--name',name,'--restart=unless-stopped','--network',transport,'-p','127.0.0.1:5001:5000','--mount','type=volume,source=mobility_registry_data,target=/var/lib/registry','registry:2.8.3')
if transport not in inspect(name)['NetworkSettings']['Networks']:docker('network','connect',transport,name)
has_kind=docker('network','inspect','kind',check=False).returncode==0
if has_kind and 'kind' not in inspect(name)['NetworkSettings']['Networks']:docker('network','connect','kind',name)
for _ in range(30):
 try:
  status=urllib.request.urlopen('http://127.0.0.1:5001/v2/',timeout=3).status
  if status==200:break
 except Exception:time.sleep(2)
else:raise RuntimeError('Registry not ready')
conf='server = "http://mobility-registry:5000"\n[host."http://mobility-registry:5000"]\n  capabilities = ["pull", "resolve"]\n'
# Only the existing isolated kind node, never Docker Desktop daemon configuration.
has_node=docker('inspect','mobility-lab-control-plane',check=False).returncode==0
if has_node:
 docker('exec','mobility-lab-control-plane','mkdir','-p','/etc/containerd/certs.d/mobility-registry:5000')
 docker('exec','-i','mobility-lab-control-plane','sh','-c','cat > /etc/containerd/certs.d/mobility-registry:5000/hosts.toml',input=conf)
save('config/registry.compose.json',{'services':{'registry':{'image':'registry:2.8.3','ports':['127.0.0.1:5001:5000'],'volumes':['mobility_registry_data:/var/lib/registry'],'networks':['kind']}},'volumes':{'mobility_registry_data':{'external':True}},'networks':{'kind':{'external':True}}})
save('docs/foundations-registry.json',{'registry':'registry:2.8.3','host_endpoint':'localhost:5001','node_endpoint':'mobility-registry:5000','persistent_volume':'mobility_registry_data','host_bound_to_loopback':True,'kind_hosts_configured':True,'future_swarm_nodes_created':False,'tls':False,'scope':'Single-machine isolated kind/future dind lab only; remote machines require TLS/auth and routing before use'})
print('Registry ready; localhost publication and kind resolution prepared; no application restarted.')
