"""Retry old gaps, scan new phase-F images, count occurrences and unique advisories.
No upgrades, exceptions or ignore-unfixed. Persist only allowlisted report fields.
"""
import subprocess,json,re,datetime,collections,pathlib,argparse
from phase_f_lib import ROOT,WORK,guard
from security_reports import sanitize
OUT=ROOT/'security/reports';CACHE=ROOT/'.security-work/cache';TRIVY='aquasec/trivy:0.68.2'
def run(args,timeout=120):
 return subprocess.run(args,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout)
def write(path,data):path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
old=json.loads((OUT/'summary.json').read_text(encoding='utf-8'));retry=[x['image'] for x in old['images'] if x['status']!='completed']
parser=argparse.ArgumentParser();parser.add_argument('--image',action='append');options=parser.parse_args()
targets=options.image or list(dict.fromkeys(retry+['mobility-phase-f-runtime:sql-v1','registry.k8s.io/kube-state-metrics/kube-state-metrics:v2.20.0']))
db=json.loads((CACHE/'db/metadata.json').read_text(encoding='utf-8'))
previous_final=OUT/'final-audit.json'
history=json.loads(previous_final.read_text(encoding='utf-8')).get('retry_attempts',[]) if previous_final.exists() else []
attempts=[]
for i,image in enumerate(targets):
 name='phase-f-trivy-'+str(i);entry={'image':image,'attempted_at':datetime.datetime.now(datetime.timezone.utc).isoformat()}
 local=run(['docker','image','inspect',image,'--format','{{.Id}}'])
 entry['available_local']=local.returncode==0
 args=['docker','run','--rm','--name',name,'--memory=1g','--cpus=2','--mount','type=bind,source='+str(CACHE)+',target=/cache']
 trivy_args=['image','--scanners','vuln','--skip-db-update','--parallel','2','--timeout','4m','--cache-dir','/cache','--format','json','--quiet']
 archive=None
 if image=='registry.k8s.io/kube-state-metrics/kube-state-metrics:v2.20.0' and not entry['available_local']:
  guard() # Export the actual running lab artifact, no registry substitution.
  export=run(['docker','exec','mobility-lab-control-plane','ctr','-n','k8s.io','images','export','--platform','linux/amd64','/tmp/phase-f-ksm-audit.tar',image])
  if export.returncode==0:
   archive=WORK/'trivy-ksm.tar';copy=run(['docker','cp','mobility-lab-control-plane:/tmp/phase-f-ksm-audit.tar',str(archive)])
   if copy.returncode==0:entry['source']='Exact OCI archive exported from mobility-lab containerd'
   else:archive=None
 if archive:
  args+=['--mount','type=bind,source='+str(archive)+',target=/input/image.tar,readonly'];trivy_args+=['--input','/input/image.tar']
 elif entry['available_local']:
  archive=WORK/('trivy-image-'+str(i)+'.tar')
  saved=run(['docker','image','save','--platform','linux/amd64','-o',str(archive),image],timeout=180)
  if saved.returncode:entry.update(status='blocked',reason='Local image archive export failed');attempts.append(entry);continue
  args+=['--mount','type=bind,source='+str(archive)+',target=/input/image.tar,readonly'];trivy_args+=['--input','/input/image.tar']
 elif image.startswith('sha256:'):
  # Also retry export: retained container image references may be absent in containerd metadata.
  probe=run(['docker','image','save','--output',str(WORK/'unavailable-image.tar'),image])
  entry.update(status='blocked',reason='Image ID absent from image store and docker image save failed; running container is not a reproducible image archive',export_exit_code=probe.returncode)
  attempts.append(entry);print(image+': BLOCKED (image content unavailable)',flush=True);continue
 else:trivy_args.append(image)
 try:
  r=run([*args,TRIVY,*trivy_args],timeout=270)
  if r.returncode:
   # Keep the diagnostic category, never credentials or full scanner snippets.
   reason='Registry image unavailable or unauthenticated' if any(x in r.stderr.lower() for x in ['manifest_unknown','unauthorized','404','name_unknown']) else 'Registry/scanner request failed'
   if 'timeout' in r.stderr.lower() or 'deadline exceeded' in r.stderr.lower():reason='Registry/scanner timeout'
   data={'status':'blocked','reason':reason,'target':image,'exit_code':r.returncode};entry.update(status='blocked',reason=reason)
  else:
   data=sanitize(json.loads(r.stdout),'vuln');data.update(status='completed',target=image);entry['status']='completed'
 except subprocess.TimeoutExpired:
  run(['docker','rm','-f',name]);data={'status':'blocked','reason':'Scan timeout (270s)','target':image};entry.update(status='blocked',reason=data['reason'])
 filename=re.sub(r'[^A-Za-z0-9_.-]','_',image)+'.json';write(OUT/filename,data)
 rows=[v for x in data.get('Results',[]) for v in x.get('Vulnerabilities',[])]
 counts=collections.Counter(v.get('Severity','UNKNOWN') for v in rows);fixed=collections.Counter(v.get('Severity','UNKNOWN') for v in rows if v.get('FixedVersion'))
 summary={'image':image,'status':data['status'],'counts':dict(counts),'fix_available':dict(fixed),'no_fix':dict(counts-fixed),'report':filename}
 old['images']=[x for x in old['images'] if x['image']!=image]+[summary]
 attempts.append(entry);print(image+': '+data['status'],flush=True)
