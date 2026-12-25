"""Bounded demonstrations on mobility-lab only; never delete a PVC or business data."""
from foundation_lib import ROOT,WORK,save
from phase_f_lib import guard,kub,get,apply,KC
import argparse,time,json,base64,hashlib,subprocess,datetime,yaml

guard();IMAGE='mobility-registry:5000/mobility-ingest:1.2.0'

def wait(fn,seconds=240):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        value=fn()
        if value:return value
        time.sleep(4)
    raise RuntimeError('Kubernetes demonstration timed out')

def sql(statement):
    return kub('-n','mobility','exec','-i','postgres-0','--','sh','-c',
        'psql -U "$POSTGRES_USER" -d mobility -At -v ON_ERROR_STOP=1',text_input=statement).stdout.strip()

def snapshot():
    return json.loads(sql("""SELECT json_build_object(
      'clean',(select count(*) from mobility.clean_trips),
      'blue',(select count(*) from blue.hourly_indicators),
      'green',(select count(*) from green.hourly_indicators),
      'forecasts',(select count(*) from mobility.forecasts),
      'clean_hash',(select md5(string_agg(row(t.*)::text,'' order by source_month,source_row)) from mobility.clean_trips t),
      'forecast_hash',(select md5(string_agg(row(f.*)::text,'' order by forecast_origin,hour,zone_id,model_version)) from mobility.forecasts f));"""))

def pod(name,role='pipeline',env=False):
    obj={'apiVersion':'v1','kind':'Pod','metadata':{'name':name,'namespace':'mobility','labels':{'role':role,'access-minio':'true' if env else 'false','soutenance':'test'}},'spec':{'serviceAccountName':'pipeline' if role=='pipeline' else 'default','automountServiceAccountToken':False,'restartPolicy':'Never','securityContext':{'runAsNonRoot':True,'runAsUser':10001},'containers':[{'name':'client','image':IMAGE,'command':['python','-u','-c','import time;time.sleep(1800)'],'resources':{'requests':{'cpu':'5m','memory':'16Mi'},'limits':{'cpu':'200m','memory':'128Mi'}}}]}}
    if env:obj['spec']['containers'][0]['envFrom']=[{'configMapRef':{'name':'app-config'}},{'secretRef':{'name':'minio-ingest'}}]
    apply(obj=obj);kub('-n','mobility','wait','--for=condition=Ready','pod/'+name,'--timeout=120s',timeout=140)

def pipeline():
    before=snapshot()
    assert before['clean'] in [0,4320], 'Non-fixture warehouse found: do not replace any data'
    seed='soutenance-seed-'+str(int(time.time()));pod(seed,env=True)
    try:
        fixture=ROOT/'.foundation-work/fixture/input';assert fixture.is_dir()
        for path in fixture.iterdir():
            if path.suffix not in ['.csv','.parquet']:continue
            code="""import sys,base64,hashlib
from mobility.common import s3_client,BUCKET
from botocore.exceptions import ClientError
data=base64.b64decode(sys.stdin.read());c=s3_client();name=%r;digest=hashlib.sha256(data).hexdigest()
try:h=c.head_object(Bucket=BUCKET,Key=name)
except ClientError as e:
 if e.response['Error']['Code'] not in ['404','NoSuchKey','NotFound']:raise
 c.put_object(Bucket=BUCKET,Key=name,Body=data,Metadata={'sha256':digest})
else:
 assert h.get('Metadata',{}).get('sha256')==digest,'Existing object differs; refusing overwrite'
print('FIXTURE_READY')
""" % path.name
            kub('-n','mobility','exec','-i',seed,'--','python','-c',code,text_input=base64.b64encode(path.read_bytes()).decode())
    finally:kub('-n','mobility','delete','pod',seed,'--wait=false')
    jobs=[]
    for cron in ['pipeline-daily','train-weekly']:
        if cron=='train-weekly':
            for d in yaml.safe_load_all((ROOT/'k8s/04-pipeline.yaml').read_text()):
                if d and d['kind']=='PersistentVolumeClaim':
                    if kub('-n','mobility','get','pvc',d['metadata']['name'],check=False).returncode:apply(obj=d)
        name='soutenance-'+cron+'-'+str(int(time.time()))
        obj=json.loads(kub('-n','mobility','create','job',name,'--from=cronjob/'+cron,'--dry-run=client','-o','json').stdout)
        for c in obj['spec']['template']['spec'].get('initContainers',[])+obj['spec']['template']['spec']['containers']:
            env={e['name']:e for e in c.get('env',[])}
            env.update({k:{'name':k,'value':v} for k,v in {'MONTHS':'2025-01,2025-02,2025-03','FORECAST_ORIGIN':'2025-04-01','MODEL_THREADS':'1','BATCH_SIZE':'2000','INPUT_DIR':'/fixture-unavailable','MINIO_BUCKET':'raw'}.items()})
            c['env']=list(env.values())
        apply(obj=obj)
        result=kub('-n','mobility','wait','--for=condition=complete','job/'+name,'--timeout=240s',timeout=260,check=False)
        assert result.returncode==0, 'Synthetic Kubernetes Job did not complete: '+name
        jobs.append(name);print(name+': Complete',flush=True)
    after=snapshot()
    assert after['clean']==after['blue']==after['green']==4320
    assert after['forecasts']==336
    save('docs/soutenance-k8s-pipeline.json',{'before':before,'after':after,'jobs':jobs,'fixture':'synthetic, two zones and three months','production_compose_untouched':True})

