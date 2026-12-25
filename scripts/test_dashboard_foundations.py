"""Render the updated dashboard against the restored warehouse copy, read-only."""
import time
from foundation_lib import *
report=json.loads((ROOT/'docs/foundations-backup-results.json').read_text());volume=next(x for x in report['test_volumes_retained'] if x.endswith('cold-pgdata'))
assert volume.startswith('mobility-restore-')
backup=pathlib.Path((WORK/'latest-backup.txt').read_text());private=WORK/'dashboard-test';private.mkdir(exist_ok=True)
name='mobility-foundation-ui-postgres';network='mobility-foundation-test'
try:
 docker('run','-d','--name',name,'--network',network,'--memory=512m','--cpus=1','--env-file',backup/'restore-private/postgres.env','--mount','type=volume,source='+volume+',target=/var/lib/postgresql/data','postgres:16-alpine')
 for _ in range(60):
  if docker('exec',name,'pg_isready','-U','restore_lab','-d','mobility',check=False).returncode==0:break
  time.sleep(2)
 env=(backup/'restore-private/postgres.env').read_text()+'POSTGRES_HOST='+name+'\nPGOPTIONS=-c default_transaction_read_only=on\n'
 path=private/'ui.env';path.write_text(env)
 results=[]
 for schema in ['blue','green']:
  code="from streamlit.testing.v1 import AppTest; a=AppTest.from_file('/opt/dashboard/app.py').run(timeout=45); assert not a.exception; assert len(a.dataframe)==2; print('DASHBOARD_RENDERED',len(a.dataframe))"
  r=docker('run','--rm','--memory=768m','--cpus=1','--network',network,'--env-file',path,'-e','AGG_SCHEMA='+schema,'--entrypoint','python','localhost:5001/mobility-dashboard:1.1.1','-c',code,timeout=100,check=False)
  (private/(schema+'-private.log')).write_text(r.stdout+r.stderr)
  assert r.returncode==0 and 'DASHBOARD_RENDERED' in r.stdout,'Updated dashboard failed isolated render'
  results.append({'schema':schema,'rendered':True,'dataframes':2})
 save('docs/foundations-dashboard-results.json',{'image':'localhost:5001/mobility-dashboard:1.1.1','read_only_database_connection':True,'restored_data_only':True,'results':results,'success':True})
 print('Updated Streamlit/Pillow: actual Blue and Green dashboard rendering PASS',flush=True)
finally:docker('rm','-f',name,check=False)
