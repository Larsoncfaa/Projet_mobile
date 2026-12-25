"""Five-node dind Swarm, isolated from the user's existing host Swarm and data."""
from foundation_lib import *
import argparse,time,secrets,yaml,datetime

PREFIX='mobility-defense';NETWORK=PREFIX+'-swarm';MANAGER=PREFIX+'-m1'
NODES=[PREFIX+'-'+x for x in ['m1','m2','m3','w1','w2']]
IMAGE='docker@sha256:788c403e819858c41171119a6fa32ac79431d3ea5b50596a9712a5a7db5a1679'
REGISTRY=PREFIX+'-registry:5000';directory=WORK/'soutenance-swarm';directory.mkdir(exist_ok=True)

def inner(*args,node=MANAGER,**kw):return docker('exec',node,'docker',*args,**kw)
def write(node,path,text):docker('exec','-i',node,'sh','-c','cat > "$1"','write',path,input=text)
def node_json():return [json.loads(x) for x in inner('node','ls','--format','{{json .}}').stdout.splitlines()]
def service_json(name):return json.loads(inner('service','inspect',name).stdout)[0]
def wait(fn,seconds=240):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        value=fn()
        if value:return value
        time.sleep(3)
    raise RuntimeError('Isolated Swarm convergence timed out')

