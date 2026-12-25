from foundation_lib import *
services={}
for service,role in [('clean','pipeline'),('aggregate-blue','pipeline'),('aggregate-green','pipeline'),('train','train'),('dashboard','dashboard')]:
 env={'POSTGRES_USER':'${'+role.upper()+'_POSTGRES_USER:?Generate runtime identities}','POSTGRES_PASSWORD':'${'+role.upper()+'_POSTGRES_PASSWORD:?Generate runtime identities}','DATABASE_URL':''}
 if service=='clean':env.update(MINIO_ACCESS_KEY='${READER_MINIO_ACCESS_KEY:?Generate runtime identities}',MINIO_SECRET_KEY='${READER_MINIO_SECRET_KEY:?Generate runtime identities}')
 elif service!='dashboard':env.update(MINIO_ACCESS_KEY='',MINIO_SECRET_KEY='')
 services[service]={'environment':env}
services['ingest']={'environment':{'MINIO_ACCESS_KEY':'${INGEST_MINIO_ACCESS_KEY:?Generate runtime identities}','MINIO_SECRET_KEY':'${INGEST_MINIO_SECRET_KEY:?Generate runtime identities}','POSTGRES_USER':'','POSTGRES_PASSWORD':'','DATABASE_URL':''}}
env={'POSTGRES_USER':'','POSTGRES_PASSWORD':'','MINIO_ACCESS_KEY':'','MINIO_SECRET_KEY':'','DATABASE_URL':''}
for role in ['pipeline','train']:
 for key in ['POSTGRES_USER','POSTGRES_PASSWORD']:env[role.upper()+'_'+key]='${'+role.upper()+'_'+key+':?Generate runtime identities}'
for role in ['ingest','reader']:
 for key in ['MINIO_ACCESS_KEY','MINIO_SECRET_KEY']:env[role.upper()+'_'+key]='${'+role.upper()+'_'+key+':?Generate runtime identities}'
services['airflow-scheduler']={'environment':env}
save('config/compose.identities.json',{'services':services})
print('Prepared identity overlay with references only, no credential values.')
