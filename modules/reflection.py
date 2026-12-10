"""Durable, read-only collaboration reflection, shared by manual and periodic triggers."""
import datetime as dt, threading
from gateway import GatewayBusiness, process_chat_job
from service import now, uid

from reflection_skill import DISPLAY_TEXT, MODE
PROMPT=DISPLAY_TEXT
WHERE="json_extract(c.context_json,'$.entry.type')='collaborationReflection'"
JOIN='ai_jobs j JOIN chat_context c ON c.input_id=j.input_id JOIN raw_inputs r ON r.id=j.input_id'

def ago(days=0,hours=0):
 return (dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=days,hours=hours)).isoformat(timespec='microseconds')

class Reflections:
 def __init__(self,server):
  self.server=server;self.lock=threading.Lock();self.stop=threading.Event();self.worker=None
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
 def request(self,manual=False):
  # One scheduler per local service; the job lease protects actual execution.
  with self.lock:
   b=GatewayBusiness(self.server.db)
   try:
    pending=b.rows(f"SELECT j.id,j.status,j.updated_at,j.lease_until FROM {JOIN} WHERE {WHERE} AND j.status IN ('queued','retry','running') ORDER BY r.recorded_at DESC LIMIT 1")
    model=self.server.model
    if pending:
     j=pending[0]
     ready=j['status']=='queued' or j['status']=='retry' and (manual or j['updated_at']<=ago(hours=1)) or j['status']=='running' and j['lease_until'] and j['lease_until']<=now()
     if model and ready:self.launch(j['id'],model)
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
      out,_,_=b.save_input({'text':PROMPT,'expectedRevision':b.rev(),'requestId':'reflection-'+uid(),'refs':[],'context':{'source':'business','page':'growth','entry':{'type':MODE,'trigger':'manual' if manual else 'auto'}}});break
     except Conflict:
      if _==1:raise
    if model:self.launch(out['jobId'],model)
    return out['jobId']
   finally:b.c.close()
 def launch(self,job,model):
  if self.worker and self.worker.is_alive():return
  def run():
   try:process_chat_job(self.server.db,job,model)
   except Exception:pass # gateway persists retryable failure; do not leak prompts/keys
  self.worker=threading.Thread(target=run,daemon=True);self.worker.start()
 def start(self):
  def loop():
   while not self.stop.is_set():
    try:self.request()
    except Exception:pass
    self.stop.wait(60)
  threading.Thread(target=loop,daemon=True).start()
