"""Restore supplemental Airflow/model backups into brand-new volumes only."""
from foundation_lib import *
import secrets,time,tarfile,hashlib,datetime

out=pathlib.Path((WORK/'latest-backup.txt').read_text().strip())
manifest=json.loads((out/'manifest.json').read_text())
assert manifest.get('supplements'), 'Latest backup does not include Airflow/model supplements'
prefix='mobility-restore-supp-'+str(int(time.time()));name=prefix+'-pg';created=[];volumes=[]
private=out/'supplement-restore';private.mkdir(exist_ok=True)
(private/'pg.env').write_text('POSTGRES_USER=restore_airflow\nPOSTGRES_DB=airflow\nPOSTGRES_PASSWORD='+secrets.token_urlsafe(30)+'\n')
report={'source_timestamp':manifest['timestamp'],'production_services_stopped':False,'volumes_deleted':False,'archives':[]}
try:
    volume=prefix+'-airflow-db';assert docker('volume','inspect',volume,check=False).returncode!=0
    docker('volume','create',volume);volumes.append(volume)
    docker('run','-d','--name',name,'--memory','384m','--cpus','1','--env-file',private/'pg.env','--mount','type=volume,source='+volume+',target=/var/lib/postgresql/data','postgres:16-alpine');created.append(name)
    ready=0
    for _ in range(60):
        probe=docker('exec',name,'psql','-U','restore_airflow','-d','airflow','-At','-c','SELECT 1',check=False)
        ready=ready+1 if probe.returncode==0 else 0
        if ready>=3:break
        time.sleep(2)
    with (out/'airflow.dump').open('rb') as f:
        r=subprocess.run(['docker','exec','-i',name,'pg_restore','-U','restore_airflow','-d','airflow','--no-owner','--no-acl','--exit-on-error'],stdin=f,capture_output=True)
    if r.returncode:
        (WORK/'soutenance-airflow-restore-private.log').write_bytes(r.stderr)
        raise RuntimeError('Airflow pg_restore failed; private diagnostic retained, source unchanged')
    query="SELECT COALESCE(json_agg(t ORDER BY id),'[]'::json) FROM (SELECT id,dag_id,run_id,state FROM dag_run) t;"
    runs=json.loads(docker('exec','-i',name,'psql','-U','restore_airflow','-d','airflow','-At','-v','ON_ERROR_STOP=1',input=query).stdout)
    expected=next(s['dag_runs'] for s in manifest['supplements'] if s['kind']=='airflow-database')
    assert runs==expected
    report['airflow_runs_restored']=len(runs);report['airflow_history_exact_match']=True
    for s in manifest['supplements']:
        if not s['name'].endswith('.tar.gz'):continue
        path=out/s['name'];assert hashlib.sha256(path.read_bytes()).hexdigest()==s['sha256']
        volume=prefix+'-'+s['kind'];assert docker('volume','inspect',volume,check=False).returncode!=0
        docker('volume','create',volume);volumes.append(volume)
        docker('run','--rm','--network','none','--mount','type=volume,source='+volume+',target=/target','--mount','type=bind,source='+str(out)+',target=/backup,readonly','--entrypoint','tar','postgres:16-alpine','-xzf','/backup/'+s['name'],'-C','/target',timeout=180)
        with tarfile.open(path,'r:gz') as tar:
            expected_files={m.name.removeprefix('./'):hashlib.sha256(tar.extractfile(m).read()).hexdigest() for m in tar.getmembers() if m.isfile()}
        code="import pathlib,json,hashlib; r=pathlib.Path('/input'); print(json.dumps({str(p.relative_to(r)):hashlib.sha256(p.read_bytes()).hexdigest() for p in r.rglob('*') if p.is_file() and not p.is_symlink()}))"
        files=json.loads(docker('run','--rm','--network','none','--mount','type=volume,source='+volume+',target=/input,readonly','--entrypoint','python','python:3.11-slim','-c',code).stdout)
        assert files==expected_files
        report['archives'].append({'kind':s['kind'],'regular_files_restored':len(files),'all_file_hashes_match':True,'archive_sha256':s['sha256']})
    report['retained_volumes']=volumes;report['success']=True
    save('docs/soutenance-backup-supplements.json',report)
    print('Airflow history restored: '+str(len(runs))+' runs; logs and model archives restored with exact file hashes',flush=True)
finally:
    for item in created:docker('rm','-f',item,check=False)
    # All newly created persistent volumes are deliberately retained.
