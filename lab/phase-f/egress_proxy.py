"""CONNECT-only TLC allowlist gateway. No credential/request-content logging."""
import http.server,socket,select,ipaddress
ALLOWED={'d37ci6vzurychx.cloudfront.net'}
class Handler(http.server.BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def deny(self):self.send_error(403,'Destination not allowed')
 def do_GET(self):self.deny()
 def do_CONNECT(self):
  host,sep,port=self.path.rpartition(':')
  if host.lower() not in ALLOWED or port!='443':return self.deny()
  try:
   ips=[r[4][0] for r in socket.getaddrinfo(host,443,socket.AF_INET,socket.SOCK_STREAM)]
   if not ips or any(not ipaddress.ip_address(x).is_global for x in ips):return self.deny()
   upstream=socket.create_connection((ips[0],443),timeout=10)
  except OSError:return self.send_error(502,'Upstream unavailable')
  self.send_response(200,'Connection established');self.end_headers()
  try:
   peers=[self.connection,upstream]
   while True:
    ready,_,_=select.select(peers,[],[],60)
    if not ready:break
    for src in ready:
     data=src.recv(65536)
     if not data:return
     dst=upstream if src is self.connection else self.connection;dst.sendall(data)
  finally:upstream.close()
http.server.ThreadingHTTPServer(('0.0.0.0',3128),Handler).serve_forever()
