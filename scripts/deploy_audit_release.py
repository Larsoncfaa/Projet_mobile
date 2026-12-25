"""Update only stateless Compose services; preserve databases, volumes and secrets."""
from foundation_lib import *
import re

for component in ['ingest','clean','aggregate','train','dashboard','airflow']:
    docker('image','inspect','localhost:5001/mobility-'+component+':1.2.0')
path = ROOT / '.env'
text = path.read_text(encoding='utf-8-sig')
backup = WORK / 'audit-dotenv-before'
if not backup.exists():
    backup.write_text(text)
for key, value in dict(REGISTRY='localhost:5001', IMAGE_TAG='1.2.0', MOBILITY_ENABLE_SCHEDULES='true', MOBILITY_DAGS_DIR='./airflow/dags').items():
    pattern = '^' + key + '=.*$'
    text = re.sub(pattern, key+'='+value, text, flags=re.M) if re.search(pattern,text,re.M) else text+'\n'+key+'='+value+'\n'
path.write_text(text,encoding='utf-8')
docker('compose','config','-q')
r = docker('compose','up','-d','--no-deps','--no-build','airflow-webserver','airflow-scheduler','dashboard', timeout=180)
print('Airflow webserver, scheduler and dashboard updated; no stateful service recreated.')
for dag in ['mobility_q1_pipeline','mobility_weekly_train']:
    r = docker('exec','mobility-airflow-scheduler-1','airflow','dags','unpause',dag,timeout=120)
    print(dag+': unpaused')
