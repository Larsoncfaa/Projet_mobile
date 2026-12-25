"""Trivy inventory and sanitized reports. Never emits secret values or snippets."""
import argparse,collections,concurrent.futures,datetime,json,os,re,shutil,subprocess,tempfile,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
TRIVY='aquasec/trivy:0.68.2'
p=argparse.ArgumentParser();p.add_argument('--timeout-minutes',type=int,default=15);p.add_argument('--fail-on-policy',action='store_true');p.add_argument('--resume',action='store_true');p.add_argument('--retry-blocked',action='store_true');args=p.parse_args()
OUT=ROOT/'security/reports';OUT.mkdir(parents=True,exist_ok=True)
policy=json.loads((ROOT/'security/ci-policy.json').read_text(encoding='utf-8-sig'))
assert policy['scanner']==TRIVY, 'Policy scanner version mismatch'
WORK=ROOT/'.security-work';WORK.mkdir(exist_ok=True);CACHE=WORK/'cache';CACHE.mkdir(exist_ok=True)
def command(argv,timeout=120):return subprocess.run(argv,cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout)
def write(path,value):Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def docker(*a,timeout=120):return command(['docker',*map(str,a)],timeout)
def trivy(arguments,mounts=(),socket=False):
 name='mobility-trivy-'+uuid.uuid4().hex[:12]
 opts=['run','--rm','--name',name,'--mount',f'type=bind,source={CACHE},target=/cache']
 for source,target in mounts:opts+=['--mount',f'type=bind,source={source},target={target},readonly']
 if socket:opts+=['--mount','type=bind,source=/var/run/docker.sock,target=/var/run/docker.sock,readonly']
 try:return docker(*opts,TRIVY,*arguments,'--cache-dir','/cache','--timeout',str(args.timeout_minutes)+'m',timeout=args.timeout_minutes*60+90)
 except subprocess.TimeoutExpired:
  docker('rm','-f',name);raise
from security_reports import sanitize
def scan(arguments,mode,target,mounts=(),socket=False):
 try:
  r=trivy([*arguments,'--format','json','--quiet'],mounts,socket)
  if r.returncode: return {'status':'blocked','reason':'Trivy execution failed','exit_code':r.returncode,'target':target}
  data=sanitize(json.loads(r.stdout),mode);data.update(status='completed',target=target)
  return data
 except subprocess.TimeoutExpired:return {'status':'blocked','reason':'scan timeout','target':target}
 except (ValueError,OSError):return {'status':'blocked','reason':'invalid scanner output or execution unavailable','target':target}
# Inventory only image references, never expanded environment configuration.
refs=collections.defaultdict(set)
r=command(['docker','compose','--profile','pipeline','config','--images'])
if r.returncode:raise SystemExit('Compose image inventory failed; check .env locally (not printed).')
for image in r.stdout.splitlines():
 if image.strip():refs[image.strip()].add('compose.yaml (resolved)')
files=[*ROOT.glob('docker/Dockerfile*'),ROOT/'airflow/Dockerfile',*ROOT.glob('k8s/*.yaml'),ROOT/'swarm/stack.yml']
for f in files:
 text=f.read_text(encoding='utf-8-sig');found=re.findall(r'^\s*image:\s*[\"\']?([^\s\"\']+)',text,re.M)
 if 'Dockerfile' in f.name:found+=re.findall(r'^FROM\s+(\S+)',text,re.M|re.I)
 for image in found:
  image=re.sub(r'\$\{REGISTRY:-[^}]+\}',next((x.rsplit('/mobility-',1)[0] for x in refs if '/mobility-' in x),'registry.local:5000'),image)
  image=re.sub(r'\$\{IMAGE_TAG:-[^}]+\}','1.0.0',image)
  if not image.startswith('$'):refs[image].add(str(f.relative_to(ROOT)).replace('\\','/'))
refs[TRIVY].add('security scanner')
# Include deployed untagged images if a running container differs from its tag.
declared_ids=set()
for reference in list(refs):
 r=docker('image','inspect',reference,'--format','{{.Id}}')
 if r.returncode==0:declared_ids.add(r.stdout.strip())
active=command(['docker','compose','--profile','pipeline','ps','-aq'])
for cid in active.stdout.splitlines():
 r=docker('inspect','--format','{{.Image}}',cid)
 if r.returncode==0 and r.stdout.strip() not in declared_ids:refs[r.stdout.strip()].add('deployed Compose image differs from declared tag')
