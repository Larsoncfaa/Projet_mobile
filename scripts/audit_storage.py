"""Verify MinIO inventory against committed warehouse provenance; no writes."""
from foundation_lib import *

source=inspect('mobility-airflow-scheduler-1')
env=dict(x.split('=',1) for x in source['Config']['Env'] if '=' in x)
for key in ['MINIO_ACCESS_KEY','MINIO_SECRET_KEY']:
    env[key]=env.get('READER_'+key) or env.get(key,'')
path=WORK/'audit-storage-private.env'
path.write_text(''.join(k+'='+env[k]+'\n' for k in ['MINIO_ENDPOINT','MINIO_ACCESS_KEY','MINIO_SECRET_KEY','MINIO_BUCKET']))
code="""import json
from mobility.common import s3_client,BUCKET
c=s3_client();r=[]
for o in c.list_objects_v2(Bucket=BUCKET)['Contents']:
 h=c.head_object(Bucket=BUCKET,Key=o['Key'])
 r.append({'key':o['Key'],'bytes':o['Size'],'etag':o['ETag'],'last_modified':str(o['LastModified']),'sha256':h.get('Metadata',{}).get('sha256')})
print(json.dumps(r))
"""
objects=json.loads(docker('run','--rm','--network','mobility_processing','--env-file',path,'--entrypoint','python','localhost:5001/mobility-ingest:1.2.0','-c',code).stdout)
query="SELECT to_char(source_month,'YYYY-MM') AS month,COALESCE(reasons->>'raw_sha256',source_sha256) AS raw_sha256,rows_accepted FROM mobility.quality ORDER BY source_month"
r=docker('exec','-i','mobility-postgres-1','sh','-c','psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -v ON_ERROR_STOP=1',input='SELECT json_agg(t) FROM ('+query+')t;')
quality=json.loads(r.stdout)
matches={q['month']:next(o['sha256'] for o in objects if o['key']=='yellow_tripdata_'+q['month']+'.parquet')==q['raw_sha256'] for q in quality}
assert all(matches.values())
save('docs/audit-storage.json',dict(objects=objects,quality_raw_checksums_match=matches))
print(json.dumps(dict(object_count=len(objects),bytes=sum(o['bytes'] for o in objects),quality_raw_checksums_match=matches),indent=2))
