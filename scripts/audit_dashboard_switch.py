"""Exercise real Compose Blue -> Green -> Blue and render the business queries."""
from foundation_lib import *

results = []
try:
    for schema in ['blue', 'green', 'blue']:
        env = dict(os.environ, AGG_SCHEMA=schema)
        docker('compose','up','-d','--no-deps','--no-build','dashboard',env=env,timeout=180)
        info = inspect('mobility-dashboard-1')
        values = dict(x.split('=',1) for x in info['Config']['Env'] if '=' in x)
        assert values['AGG_SCHEMA'] == schema
        values['PGOPTIONS'] = '-c default_transaction_read_only=on'
        path = WORK / 'audit-dashboard-private.env'
        path.write_text(''.join(k+'='+v+'\n' for k,v in values.items()))
        code = """import json
from streamlit.testing.v1 import AppTest
a=AppTest.from_file('/opt/dashboard/app.py').run(timeout=90)
assert not a.exception
assert len(a.dataframe)==2
columns=list(a.dataframe[0].value.columns)
import os
assert ('avg_tip_amount' in columns)==(os.environ['AGG_SCHEMA']=='green')
assert len(a.dataframe[1].value)>0
print('AUDIT_RENDER '+json.dumps({'schema':os.environ['AGG_SCHEMA'],'columns':columns,'aggregate_display_rows':len(a.dataframe[0].value),'forecast_display_rows':len(a.dataframe[1].value)}))
"""
        r=docker('run','--rm','--network','mobility_storage','--env-file',path,'--entrypoint','python','localhost:5001/mobility-dashboard:1.2.0','-c',code,timeout=120,check=False)
        (WORK / ('audit-dashboard-'+schema+'.log')).write_text(r.stdout+r.stderr)
        assert r.returncode==0, 'Dashboard rendering failed; private log retained'
        line=next(x for x in r.stdout.splitlines() if x.startswith('AUDIT_RENDER '))
        result=json.loads(line[len('AUDIT_RENDER '):]);results.append(result);print(json.dumps(result),flush=True)
finally:
    docker('compose','up','-d','--no-deps','--no-build','dashboard',env=dict(os.environ,AGG_SCHEMA='blue'),timeout=180)
save('docs/audit-dashboard-switch.json',dict(results=results,returned_to_blue=True))
