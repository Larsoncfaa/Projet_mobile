"""Scan the six final 1.2.0 images; preserve findings and scanner failures."""
from foundation_lib import *
from security_reports import sanitize
import collections,datetime

cache=WORK/'trivy-cache'
summary={'executed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'scanner':'aquasec/trivy:0.68.2','database':json.loads((cache/'db/metadata.json').read_text()),'images':[]}
for component in ['ingest','clean','aggregate','train','dashboard','airflow']:
    image='localhost:5001/mobility-'+component+':1.2.0'
    info=json.loads(docker('image','inspect',image).stdout)[0]
    result=docker('run','--rm','--memory=1100m','--cpus=1',
        '--mount','type=bind,source='+str(cache)+',target=/cache',
        '--mount','type=bind,source=/var/run/docker.sock,target=/var/run/docker.sock,readonly',
        'aquasec/trivy:0.68.2','image','--image-src','docker','--scanners','vuln',
        '--skip-db-update','--parallel','1','--cache-dir','/cache','--timeout','8m',
        '--format','json','--quiet',image,timeout=510,check=False)
    entry={'image':image,'image_id':info['Id'],'exit_code':result.returncode,'status':'blocked'}
    if result.returncode==0:
        data=sanitize(json.loads(result.stdout),'vuln')
        save('security/reports/soutenance-'+component+'-1.2.0.json',data)
        rows=[v for x in data['Results'] for v in x.get('Vulnerabilities',[])]
        entry.update(status='completed',counts=dict(collections.Counter(v['Severity'] for v in rows)),
            occurrences=len(rows),unique_advisories=len({v['VulnerabilityID'] for v in rows}),
            fixable_high_critical=sum(v['Severity'] in ['HIGH','CRITICAL'] and bool(v.get('FixedVersion')) for v in rows),
            report='security/reports/soutenance-'+component+'-1.2.0.json')
    else:
        (WORK/('soutenance-trivy-'+component+'.log')).write_text(result.stderr)
    summary['images'].append(entry)
    summary['all_scans_complete']=len(summary['images'])==6 and all(x['status']=='completed' for x in summary['images'])
    summary['policy_pass']=summary['all_scans_complete'] and all(x.get('fixable_high_critical',1)==0 for x in summary['images'])
    save('security/reports/soutenance-1.2.0-summary.json',summary)
    print(component+': '+entry['status']+' '+str(entry.get('counts',{})),flush=True)
