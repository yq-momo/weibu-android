"""Action domain v0.8. Trusted application service; AI proposals use the same handlers.
No model or automatic worker in this module. Historical units are never deleted.
"""
from business import Business, DIRECT, check_fields, date_value, minutes
from service import Conflict, now, uid, dump, required_text
import datetime as dt, json, hashlib
from zoneinfo import ZoneInfo

NEW={'decompose','schedule','unschedule','moveUnit','reorderPlan','suspend','resume','setReviewDate'}
AI_ALLOWED=NEW
COMMANDS=sorted(DIRECT|NEW|{'capture'})

def day(v):
    if not isinstance(v,str) or len(v)!=10: raise ValueError('date YYYY-MM-DD required')
    d=dt.date.fromisoformat(v)
    if d.isoformat()!=v:raise ValueError('invalid date')
    return v

class ActionBusiness(Business):
    def __init__(self,path):
        super().__init__(path)
        if self.c.execute('PRAGMA user_version').fetchone()[0]!=8:raise ValueError('requires v0.8')
        self.actor='user';self.parent=None
    def today(self):
        z=ZoneInfo(self.c.execute('SELECT timezone FROM app_state WHERE id=1').fetchone()[0] or 'Asia/Shanghai')
        return dt.datetime.now(z).date().isoformat()
    def audit(self,kind,stamp,base,refs,before,after,summary=None):
        i=super().audit(kind,stamp,base,refs,before,after,summary)
        if self.actor!='user':self.c.execute('UPDATE decision_log SET actor=? WHERE id=?',(self.actor,i))
        if self.parent:self.c.execute("INSERT OR IGNORE INTO trace_edges VALUES('decision',?,'decision',?,'result_of')",(i,self.parent))
        return i
    def command(self,kind,payload,op_id,expected_revision,actor='user'):
        if kind not in NEW and kind!='createItem':return super().command(kind,payload,op_id,expected_revision,actor)
        if actor!='user':raise ValueError('user command only; AI uses leased job')
        required_text(op_id)
        if type(expected_revision) is not int or expected_revision<0:raise ValueError('invalid revision')
        fp=hashlib.sha256(dump([kind,payload,expected_revision,actor]).encode()).hexdigest()
        with self.tx():
            prior=self.c.execute('SELECT * FROM command_receipts WHERE op_id=?',(op_id,)).fetchone()
            if prior:
                if prior['request_fingerprint']!=fp:raise Conflict('opId reused')
                return {'revision':prior['committed_revision'],'duplicate':True,'opId':op_id}
            if self.rev()!=expected_revision:raise Conflict('revision changed')
            t=now();out=self._direct(kind,payload,t,expected_revision);new=expected_revision+1
            self.c.execute('UPDATE app_state SET revision=? WHERE id=1',(new,));self.c.execute('INSERT INTO command_receipts VALUES(?,?,?,?,?,?,?)',(op_id,fp,actor,kind,expected_revision,new,t));return {'revision':new,'opId':op_id,**out}
    def unit(self,i):
        u=self.one('plan_units',i);u['members']=self.rows('SELECT m.action_id,m.member_position,a.status FROM plan_unit_actions m JOIN actions a ON a.id=m.action_id WHERE m.unit_id=? ORDER BY m.member_position,m.action_id',(i,));return u
    def live(self,d):return self.rows("SELECT id,position,is_baseline,protection,status FROM plan_units WHERE day=? AND status IN('scheduled','completed') ORDER BY position",(d,))
    def touch(self,d,t):self.c.execute('UPDATE day_plans SET revision=revision+1,updated_at=? WHERE day=?',(t,d))
    def assign(self,d,ids,baseline,protection,t):
        day(d)
        if d<self.today():raise ValueError('cannot schedule into past')
        if type(baseline) is not bool or protection not in ('core','normal','flexible'):raise ValueError('invalid unit attributes')
        if not isinstance(ids,list) or not ids or len(ids)!=len(set(ids)):raise ValueError('unique nonempty action IDs required')
        for a in ids:
            x=self.one('actions',a)
            if x['status']!='pending' or self.one('items',x['item_id'])['status']!='active':raise ValueError('action not ready')
            if self.c.execute('SELECT 1 FROM plan_unit_actions WHERE action_id=? AND active=1',(a,)).fetchone():raise ValueError('action already scheduled')
        live=self.live(d)
        if len(live)>=8:raise ValueError('eight-leaf display limit; preserve extra actions in pool')
        if baseline and any(x['is_baseline']!=1 for x in live):raise ValueError('baseline must form prefix; reorder explicitly')
        self.c.execute("INSERT OR IGNORE INTO day_plans(day,precision,updated_at) VALUES(?,'detailed',?)",(d,t))
        i=uid();self.c.execute('INSERT INTO plan_units(id,day,title,position,protection,created_at,is_baseline) VALUES(?,?,?,?,?,?,?)',(i,d,'行动单元',max([x['position'] for x in live],default=0)+1,protection,t,int(baseline)))
        self.c.executemany('INSERT INTO plan_unit_actions(unit_id,action_id,member_position) VALUES(?,?,?)',[(i,a,n) for n,a in enumerate(ids,1)]);self.touch(d,t);return i
    def return_unit(self,i,t):
        u=self.unit(i)
        if u['status']!='scheduled' or any(x['status']!='pending' for x in u['members']):raise ValueError('partly/completed unit needs explicit repair; preserve execution')
        if self.actor=='ai' and u['protection']=='core':raise ValueError('AI cannot replace protected unit')
        self.c.execute("UPDATE plan_units SET status='returned',closed_at=?,close_reason='plan adjustment' WHERE id=?",(t,i));self.touch(u['day'],t);return u
    def _direct(self,k,p,t,base):
        if k=='createItem':
            check_fields(p,['title'],['outcome','dueAt','status','reviewAfter','holdReason','holdKind']);status=p.get('status','active')
            if status not in ('active','suspended'):raise ValueError('invalid initial status')
            review=day(p['reviewAfter']) if p.get('reviewAfter') is not None else None;hold=p.get('holdKind','other') if status=='suspended' else None
            if status=='suspended' and hold!='user' and review is None:raise ValueError('automatic hold requires review date')
            if status=='active' and any(p.get(x) is not None for x in ('reviewAfter','holdReason','holdKind')):raise ValueError('active item cannot carry hold fields')
            i=uid();self.c.execute('INSERT INTO items(id,title,outcome,due_at,status,hold_kind,hold_reason,review_after,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)',(i,required_text(p['title']),p.get('outcome'),date_value(p.get('dueAt')),status,hold,p.get('holdReason'),review,t,t));self.audit(k,t,base,[{'type':'item','id':i}],None,self.one('items',i));return {'itemId':i}
        if k=='decompose':
            check_fields(p,['itemId','actions']);i=p['itemId'];item=self.one('items',i)
            if item['status']!='active':raise ValueError('activate item first')
            if not isinstance(p['actions'],list) or not 1<=len(p['actions'])<=16:raise ValueError('1..16 actions per batch')
            ids=[]
            for a in p['actions']:
                check_fields(a,['title'],['minutes','note','completionCriterion']);x=uid();self.c.execute('INSERT INTO actions(id,item_id,title,completion_criterion,estimated_minutes,note,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)',(x,i,required_text(a['title']),a.get('completionCriterion'),minutes(a['minutes']) if a.get('minutes') is not None else None,a.get('note'),t,t));ids.append(x)
            self.audit(k,t,base,[{'type':'item','id':i}]+[{'type':'action','id':x} for x in ids],None,{'addedActionIds':ids});return {'actionIds':ids}
        if k in ('suspend','resume','setReviewDate'):
            check_fields(p,['itemId'],['reviewAfter','holdReason','holdKind'] if k=='suspend' else ['reviewAfter'] if k=='setReviewDate' else [])
            i=p['itemId'];old=self.one('items',i)
            if k=='resume':
                if old['status']!='suspended' or (self.actor=='ai' and old['hold_kind']=='user'):raise ValueError('cannot resume item')
                self.c.execute("UPDATE items SET status='active',hold_kind=NULL,hold_reason=NULL,review_after=NULL,last_reviewed_at=?,updated_at=? WHERE id=?",(t,t,i))
            elif k=='suspend':
                if old['status']!='active':raise ValueError('item not active')
                hold=p.get('holdKind','user' if self.actor=='user' else 'other');rv=day(p['reviewAfter']) if p.get('reviewAfter') is not None else None
                if self.actor=='ai' and hold=='user':raise ValueError('AI cannot assert user hold')
                if hold!='user' and not rv:raise ValueError('review date required')
                # Whole units must be returned explicitly, atomically via an AI batch if needed.
                self.c.execute("UPDATE items SET status='suspended',hold_kind=?,hold_reason=?,review_after=?,last_reviewed_at=?,updated_at=? WHERE id=?",(hold,p.get('holdReason'),rv,t,t,i))
            else:
                if old['status']!='suspended' or (self.actor=='ai' and old['hold_kind']=='user'):raise ValueError('not reviewable')
                rv=day(p['reviewAfter']);self.c.execute('UPDATE items SET review_after=?,last_reviewed_at=?,updated_at=? WHERE id=?',(rv,t,t,i))
            self.audit(k,t,base,[{'type':'item','id':i}],old,self.one('items',i));return {'itemId':i}
        if k=='schedule':
            check_fields(p,['day','actionIds'],['baseline','protection']);i=self.assign(p['day'],p['actionIds'],p.get('baseline',False),p.get('protection','normal'),t);self.audit(k,t,base,[{'type':'unit','id':i},{'type':'day','id':p['day']}]+[{'type':'action','id':x} for x in p['actionIds']],None,self.unit(i));return {'unitId':i}
        if k in ('unschedule','moveUnit'):
            check_fields(p,['unitId']+(['day'] if k=='moveUnit' else []),['baseline'] if k=='moveUnit' else []);old=self.return_unit(p['unitId'],t);refs=[{'type':'unit','id':old['id']},{'type':'day','id':old['day']}]+[{'type':'action','id':x['action_id']} for x in old['members']];out={'returnedUnitId':old['id']}
            if k=='moveUnit':
                if p['day']==old['day']:raise ValueError('same day; use reorder')
                n=self.assign(p['day'],[x['action_id'] for x in old['members']],p.get('baseline',False),old['protection'],t);self.c.execute("INSERT INTO trace_edges VALUES('unit',?,'unit',?,'result_of')",(n,old['id']));refs += [{'type':'unit','id':n},{'type':'day','id':p['day']}];out['unitId']=n
            self.audit(k,t,base,refs,old,{'returned':self.unit(old['id']),**({'new':self.unit(out['unitId'])} if 'unitId'in out else {})});return out
        if k=='reorderPlan':
            check_fields(p,['day','unitIds','baselineCount']);d=day(p['day']);live=self.live(d);order=p['unitIds'];n=p['baselineCount']
            if d<self.today() or not isinstance(order,list) or len(order)!=len(set(order)) or set(order)!={x['id'] for x in live} or type(n)is not int or not 0<=n<=len(order):raise ValueError('invalid complete day order')
            by={x['id']:x for x in live}
            for j,i in enumerate(order,1):
                u=by[i];locked=u['status']=='completed' or any(x['status']=='completed' for x in self.unit(i)['members']) or (self.actor=='ai' and u['protection']=='core')
                if locked and (u['position']!=j or u['is_baseline']!=int(j<=n)):raise ValueError('cannot reorder completed/partial/protected unit')
            offset=max([x['position'] for x in live],default=0)+len(order)+1
            self.c.execute("UPDATE plan_units SET position=position+? WHERE day=? AND status IN('scheduled','completed')",(offset,d));self.c.executemany('UPDATE plan_units SET position=?,is_baseline=? WHERE id=?',[(j,int(j<=n),i) for j,i in enumerate(order,1)]);self.touch(d,t);self.audit(k,t,base,[{'type':'day','id':d}]+[{'type':'unit','id':i} for i in order],live,self.live(d));return {}
        return super()._direct(k,p,t,base)
    def planning_candidates(self,as_of=None,limit=100):
        d=day(as_of or self.today());
        if type(limit)is not int or not 1<=limit<=500:raise ValueError('limit 1..500')
        own=not self.c.in_transaction
        if own:self.c.execute('BEGIN')
        try:
            specs={'active':("SELECT id,title,due_at,outcome FROM items WHERE status='active' ORDER BY due_at IS NULL,due_at,id",()),'ready':('SELECT * FROM ready_action_pool ORDER BY due_at IS NULL,due_at,item_id,id',()),'reviewDue':("SELECT id,title,due_at,review_after,hold_reason FROM items WHERE status='suspended' AND hold_kind IS NOT 'user' AND review_after IS NOT NULL AND review_after<=? ORDER BY review_after,id",(d,))}
            specs['legacyReviewMissing']=("SELECT id,title,due_at,hold_reason FROM items WHERE status='suspended' AND hold_kind IS NOT 'user' AND review_after IS NULL ORDER BY due_at IS NULL,due_at,id",())
            specs['overdueUnits']=("SELECT id,day,position,protection FROM plan_units WHERE status='scheduled' AND day<? ORDER BY day,position",(d,))
            out={'revision':self.rev(),'asOf':d,'truncated':{}}
            for k,(q,args) in specs.items():
                rows=self.rows(q+' LIMIT ?',(*args,limit+1));out[k]=rows[:limit];out['truncated'][k]=len(rows)>limit
            return out
        finally:
            if own:self.c.execute('ROLLBACK')
    def context(self,job_id):
        self.c.execute('BEGIN')
        try:
            out=super().context(job_id)
            if out['scene'] in ('decompose','plan_7days','repair'):
                out.pop('items',None)
                out['actionCandidates']=self.planning_candidates()
                out['scheduledUnits']=self.rows("SELECT * FROM scheduled_action_read WHERE day>=? ORDER BY day,unit_position,member_position LIMIT 501",(self.today(),))
                out['scheduledTruncated']=len(out['scheduledUnits'])>500;out['scheduledUnits']=out['scheduledUnits'][:500]
                out['calendar']=self.rows("SELECT * FROM calendar_events WHERE status!='cancelled' AND julianday(ends_at)>julianday(?) AND julianday(starts_at)<julianday(?, '+7 days') ORDER BY julianday(starts_at) LIMIT 501",(self.today(),self.today()))
                out['calendarTruncated']=len(out['calendar'])>500;out['calendar']=out['calendar'][:500]
            return out
        finally:self.c.execute('ROLLBACK')
    def apply_action_job(self,job_id,lease_token,commands,reason,evidence=(),method_version='action-v0.8'):
        """Trusted worker only: all commands commit together, not publicly exposed as HTTP."""
        required_text(reason);required_text(method_version)
        if not isinstance(commands,list) or not 1<=len(commands)<=32:raise ValueError('invalid batch')
        with self.tx():
            t=now();j=self.c.execute('SELECT * FROM ai_jobs WHERE id=?',(job_id,)).fetchone()
            if not j or j['status']!='running' or j['lease_token']!=lease_token or j['lease_until']<=t:raise Conflict('lease invalid')
            if j['base_revision']!=self.rev():
                self.c.execute("UPDATE ai_jobs SET status='stale',lease_token=NULL,lease_until=NULL,updated_at=? WHERE id=?",(t,job_id));return {'status':'stale','revision':self.rev()}
            if j['scene'] not in ('decompose','plan_7days','repair','capture','communicate'):raise ValueError('unsupported scene')
            allowed={'decompose':{'decompose','resume','suspend','setReviewDate'},'plan_7days':AI_ALLOWED,'repair':AI_ALLOWED,'capture':{'createItem','decompose','createCalendar'},'communicate':{'createItem','decompose','createCalendar'}}[j['scene']]
            refs=list(evidence)
            for r in refs:
                check_fields(r,['type','id']);
                if not self.c.execute('SELECT 1 FROM trace_catalog WHERE kind=? AND object_id=?',(r['type'],r['id'])).fetchone():raise ValueError('missing evidence')
            base=self.rev();parent=uid();self.c.execute('INSERT INTO decision_log(id,kind,summary,reason,status,created_at,source_input_id,scene,evidence_json,method_version,input_revision,applied_revision,actor) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(parent,'action_batch','行动管理决策',reason,'applied',t,j['input_id'],j['scene'],dump(refs),method_version,base,base+1,'ai'))
            self.actor='ai';self.parent=parent;results=[];aliases={}
            try:
                for cmd in commands:
                    check_fields(cmd,['type','payload'],['as']);kind=cmd['type'];p=dict(cmd['payload'])
                    if kind not in allowed:raise ValueError('AI command not allowed')
                    if kind=='createItem' and (p.get('holdKind')=='user'):raise ValueError('AI cannot assert user hold')
                    if kind=='createCalendar' and (not j['input_id'] or p.pop('source',None)!='user_stated'):raise ValueError('calendar requires user stated source')
                    if 'itemId' in p and p['itemId'] in aliases:p['itemId']=aliases[p['itemId']]
                    r=self._direct(kind,p,t,base);results.append(r)
                    if 'as'in cmd:
                        alias=required_text(cmd['as']);
                        if kind!='createItem' or alias in aliases:raise ValueError('invalid alias')
                        aliases[alias]=r['itemId']
                    if kind=='createItem' and j['input_id']:
                        self.c.execute('UPDATE items SET source_input_id=? WHERE id=?',(j['input_id'],r['itemId']));self.c.execute('INSERT INTO input_links(input_id,item_id) VALUES(?,?)',(j['input_id'],r['itemId']))
                    if kind=='createCalendar':
                        self.c.execute('UPDATE calendar_events SET source_input_id=? WHERE id=?',(j['input_id'],r['calendarId']));self.c.execute('INSERT INTO input_links(input_id,calendar_id) VALUES(?,?)',(j['input_id'],r['calendarId']))
                self.c.execute("UPDATE ai_jobs SET status='succeeded',decision_id=?,lease_token=NULL,lease_until=NULL,updated_at=? WHERE id=?",(parent,t,job_id))
                if j['input_id']:self.c.execute('UPDATE raw_inputs SET processed_at=?,related_decision_id=? WHERE id=?',(t,parent,j['input_id']))
                self.c.execute('UPDATE app_state SET revision=revision+1 WHERE id=1');return {'status':'succeeded','revision':base+1,'results':results,'decisionId':parent}
            finally:self.actor='user';self.parent=None