def activate():
    state=snapshot()
    assert state['clean']==4320 and state['forecasts']==336, 'Enable only after validating the isolated synthetic dataset'
    p=ROOT/'lab/soutenance/cronjobs.yaml';documents=list(yaml.safe_load_all(p.read_text()))
    for d in documents:
        d['metadata'].setdefault('labels',{})['soutenance-dataset']='synthetic'
        d['spec'].update(suspend=False,startingDeadlineSeconds=300)
        spec=d['spec']['jobTemplate']['spec']['template']['spec']
        for c in spec.get('initContainers',[])+spec['containers']:
            env={e['name']:e for e in c.get('env',[])}
            env.update({k:{'name':k,'value':v} for k,v in {'MONTHS':'2025-01,2025-02,2025-03','FORECAST_ORIGIN':'2025-04-01','MODEL_THREADS':'1','BATCH_SIZE':'2000','INPUT_DIR':'/fixture-unavailable'}.items()})
            c['env']=list(env.values())
    p.write_text(yaml.safe_dump_all(documents,sort_keys=False));apply(path=p)
    save('docs/soutenance-k8s-schedules.json',{'dataset':'synthetic','separate_from_compose':True,'no_external_download_fallback':True,'daily_cron':'0 2 * * *','weekly_cron':'0 4 * * 0','suspended':False,'missed_schedule_deadline_seconds':300})
    print('Isolated synthetic CronJobs active; production warehouse and Airflow unchanged',flush=True)

def persistence():
    before=snapshot();old=get('-n','mobility','get','pod','postgres-0');pvc=get('-n','mobility','get','pvc','data-postgres-0')
    assert before['clean']>0, 'Run fixture pipeline first; empty persistence proof is not accepted'
    kub('-n','mobility','delete','pod','postgres-0','--wait=true',timeout=120)
    wait(lambda:kub('-n','mobility','get','pod','postgres-0',check=False).returncode==0,90)
    kub('-n','mobility','wait','--for=condition=Ready','pod/postgres-0','--timeout=180s',timeout=200)
    after=snapshot();new=get('-n','mobility','get','pod','postgres-0');claim=get('-n','mobility','get','pvc','data-postgres-0')
    assert before==after and old['metadata']['uid']!=new['metadata']['uid']
    assert pvc['metadata']['uid']==claim['metadata']['uid'] and pvc['spec']['volumeName']==claim['spec']['volumeName']
    save('docs/soutenance-k8s-persistence.json',{'before':before,'after':after,'old_pod_uid':old['metadata']['uid'],'new_pod_uid':new['metadata']['uid'],'pvc_uid':claim['metadata']['uid'],'volume':claim['spec']['volumeName'],'data_preserved':True,'pvc_deleted':False})
    print('PostgreSQL Pod recreated; populated warehouse hashes and PVC unchanged',flush=True)

