"""Narrow read-only Docker logging API. No raw inspect/environment is forwarded.
The socket is still privileged: isolate this proxy and restrict its network.
"""
import http.client,http.server,json,os,re,socket,urllib.parse
PROJECT=os.environ['MOBILITY_PROJECT']
LABELS={'com.docker.compose.project','com.docker.compose.service','com.docker.compose.config-hash'}
class DockerConnection(http.client.HTTPConnection):
 def __init__(self):super().__init__('localhost',timeout=300)
 def connect(self):
  self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);self.sock.settimeout(self.timeout);self.sock.connect('/var/run/docker.sock')
def engine(path):
 c=DockerConnection();c.request('GET',path);r=c.getresponse()
 try:
  if r.status!=200:raise ValueError('Docker read unavailable')
  return json.loads(r.read())
 finally:c.close()
def containers():
 filters=urllib.parse.urlencode({'all':'true','filters':json.dumps({'label':['com.docker.compose.project='+PROJECT]})})
 return engine('/containers/json?'+filters)
def safe_labels(x):return {k:v for k,v in (x or {}).items() if k in LABELS}
class Proxy(http.server.BaseHTTPRequestHandler):
 protocol_version='HTTP/1.0'
 def log_message(self,*args):pass
 def reply(self,status,body,content_type='application/json'):
  data=body if isinstance(body,bytes) else json.dumps(body).encode()
  self.send_response(status);self.send_header('Content-Type',content_type);self.send_header('Content-Length',str(len(data)));self.end_headers()
  if self.command!='HEAD':self.wfile.write(data)
 def forbidden(self):self.reply(403,{'error':'read-only project logging API'})
 do_POST=do_PUT=do_PATCH=do_DELETE=do_CONNECT=do_OPTIONS=lambda self:self.forbidden()
 def do_HEAD(self):self.do_GET()
 def do_GET(self):
  try:self.read_only()
  except (BrokenPipeError,ConnectionResetError,TimeoutError,socket.timeout):pass
  except Exception:self.reply(502,{'error':'Docker logging read unavailable'})
 def read_only(self):
  parsed=urllib.parse.urlsplit(self.path)
  path=re.sub(r'^/v[0-9.]+/','/',parsed.path)
  if path=='/_ping':return self.reply(200,b'OK','text/plain')
  if path=='/version':
   v=engine('/version');return self.reply(200,{k:v[k] for k in ['Version','ApiVersion','MinAPIVersion','Os','Arch'] if k in v})
  if path=='/containers/json':
   items=[]
   for c in containers():
    safe={k:c[k] for k in ['Id','Names','Image','ImageID','Ports','NetworkSettings','State','Status'] if k in c};safe['Labels']=safe_labels(c.get('Labels',{}));items.append(safe)
   return self.reply(200,items)
  if path=='/networks':
   items=[]
   network_ids={v.get('NetworkID') for c in containers() for v in c.get('NetworkSettings',{}).get('Networks',{}).values()}
   for n in engine('/networks'):
    if n.get('Id') in network_ids or (n.get('Labels') or {}).get('com.docker.compose.project')==PROJECT:
     safe={k:n[k] for k in ['Id','Name','Internal','Ingress','Scope'] if k in n};safe['Labels']=safe_labels(n.get('Labels',{}));items.append(safe)
   return self.reply(200,items)
  match=re.fullmatch(r'/containers/([a-f0-9]{12,64})/(json|logs)',path)
  if not match:return self.forbidden()
  cid,kind=match.groups()
  if not any(c['Id']==cid for c in containers()):return self.forbidden()
  if kind=='json':
   c=engine('/containers/'+cid+'/json')
   # Alloy needs Tty and LogConfig. Environment, mounts, args, paths never leave.
   return self.reply(200,{'Id':c['Id'],'Name':c.get('Name',''),'Config':{'Tty':c.get('Config',{}).get('Tty',False)},'HostConfig':{'LogConfig':{'Type':c.get('HostConfig',{}).get('LogConfig',{}).get('Type','')}},'State':{k:v for k,v in c.get('State',{}).items() if k in ['Status','Running','StartedAt','FinishedAt']}})
  allowed={'follow','stdout','stderr','since','until','timestamps','tail'}
  params=urllib.parse.parse_qs(parsed.query)
  query=urllib.parse.urlencode({k:v[-1] for k,v in params.items() if k in allowed})
  c=DockerConnection()
  try:
   c.request('GET','/containers/'+cid+'/logs?'+query);r=c.getresponse()
   self.send_response(r.status);self.send_header('Content-Type',r.getheader('Content-Type','application/vnd.docker.raw-stream'));self.end_headers()
   if self.command=='HEAD':return
   while True:
    chunk=r.read1(65536)
    if not chunk:break
    self.wfile.write(chunk);self.wfile.flush()
  finally:c.close()
if __name__=='__main__':http.server.ThreadingHTTPServer(('0.0.0.0',2375),Proxy).serve_forever()
