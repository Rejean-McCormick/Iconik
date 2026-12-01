import base64, json, os, secrets, subprocess, sys, threading, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
from .core import ROOT,Store,bootstrap,parse_csv,generate

STORE=Store(); TOKEN=secrets.token_urlsafe(32); RUN={'active':False,'message':''}; RUN_LOCK=threading.Lock(); STOP=threading.Event(); LEGACY=None

def batch(p, ids, engine, token, cutout, reference):
    try:
        for i in ids:
            if STOP.is_set():break
            RUN['message']='Generating: '+i
            generate(STORE,p,i,engine,token,cutout,reference)
        RUN['message']='Stop requested.' if STOP.is_set() else 'Batch complete.'
    except Exception as e:RUN['message']=str(e).replace(token,'[redacted]') if token else str(e)
    finally:RUN['active']=False

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,data,status=200,mime='application/json'):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status); self.send_header('Content-Type',mime); self.send_header('Content-Length',str(len(data))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        try:
            u=urlsplit(self.path); q=parse_qs(u.query); path=u.path
            if path=='/':return self.send((ROOT/'web/index.html').read_bytes(),mime='text/html; charset=utf-8')
            if path=='/app.js':return self.send((ROOT/'web/app.js').read_bytes(),mime='application/javascript')
            if path=='/style.css':return self.send((ROOT/'web/style.css').read_bytes(),mime='text/css')
            if path=='/api/init':return self.send({'session':TOKEN,'projects':STORE.projects(),'run':RUN})
            p=q.get('p',[''])[0]
            if path=='/api/tasks':return self.send({'project':STORE.project(p),'tasks':STORE.inventory(p)})
            if path=='/api/status':return self.send(RUN)
            if path=='/api/image':return self.send(STORE.image(p,q['i'][0],q['v'][0]).read_bytes(),mime='image/webp')
            if path=='/api/export':
                f=STORE.folder(p)/'exports/approved.zip'; STORE.project(p)
                return self.send(f.read_bytes(),mime='application/zip')
            self.send({'error':'Unknown route.'},404)
        except Exception as e:self.send({'error':str(e)},400)
    def do_POST(self):
        global LEGACY
        try:
            if self.headers.get('X-Iconik-Session')!=TOKEN or self.headers.get('Origin') not in (None,f'http://127.0.0.1:{self.server.server_port}'):
                return self.send({'error':'Session rejected.'},403)
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=24*1024*1024:raise ValueError('Request too large or empty.')
            b=json.loads(self.rfile.read(size)); p=b.get('p'); i=b.get('i'); route=self.path
            if route=='/api/create':r=STORE.create(p,b['label'],b['style'],b['size'],b['connector'])
            elif route=='/api/import':r={'count':STORE.import_tasks(p,parse_csv(b['csv']))}
            elif route=='/api/edit':STORE.edit(p,i,b['composition']);r={'ok':True}
            elif route=='/api/upload':r={'version':STORE.save(p,i,base64.b64decode(b['data'],validate=True),cutout=b.get('cutout',False))}
            elif route=='/api/approve':STORE.approve(p,i,b.get('version'));r={'ok':True}
            elif route=='/api/export':STORE.export(p);r={'ok':True}
            elif route=='/api/stop':STOP.set();r={'ok':True}
            elif route=='/api/generate':
                ids=b['ids']; token=b.get('token') or os.environ.get('REPLICATE_API_TOKEN',''); engine=b['engine']; reference=base64.b64decode(b['reference'],validate=True) if b.get('reference') else None
                from .core import ENGINES
                if not token or engine not in ENGINES or not isinstance(ids,list) or not 1<=len(ids)<=126 or len(set(ids))!=len(ids):raise ValueError('Invalid batch, engine or token.')
                for x in ids:STORE.task(p,x)
                with RUN_LOCK:
                    if RUN['active']:raise ValueError('A batch is already running.')
                    STOP.clear(); RUN.update(active=True,message='Batch started.'); threading.Thread(target=batch,args=(p,ids,engine,token,bool(b.get('cutout')),reference),daemon=True).start()
                r={'ok':True}
            elif route=='/api/legacy':
                if LEGACY is None or LEGACY.poll() is not None:LEGACY=subprocess.Popen([sys.executable,str(ROOT/'compat/ekole/atelier.py')],cwd=ROOT/'compat/ekole')
                else:raise ValueError('Ekole workflows are already open in another tab.')
                r={'ok':True}
            else:return self.send({'error':'Unknown route.'},404)
            self.send(r)
        except Exception as e:self.send({'error':str(e)},400)

def main():
    bootstrap(STORE)
    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as s:
        url=f'http://127.0.0.1:{s.server_port}/';print('Iconik — '+url,flush=True);webbrowser.open(url)
        try:s.serve_forever()
        except KeyboardInterrupt:pass
if __name__=='__main__':main()
