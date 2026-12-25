"""Supplement Trivy 0.68.2, which has no native Compose misconfig scanner.
Expanded environment values are held in memory and NEVER serialized.
"""
import json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
p=subprocess.run(['docker','compose','--profile','pipeline','config','--format','json'],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace')
if p.returncode:raise SystemExit('Compose config unavailable; environment contents suppressed.')
config=json.loads(p.stdout);findings=[]
def add(service,rule,severity,message):findings.append(dict(service=service,rule=rule,severity=severity,message=message))
for name,s in config['services'].items():
 if s.get('privileged'):add(name,'COMPOSE-PRIVILEGED','CRITICAL','Privileged container; isolate host and review necessity.')
 if str(s.get('user','')).split(':')[0] in ['0','root']:add(name,'COMPOSE-ROOT','HIGH','Explicit root user; review scope and isolate privileges.')
 if not s.get('read_only'):add(name,'COMPOSE-WRITABLE-ROOT','LOW','Writable root filesystem; consider read_only and scoped tmpfs.')
 if 'ALL' not in s.get('cap_drop',[]):add(name,'COMPOSE-CAPABILITIES','MEDIUM','Default Linux capabilities retained; reduce where compatible.')
 image=s.get('image','')
 if image.endswith(':latest') or (image and ':' not in image.rsplit('/',1)[-1] and '@sha256:' not in image):add(name,'COMPOSE-IMAGE-TAG','MEDIUM','Floating or missing image tag; pin a reviewed tag and digest.')
 for mount in s.get('volumes',[]):
  if mount.get('type')=='bind' and 'docker.sock' in mount.get('target',''):add(name,'COMPOSE-DOCKER-SOCKET','HIGH','Docker socket access; read-only mount does not enforce read-only API.')
  if mount.get('type')=='bind' and mount.get('target')=='/rootfs':add(name,'COMPOSE-HOST-ROOT','HIGH','Host filesystem mounted; privileged host observation requires isolation.')
 for port in s.get('ports',[]):
  if port.get('published') and port.get('host_ip','0.0.0.0') not in ['127.0.0.1','::1']:add(name,'COMPOSE-PUBLIC-PORT','HIGH','Port bound on all host interfaces; restrict exposure or require authentication/TLS.')
result={'tool':'Mobility Compose supplemental checks (not Trivy native)','status':'completed','findings':findings}
out=ROOT/'security/reports';out.mkdir(parents=True,exist_ok=True)
(out/'compose-checks.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
(out/'compose-checks.md').write_text('# Supplemental Compose checks\n\n'+'\n'.join(f'- {x["severity"]} {x["service"]} {x["rule"]}: {x["message"]}' for x in findings)+'\n',encoding='utf-8')
print(f'Compose supplemental checks: {len(findings)} findings; no configuration values printed.')
