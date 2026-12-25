"""Foundation tooling: explicit lab boundary and secret-safe command execution."""
import pathlib,subprocess,json,sys,os
ROOT=pathlib.Path(__file__).resolve().parents[1];WORK=ROOT/'.foundation-work';WORK.mkdir(exist_ok=True)
sys.path.insert(0,str(WORK/'pydeps'))
def run(args,*,env=None,input=None,timeout=300,check=True):
 r=subprocess.run(list(map(str,args)),cwd=ROOT,env=env,input=input,capture_output=True,text=isinstance(input,str) or input is None,encoding='utf-8' if isinstance(input,str) or input is None else None,errors='replace' if isinstance(input,str) or input is None else None,timeout=timeout)
 if check and r.returncode:raise RuntimeError('Command failed: '+str(args[0])+' (exit '+str(r.returncode)+'); details retained privately when applicable')
 return r
def docker(*args,**kw):return run(['docker',*args],**kw)
def inspect(name):return json.loads(docker('inspect',name).stdout)[0]
def save(path,data):
 p=ROOT/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def verify_baseline():
 before=json.loads((WORK/'baseline.json').read_text());now=[inspect(x['id']) for x in before]
 return [{'name':b['name'],'unchanged':n['State']['StartedAt']==b['started'] and n['RestartCount']==b['restarts'] and n['State']['Running']} for b,n in zip(before,now)]