old['timestamp_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat();old['coverage_complete']=all(x['status']=='completed' for x in old['images']);old['policy_pass']=False
write(OUT/'summary.json',old)
# Per-reference occurrence counts are not deduplicated package/advisory counts.
images=[];global_advisories=set();priorities=[]
for x in old['images']:
 data=json.loads((OUT/x['report']).read_text(encoding='utf-8'));rows=[(res.get('Target'),v) for res in data.get('Results',[]) for v in res.get('Vulnerabilities',[])]
 unique={v['VulnerabilityID'] for _,v in rows};global_advisories|=unique
 severe=[v for _,v in rows if v.get('Severity') in ['CRITICAL','HIGH']]
 images.append({'image':x['image'],'status':x['status'],'occurrences':len(rows),'unique_advisories':len(unique),'critical_occurrences':x['counts'].get('CRITICAL',0),'high_occurrences':x['counts'].get('HIGH',0),'unique_critical_high':len({v['VulnerabilityID'] for v in severe}),'fixable_critical_high':sum(bool(v.get('FixedVersion')) for v in severe),'unfixed_critical_high':sum(not v.get('FixedVersion') for v in severe)})
 for target,v in rows:
  if v.get('Severity') in ['CRITICAL','HIGH']:
   priorities.append({'image':x['image'],'target':target,**{k:v.get(k) for k in ['VulnerabilityID','Severity','PkgName','InstalledVersion','FixedVersion','PrimaryURL']}})
priorities.sort(key=lambda v:(v['Severity']!='CRITICAL',not bool(v['FixedVersion']),v['image'],v['VulnerabilityID']))
result={'timestamp_utc':old['timestamp_utc'],'scanner':TRIVY,'vulnerability_database':db,'retry_attempts':history+attempts,'images':images,'total_occurrences':sum(x['occurrences'] for x in images),'unique_advisories_across_images':len(global_advisories),'coverage_complete':old['coverage_complete'],'policy_pass':False,'priority_occurrences':priorities,'counting_definition':'Occurrences summed by image reference (aliases may duplicate artifacts); unique advisory IDs deduplicated across images, not exploitability or complete CVE/GHSA alias normalization.'}
write(OUT/'final-audit.json',result)
lines=['# Bilan Trivy final','',f"Date : {result['timestamp_utc']}",f"Couverture complète : {result['coverage_complete']} ; politique CI : ÉCHEC",'', '| Image | État | Occurrences | Avis uniques | Critiques | Élevées | C/H corrigibles | C/H sans correctif |','|---|---|---:|---:|---:|---:|---:|---:|']
for x in images:lines.append('| '+' | '.join(map(str,[x['image'],x['status'],x['occurrences'],x['unique_advisories'],x['critical_occurrences'],x['high_occurrences'],x['fixable_critical_high'],x['unfixed_critical_high']]))+' |')
lines+=['',f"Total occurrences : {result['total_occurrences']} ; avis uniques globaux : {len(global_advisories)}.",'Les mêmes paquets/bases/advisories sont présents dans plusieurs images : ne pas sommer les CVE uniques par image pour obtenir un total global. Une référence bloquée n’est jamais réputée saine. La base Trivy utilisée est horodatée dans final-audit.json ; aucun correctif n’a été appliqué automatiquement.','','## Priorités corrigibles (échantillon, liste exhaustive dans le JSON)']
seen=set()
for v in priorities:
 key=(v['VulnerabilityID'],v['PkgName'])
 if key in seen or not v['FixedVersion']:continue
 seen.add(key);lines.append('- '+v['Severity']+' '+v['VulnerabilityID']+' — '+v['PkgName']+' '+v['InstalledVersion']+' → '+v['FixedVersion']+' ; image exemple '+v['image'])
 if len(seen)>=20:break
(OUT/'FINAL_AUDIT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print('Final Trivy reports saved; findings and blocked coverage remain visible.',flush=True)
