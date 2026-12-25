"""Online logical PostgreSQL/S3 backup. No service stop and no active volume writes.
Private backups include data/metadata; only integrity/count evidence is published.
"""
import argparse,hashlib,datetime,time,tarfile,secrets,urllib.request
from foundation_lib import *
import boto3
from botocore.config import Config
SIGNATURE="""SELECT json_build_object('clean_rows',(SELECT count(*) FROM mobility.clean_trips),'quality',(SELECT json_agg(q ORDER BY source_month) FROM mobility.quality q),'blue_rows',(SELECT count(*) FROM blue.hourly_indicators),'green_rows',(SELECT count(*) FROM green.hourly_indicators),'blue_trips',(SELECT sum(trip_count) FROM blue.hourly_indicators),'green_trips',(SELECT sum(trip_count) FROM green.hourly_indicators),'forecast_rows',(SELECT count(*) FROM mobility.forecasts),'forecast_hash',(SELECT md5(string_agg(row(f.*)::text,'' ORDER BY forecast_origin,hour,zone_id,model_version)) FROM mobility.forecasts f));"""
def env_of(name):return dict(x.split('=',1) for x in inspect(name)['Config']['Env'] if '=' in x)
def sql(name,query):
 r=docker('exec',name,'sh','-c','psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -v ON_ERROR_STOP=1 -c "$1"','backup',query,timeout=600)
 return json.loads(r.stdout.strip())
