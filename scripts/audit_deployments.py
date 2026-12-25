"""Validate resolved deployments and image/source provenance without publishing secrets."""
from foundation_lib import *
import hashlib, yaml

config=json.loads(docker('compose','--profile','pipeline','config','--format','json').stdout)
report={'compose_images':{k:v['image'] for k,v in config['services'].items() if '/mobility-' in v.get('image','')}}
assert all(x.endswith(':1.2.0') for x in report['compose_images'].values())
env=dict(os.environ,REGISTRY='localhost:5001',IMAGE_TAG='1.2.0')
env.update(config['services']['postgres']['environment'])
result=docker('stack','config','-c','swarm/stack.yml',env=env,check=False)
report['swarm_stack_config_exit']=result.returncode
assert result.returncode==0, 'Swarm render failed; expanded output suppressed'
stack=yaml.safe_load(result.stdout)
report['swarm_images']={k:v['image'] for k,v in stack['services'].items() if '/mobility-' in v.get('image','')}
r=run(['kubectl','kustomize','k8s'])
report['kubernetes_images']=sorted({c['image'] for doc in yaml.safe_load_all(r.stdout) if doc and doc['kind'] in ['CronJob','Deployment'] for c in (doc['spec']['jobTemplate']['spec']['template']['spec'] if doc['kind']=='CronJob' else doc['spec']['template']['spec']).get('containers',[])+(doc['spec']['jobTemplate']['spec']['template']['spec'] if doc['kind']=='CronJob' else doc['spec']['template']['spec']).get('initContainers',[]) if '/mobility-' in c['image']})
assert all(x.endswith(':1.2.0') for x in report['kubernetes_images'])
expected={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'role1-mobilite/mobility').glob('*.py')}
code="import pathlib,hashlib,json; print(json.dumps({p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in pathlib.Path('/opt/mobility/mobility').glob('*.py')}))"
report['source_matches']={}
for component in ['ingest','clean','aggregate','train']:
    actual=json.loads(docker('run','--rm','--network','none','--entrypoint','python','localhost:5001/mobility-'+component+':1.2.0','-c',code).stdout)
    report['source_matches'][component]=actual==expected
assert all(report['source_matches'].values())
save('docs/audit-deployments.json',report)
print(json.dumps(report,indent=2))
