"""Host-only lab metrics tunnel supervisor. No system service/config is changed."""
import pathlib,subprocess,time,sys,json,os
from phase_f_lib import ROOT,WORK,KC,guard

def main():
 guard()
 (WORK/'tunnel-supervisor.json').write_text(json.dumps({'pid':os.getpid(),'port':19341,'target':'service/kubelet-metrics:9399'}),encoding='utf-8')
 while True:
  with (WORK/'metrics-port-forward.log').open('a',encoding='utf-8') as log:
   p=subprocess.Popen(['kubectl','--kubeconfig',str(KC),'-n','mobility-monitoring','port-forward','--address=127.0.0.1','service/kubelet-metrics','19341:9399'],stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
   p.wait()
  time.sleep(5)
if __name__=='__main__':main()
