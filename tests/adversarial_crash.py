"""Supplementary real-process SIGKILL test, via HTTP (not browser). Usage as regression.py."""
import sys,tempfile,subprocess,shutil,json,sqlite3,threading,time,urllib.parse,http.client,datetime,os
from contextlib import closing
from pathlib import Path
root=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
worker='''import sys,time,threading
from pathlib import Path
sys.path.insert(0,sys.argv[1]);from server import make_server
def model(msg,tools):
 print('MODEL_ENTERED',flush=True);time.sleep(120);return {'content':'测试回复'}
s=make_server(sys.argv[2],model=model if len(sys.argv)<4 else None);print(str(s.server_port)+' '+s.token,flush=True);s.serve_forever()
'''
with tempfile.TemporaryDirectory() as d:
 db=Path(d)/'db.sqlite';shutil.copy(root/'weibu-v0.10.sqlite',db)
 def launch(no_model=False):
  p=subprocess.Popen([sys.executable,'-u','-c',worker,str(root),str(db),*(['no-model'] if no_model else [])],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);port,token=p.stdout.readline().strip().split();return p,int(port),token
 def request(port,token,path,body=None):
  c=http.client.HTTPConnection('127.0.0.1',port,timeout=20);c.request('GET' if body is None else 'POST',path,json.dumps(body) if body is not None else None,headers={'X-Weibu-Session':token,'Content-Type':'application/json'});r=c.getresponse();data=json.loads(r.read());c.close();return r.status,data
 p,port,token=launch();p2=None
 try:
  _,state=request(port,token,'/api/state');payload={'text':'进程崩溃时原话保留','expectedRevision':state['revision'],'requestId':'crash-1','refs':[],'context':{}}
  def submit():
   try:request(port,token,'/api/chat-submit',payload)
   except Exception:pass
  t=threading.Thread(target=submit,daemon=True);t.start();assert p.stdout.readline().strip()=='MODEL_ENTERED';p.kill();p.wait();t.join(2)
  p2,port2,token2=launch(True);code,data=request(port2,token2,'/api/chat-jobs');job=data['jobs'][0];code_retry,retry=request(port2,token2,'/api/chat-jobs',{'id':job['id'],'action':'retry'});code_cancel,cancel=request(port2,token2,'/api/chat-jobs',{'id':job['id'],'action':'cancel'})
  with closing(sqlite3.connect(db)) as c: row=c.execute('select status,lease_until from ai_jobs where id=?',(job['id'],)).fetchone();count=c.execute('select count(*) from raw_inputs where text=?',(payload['text'],)).fetchone()[0];integrity=c.execute('pragma integrity_check').fetchone()[0]
  remain=(datetime.datetime.fromisoformat(row[1])-datetime.datetime.now(datetime.timezone.utc)).total_seconds() if row[1] else 0
  result={'case':'A12-process-kill-while-AI-running','status':'PASS' if count==1 and job['retryable'] and code_cancel==200 and not row[1] and integrity=='ok' else 'FAIL','raw_count':count,'integrity':integrity,'job':job,'cancel_http':code_cancel,'cancel':cancel,'retry_http':code_retry,'retry':retry,'lease_remaining_seconds':round(remain,1),'note':'Real OS process killed after model starts; model stub never produces result before kill.'};print(json.dumps(result,ensure_ascii=False,indent=2));(out/'crash.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
 finally:
  for proc in (p,p2):
   if not proc:continue
   if proc.poll() is None:proc.kill()
   proc.communicate(timeout=10)
  # Windows can signal process exit just before the last mapped handle
  # disappears. Only retry disposal of our own temporary lock, after both
  # processes exited. Never retry the kill, the commands or their checks.
  if os.name=='nt':
   lock=db.with_name(db.name+'.server.lock')
   end=time.monotonic()+2
   while True:
    try:lock.unlink(missing_ok=True);break
    except PermissionError as e:
     if e.winerror!=32 or time.monotonic()>=end:raise
     time.sleep(.04)

sys.exit(0 if result["status"]=="PASS" else 1)
