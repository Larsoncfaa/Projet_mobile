"""Legacy Compose/Swarm schema compatibility, on a disposable lab database only."""
import json
from phase_f_lib import *
guard();name='phase_f_legacy_check'
def admin(sql,db='mobility'):
 return kub('-n','mobility','exec','-i','postgres-0','--','sh','-c','psql -U "$POSTGRES_USER" -d "$1" -v ON_ERROR_STOP=1','phase-f',db,text_input=sql)
# Fail rather than overwrite any pre-existing database with this test name.
r=admin("SELECT datname FROM pg_database WHERE datname='phase_f_legacy_check';")
assert name not in r.stdout,'Test database already exists; retain it and inspect manually.'
created=False;pod=False
try:
 admin('CREATE DATABASE phase_f_legacy_check;');created=True
 schema=(ROOT/'role1-mobilite/sql/init.sql').read_text(encoding='utf-8-sig')
 admin(schema+'\nGRANT USAGE ON SCHEMA mobility,blue,green TO mobility_pipeline; GRANT SELECT ON ALL TABLES IN SCHEMA mobility,blue,green TO mobility_pipeline;',name)
 code="""import json
from mobility.common import db,init_db
from mobility.schema import require_schema
with db() as c:
 init_db(c)
 assert c.execute("select to_regclass('mobility.schema_migrations')").fetchone()[0] is None
 try:require_schema(c,strict=True)
 except RuntimeError:strict_blocked=True
 else:strict_blocked=False
 assert strict_blocked
 print(json.dumps({'legacy_readonly_init':True,'strict_mode_blocks_unmigrated_schema':True,'no_marker_created_by_runtime':True}))
"""
 obj={'apiVersion':'v1','kind':'Pod','metadata':{'name':'phase-f-legacy-check','namespace':'mobility','labels':{'role':'pipeline','phase-f':'proof'}},'spec':{'restartPolicy':'Never','serviceAccountName':'pipeline','automountServiceAccountToken':False,'securityContext':{'runAsUser':10001,'runAsNonRoot':True},'containers':[{'name':'test','image':'mobility-phase-f-runtime:sql-v1','imagePullPolicy':'IfNotPresent','command':['python','-B','-c',code],'envFrom':[{'secretRef':{'name':'db-pipeline'}}],'env':[{'name':'POSTGRES_DB','value':name},{'name':'POSTGRES_HOST','value':'postgres'},{'name':'MOBILITY_REQUIRE_MIGRATION','value':'false'}],'resources':{'limits':{'memory':'256Mi','cpu':'200m'}},'securityContext':{'allowPrivilegeEscalation':False,'readOnlyRootFilesystem':True,'capabilities':{'drop':['ALL']}}}]}}
 apply(obj=obj);pod=True
 kub('-n','mobility','wait','--for=jsonpath={.status.phase}=Succeeded','pod/phase-f-legacy-check','--timeout=90s',timeout=100)
 output=json.loads(kub('-n','mobility','logs','phase-f-legacy-check').stdout.strip().splitlines()[-1]);assert all(output.values())
 (WORK/'migration-compat-results.json').write_text(json.dumps(output,indent=2),encoding='utf-8');print('Legacy read-only init and strict migration guard: PASS')
finally:
 if pod:kub('-n','mobility','delete','pod','phase-f-legacy-check','--wait=true','--timeout=30s',check=False)
 if created:admin('DROP DATABASE phase_f_legacy_check;') # only our new empty fixture database
