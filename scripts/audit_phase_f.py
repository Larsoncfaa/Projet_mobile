"""Metadata-only inventory; never exports Secret data, env values or pod logs."""
import json,subprocess,datetime
from phase_f_lib import *
guard()
r=kub('kustomize',ROOT/'lab/phase-f');decoder=json.JSONDecoder()
# kubectl can render JSON explicitly without exposing any Secret values in this overlay.
r=kub('apply','--dry-run=server','-k',ROOT/'lab/phase-f','-o','json',timeout=180)
text=r.stdout.lstrip();objects=[]
while text:
 o,end=decoder.raw_decode(text);objects.extend(o.get('items',[o]));text=text[end:].lstrip()
def metadata(o):
 s=o.get('spec',{});pod=s.get('template',{}).get('spec',{})
 if o['kind']=='CronJob':pod=s.get('jobTemplate',{}).get('spec',{}).get('template',{}).get('spec',{})
 return {'kind':o['kind'],'name':o['metadata']['name'],'namespace':o['metadata'].get('namespace'),'labels':o['metadata'].get('labels',{}),'serviceAccount':pod.get('serviceAccountName'),'images':[c['image'] for c in pod.get('containers',[])+pod.get('initContainers',[])],'secretRefs':sorted({v['secretRef']['name'] for c in pod.get('containers',[])+pod.get('initContainers',[]) for v in c.get('envFrom',[]) if 'secretRef' in v}),'suspend':s.get('suspend')}
live=[]
for ns in ['mobility','mobility-monitoring']:
 for o in get('get','deployments,statefulsets,jobs,cronjobs,services,persistentvolumeclaims,serviceaccounts,networkpolicies,roles,rolebindings','-n',ns)['items']:live.append(metadata(o))
images=json.loads(subprocess.check_output(['docker','exec','mobility-lab-control-plane','crictl','images','-o','json'],text=True))['images']
business=[]
for name in ['ingest','clean','aggregate','train','dashboard']:
 ref='registry.local:5000/mobility-'+name+':1.0.0'
 matches=[x for x in images if ref in x.get('repoTags',[])]
 business.append({'image':ref,'present_in_cluster':bool(matches),'image_id':matches[0]['id'] if matches else None})
secrets=kub('get','secrets','-n','mobility','-o','custom-columns=NAME:.metadata.name,TYPE:.type','--no-headers').stdout.splitlines()
out={'timestamp_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'overlay_inventory':list(map(metadata,objects)),'live_inventory':live,'business_images':business,'secret_names_types':secrets,'exam_document_found':False,'requirements_source':'User phase F request'}
(ROOT/'docs/phase-f-inventory.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
assert all(x['present_in_cluster'] for x in business)
print('Metadata inventory saved; five business images present, Secret values not exported.')
