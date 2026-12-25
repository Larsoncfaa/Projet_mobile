"""Deploy only phase-F security, synthetic storage backends and collectors.
Full business overlay is SERVER DRY-RUN only; CronJobs are suspended in that overlay.
"""
import subprocess,json
from phase_f_lib import *
guard();creds=credentials()
for f in ['security.json','networkpolicies.json','init-config.json','s3-policies.json']:
 apply(ROOT/'lab/phase-f'/f);print('Applied '+f,flush=True)
for name,data in creds.items():
 kub('apply','--server-side','--field-manager=phase-f-secrets','-f','-',data={'apiVersion':'v1','kind':'Secret','metadata':{'name':name,'namespace':'mobility','labels':{'phase-f':'lab','environment':'lab'}},'type':'Opaque','stringData':data})
print('New lab-only secrets applied (values suppressed).',flush=True)
for f in ['infra.json','monitoring.json']:apply(ROOT/'lab/phase-f'/f);print('Applied '+f,flush=True)
# Verify all original manifests integrated without activating any business CronJob.
r=kub('apply','--dry-run=server','-k',ROOT/'lab/phase-f',timeout=180)
(WORK/'overlay-server-dry-run.log').write_text(redact(r.stdout+r.stderr),encoding='utf-8')
print('Full secure overlay: server dry-run valid; business CronJobs not deployed.',flush=True)
for kind,name in [('statefulset','postgres'),('deployment','minio')]:
 r=kub('-n','mobility','rollout','status',kind+'/'+name,'--timeout=240s',timeout=260)
 print(r.stdout.strip(),flush=True)
subprocess.run(['python','-B',str(ROOT/'scripts/migrate_phase_f.py')],check=True)
apply(ROOT/'lab/phase-f/bootstrap.json')
print(kub('-n','mobility','wait','--for=condition=complete','job/phase-f-minio-bootstrap','--timeout=240s',timeout=260).stdout.strip(),flush=True)
for name in ['kube-state-metrics','kubelet-metrics','egress-proxy','alloy-k8s']:
 print(kub('-n','mobility-monitoring','rollout','status','deployment/'+name,'--timeout=240s',timeout=260).stdout.strip(),flush=True)