def setup():
    if docker('network','inspect',NETWORK,check=False).returncode:docker('network','create','--subnet','10.245.80.0/24',NETWORK)
    for i,name in enumerate(NODES):
        if docker('inspect',name,check=False).returncode:
            memory='512m' if i==0 else ('192m' if i<3 else '320m')
            docker('run','-d','--privileged','--name',name,'--hostname',name,
                '--network',NETWORK,'--memory',memory,'--cpus','0.75' if i==0 else ('0.25' if i<3 else '0.5'),
                '--mount','type=volume,source='+name+'-data,target=/var/lib/docker',
                '--entrypoint','/usr/local/bin/dockerd-entrypoint.sh',IMAGE,'dockerd','--host=unix:///var/run/docker.sock',
                '--storage-driver=vfs','--insecure-registry='+REGISTRY)
        else:docker('start',name)
        wait(lambda:inner('info',node=name,check=False).returncode==0,90)
    ip=inspect(MANAGER)['NetworkSettings']['Networks'][NETWORK]['IPAddress']
    if inner('info','--format','{{.Swarm.LocalNodeState}}').stdout.strip()!='active':inner('swarm','init','--advertise-addr',ip)
    for name in NODES[1:]:
        if inner('info','--format','{{.Swarm.LocalNodeState}}',node=name).stdout.strip()=='active':continue
        role='manager' if '-m' in name else 'worker'
        token=inner('swarm','join-token','-q',role).stdout.strip()
        inner('swarm','join','--token',token,ip+':2377',node=name)
    wait(lambda:len([n for n in node_json() if n['Status']=='Ready'])==5)
    inner('node','update','--label-add','storage=true',NODES[0])
    for name in NODES[3:]:inner('node','update','--label-add','compute=true',name)
    relay=PREFIX+'-registry'
    registry_config=ROOT/'lab/soutenance/registry-readonly.yaml'
    registry_config.write_text('version: 0.1\nstorage:\n  filesystem:\n    rootdirectory: /var/lib/registry\n  maintenance:\n    readonly:\n      enabled: true\n    uploadpurging:\n      enabled: false\nhttp:\n  addr: :5000\n')
    if not docker('inspect',relay,check=False).returncode and not inspect(relay)['State']['Running']:
        docker('rm',relay) # Only our failed stateless, read-only registry relay; never -v.
    if docker('inspect',relay,check=False).returncode:
        docker('run','-d','--name',relay,'--network',NETWORK,'--memory','96m',
            '--mount','type=volume,source=mobility_registry_data,target=/var/lib/registry,readonly',
            '--mount','type=bind,source='+str(registry_config)+',target=/etc/docker/registry/config.yml,readonly','registry:2.8.3')
    for old,new in [('postgres:16-alpine','defense-postgres:16-alpine'),('netvark/minio:20260213','defense-minio:20260213'),('prom/node-exporter:v1.8.2','defense-node-exporter:v1.8.2')]:
        if docker('image','inspect',old,check=False).returncode:docker('pull',old,timeout=180)
        target='localhost:5001/'+new
        docker('tag',old,target);docker('push',target,timeout=180)
    for secret in ['postgres_password','minio_access_key','minio_secret_key']:
        if inner('secret','inspect',secret,check=False).returncode:
            docker('exec','-i',MANAGER,'docker','secret','create',secret,'-',input=secrets.token_urlsafe(30))
    for name,path in [('cleaning_bounds','swarm/configs/cleaning_bounds.env'),('taxi_zones_config','swarm/configs/taxi_zones_config.env'),('mobility_schema','role1-mobilite/sql/init.sql')]:
        if inner('config','inspect',name,check=False).returncode:docker('exec','-i',MANAGER,'docker','config','create',name,'-',input=(ROOT/path).read_text())
    env=dict(os.environ,REGISTRY=REGISTRY,IMAGE_TAG='1.2.0',POSTGRES_USER='defense_admin',POSTGRES_DB='mobility')
    rendered=json.loads(docker('compose','-f','swarm/stack.yml','config','--format','json',env=env).stdout)
    stack={k:rendered[k] for k in ['services','networks','volumes','secrets','configs']}
    stack['version']='3.8'
    for s in stack['services'].values():
        for field in ['restart','profiles','build']:s.pop(field,None)
        for field in list(s):
            if s[field] is None:s.pop(field)
        for resources in s.get('deploy',{}).get('resources',{}).values():
            if 'cpus' in resources:resources['cpus']=str(resources['cpus'])
        for port in s.get('ports',[]):
            if 'published' in port:port['published']=int(port['published'])
    stack['services']['postgres']['image']=REGISTRY+'/defense-postgres:16-alpine'
    stack['services']['minio']['image']=REGISTRY+'/defense-minio:20260213'
    stack['services']['node-exporter']['image']=REGISTRY+'/defense-node-exporter:v1.8.2'
    # Docker stack interpolates once more inside dind; preserve shell dollar signs.
    original=yaml.safe_load((ROOT/'swarm/stack.yml').read_text())
    stack['services']['minio']['command']=original['services']['minio']['command']
    stack['services']['postgres']['healthcheck']['test']=original['services']['postgres']['healthcheck']['test']
    for name in ['postgres','minio']:
        stack['services'][name]['deploy'].setdefault('resources',{})['limits']={'memory':'192M','cpus':'0.5'}
    dashboard=stack['services']['dashboard']
    # Phase C needs storage placement, exporters and compute failover. Keep the
    # business dashboard on Compose/Kubernetes; avoid pulling another 1 GB image
    # into each nested daemon on this 8 GB workstation before the defense.
    dashboard['deploy']['replicas']=0
    dashboard['deploy']['resources']={'reservations':{'cpus':'0.1','memory':'64M'},'limits':{'cpus':'0.5','memory':'192M'}}
    dashboard['deploy']['update_config']['delay']='2s'
    dashboard['deploy']['rollback_config']['delay']='2s'
    # Nested nodes share one workstation; use a unique mesh port, never host 8501.
    dashboard['ports'][0]['published']=18501
    manifest=yaml.safe_dump(stack,sort_keys=False)
    (ROOT/'lab/soutenance/swarm-stack.yaml').write_text(manifest)
    docker('exec',MANAGER,'mkdir','-p','/lab')
    write(MANAGER,'/lab/stack.yml',manifest)
    deployment=inner('stack','deploy','--resolve-image','always','-c','/lab/stack.yml','mobility',timeout=240,check=False)
    if deployment.returncode:raise RuntimeError('Demo stack rejected: '+deployment.stderr[:500])
    wait(lambda:all(s in inner('service','ls','--format','{{.Name}} {{.Replicas}}').stdout for s in ['mobility_postgres 1/1','mobility_minio 1/1','mobility_dashboard 0/0','mobility_node-exporter 5/5']),360)
    report={'timestamp':datetime.datetime.now(datetime.timezone.utc).isoformat(),'nodes':node_json(),'services':inner('service','ls','--format','{{.Name}} {{.Replicas}}').stdout,'host_swarm_untouched':True}
    save('docs/soutenance-swarm-setup.json',report)
    print(report['services'],flush=True)

def pg(statement):
    tasks=inner('ps','-q','--filter','label=com.docker.swarm.service.name=mobility_postgres').stdout.split()
    assert len(tasks)==1
    return docker('exec','-i',MANAGER,'docker','exec','-i',tasks[0],'sh','-c','psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -v ON_ERROR_STOP=1',input=statement).stdout.strip()

