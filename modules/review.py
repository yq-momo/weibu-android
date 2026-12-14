"""Read-only context construction. No model or raw SQL exposed to callers."""
import sqlite3, json, datetime as dt
from collections import deque
from zoneinfo import ZoneInfo
from pathlib import Path
from contextlib import contextmanager
EVENTS={'input':('raw_inputs','recorded_at'),'decision':('decision_log','created_at'),'execution':('execution_events','occurred_at'),'feedback':('decision_feedback','created_at'),'knowledge_revision':('knowledge_revisions','changed_at'),'snapshot':('day_plan_snapshots','captured_at')}
OBJECTS={'item':'items','action':'actions','calendar':'calendar_events','knowledge':'personal_knowledge','unit':'plan_units','day':'day_plans','direction':'day_directions'}
class Review:
 def __init__(self,path,visible_chat_input=None):
  self.c = sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True, isolation_level=None)
  try:
   self.c.row_factory = sqlite3.Row
   self.c.execute('PRAGMA query_only=ON')
   self.c.execute('PRAGMA busy_timeout=5000')
   self.version = self.c.execute('PRAGMA user_version').fetchone()[0]
   if self.version not in (6, 7, 8, 9, 10):
    raise ValueError('requires v0.6–0.10')
  except BaseException:
   self.c.close()
   raise
  self.visible_chat_input=visible_chat_input
  self.events=dict(EVENTS);self.objects=dict(OBJECTS)
  if self.version==10:
   self.events['change']=('change_log','occurred_at');self.objects.update(stage='stages',rule='general_rules',setting='app_state',membership='plan_unit_actions')
 def rows(self,q,p=()):return [dict(r) for r in self.c.execute(q,p)]
 @contextmanager
 def snapshot(self):
  self.c.execute('BEGIN')
  try:yield
  finally:self.c.execute('ROLLBACK')
 def input_filter(self):
  # When accessed through the AI gateway, the queue is a confidentiality boundary.
  if self.visible_chat_input is None:return '',()
  return " AND (id=? OR NOT EXISTS(SELECT 1 FROM ai_jobs j JOIN chat_context c ON c.input_id=j.input_id WHERE j.input_id=raw_inputs.id AND j.scene='communicate' AND j.status!='succeeded'))",(self.visible_chat_input,)
 def get(self,k,i):
  if k=='input':
   clause,params=self.input_filter();r=self.rows('SELECT * FROM raw_inputs WHERE id=?'+clause,(i,*params));return r[0] if r else None
  if k=='membership':
   keys=json.loads(i);r=self.rows('SELECT * FROM plan_unit_actions WHERE unit_id=? AND action_id=?',keys);return r[0] if r else None
  tab=self.events[k][0] if k in self.events else self.objects[k]; col='day' if k=='day' else 'id';r=self.rows(f'SELECT * FROM {tab} WHERE {col}=?',(i,));return r[0] if r else None
 def edges(self,k,i):
  return self.rows('SELECT * FROM trace_edges WHERE src_kind=? AND src_id=? UNION SELECT * FROM trace_edges WHERE dst_kind=? AND dst_id=?',(k,i,k,i))
 def date_range(self,start,end,tz):
  a,b=dt.date.fromisoformat(start),dt.date.fromisoformat(end);z=ZoneInfo(tz)
  if b<a or (b-a).days>366:raise ValueError('invalid date range (max 367 days)')
  return dt.datetime.combine(a,dt.time.min,z).isoformat(),dt.datetime.combine(b+dt.timedelta(days=1),dt.time.min,z).isoformat()
 def review_period(self,days=3,timezone='Asia/Shanghai',as_of=None,**limits):
  if type(days) is not int or not 1<=days<=367:raise ValueError('days must be 1..367')
  end=dt.date.fromisoformat(as_of) if as_of else dt.datetime.now(ZoneInfo(timezone)).date()
  return self.period((end-dt.timedelta(days=days-1)).isoformat(),end.isoformat(),tz=timezone,**limits)
 def review_item(self,item_id,**limits):return self.item(item_id,**limits)
 def review_event(self,kind,id,**limits):return self.event(kind,id,**limits)
 def calendar_history(self,a,b):
  """Committed former calendar states, selected by business interval, not log time."""
  if self.version!=10:return [],set(),[{'kind':'calendar_history_unavailable'}]
  limit=10000
  changes=self.rows("SELECT id,object_id,committed_revision,mutation,delta_json FROM change_log WHERE object_kind='calendar' ORDER BY committed_revision DESC,rowid DESC LIMIT ?",(limit+1,))
  missing=[]
  if len(changes)>limit:
   return [],set(),[{'kind':'calendar_history_scan_limit','limit':limit}]
  states={r['id']:r for r in self.rows('SELECT * FROM calendar_events')};groups={}
  for r in changes:groups.setdefault((r['object_id'],r['committed_revision']),[]).append(r)
  history=[];anchors=set()
  for (ident,rev),rows in groups.items():
   state=states.get(ident)
   if state is None:
    missing.append({'kind':'calendar_history_missing_state','id':ident});continue
   before=dict(state)
   for r in rows:
    if r['mutation']=='insert':before=None;break
    before.update(json.loads(r['delta_json'])['before'])
   states[ident]=before
   if before is None:continue
   try:
    start,end=(dt.datetime.fromisoformat(before[k]) for k in ('starts_at','ends_at'))
    overlaps=start<dt.datetime.fromisoformat(b) and end>dt.datetime.fromisoformat(a)
   except (TypeError,ValueError,KeyError):
    missing.append({'kind':'calendar_history_invalid_interval','id':ident});continue
   if overlaps:
    history.append({'id':ident,'state_before_revision':rev,'record':{k:before[k] for k in ('title','starts_at','ends_at','timezone','status')},'change_ids':[r['id'] for r in rows]});anchors.add(('calendar',ident))
  return history,anchors,missing
 def period(self,start,end,tz='Asia/Shanghai',max_events=500,max_depth=8):
  a,b=self.date_range(start,end,tz)
  with self.snapshot():
   seeds=set();facts={};counts={};missing=[]
   for k,(table,col) in self.events.items():
    where=f'julianday({col})>=julianday(?) AND julianday({col})<julianday(?)';p=(a,b)
    if k=='input':
     clause,params=self.input_filter();where+=clause;p+=params
    if k=='snapshot':where+= ' OR day BETWEEN ? AND ?';p+= (start,end)
    counts[k]=self.c.execute(f'SELECT count(*) FROM {table} WHERE {where}',p).fetchone()[0]
    seeds.update((k,r['id']) for r in self.rows(f'SELECT id FROM {table} WHERE {where} ORDER BY julianday({col}),id LIMIT ?',(*p,max_events+1)))
   facts['day_plans']=self.rows('SELECT * FROM day_plans WHERE day BETWEEN ? AND ? ORDER BY day',(start,end))
   facts['units_current']=self.rows('SELECT * FROM plan_units WHERE day BETWEEN ? AND ? ORDER BY day,position',(start,end))
   facts['members_current_and_historical']=self.rows('SELECT m.*,a.item_id,a.title,a.status AS current_action_status,a.estimated_minutes AS current_estimate FROM plan_unit_actions m JOIN plan_units u ON u.id=m.unit_id JOIN actions a ON a.id=m.action_id WHERE u.day BETWEEN ? AND ? ORDER BY u.day,u.position,m.member_position',(start,end))
   facts['directions_current']=self.rows('SELECT * FROM day_directions WHERE day BETWEEN ? AND ? ORDER BY day,id',(start,end))
   facts['calendar_current']=self.rows('SELECT * FROM calendar_events WHERE julianday(starts_at)<julianday(?) AND julianday(ends_at)>julianday(?) ORDER BY julianday(starts_at)',(b,a))
   history,calendar_anchors,calendar_missing=self.calendar_history(a,b);facts['calendar_former_states']=history;missing.extend(calendar_missing)
   facts['knowledge_current_overlapping']=self.rows("SELECT * FROM personal_knowledge WHERE status='active' AND (valid_from IS NULL OR julianday(valid_from)<julianday(?)) AND (valid_until IS NULL OR julianday(valid_until)>julianday(?))",(b,a))
   original={r['day'] for r in self.rows("SELECT day FROM day_plan_snapshots WHERE phase='original' AND day BETWEEN ? AND ?",(start,end))}
   missing += [{'kind':'missing_original_plan','day':p['day']} for p in facts['day_plans'] if p['day'] not in original]
   # Related objects anchor background: sources/decisions linked to actual members/calendar, not every unrelated historical event.
   anchors={('item',r['item_id']) for r in facts['members_current_and_historical']}|{('action',r['action_id']) for r in facts['members_current_and_historical']}|{('unit',r['id']) for r in facts['units_current']}|{('calendar',r['id']) for r in facts['calendar_current']}|{('item',r['item_id']) for r in facts['directions_current']}
   # Outcome changes outside interval are kept as background, never counted as in-period facts.
   out=self._build(seeds,anchors|calendar_anchors,max_events,max_depth,missing)
   out.update(mode='period',scope={'start':start,'end_inclusive':end,'timezone':tz},facts=facts,seed_counts=counts)
   clause,params=self.input_filter();out['coverage']['pending_inputs_in_scope']=self.c.execute('SELECT count(*) FROM raw_inputs WHERE processed_at IS NULL AND julianday(recorded_at)>=julianday(?) AND julianday(recorded_at)<julianday(?)'+clause,(a,b,*params)).fetchone()[0]
   if sum(counts.values())>len(seeds):out['coverage']['truncated']=True
   return self.finish(out)
 def item(self,item_id,max_events=500,max_depth=8):
  with self.snapshot():
   item=self.get('item',item_id)
   if item is None:raise ValueError('unknown item')
   actions=self.rows('SELECT * FROM actions WHERE item_id=? ORDER BY id',(item_id,)); units=self.rows('SELECT DISTINCT u.* FROM plan_units u JOIN plan_unit_actions m ON u.id=m.unit_id JOIN actions a ON a.id=m.action_id WHERE a.item_id=? ORDER BY u.day,u.position',(item_id,));directions=self.rows('SELECT * FROM day_directions WHERE item_id=? ORDER BY day',(item_id,));anchors={('item',item_id)}|{('action',r['id']) for r in actions}|{('unit',r['id']) for r in units}|{('direction',r['id']) for r in directions}
   out=self._build(set(),anchors,max_events,max_depth,[])
   related_days=sorted({r['day'] for r in units}|{r['day'] for r in directions})
   history=[r for day in related_days for r in self.rows('SELECT * FROM day_plan_snapshots WHERE day=? ORDER BY plan_revision',(day,))]
   out.update(mode='item',scope={'item_id':item_id},facts={'item_current':item,'actions_current':actions,'units_current_and_historical':units,'directions':directions,'day_snapshots_for_related_dates':history})
   return self.finish(out)
 def event(self,kind,id,max_events=500,max_depth=8):
  if kind not in self.events and kind not in self.objects:raise ValueError('unknown kind')
  with self.snapshot():
   row=self.get(kind,id)
   if row is None:raise ValueError('unknown object')
   out=self._build({(kind,id)} if kind in self.events else set(),{(kind,id)} if kind in self.objects else set(),max_events,max_depth,[])
   out.update(mode='event',scope={'kind':kind,'id':id},facts={'selected_current_or_historical_record':row})
   return self.finish(out)
 def _build(self,seeds,anchors,max_events,max_depth,missing):
  if not 1<=max_events<=5000 or not 0<=max_depth<=30:raise ValueError('invalid limits')
  graph={}; related={}; visited=set(); events=[];truncated=False;pending=deque((x,0,'scope') for x in sorted(seeds)); queued=set(seeds)
  def add_edge(e):graph[tuple(e.values())]=e
  def enqueue(n,depth,scope):
   if n in queued:return
   queued.add(n);pending.append((n,depth,scope))
  def attach_object(o,depth):
   nonlocal truncated
   if o in related:return
   related[o]=self.get(*o)
   if related[o] is None:missing.append({'kind':'broken_link','node':o});return
   for e in self.edges(*o):
    if e['src_kind']==o[0] and e['src_id']==o[1] and e['relation']=='source' and e['dst_kind'] in self.events:
     add_edge(e);target=(e['dst_kind'],e['dst_id'])
     if depth<max_depth:enqueue(target,depth+1,'linked_background')
     elif target not in queued:truncated=True
  def other(e,n):
   a=(e['src_kind'],e['src_id']);b=(e['dst_kind'],e['dst_id']);return b if a==n else a
  for n in sorted(anchors):
   for e in self.edges(*n):
    add_edge(e);o=other(e,n)
    if o[0] in self.events:enqueue(o,0,'linked_background')
  while pending:
   n,depth,scope=pending.popleft()
   if n in visited:continue
   if len(events)>=max_events:truncated=True;break
   visited.add(n);row=self.get(*n)
   if row is None:missing.append({'kind':'broken_link','node':n});continue
   events.append({'kind':n[0],'id':n[1],'scope':scope,'record':row})
   if n[0]=='decision':
    # Preserve legacy declared JSON references, report missing/unregistered links explicitly.
    for field in ('evidence_json','affected_json'):
     raw=row.get(field)
     if not raw:continue
     val=json.loads(raw)
     if not isinstance(val,list):missing.append({'kind':'unparsed_legacy_reference','event':n,'field':field});continue
     for ref in val:
      if not isinstance(ref,dict) or ref.get('type') not in self.events|self.objects or not isinstance(ref.get('id'),str):missing.append({'kind':'unparsed_legacy_reference','event':n,'field':field});continue
      o=(ref['type'],ref['id'])
      if not self.get(*o):missing.append({'kind':'broken_declared_reference','event':n,'target':o});continue
      e={'src_kind':n[0],'src_id':n[1],'dst_kind':o[0],'dst_id':o[1],'relation':'used' if field=='evidence_json' else 'affects'};add_edge(e)
      if o[0] in self.events:
       if depth<max_depth:enqueue(o,depth+1,'linked_background')
       elif o not in queued:truncated=True
      else:attach_object(o,depth)
   for e in self.edges(*n):
    add_edge(e);o=other(e,n)
    if o[0] in self.events:
     if depth<max_depth:enqueue(o,depth+1,'linked_background')
     elif o not in queued:truncated=True
    else:attach_object(o,depth)
  # Sort chronology by parsed timestamps, not lexical mixed-offset strings.
  def time(x):
   s=x['record'][self.events[x['kind']][1]]
   try:
    t=dt.datetime.fromisoformat(s)
    return t.replace(tzinfo=dt.timezone.utc).timestamp() if t.tzinfo is None else t.timestamp()
   except (ValueError,TypeError):missing.append({'kind':'invalid_timestamp','node':[x['kind'],x['id']]});return 0
  events.sort(key=lambda x:(time(x),x['kind'],self.c.execute('SELECT rowid FROM change_log WHERE id=?',(x['id'],)).fetchone()[0] if x['kind']=='change' else x['id']))
  return {'revision':self.c.execute('SELECT revision FROM app_state WHERE id=1').fetchone()[0],'events':events,'relations':list(graph.values()),'related_current_objects':[{'kind':k,'id':i,'record':r} for (k,i),r in sorted(related.items())],'coverage':{'scope_seeds':len(seeds),'scope_returned':sum(e['scope']=='scope' for e in events),'returned_events':len(events),'truncated':truncated,'missing':missing,'limits':{'max_events':max_events,'max_depth':max_depth},'note':'Only recorded facts and explicit references; missing causes cannot be reconstructed.'}}
 def finish(self,out):
  c=out['coverage'];
  if self.version==10:
   meta=self.rows('SELECT audit_started_at,audit_base_revision FROM app_state WHERE id=1')[0];c['change_tracking_boundary']=meta
   if out['mode']=='period' and dt.date.fromisoformat(out['scope']['start'])<dt.datetime.fromisoformat(meta['audit_started_at']).astimezone(ZoneInfo(out['scope']['timezone'])).date():c['missing'].append({'kind':'pre_tracking_period','note':'The unified change journal was not active for the entire requested period; legacy records may be incomplete.'})
  c['complete_within_recorded_scope']=not c['truncated'] and not c['missing'] and c['scope_returned']==c['scope_seeds']
  c['limitations']=['Current objects are not historical snapshots. Calendar former states are committed pre-change records matching the business interval, not evidence of attendance.','Unlogged changes and inferred causes cannot be recovered.','Valid legacy JSON references are indexed at migration/write time; unresolved or nonstandard references are reported only when their decision is retrieved.','Item day snapshots are background for associated dates, not proof of item membership. No semantic search or state-theme classifier in this version.']
  return out
 def history_at(self,kind,object_id,revision):
  """Rebuild tracked fields at a committed revision, never claim pre-migration history."""
  if self.version!=10:raise ValueError('requires v0.10')
  # Imported lazily to preserve historical module usage via review_cli.
  import sys
  sys.path.insert(0,str(Path(__file__).parent))
  from change_tracking import TRACKED
  fields=next((v[2] for v in TRACKED.values() if v[0]==kind),None)
  if fields is None or type(revision) is not int:raise ValueError('invalid history request')
  with self.snapshot():
   meta=self.rows('SELECT revision,audit_base_revision FROM app_state WHERE id=1')[0]
   if not meta['audit_base_revision']<=revision<=meta['revision']:raise ValueError('revision outside verified change history')
   row=self.get(kind,object_id)
   if row is None:raise ValueError('unknown object')
   state={k:row[k] for k in fields}
   changes=self.rows('SELECT mutation,delta_json FROM change_log WHERE object_kind=? AND object_id=? AND committed_revision>? ORDER BY committed_revision DESC,rowid DESC',(kind,object_id,revision))
   for change in changes:
    if change['mutation']=='insert':state=None;break
    state.update(json.loads(change['delta_json'])['before'])
   if kind=='calendar' and state is not None:
    from mind_calendar import facts
    state.update(facts(self.c,object_id,revision))
   return {'kind':kind,'id':object_id,'revision':revision,'exists':state is not None,'fields':state,'coverage_start_revision':meta['audit_base_revision']}
