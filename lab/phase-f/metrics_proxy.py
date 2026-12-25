"""Metrics-only kubelet bridge. Token stays inside this unprivileged Pod.
Serving certificate is pinned from the new lab node; no insecure TLS fallback.
Only mobility namespace samples are returned. No arbitrary URL or API proxy.
"""
import http.client,http.server,os,socket,ssl
from pathlib import Path
class Pinned(http.client.HTTPSConnection):
 def connect(self):
  ctx=ssl.create_default_context(cafile='/certs/kubelet-ca.pem')
  ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN  # trust pinned lab serving certificate, still verify name
  self.sock=ctx.wrap_socket(socket.create_connection((os.environ['NODE_IP'],10250),timeout=12),server_hostname=os.environ['NODE_NAME'])
class Handler(http.server.BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_GET(self):
  if self.path=='/healthz':body=b'ok';code=200
  elif self.path in ['/metrics/state','/metrics/alloy']:
   host='kube-state-metrics.mobility-monitoring.svc' if self.path.endswith('state') else 'alloy-k8s.mobility-monitoring.svc'
   port=8080 if self.path.endswith('state') else 12345
   c=http.client.HTTPConnection(host,port,timeout=12)
   try:
    c.request('GET','/metrics');r=c.getresponse();body=r.read();code=r.status
   except Exception:body=b'collector scrape failed\n';code=502
   finally:c.close()
  elif self.path in ['/metrics/cadvisor','/metrics/resource']:
   c=Pinned(os.environ['NODE_IP'],10250,timeout=15)
   try:
    token=Path('/var/run/secrets/kubernetes.io/serviceaccount/token').read_text().strip()
    c.request('GET',self.path,headers={'Authorization':'Bearer '+token});r=c.getresponse()
    if r.status!=200:raise ValueError('upstream status')
    lines=r.read().decode().splitlines()
    body=('\n'.join(x for x in lines if x.startswith('#') or 'namespace="mobility"' in x)+'\n').encode();code=200
   except Exception:body=b'kubelet scrape failed\n';code=502
   finally:c.close()
  else:body=b'not found\n';code=404
  self.send_response(code);self.send_header('Content-Type','text/plain; version=0.0.4');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
http.server.ThreadingHTTPServer(('0.0.0.0',9399),Handler).serve_forever()