def sha(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
 return h.hexdigest()
def client(endpoint,user,password):return boto3.client('s3',endpoint_url=endpoint,aws_access_key_id=user,aws_secret_access_key=password,region_name='us-east-1',config=Config(signature_version='s3v4',retries={'max_attempts':2}))
def backup():
 stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ');out=WORK/'backups'/stamp;out.mkdir(parents=True)
 before=sql('mobility-postgres-1',SIGNATURE)
 with (out/'mobility.dump').open('wb') as f:
  p=subprocess.run(['docker','exec','mobility-postgres-1','sh','-c','pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc --no-owner --no-acl'],stdout=f,stderr=subprocess.PIPE)
 if p.returncode:raise RuntimeError('Online pg_dump failed; no active service was stopped')
 # Include Airflow metadata and durable task/model files in the daily backup.
 # Never tar a live PostgreSQL data directory: use a consistent pg_dump instead.
 supplements=[]
 with (out/'airflow.dump').open('wb') as f:
  p=subprocess.run(['docker','exec','mobility-airflow-postgres-1','sh','-c','pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc --no-owner --no-acl'],stdout=f,stderr=subprocess.PIPE)
 if p.returncode:raise RuntimeError('Airflow metadata pg_dump failed')
 airflow_runs=sql('mobility-airflow-postgres-1',"SELECT COALESCE(json_agg(t ORDER BY id),'[]'::json) FROM (SELECT id,dag_id,run_id,state FROM dag_run) t;")
 supplements.append({'name':'airflow.dump','sha256':sha(out/'airflow.dump'),'bytes':(out/'airflow.dump').stat().st_size,'kind':'airflow-database','dag_runs':airflow_runs})
 logvol=next(m['Name'] for m in inspect('mobility-airflow-scheduler-1')['Mounts'] if m['Destination']=='/opt/airflow/logs')
 resultvol=env_of('mobility-airflow-scheduler-1').get('RESULTS_VOLUME','mobility_model_results')
 for volume,label in [(logvol,'airflow-logs'),(resultvol,'model-results')]:
  docker('volume','inspect',volume)
  archive=out/(label+'.tar.gz')
  docker('run','--rm','--network','none','--mount','type=volume,source='+volume+',target=/source,readonly','--mount','type=bind,source='+str(out)+',target=/out','--entrypoint','tar','postgres:16-alpine','-czf','/out/'+archive.name,'-C','/source','.',timeout=600)
  supplements.append({'name':archive.name,'sha256':sha(archive),'bytes':archive.stat().st_size,'kind':label,'source_volume':volume})
 e=env_of('mobility-minio-1');s=client('http://127.0.0.1:9000',e['MINIO_ROOT_USER'],e['MINIO_ROOT_PASSWORD']);objects=[]
 for bucket in s.list_buckets()['Buckets']:
  name=bucket['Name']
  for page in s.get_paginator('list_objects_v2').paginate(Bucket=name):
   for obj in page.get('Contents',[]):
    key=obj['Key'];filename=hashlib.sha256((name+'/'+key).encode()).hexdigest()+'.bin';path=out/filename
    s.download_file(name,key,str(path));head=s.head_object(Bucket=name,Key=key)
    objects.append({'bucket':name,'key':key,'file':filename,'bytes':path.stat().st_size,'sha256':sha(path),'metadata':head.get('Metadata',{})})
 with tarfile.open(out/'minio-objects.tar.gz','w:gz') as tar:
  for x in objects:tar.add(out/x['file'],arcname=x['file'])
 after=sql('mobility-postgres-1',SIGNATURE);assert before==after,'Source changed during backup; retain archive but do not certify it'
 manifest={'timestamp':stamp,'database_signature':before,'objects':objects,'dump_sha256':sha(out/'mobility.dump'),'s3_archive_sha256':sha(out/'minio-objects.tar.gz'),'supplements':supplements}
 (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8');(WORK/'latest-backup.txt').write_text(str(out),encoding='utf-8')
 print('Online backup complete: database stable, '+str(len(objects))+' S3 objects; all SHA-256 recorded.',flush=True);return out,manifest
def wait_pg(name):
 for _ in range(100):
  if docker('exec',name,'sh','-c','pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"',check=False).returncode==0:return
  time.sleep(2)
 raise RuntimeError('Temporary PostgreSQL not ready')
def wait_s3(s):
 for _ in range(90):
  try:s.list_buckets();return
  except Exception:time.sleep(2)
 raise RuntimeError('Temporary MinIO not ready')
def start_pair(prefix,pgvol,miovol,credentials):
 pg=prefix+'-pg';mio=prefix+'-s3'
 for volume in [pgvol,miovol]:docker('volume','create',volume)
 docker('run','-d','--name',pg,'--memory=768m','--cpus=2','--env-file',credentials/'postgres.env','--mount','type=volume,source='+pgvol+',target=/var/lib/postgresql/data','postgres:16-alpine')
 docker('run','-d','--name',mio,'--memory=384m','--cpus=1','--env-file',credentials/'minio.env','--mount','type=volume,source='+miovol+',target=/data','-p','127.0.0.1::9000','netvark/minio:20260213','server','/data')
 wait_pg(pg);port=inspect(mio)['NetworkSettings']['Ports']['9000/tcp'][0]['HostPort'];e=dict(x.split('=',1) for x in (credentials/'minio.env').read_text().splitlines());s=client('http://127.0.0.1:'+port,e['MINIO_ROOT_USER'],e['MINIO_ROOT_PASSWORD']);wait_s3(s);return pg,mio,s
def verify(pg,s,manifest):
 assert sql(pg,SIGNATURE)==manifest['database_signature'],'Restored database signature differs'
 for x in manifest['objects']:
  h=hashlib.sha256();body=s.get_object(Bucket=x['bucket'],Key=x['key'])['Body']
  for data in iter(lambda:body.read(1024*1024),b''):h.update(data)
  assert h.hexdigest()==x['sha256'];assert s.head_object(Bucket=x['bucket'],Key=x['key']).get('Metadata',{})==x['metadata']
def restore_test(out,manifest):
 assert sha(out/'mobility.dump')==manifest['dump_sha256'];assert sha(out/'minio-objects.tar.gz')==manifest['s3_archive_sha256']
 prefix='mobility-restore-'+str(int(time.time()));private=out/'restore-private';private.mkdir(exist_ok=True)
 (private/'postgres.env').write_text('POSTGRES_USER=restore_lab\nPOSTGRES_DB=mobility\nPOSTGRES_PASSWORD='+secrets.token_urlsafe(30)+'\n')
 (private/'minio.env').write_text('MINIO_ROOT_USER=restorelab\nMINIO_ROOT_PASSWORD='+secrets.token_urlsafe(30)+'\n')
 volumes=[prefix+'-pgdata',prefix+'-miniodata'];containers=[]
 try:
  pg,mio,s=start_pair(prefix,*volumes,private);containers.extend([pg,mio])
  with (out/'mobility.dump').open('rb') as f:
   p=subprocess.run(['docker','exec','-i',pg,'sh','-c','pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --no-acl --exit-on-error'],stdin=f,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
  if p.returncode:raise RuntimeError('pg_restore failed (private details not published)')
  for x in manifest['objects']:
   try:s.create_bucket(Bucket=x['bucket'])
   except s.exceptions.BucketAlreadyOwnedByYou:pass
   s.upload_file(str(out/x['file']),x['bucket'],x['key'],ExtraArgs={'Metadata':x['metadata']})
  verify(pg,s,manifest);print('Logical SQL + complete S3 restore verified.',flush=True)
  # Cold tar archives are taken ONLY from restored temporary volumes, not active PG data.
  for name in containers:docker('stop',name,timeout=120)
  archives=[]
  for vol,label in zip(volumes,['pgdata','miniodata']):
   path=out/(label+'.tar.gz');docker('run','--rm','--network','none','--mount','type=volume,source='+vol+',target=/source,readonly','--mount','type=bind,source='+str(out)+',target=/out','--entrypoint','tar','postgres:16-alpine','-czf','/out/'+path.name,'-C','/source','.',timeout=1200);archives.append({'name':path.name,'sha256':sha(path),'bytes':path.stat().st_size})
  target=[prefix+'-cold-pgdata',prefix+'-cold-miniodata']
  for vol,a in zip(target,archives):
   docker('volume','create',vol);docker('run','--rm','--network','none','--mount','type=volume,source='+vol+',target=/target','--mount','type=bind,source='+str(out)+',target=/backup,readonly','--entrypoint','tar','postgres:16-alpine','-xzf','/backup/'+a['name'],'-C','/target',timeout=1200)
  pg2,mio2,s2=start_pair(prefix+'-cold',*target,private);containers.extend([pg2,mio2]);verify(pg2,s2,manifest)
  save('docs/foundations-backup-results.json',{'timestamp':manifest['timestamp'],'online_dump':True,'active_services_stopped':False,'source_stable_during_backup':True,'database_signature':manifest['database_signature'],'s3_objects':len(manifest['objects']),'s3_bytes':sum(x['bytes'] for x in manifest['objects']),'object_content_and_metadata_verified':True,'logical_restore_to_empty_volumes':True,'cold_archives':archives,'cold_restore_to_second_empty_volumes':True,'existing_volumes_deleted':False,'test_volumes_retained':volumes+target,'success':True})
  print('Cold archives restored to a second empty pair: PASS. No existing volume deleted.',flush=True)
 finally:
  for name in containers:docker('rm','-f',name,check=False)
parser=argparse.ArgumentParser();parser.add_argument('--restore-test',action='store_true');parser.add_argument('--existing-backup',type=pathlib.Path);a=parser.parse_args()
if a.existing_backup:out=a.existing_backup;manifest=json.loads((out/'manifest.json').read_text())
else:out,manifest=backup()
if a.restore_test:restore_test(out,manifest)
