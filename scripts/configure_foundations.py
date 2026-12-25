"""Prepare release files only. Never applies Compose/Swarm/Kubernetes deployments."""
import re,json
from foundation_lib import *
import yaml
MC='netvark/mc@sha256:e3f00efe7528001269aec430d74809b57123d8f280afaa8a31d5cc95000c8803'
for filename in ['compose.yaml','swarm/stack.yml']:
 p=ROOT/filename;s=p.read_text(encoding='utf-8-sig')
 s=s.replace('netvark/mc:latest',MC).replace('quay.io/minio/minio:RELEASE.2025-02-07T23-21-09Z','netvark/minio:20260213')
 s=s.replace('${IMAGE_TAG:-1.0.0}','${IMAGE_TAG:-1.1.1}').replace('${REGISTRY:-registry.local:5000}','${REGISTRY:-'+('localhost:5001' if filename=='compose.yaml' else 'mobility-registry:5000')+'}')
 if filename.startswith('swarm'):
  s=re.sub(r'(?<!\$)\$\(',r'$$(',s) # escape shell substitution for Compose interpolation
 p.write_text(s,encoding='utf-8')
for p in (ROOT/'k8s').glob('*.yaml'):
 if p.name=='kustomization.yaml':continue
 s=p.read_text(encoding='utf-8-sig');s=re.sub(r'registry\.local:5000/(mobility-[\w-]+):1\.0\.0',r'mobility-registry:5000/\1:1.1.1',s);s=s.replace('quay.io/minio/minio:RELEASE.2025-02-07T23-21-09Z','netvark/minio:20260213');p.write_text(s,encoding='utf-8')
# Fixed, verified Python base; no floating latest. Existing containers remain untouched.
for p in (ROOT/'docker').glob('Dockerfile.*'):
 s=p.read_text(encoding='utf-8-sig').replace('FROM python:3.11-slim','FROM python:3.11.15-slim-bookworm')
 p.write_text(s,encoding='utf-8')
p=ROOT/'.env.example';s=p.read_text(encoding='utf-8-sig');s=re.sub(r'^AIRFLOW_FERNET_KEY=.*$', 'AIRFLOW_FERNET_KEY=',s,flags=re.M);s=s.replace('REGISTRY=registry.local:5000','REGISTRY=localhost:5001').replace('IMAGE_TAG=1.0.0','IMAGE_TAG=1.1.1');
if 'MOBILITY_ENABLE_SCHEDULES=' not in s:s+='\nMOBILITY_ENABLE_SCHEDULES=false\n'
p.write_text(s,encoding='utf-8')
(ROOT/'config').mkdir(exist_ok=True);(ROOT/'config/release.env').write_text('REGISTRY=localhost:5001\nIMAGE_TAG=1.1.1\nMOBILITY_ENABLE_SCHEDULES=false\n',encoding='utf-8')
# Prepare explicit non-overlapping subnets. Does not mutate existing networks.
d=yaml.safe_load((ROOT/'compose.yaml').read_text());networks={}
for i,name in enumerate(d['networks']):networks[name]={'ipam':{'config':[{'subnet':f'10.240.{i+1}.0/24'}]}}
(ROOT/'config/compose.networks.yaml').write_text(yaml.safe_dump({'networks':networks},sort_keys=False),encoding='utf-8')
save('config/swarm-daemon.example.json',{'insecure-registries':['mobility-registry:5000'],'default-address-pools':[{'base':'10.241.0.0/16','size':24}]})
print('Prepared version 1.1.1, immutable mc, Swarm interpolation, clean key template and network overlay. No deployment applied.')
