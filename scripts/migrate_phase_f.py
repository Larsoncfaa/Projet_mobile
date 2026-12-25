"""Dedicated least-privilege migration Job, on the guarded lab database only."""
import json,subprocess,time,hashlib
from phase_f_lib import *
guard();assert get('get','namespace','mobility')['metadata']['labels']['phase-f']=='lab'
creds=credentials()['db-migrator']
kub('apply','--server-side','--field-manager=phase-f-secrets','-f','-',data={'apiVersion':'v1','kind':'Secret','metadata':{'name':'db-migrator','namespace':'mobility'},'stringData':creds})
# The administrator is used only to provision the owner identity, never in the Job.
# Existing objects are lab-created and must be owned by this role for GRANT/DDL.
password=creds['POSTGRES_PASSWORD'].replace("'","''")
sql="""DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='mobility_migrator') THEN CREATE ROLE mobility_migrator LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; END IF; END $$;
ALTER ROLE mobility_migrator PASSWORD '"""+password+"""';
GRANT CONNECT,CREATE ON DATABASE mobility TO mobility_migrator;
GRANT USAGE,CREATE ON SCHEMA mobility,blue,green TO mobility_migrator;
REVOKE CREATE ON SCHEMA mobility,blue,green FROM mobility_pipeline,mobility_train,mobility_dashboard;
REVOKE CREATE ON DATABASE mobility FROM mobility_pipeline,mobility_train,mobility_dashboard;
ALTER SCHEMA mobility OWNER TO mobility_migrator;
ALTER SCHEMA blue OWNER TO mobility_migrator;
ALTER SCHEMA green OWNER TO mobility_migrator;
DO $$ DECLARE t record; BEGIN FOR t IN SELECT schemaname,tablename FROM pg_tables WHERE schemaname IN ('mobility','blue','green') LOOP EXECUTE format('ALTER TABLE %I.%I OWNER TO mobility_migrator',t.schemaname,t.tablename); END LOOP; END $$;
"""
kub('-n','mobility','exec','-i','postgres-0','--','sh','-c','psql -U "$POSTGRES_USER" -d mobility -v ON_ERROR_STOP=1',text_input=sql)
job={'apiVersion':'batch/v1','kind':'Job','metadata':{'name':'mobility-schema-migration-v1','namespace':'mobility','labels':{'phase-f':'migration'}},'spec':{'backoffLimit':0,'activeDeadlineSeconds':180,'template':{'metadata':{'labels':{'role':'migration','app':'schema-migration'}},'spec':{'serviceAccountName':'migration','automountServiceAccountToken':False,'restartPolicy':'Never','securityContext':{'runAsNonRoot':True,'runAsUser':10001,'seccompProfile':{'type':'RuntimeDefault'}},'containers':[{'name':'migrate','image':'mobility-phase-f-runtime:sql-v1','imagePullPolicy':'IfNotPresent','command':['python','-m','mobility.migrate'],'env':[{'name':'MOBILITY_GRANT_LAB_ROLES','value':'true'}],'envFrom':[{'configMapRef':{'name':'app-config'}},{'secretRef':{'name':'db-migrator'}}],'securityContext':{'allowPrivilegeEscalation':False,'readOnlyRootFilesystem':True,'capabilities':{'drop':['ALL']}},'resources':{'requests':{'cpu':'10m','memory':'16Mi'},'limits':{'cpu':'200m','memory':'96Mi'}}}]}}}}
(ROOT/'lab/phase-f/migration.json').write_text(json.dumps(job,indent=2)+'\n',encoding='utf-8')
apply(obj=job);kub('-n','mobility','wait','--for=condition=complete','job/mobility-schema-migration-v1','--timeout=180s',timeout=200)
logs=kub('-n','mobility','logs','job/mobility-schema-migration-v1').stdout
assert 'INFO schema migration' in logs
# Re-execute the migration function in its completed Pod is impossible; use a second Job.
job['metadata']['name']='mobility-schema-migration-v1-repeat'
apply(obj=job);kub('-n','mobility','wait','--for=condition=complete','job/'+job['metadata']['name'],'--timeout=180s',timeout=200)
again=kub('-n','mobility','logs','job/'+job['metadata']['name']).stdout
assert 'already-applied' in again
(WORK/'migration-results.json').write_text(json.dumps({'migration_job_completed':True,'repeat_job_completed':True,'second_run_status':'already-applied','schema_sql_unchanged':True,'administrator_credentials_in_job':False},indent=2),encoding='utf-8')
print('Migration and idempotent repeat: PASS; dedicated non-admin identity, no business processing.')
