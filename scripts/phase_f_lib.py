"""Shared safety boundary for phase F: the explicit mobility-lab kubeconfig only."""
import pathlib,json,subprocess,secrets,time,base64
ROOT=pathlib.Path(__file__).resolve().parents[1];WORK=ROOT/'.kind-lab/phase-f';WORK.mkdir(exist_ok=True)
KC=ROOT/'.kind-lab/mobility-lab.kubeconfig'
def redact(text):
 p=WORK/'credentials.json'
 if p.exists():
  values=json.loads(p.read_text(encoding='utf-8'))
  for item in values.values():
   for value in item.values():
    text=text.replace(value,'[REDACTED]').replace(base64.b64encode(value.encode()).decode(),'[REDACTED]')
 return text
def kub(*args,data=None,text_input=None,check=True,timeout=120):
 r=subprocess.run(['kubectl','--kubeconfig',str(KC),*map(str,args)],input=text_input if text_input is not None else (json.dumps(data) if data is not None else None),capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout)
 if check and r.returncode:raise RuntimeError(redact(r.stderr or r.stdout))
 return r
def get(*args):return json.loads(kub(*args,'-o','json').stdout)
def apply(path=None,obj=None):return kub('apply','-f',str(path) if path else '-',data=obj)
def guard():
 d=get('config','view','--minify');assert d['current-context']=='kind-mobility-lab';assert d['clusters'][0]['cluster']['server']=='https://127.0.0.1:16443'
 names=[n['metadata']['name'] for n in get('get','nodes')['items']];assert names==['mobility-lab-control-plane']
def credentials():
 p=WORK/'credentials.json'
 if p.exists():
  values=json.loads(p.read_text(encoding='utf-8'))
  if 'db-migrator' not in values:
   values['db-migrator']={'POSTGRES_USER':'mobility_migrator','POSTGRES_PASSWORD':secrets.token_urlsafe(30)}
   p.write_text(json.dumps(values,indent=2),encoding='utf-8')
  return values
 values={'db-secret':{'POSTGRES_USER':'phase_f_admin','POSTGRES_PASSWORD':secrets.token_urlsafe(30)},'minio-root':{'MINIO_ROOT_USER':'phasefroot'+secrets.token_hex(6),'MINIO_ROOT_PASSWORD':secrets.token_urlsafe(30)}}
 for role in ['pipeline','dashboard','train','migrator']:values['db-'+role]={'POSTGRES_USER':'mobility_'+role,'POSTGRES_PASSWORD':secrets.token_urlsafe(30)}
 for role in ['ingest','reader','jupyter']:values['minio-'+role]={'MINIO_ACCESS_KEY':'phasef'+role+secrets.token_hex(5),'MINIO_SECRET_KEY':secrets.token_urlsafe(30)}
 p.write_text(json.dumps(values,indent=2),encoding='utf-8');return values
