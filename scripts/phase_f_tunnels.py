"""Host-only lab metrics tunnel supervisor. No system service/config is changed."""
import pathlib,subprocess,time,sys,json,os,urllib.request
from phase_f_lib import ROOT,WORK,KC,guard

def main():
 guard()
 (WORK/'tunnel-supervisor.json').write_text(json.dumps({'pid':os.getpid(),'port':19341,'target':'service/kubelet-metrics:9399'}),encoding='utf-8')
 while True:
  with (WORK/'metrics-port-forward.log').open('a',encoding='utf-8') as log:
   p=subprocess.Popen(['kubectl','--kubeconfig',str(KC),'-n','mobility-monitoring','port-forward','--address=127.0.0.1','service/kubelet-metrics','19341:9399'],stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
   failures=0
   while p.poll() is None:
    try:
     p.wait(timeout=10)
    except subprocess.TimeoutExpired:
     try:
      with urllib.request.urlopen('http://127.0.0.1:19341/healthz',timeout=3) as response:
       if response.status!=200:raise RuntimeError('metrics health failed')
      failures=0
     except Exception:
      failures+=1
      if failures>=3:
       # Restart only the child this supervisor created, never another process.
       p.terminate()
       try:p.wait(timeout=5)
       except subprocess.TimeoutExpired:p.kill();p.wait()
  time.sleep(5)
if __name__=='__main__':main()