def hpa():
    kub('wait','--for=condition=Available','apiservice/v1beta1.metrics.k8s.io','--timeout=90s',timeout=100)
    name=get('-n','mobility','get','pods','-l','app=dashboard')['items'][0]['metadata']['name']
    code='import time; end=time.monotonic()+100; n=0\nwhile time.monotonic()<end:n=(n+1)%1000003'
    args=['kubectl','--kubeconfig',str(KC),'-n','mobility','exec',name,'--','python','-c',code]
    before=get('-n','mobility','get','deployment','dashboard')['status']['replicas']
    with (WORK/'soutenance-hpa-private.log').open('w') as log:
        load=subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT)
        try:
            peak=wait(lambda:(n if (n:=get('-n','mobility','get','deployment','dashboard')['status'].get('replicas',0))>2 else False),180)
        finally:load.wait(timeout=120)
    after=wait(lambda:get('-n','mobility','get','deployment','dashboard')['status'].get('replicas',0)==2,240)
    status=get('-n','mobility','get','hpa','dashboard')
    save('docs/soutenance-k8s-hpa.json',{'replicas_before':before,'replicas_peak':peak,'replicas_after':2,'metrics':status['status'].get('currentMetrics'),'conditions':status['status'].get('conditions'),'load':'bounded 100-second CPU process in one dashboard Pod; real metrics, no fabricated values'})
    print('HPA scale-up '+str(before)+' -> '+str(peak)+' and scale-down -> 2',flush=True)

def rolling():
    client='soutenance-http-'+str(int(time.time()));pod(client,role='demo-client')
    baseline="""import time,urllib.request
for attempt in range(20):
 try:
  assert urllib.request.urlopen('http://dashboard:8501/_stcore/health',timeout=2).status==200
  print('BASELINE_HTTP_200');break
 except Exception:time.sleep(1)
else:raise RuntimeError('Service unavailable before rolling test')
"""
    kub('-n','mobility','exec',client,'--','python','-c',baseline,timeout=70)
    code="""import time,urllib.request,json
from pathlib import Path
rows=[];end=time.monotonic()+600
while time.monotonic()<end and not Path('/tmp/rolling-finished').exists():
 try:
  r=urllib.request.urlopen('http://dashboard:8501/_stcore/health',timeout=2);rows.append(r.status)
 except Exception:rows.append(0)
 time.sleep(0.4)
print('HTTP_JSON '+json.dumps({'requests':len(rows),'failures':sum(x!=200 for x in rows)}))
"""
    args=['kubectl','--kubeconfig',str(KC),'-n','mobility','exec',client,'--','python','-u','-c',code]
    logpath=WORK/'soutenance-rolling-http.log'
    images=[]
    try:
        with logpath.open('w') as log:
            monitor=subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT)
            for version in ['1.1.1','1.2.0','undo','1.2.0']:
                if version=='undo':kub('-n','mobility','rollout','undo','deployment/dashboard')
                else:kub('-n','mobility','set','image','deployment/dashboard','dashboard=mobility-registry:5000/mobility-dashboard:'+version)
                kub('-n','mobility','rollout','status','deployment/dashboard','--timeout=180s',timeout=200)
                image=get('-n','mobility','get','deployment','dashboard')['spec']['template']['spec']['containers'][0]['image']
                if version=='undo':assert image.endswith(':1.1.1')
                images.append(image);print('Rolling stage '+version+': ready',flush=True)
            kub('-n','mobility','exec',client,'--','python','-c',"from pathlib import Path; Path('/tmp/rolling-finished').touch()")
            monitor.wait(timeout=15)
        line=next(x for x in logpath.read_text().splitlines() if x.startswith('HTTP_JSON '));measure=json.loads(line[len('HTTP_JSON '):])
        save('docs/soutenance-k8s-rolling.json',{'images':images,'http':measure,'final_image':images[-1],'readiness_probe':True,'rollback_actual':True})
        assert measure['requests']>20 and measure['failures']==0,'HTTP interruptions recorded; see evidence'
        print('Rolling update and rollback: '+str(measure['requests'])+' HTTP checks, zero failures',flush=True)
    finally:
        kub('-n','mobility','set','image','deployment/dashboard','dashboard=mobility-registry:5000/mobility-dashboard:1.2.0')
        kub('-n','mobility','delete','pod',client,'--wait=false')

parser=argparse.ArgumentParser();parser.add_argument('action',choices=['pipeline','persistence','hpa','rolling','activate','all']);a=parser.parse_args()
for name,fn in [('pipeline',pipeline),('persistence',persistence),('hpa',hpa),('rolling',rolling)]:
    if a.action in [name,'all']:fn()
if a.action=='activate':activate()