def repair_workers():
    repaired=[]
    for name in NODES[3:]:
        info=inspect(name)
        if info['Config']['Entrypoint']==['/usr/local/bin/dockerd-entrypoint.sh']:
            if not info['State']['Running']:docker('start',name)
            continue
        old=json.loads(inner('node','inspect',name).stdout)[0]
        address=old['Status']['Addr'];volume=next(m['Name'] for m in info['Mounts'] if m['Destination']=='/var/lib/docker')
        if info['State']['Running']:docker('stop','--time','10',name)
        # Replace only our dind wrapper; preserve the complete Docker/Swarm data
        # volume, node identity and IP. No volume deletion or swarm leave.
        docker('rm',name)
        docker('run','-d','--privileged','--name',name,'--hostname',name,'--network',NETWORK,'--ip',address,
            '--memory','320m','--cpus','0.5','--mount','type=volume,source='+volume+',target=/var/lib/docker',
            '--entrypoint','/usr/local/bin/dockerd-entrypoint.sh',IMAGE,'dockerd','--host=unix:///var/run/docker.sock',
            '--storage-driver=vfs','--insecure-registry='+REGISTRY)
        wait(lambda:inner('info',node=name,check=False).returncode==0,120)
        wait(lambda:any(n['Hostname']==name and n['Status']=='Ready' for n in node_json()),120)
        current=json.loads(inner('node','inspect',name).stdout)[0]
        assert current['ID']==old['ID']
        repaired.append({'node':name,'node_id_preserved':True,'volume_preserved':volume,'ip_preserved':address})
    save('docs/soutenance-swarm-wrapper-repair.json',repaired)
    print('Official dind entrypoint active; node IDs, addresses and volumes preserved',flush=True)

def failover():
    for node in NODES[3:]:
        inner('pull','--platform','linux/amd64',REGISTRY+'/defense-postgres:16-alpine',node=node,timeout=240)
    run_id=os.environ.get('MOBILITY_DEMO_RUN_ID',str(int(time.time())))
    assert run_id.isdigit()
    service='mobility_resume_'+run_id
    pg('CREATE TABLE IF NOT EXISTS defense_checkpoint (run_id text PRIMARY KEY, progress integer NOT NULL);')
    code="""set -eu
export PGHOST=postgres PGDATABASE=mobility PGUSER=defense_admin
PGPASSWORD="$(cat /run/secrets/postgres_password)"; export PGPASSWORD
while true; do
 n=$(psql -qAt -v ON_ERROR_STOP=1 -c "INSERT INTO defense_checkpoint VALUES ('$RUN_ID',1) ON CONFLICT(run_id) DO UPDATE SET progress=LEAST(defense_checkpoint.progress+1,60) RETURNING progress;")
 echo "CHECKPOINT $n"
 if [ "$n" = 60 ]; then sleep 3600; else sleep 0.5; fi
done
"""
    processing=service_json('mobility_ingest')['Spec']['TaskTemplate']['Networks'][0]['Target']
    inner('service','create','--name',service,'--replicas','1','--constraint','node.labels.compute==true',
        '--reserve-memory','64m','--limit-memory','96m','--limit-cpu','0.2','--restart-condition','on-failure',
        '--network',processing,'--secret','postgres_password','--env','RUN_ID='+run_id,
        '--entrypoint','sh',REGISTRY+'/defense-postgres:16-alpine','-ec',code,timeout=180)
    def progress():
        value=pg("SELECT progress FROM defense_checkpoint WHERE run_id='"+run_id+"';")
        return int(value) if value else 0
    wait(lambda:progress()>=5,180)
    task=next(json.loads(x) for x in inner('service','ps',service,'--filter','desired-state=running','--format','{{json .}}').stdout.splitlines())
    failed=task['Node'];initial=progress();started=time.monotonic()
    try:
        docker('stop','--time','1',failed)
        wait(lambda:progress()>=60,180)
        resumed=next(json.loads(x) for x in inner('service','ps',service,'--filter','desired-state=running','--format','{{json .}}').stdout.splitlines())
        assert resumed['Node']!=failed
        report={'failed_worker':failed,'replacement_worker':resumed['Node'],'checkpoint_before':initial,'checkpoint_after':progress(),'seconds_to_completion':round(time.monotonic()-started,2),'managers_during_failure':[n for n in node_json() if n.get('ManagerStatus')],'data_loss':False,'synthetic_checkpoint_not_full_nyc_pipeline':True}
    finally:
        docker('start',failed)
        inner('service','scale',service+'=0')
    wait(lambda:len([n for n in node_json() if n['Status']=='Ready'])==5,120)
    wait(lambda:'mobility_node-exporter 5/5' in inner('service','ls','--format','{{.Name}} {{.Replicas}}').stdout,120)
    save('docs/soutenance-swarm-failover.json',report)
    print(json.dumps(report),flush=True)

parser=argparse.ArgumentParser();parser.add_argument('action',choices=['setup','status','failover','repair-workers']);a=parser.parse_args()
if a.action=='setup':setup()
elif a.action=='failover':failover()
elif a.action=='repair-workers':repair_workers()
else:
    print(inner('node','ls').stdout);print(inner('stack','services','mobility').stdout)
