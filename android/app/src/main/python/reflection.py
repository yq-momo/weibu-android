"""Durable, read-only collaboration reflection, shared by manual and periodic triggers."""
import datetime as dt, threading
from gateway import GatewayBusiness
from chat_state import interpret
from service import now, uid

from reflection_skill import DISPLAY_TEXT, MODE
PROMPT=DISPLAY_TEXT
WHERE="json_extract(c.context_json,'$.entry.type')='collaborationReflection'"
JOIN='ai_jobs j JOIN chat_context c ON c.input_id=j.input_id JOIN raw_inputs r ON r.id=j.input_id'

def ago(days=0,hours=0):
 return (dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=days,hours=hours)).isoformat(timespec='microseconds')

class Reflections:
 def __init__(self,server):
  self.server=server;self.lock=threading.Lock();self.stop=threading.Event();self.thread=None
  b=GatewayBusiness(server.db)
  try:
   b.c.execute('CREATE TABLE IF NOT EXISTS collaboration_reflection_clock(id INTEGER PRIMARY KEY CHECK(id=1),started_at TEXT NOT NULL)')
   b.c.execute('INSERT OR IGNORE INTO collaboration_reflection_clock VALUES(1,?)',(now(),))
  finally:b.c.close()
 def status(self):
  b=GatewayBusiness(self.server.db)
  try:
   rows=b.rows(f"SELECT j.id,j.status,j.reply,j.updated_at,r.text,r.recorded_at,json_extract(c.context_json,'$.entry.trigger') AS trigger FROM {JOIN} WHERE {WHERE} ORDER BY r.recorded_at DESC,j.id DESC LIMIT 30")
   last=b.c.execute(f"SELECT MAX(j.updated_at) FROM {JOIN} WHERE {WHERE} AND j.status='succeeded'").fetchone()[0]
   return {'lastSuccess':last,'records':rows,'configured':bool(self.server.model)}
  finally:b.c.close()
 def request(self,manual=False,conversation='main'):
  # One scheduler per local service; the job lease protects actual execution.
  with self.lock:
   b=GatewayBusiness(self.server.db)
   try:
    pending=b.rows(f"SELECT j.id,j.status,j.updated_at,j.lease_until,j.attempt FROM {JOIN} WHERE {WHERE} AND j.status IN ('queued','retry','running') ORDER BY r.recorded_at DESC LIMIT 1")
    model=self.server.model
    if pending:
     j=pending[0]
     if manual and model and j['status']=='retry':
      with b.tx():
       current=b.chat_job(j['id'])
       if (current['status']=='retry' and current['attempt']==j['attempt']
           and interpret(current,now()).retryable):
        b.c.execute('UPDATE ai_jobs SET available_at=? WHERE id=?',(now(),j['id']))
        b.c.execute('UPDATE chat_delivery SET error_code=NULL WHERE job_id=?',(j['id'],))
     self.server.worker.wake.set()
     return j['id']
    if not manual:
     if not model:return None
     last=b.c.execute(f"SELECT MAX(j.updated_at) FROM {JOIN} WHERE {WHERE} AND j.status='succeeded'").fetchone()[0]
     start=b.c.execute('SELECT started_at FROM collaboration_reflection_clock WHERE id=1').fetchone()[0]
     if (last or start)>ago(days=7):return None
     recent=b.c.execute(f"SELECT MAX(j.updated_at) FROM {JOIN} WHERE {WHERE}").fetchone()[0]
     if recent and recent>ago(hours=1):return None
    # Retry one optimistic conflict from unrelated UI activity; never bypass revision checks.
    for _ in range(2):
     from service import Conflict
     try:
      out,_,_=b.save_input({'text':PROMPT,'conversationId':conversation,'expectedRevision':b.rev(),'requestId':'reflection-'+uid(),'refs':[],'context':{'source':'business','page':'growth','entry':{'type':MODE,'trigger':'manual' if manual else 'auto'}}},queued=True);break
     except Conflict:
      if _==1:raise
    self.server.worker.wake.set()
    return out['jobId']
   finally:b.c.close()
 def start(self):
  def loop():
   while not self.stop.is_set():
    try:self.request()
    except Exception:pass
    self.stop.wait(60)
  if self.thread and self.thread.is_alive():return
  self.thread=threading.Thread(target=loop,daemon=True);self.thread.start()
 def close(self):
  self.stop.set()
  if self.thread:self.thread.join()
