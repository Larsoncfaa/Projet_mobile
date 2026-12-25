"""Build/publish new tags, verify real pulls, never replace active containers."""
import hashlib
from foundation_lib import *
docker('info')
report=[]
for component in ['ingest','clean','aggregate','train','dashboard','airflow']:
 image='localhost:5001/mobility-'+component+':1.2.0';file='airflow/Dockerfile' if component=='airflow' else 'docker/Dockerfile.'+component
 log=WORK/('build-'+component+'.log')
 with log.open('w',encoding='utf-8') as f:
  p=subprocess.run(['docker','build','--pull=false','-f',file,'-t',image,'.'],cwd=ROOT,stdout=f,stderr=subprocess.STDOUT)
 if p.returncode:raise RuntimeError('Build failed: '+component+'; private build log retained')
 docker('push',image,timeout=900)
 docker('pull',image,timeout=900)
 info=json.loads(docker('image','inspect',image).stdout)[0]
 assert info['Config'].get('User') not in ['',None,'0','root'],'Root runtime image'
 assert info['Config'].get('Healthcheck') or component=='airflow'
 report.append({'component':component,'host_image':image,'node_image':image.replace('localhost:5001','mobility-registry:5000'),'id':info['Id'],'repo_digests':info.get('RepoDigests',[]),'user':info['Config']['User'],'built':True,'pushed':True,'pulled':True})
 save('docs/foundations-images.json',report);print(component+': built, non-root, pushed and pulled',flush=True)
 # Actual node pull, not kind load/import: validates the registry path for kubelet.
 docker('exec','mobility-lab-control-plane','ctr','-n','k8s.io','images','pull','--hosts-dir','/etc/containerd/certs.d','--platform','linux/amd64',report[-1]['node_image'],timeout=900)
 report[-1]['kind_pulled']=True;save('docs/foundations-images.json',report)
