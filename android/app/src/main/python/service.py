"""Reference service: intake, edit, context, claim, atomic result. Not an HTTP/Android server."""
import sqlite3, json, uuid, hashlib, datetime as dt
from contextlib import contextmanager
from pathlib import Path
from zoneinfo import ZoneInfo
SCENES={'communicate','capture','decompose','plan_7days','repair','review_learn'}
TARGETS={'item':'items','action':'actions','calendar':'calendar_events','knowledge':'personal_knowledge','decision':'decision_log'}
def now(): return dt.datetime.now(dt.timezone.utc).isoformat(timespec='microseconds')
def uid(): return uuid.uuid4().hex
def dump(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def required_text(x):
    if not isinstance(x,str) or not x.strip(): raise ValueError('non-empty text required')
    return x
class Conflict(Exception): pass
class Service:
    def __init__(self, path):
        self.c = sqlite3.connect(path, isolation_level=None)
        try:
            self.c.row_factory = sqlite3.Row
            self.c.execute('PRAGMA foreign_keys=ON')
            self.c.execute('PRAGMA busy_timeout=5000')
            version = self.c.execute('PRAGMA user_version').fetchone()[0]
            if version not in (6, 7, 8, 9, 10):
                raise ValueError('schema version mismatch')
            self._configure_schema(version)
        except BaseException:
            self.c.close()
            raise

    def _configure_schema(self, version):
        """Subclasses validate their specific schema while setup still owns the connection."""

    def rows(self,q,p=()): return [dict(r) for r in self.c.execute(q,p)]
    def rev(self): return self.c.execute('SELECT revision FROM app_state WHERE id=1').fetchone()[0]
    @contextmanager
    def tx(self):
        self.c.execute('BEGIN IMMEDIATE')
        try:
            yield; self.c.execute('COMMIT')
        except BaseException:
            self.c.execute('ROLLBACK'); raise
    def _refs(self,refs):
        for r in refs:
            if not isinstance(r,dict) or r.get('type') not in TARGETS: raise ValueError('unsupported reference type')
            if not self.c.execute('SELECT 1 FROM '+TARGETS[r['type']]+' WHERE id=?',(r.get('id'),)).fetchone(): raise ValueError('reference not found')
    def command(self,kind,payload,op_id,expected_revision,actor='user'):
        # In real deployment actor must come from authenticated caller, not request body.
        required_text(op_id)
        if type(expected_revision) is not int or expected_revision<0: raise ValueError('invalid revision')
        if actor!='user' or kind not in ('capture','editAction','setTargetIntensity'): raise ValueError('unsupported command')
        fp=hashlib.sha256(dump([kind,payload,expected_revision,actor]).encode()).hexdigest()
        with self.tx():
            prior=self.c.execute('SELECT * FROM command_receipts WHERE op_id=?',(op_id,)).fetchone()
            if prior:
                if prior['request_fingerprint']!=fp: raise Conflict('opId reused with different request')
                return {'revision':prior['committed_revision'],'duplicate':True,'opId':op_id}
            if self.rev()!=expected_revision: raise Conflict('revision changed')
            stamp=now(); out={}
            if kind=='capture':
                raw=required_text(payload['text']); source=payload.get('source','user'); required_text(source)
                external=payload.get('externalKey'); refs=payload.get('refs',[]); self._refs(refs)
                scene=payload.get('scene','capture');
                if scene not in SCENES: raise ValueError('scene')
                existing=self.c.execute('SELECT id,text FROM raw_inputs WHERE source=? AND external_key=?',(source,external)).fetchone() if external is not None else None
                if existing:
                    if existing['text']!=raw: raise Conflict('external ID changed; append explicit correction')
                    out={'inputId':existing['id'],'existing':True}
                else:
                    raw_id=uid(); job=uid(); self.c.execute('INSERT INTO raw_inputs(id,text,source,recorded_at,conversation_id,external_key,corrects_input_id) VALUES(?,?,?,?,?,?,?)',(raw_id,raw,source,stamp,payload.get('conversationId'),external,payload.get('correctsInputId')))
                    self.c.execute('INSERT INTO ai_jobs(id,input_id,scene,refs_json,available_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?)',(job,raw_id,scene,dump(refs),stamp,stamp,stamp));out={'inputId':raw_id,'jobId':job}
            elif kind=='editAction':
                p=payload; allowed={'title':'title','minutes':'estimated_minutes','note':'note','completionCriterion':'completion_criterion'}; vals={allowed[k]:p[k] for k in allowed if k in p}
                if not vals: raise ValueError('no edits')
                if 'title' in vals: required_text(vals['title'])
                if 'estimated_minutes' in vals and (type(vals['estimated_minutes']) is not int or vals['estimated_minutes']<=0): raise ValueError('positive minutes required')
                a=self.c.execute('SELECT * FROM actions WHERE id=? AND status=\'pending\'',(p['actionId'],)).fetchone()
                if not a: raise ValueError('pending action not found')
                self.c.execute('UPDATE actions SET '+','.join(k+'=?' for k in vals)+',updated_at=? WHERE id=?',(*vals.values(),stamp,p['actionId']))
                self.c.execute('INSERT INTO execution_events(id,action_id,kind,occurred_at,snapshot_json,actor) VALUES(?,?,?,?,?,?)',(uid(),p['actionId'],'edited',stamp,dump({'before':{k:a[k] for k in vals},'after':vals}),'user'))
            else:
                v=payload['intensity']; self.c.execute('UPDATE app_state SET target_intensity=? WHERE id=1',(v,))
            new=expected_revision+1; self.c.execute('UPDATE app_state SET revision=? WHERE id=1',(new,))
            self.c.execute('INSERT INTO command_receipts VALUES(?,?,?,?,?,?,?)',(op_id,fp,actor,kind,expected_revision,new,stamp))
            return {'revision':new,'opId':op_id,**out}
    def claim(self,job_id,seconds=120):
        with self.tx():
            return self.claim_in_tx(job_id, seconds, now())

    def claim_in_tx(self, job_id, seconds, stamp):
        """The caller owns BEGIN IMMEDIATE and any queue-specific eligibility check."""
        if not self.c.in_transaction:
            raise RuntimeError('claim requires a transaction')
        until = (dt.datetime.fromisoformat(stamp) + dt.timedelta(seconds=seconds)).isoformat(timespec='microseconds')
        changed = self.c.execute("""
            UPDATE ai_jobs SET status='running',attempt=attempt+1,base_revision=?,
                lease_token=?,lease_until=?,updated_at=?
            WHERE id=? AND COALESCE(last_error,'')!='approval_required'
                AND ((status IN ('queued','retry') AND available_at<=?)
                     OR (status='running' AND lease_until<=?))""",
            (self.rev(), uid(), until, stamp, job_id, stamp, stamp))
        if changed.rowcount != 1:
            raise Conflict('job not claimable')
        return dict(self.c.execute('SELECT * FROM ai_jobs WHERE id=?', (job_id,)).fetchone())

    def context(self,job_id):
        # Minimal context for capture/communicate; no all-history dump.
        j=dict(self.c.execute('SELECT * FROM ai_jobs WHERE id=?',(job_id,)).fetchone()); refs=json.loads(j['refs_json']); self._refs(refs)
        scopes={'capture':('all','capture'),'communicate':('all',),'decompose':('all','planning'),'plan_7days':('all','planning'),'repair':('all','planning'),'review_learn':('all','learning')}[j['scene']]
        q=','.join('?' for _ in scopes); method_filter=' AND id NOT IN (SELECT id FROM personal_knowledge WHERE method_key IS NOT NULL)' if self.c.execute('PRAGMA user_version').fetchone()[0]>=9 else ''; stamp=now(); raw=self.rows('SELECT id,text,source,recorded_at FROM raw_inputs WHERE id=?',(j['input_id'],))
        return {'revision':self.rev(),'scene':j['scene'],'input':raw[0] if raw else None,'targetIntensity':self.c.execute('SELECT target_intensity FROM app_state WHERE id=1').fetchone()[0],'rules':self.rows('SELECT id,content,version FROM rules_current WHERE scope IN ('+q+')',scopes),'knowledge':self.rows('SELECT id,kind,content,certainty,version FROM knowledge_current WHERE scope IN ('+q+')'+method_filter+' AND (valid_from IS NULL OR julianday(valid_from)<=julianday(?)) AND (valid_until IS NULL OR julianday(valid_until)>julianday(?))',(*scopes,stamp,stamp)),'items':self.rows('SELECT id,title,due_at,status,pending_actions FROM item_index ORDER BY due_at IS NULL,due_at,id LIMIT 100'),'references':[{'type':r['type'],'data':self.rows('SELECT * FROM '+TARGETS[r['type']]+' WHERE id=?',(r['id'],))[0]} for r in refs]}
    def apply_capture(self,job_id,lease_token,result,method_version='capture-v0.1'):
        """Demonstration of one input -> multiple outputs. Caller supplies structured proposal, not SQL."""
        with self.tx():
            j=self.c.execute('SELECT * FROM ai_jobs WHERE id=?',(job_id,)).fetchone(); stamp=now()
            if not j or j['status']!='running' or j['lease_token']!=lease_token or j['lease_until']<=stamp: raise Conflict('lease invalid')
            if j['base_revision']!=self.rev():
                self.c.execute("UPDATE ai_jobs SET status='stale',lease_token=NULL,lease_until=NULL,updated_at=? WHERE id=?",(stamp,job_id)); return {'status':'stale','revision':self.rev()}
            if j['scene'] not in ('capture','communicate') or not j['input_id']: raise ValueError('unsupported scene')
            if not isinstance(result,dict) or set(result)-{'items','events','reply','summary'}: raise ValueError('unsupported result fields')
            r=j['input_id']; effects=[]; decision=uid(); base=self.rev()
            for item in result.get('items',[]):
                title=required_text(item['title']); ident=uid(); self.c.execute('INSERT INTO items(id,title,outcome,due_at,source_input_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?)',(ident,title,item.get('outcome'),item.get('dueAt'),r,stamp,stamp)); self.c.execute('INSERT INTO input_links(input_id,item_id) VALUES(?,?)',(r,ident)); effects.append({'type':'item','id':ident})
            for ev in result.get('events',[]):
                # Only user-provided factual events; service requires explicit provenance assertion. No external AI authority implied.
                if ev.get('source')!='user_stated': raise ValueError('calendar requires user stated fact')
                start=dt.datetime.fromisoformat(ev['startsAt']); end=dt.datetime.fromisoformat(ev['endsAt']); zone=ZoneInfo(ev['timezone'])
                if start.tzinfo is None or end.tzinfo is None or end<=start: raise ValueError('invalid event time')
                ident=uid(); self.c.execute('INSERT INTO calendar_events(id,title,starts_at,ends_at,timezone,source,source_input_id) VALUES(?,?,?,?,?,?,?)',(ident,required_text(ev['title']),start.isoformat(),end.isoformat(),zone.key,'user',r));self.c.execute('INSERT INTO input_links(input_id,calendar_id) VALUES(?,?)',(r,ident));effects.append({'type':'calendar','id':ident})
            reply=result.get('reply'); summary=required_text(result.get('summary','整理输入'))
            if reply is not None: required_text(reply)
            self.c.execute('INSERT INTO decision_log(id,kind,summary,affected_json,status,created_at,source_input_id,scene,evidence_json,method_version,input_revision,applied_revision) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(decision,'intake',summary,dump(effects),'applied',stamp,r,j['scene'],dump([{'type':'input','id':r}]),method_version,base,base+1));self.c.execute('INSERT INTO input_links(input_id,decision_id) VALUES(?,?)',(r,decision))
            self.c.execute('UPDATE raw_inputs SET processed_at=?,related_decision_id=? WHERE id=?',(stamp,decision,r));self.c.execute("UPDATE ai_jobs SET status='succeeded',reply=?,decision_id=?,lease_token=NULL,lease_until=NULL,updated_at=? WHERE id=?",(reply,decision,stamp,job_id));self.c.execute('UPDATE app_state SET revision=revision+1 WHERE id=1');return {'status':'succeeded','revision':base+1,'effects':effects}
