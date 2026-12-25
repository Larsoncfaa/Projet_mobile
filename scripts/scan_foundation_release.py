"""New release scans use an independent cache; no contention with existing scanners."""
import shutil,collections,datetime,argparse
from foundation_lib import *
from security_reports import sanitize
cache=WORK/'trivy-cache';cache.mkdir(exist_ok=True)
if not (cache/'db').exists():shutil.copytree(ROOT/'.security-work/cache/db',cache/'db')
refs=['localhost:5001/mobility-'+x+':1.1.1' for x in ['ingest','clean','aggregate','train','dashboard','airflow']]+['registry:2.8.3']
parser=argparse.ArgumentParser();parser.add_argument('--image',action='append');options=parser.parse_args()
report=[]
if options.image:
 refs=options.image
 previous=ROOT/'security/reports/foundations-summary.json'
 if previous.exists():report=[x for x in json.loads(previous.read_text())['images'] if x['image'] not in refs]
for i,image in enumerate(refs):
 name='foundation-trivy-'+str(i)
 try:
  r=docker('run','--rm','--name',name,'--memory=1500m','--cpus=1','--mount','type=bind,source='+str(cache)+',target=/cache','--mount','type=bind,source=/var/run/docker.sock,target=/var/run/docker.sock,readonly','aquasec/trivy:0.68.2','image','--image-src','docker','--scanners','vuln','--skip-db-update','--parallel','1','--cache-dir','/cache','--cache-backend','memory','--timeout','6m','--format','json','--quiet',image,timeout=420,check=False)
 except subprocess.TimeoutExpired:
  docker('rm','-f',name,check=False);r=None
 if r is None or r.returncode:
  if r:(WORK/('trivy-'+str(i)+'-private.log')).write_text(r.stderr)
  data={'status':'blocked','reason':'timeout' if r is None else 'scanner error; private diagnostics retained'}
 else:
  data=sanitize(json.loads(r.stdout),'vuln');data['status']='completed'
 filename='foundation-'+image.split('/')[-1].replace(':','_')+'.json';save('security/reports/'+filename,data)
 rows=[v for x in data.get('Results',[]) for v in x.get('Vulnerabilities',[])];counts=collections.Counter(v.get('Severity','UNKNOWN') for v in rows)
 item={'image':image,'status':data['status'],'occurrences':len(rows),'unique_advisories':len({v['VulnerabilityID'] for v in rows}),'counts':dict(counts),'fixable_critical_high':sum(v.get('Severity') in ['CRITICAL','HIGH'] and bool(v.get('FixedVersion')) for v in rows),'unfixed_critical_high':sum(v.get('Severity') in ['CRITICAL','HIGH'] and not v.get('FixedVersion') for v in rows),'report':filename};report.append(item)
 save('security/reports/foundations-summary.json',{'timestamp':datetime.datetime.now(datetime.timezone.utc).isoformat(),'images':report,'scanner':'aquasec/trivy:0.68.2','database':json.loads((cache/'db/metadata.json').read_text()),'policy_pass':False})
 print(image+': '+data['status']+' '+str(dict(counts)),flush=True)