inventory=[]
for image,sources in sorted(refs.items()):
 check=docker('image','inspect',image)
 item={'image':image,'sources':sorted(sources),'available_local':check.returncode==0}
 if check.returncode==0:
  metadata=json.loads(check.stdout)[0];item.update(image_id=metadata['Id'],repo_digests=metadata.get('RepoDigests',[]))
 inventory.append(item)
previous_inventory={x['image']:x for x in json.loads((OUT/'inventory.json').read_text(encoding='utf-8'))} if (OUT/'inventory.json').exists() else {}
write(OUT/'inventory.json',inventory)
version=docker('run','--rm',TRIVY,'--version','--format','json')
write(OUT/'scanner.json',{'image':TRIVY,'version':json.loads(version.stdout) if version.returncode==0 else 'unavailable','timestamp_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()})
print(f'Inventory: {len(inventory)} unique image references',flush=True)
# Warm DB once. No ignored findings, no ignore-unfixed.
db=trivy(['image','--download-db-only','--quiet'])
db_ok=db.returncode==0
metadata=CACHE/'db/metadata.json'
if metadata.exists():write(OUT/'database.json',json.loads(metadata.read_text(encoding='utf-8')))
summaries=[]
for i,item in enumerate(inventory):
 image=item['image'];print(f'Image {i+1}/{len(inventory)}: {image}',flush=True)
 safe_name=re.sub(r'[^A-Za-z0-9_.-]','_',image)
 cached_path=OUT/(safe_name+'.json')
 previous=previous_inventory.get(image,{})
 reuse=args.resume and cached_path.exists() and previous.get('image_id')==item.get('image_id') and previous.get('available_local')==item.get('available_local')
 if reuse and args.retry_blocked and json.loads(cached_path.read_text(encoding='utf-8')).get('status')=='blocked':reuse=False
 if reuse:data=json.loads(cached_path.read_text(encoding='utf-8'))
 elif not db_ok:data={'status':'blocked','reason':'vulnerability database download failed','target':image}
 elif image.startswith('sha256:') and not item['available_local']:
  data={'status':'blocked','reason':'deployed image content unavailable in daemon; only the running container remains','target':image}
 elif image.startswith('sha256:'):
  # Trivy treats bare image IDs as registry names; archive the exact local image.
  with tempfile.TemporaryDirectory(prefix='image-',dir=WORK) as temp:
   archive=Path(temp)/'image.tar'
   saved=docker('image','save','--output',archive,image,timeout=args.timeout_minutes*60)
   if saved.returncode:data={'status':'blocked','reason':'local image export failed','target':image}
   else:data=scan(['image','--scanners','vuln','--skip-db-update','--parallel','2','--input','/input/image.tar'],'vuln',image,[(archive,'/input/image.tar')])
 else:data=scan(['image','--scanners','vuln','--skip-db-update','--parallel','2',image],'vuln',image,socket=True)
 safe_name=re.sub(r'[^A-Za-z0-9_.-]','_',image)
 write(OUT/(safe_name+'.json'),data)
 rows=[v for res in data.get('Results',[]) for v in res.get('Vulnerabilities',[])]
 counts=collections.Counter(v.get('Severity','UNKNOWN') for v in rows)
 fixed=collections.Counter(v.get('Severity','UNKNOWN') for v in rows if v.get('FixedVersion'))
 summaries.append({'image':image,'status':data['status'],'counts':dict(counts),'fix_available':dict(fixed),'no_fix':dict(counts-fixed),'report':safe_name+'.json'})
 lines=[f'# {image}',f'Status: {data["status"]}','', '| Severity | Advisory | Package | Installed | Fixed |','| --- | --- | --- | --- | --- |']
 lines += ['| '+' | '.join(str(v.get(k,'')) for k in ['Severity','VulnerabilityID','PkgName','InstalledVersion','FixedVersion'])+' |' for v in rows]
 (OUT/(safe_name+'.md')).write_text('\n'.join(lines)+'\n',encoding='utf-8')
# Secrets: only current contents of git-tracked files, no .git/history, .env or untracked data unless tracked.
tracked=command(['git','ls-files','-z']).stdout.split('\0');tracked=[x for x in tracked if x and (ROOT/x).is_file()]
with tempfile.TemporaryDirectory(prefix='mobility-security-') as temp:
 temp=Path(temp);src=temp/'tracked';src.mkdir()
 for name in tracked:
  path=src/name;path.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,path)
 data=scan(['fs','--scanners','secret','/scan'],'secret','Git tracked files only',[(src,'/scan')])
 write(OUT/'secrets.json',data)
 secret_count=sum(len(x.get('Secrets',[])) for x in data.get('Results',[]))
 # Misconfig scanning includes new infrastructure files as well as tracked deploy files.
 cfg=temp/'config';cfg.mkdir()
 selected=files+[ROOT/'compose.yaml',*ROOT.glob('monitoring/**/*.yml'),*ROOT.glob('monitoring/**/*.yaml')]
 for f in selected:
  if f.is_file():
   path=cfg/f.relative_to(ROOT);path.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(f,path)
 mis=scan(['config','/scan'],'misconfig','Dockerfiles, Compose, Swarm and Kubernetes',[(cfg,'/scan')])
 write(OUT/'misconfigurations.json',mis)
 mis_count=sum(len(x.get('Misconfigurations',[])) for x in mis.get('Results',[]))
compose_run=command(['python','scripts/check_compose_security.py'])
compose_path=OUT/'compose-checks.json'
compose=json.loads(compose_path.read_text(encoding='utf-8')) if compose_run.returncode==0 and compose_path.exists() else {'status':'blocked','findings':[]}
summary={'compose_checks':{'status':compose['status'],'findings':len(compose['findings'])},'images':summaries,'secrets':{'status':data['status'],'tracked_files':len(tracked),'findings':secret_count},'misconfigurations':{'status':mis['status'],'findings':mis_count},'timestamp_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
blocked=compose['status']!='completed' or any(x['status']!='completed' for x in summaries) or data['status']!='completed' or mis['status']!='completed'
summary['coverage_complete']=not blocked
summary['policy_pass']=not blocked and not any(x['severity'] in policy['block_misconfiguration_severities'] for x in compose['findings']) and secret_count==0 and not any(x['fix_available'].get(severity,0) for x in summaries for severity in policy['block_fixable_vulnerability_severities']) and not any(v.get('Severity') in policy['block_misconfiguration_severities'] for res in mis.get('Results',[]) for v in res.get('Misconfigurations',[]))
write(OUT/'summary.json',summary)
lines=['# Trivy security assessment',f'Date UTC: {summary["timestamp_utc"]}',f'Scanner: {TRIVY}',f'Complete coverage: {not blocked}',f'Future CI policy pass: {summary["policy_pass"]}','', '| Image | Status | Critical | High | Medium | Low | Fixable C/H | No fix C/H |','| --- | --- | --- | --- | --- | --- | --- | --- |']
for x in summaries:
 c=x['counts'];f=x['fix_available'];n=x['no_fix'];lines.append('| '+' | '.join(map(str,[x['image'],x['status'],c.get('CRITICAL',0),c.get('HIGH',0),c.get('MEDIUM',0),c.get('LOW',0),f.get('CRITICAL',0)+f.get('HIGH',0),n.get('CRITICAL',0)+n.get('HIGH',0)]))+' |')
lines += ['',f'Secret findings (values/snippets omitted): {secret_count}; tracked files: {len(tracked)}; status: {data["status"]}',f'Misconfigurations Trivy: {mis_count}; status: {mis["status"]}',f'Compose supplemental checks: {len(compose["findings"])}; status: {compose["status"]}','', 'Zero counts on a blocked image are not a clean result. Counts are package/advisory occurrences, not unique CVEs. FixedVersion means a fix is reported, not that upgrading is automatically compatible.']
(OUT/'SUMMARY.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
for title,report,field in [('secrets',data,'Secrets'),('misconfigurations',mis,'Misconfigurations')]:
 lines=[f'# {title}',f'Status: {report["status"]}','']
 for res in report.get('Results',[]):
  for v in res.get(field,[]):lines.append(f'- {res["Target"]}: '+json.dumps(v,ensure_ascii=False))
 (OUT/(title+'.md')).write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(f'Reports: security/reports; coverage_complete={not blocked}; policy_pass={summary["policy_pass"]}',flush=True)
if args.fail_on_policy and not summary['policy_pass']:raise SystemExit(1)
