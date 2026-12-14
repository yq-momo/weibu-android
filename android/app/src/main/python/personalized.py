"""v0.9 actions inherited by the active v0.10 TrackedBusiness adapter.
No model or automatic worker in this module. Historical units are never deleted.
"""
from single_actions import PARENT, check_parent, create_single, public_actions, sync_owner
from business import Business, DIRECT, check_fields, date_value, minutes
from service import Conflict, now, uid, dump, required_text
import datetime as dt, json, hashlib
from zoneinfo import ZoneInfo
from mind_controls import baseline_for_append, check_order

MAX_DECOMPOSE_ACTIONS = 16
NEW={'createSingleAction','editItem','decompose','schedule','unschedule','moveUnit','reorderPlan','suspend','resume','setMethod','setItemScope','recordFeedback','deleteAction','replaceActions','deleteItem'}
AI_ALLOWED=NEW-{'setMethod','recordFeedback','createSingleAction','editItem'}
COMMANDS=sorted(DIRECT|NEW|{'capture'})

def day(v):
    if not isinstance(v,str) or len(v)!=10: raise ValueError('date YYYY-MM-DD required')
    d=dt.date.fromisoformat(v)
    if d.isoformat()!=v:raise ValueError('invalid date')
    return v

class ActionBusiness(Business):
    def _configure_schema(self, version):
        super()._configure_schema(version)
        if version != 9:
            raise ValueError('requires v0.9')
        self.actor = 'user'
        self.parent = None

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
        # Capacity is a known estimate budget only when explicitly configured.
        cap=self.c.execute('SELECT capacity_minutes FROM day_plans WHERE day=?',(d,)).fetchone()
        if self.actor=='ai' and cap and cap[0] is not None:
            existing=self.c.execute("SELECT COALESCE(SUM(a.estimated_minutes),0) FROM actions a WHERE a.id IN (SELECT m.action_id FROM plan_unit_actions m JOIN plan_units u ON u.id=m.unit_id WHERE u.day=? AND u.status IN ('scheduled','completed'))",(d,)).fetchone()[0]
            estimates=[self.one('actions',a)['estimated_minutes'] for a in ids]
            if getattr(self,'respect_budget',False):
                missing=self.c.execute("""SELECT 1 FROM plan_units u JOIN plan_unit_actions m ON m.unit_id=u.id
                    JOIN actions a ON a.id=m.action_id WHERE u.day=? AND u.status='scheduled'
                    AND a.status='pending' AND a.estimated_minutes IS NULL LIMIT 1""",(d,)).fetchone()
                if None in estimates or missing:
                    raise ValueError('unknown minutes in a budgeted day')
            added=sum(value for value in estimates if value is not None)
            if existing+added>cap[0]:raise ValueError('known estimates exceed configured capacity; adjust or ask user')
        live=self.live(d)
        baseline=baseline_for_append(self,d,baseline,live)
        if len(live)>=8:raise ValueError('eight-leaf display limit; preserve extra actions in pool')
        if baseline and any(x['is_baseline']!=1 for x in live):raise ValueError('baseline must form prefix; reorder explicitly')
        self.c.execute("INSERT OR IGNORE INTO day_plans(day,precision,updated_at) VALUES(?,'detailed',?)",(d,t))
        i=uid();self.c.execute('INSERT INTO plan_units(id,day,title,position,protection,created_at,is_baseline) VALUES(?,?,?,?,?,?,?)',(i,d,'行动单元',max([x['position'] for x in live],default=0)+1,protection,t,int(baseline)))
        self.c.executemany('INSERT INTO plan_unit_actions(unit_id,action_id,member_position) VALUES(?,?,?)',[(i,a,n) for n,a in enumerate(ids,1)]);self.touch(d,t);return i
    def return_unit(self,i,t):
        u=self.unit(i)
        if u['status']!='scheduled' or not any(x['status']=='pending' for x in u['members']) or (u['day']>=self.today() and any(x['status']!='pending' for x in u['members'])):raise ValueError('partly/completed unit needs explicit repair; preserve execution')
        if self.actor=='ai' and u['protection']=='core':raise ValueError('AI cannot replace protected unit')
        self.c.execute("UPDATE plan_units SET status='returned',closed_at=?,close_reason='plan adjustment' WHERE id=?",(t,i));self.touch(u['day'],t);return u
    def remove_pending(self,ids,t):
        """Retire actions and close affected plans; never fabricate completion."""
        if not isinstance(ids,list) or not ids or len(ids)>100 or not all(isinstance(x,str) for x in ids) or len(set(ids))!=len(ids):raise ValueError('invalid action IDs')
        actions=[self.one('actions',i) for i in ids]
        if any(a['status']!='pending' for a in actions):raise ValueError('only pending actions can be deleted; undo completion explicitly first')
        marks=','.join('?' for _ in ids)
        units=self.rows(f"SELECT DISTINCT u.id FROM plan_units u JOIN plan_unit_actions m ON m.unit_id=u.id WHERE m.action_id IN ({marks}) AND m.active=1 AND u.status='scheduled'",ids)
        returned=[]
        for u in units:
            old=self.unit(u['id'])
            # Do not destroy credit or modify a protected/partially completed unit.
            if any(m['status']!='pending' for m in old['members']):raise ValueError('partially completed unit requires explicit adjustment')
            self.return_unit(u['id'],t);returned.append(u['id'])
        self.c.executemany("UPDATE actions SET status='deleted',updated_at=? WHERE id=?",[(t,i) for i in ids])
        return actions,returned
    def _direct(self,k,p,t,base):
        if k=='createSingleAction':
            check_fields(p,['title'],['minutes','completionCriterion','note','dueAt'])
            estimate = None if p.get('minutes') is None else minutes(p['minutes'])
            return create_single(self,p,t,base,estimate,date_value(p.get('dueAt')))
        if isinstance(p,dict) and 'itemId' in p:
            check_parent(self.c,p['itemId'])
        if k=='editAction' and isinstance(p,dict) and 'title' in p:
            result=super()._direct(k,p,t,base)
            sync_owner(self.c,result['actionId'],t)
            return result
        if k in ('deleteAction','replaceActions','deleteItem'):
            if k=='deleteAction':
                check_fields(p,['actionId']);ids=[p['actionId']];item_id=self.one('actions',ids[0])['item_id']
            else:
                check_fields(p,['itemId']+(['actionIds','actions'] if k=='replaceActions' else []),['outcome'] if k=='replaceActions' else [])
                item_id=p['itemId'];item=self.one('items',item_id)
                if item['status'] not in ('active','suspended'):raise ValueError('item is not editable')
                if k=='deleteItem':
                    if self.c.execute("SELECT 1 FROM actions WHERE item_id=? AND status='completed'",(item_id,)).fetchone():raise ValueError('item has completion history; preserve it')
                    ids=[x['id'] for x in self.rows("SELECT id FROM actions WHERE item_id=? AND status='pending'",(item_id,))]
                else:
                    if item['status']!='active':raise ValueError('activate item first')
                    ids=p['actionIds']
                    if not isinstance(ids,list) or not ids or any(self.one('actions',a)['item_id']!=item_id for a in ids):raise ValueError('replacement actions must belong to the same item')
            old,returned=self.remove_pending(ids,t) if ids else ([],[])
            refs=[{'type':'item','id':item_id}]+[{'type':'action','id':a['id']} for a in old]+[{'type':'unit','id':u} for u in returned]
            out={'itemId':item_id,'deletedActionIds':ids,'returnedUnitIds':returned}
            if k=='deleteAction' and self.c.execute(f"SELECT 1 FROM items WHERE id=? AND NOT ({PARENT})",(item_id,)).fetchone():
                sync_owner(self.c,ids[0],t)
                out.pop('itemId')
                refs=[r for r in refs if r['type']!='item']
            if k=='deleteItem':
                self.c.execute("UPDATE day_directions SET status='superseded',updated_at=? WHERE item_id=? AND status='active'",(t,item_id))
                self.c.execute("UPDATE items SET status='deleted',updated_at=? WHERE id=?",(t,item_id));out['deletedItemId']=item_id
            if k=='replaceActions':
                if 'outcome' in p:
                    if p['outcome'] is not None and not isinstance(p['outcome'],str):raise ValueError('invalid outcome')
                    self.c.execute('UPDATE items SET outcome=?,updated_at=? WHERE id=?',(p['outcome'],t,item_id))
                result=self._direct('decompose',{'itemId':item_id,'actions':p['actions']},t,base);out['actionIds']=result['actionIds'];refs.extend({'type':'action','id':i} for i in result['actionIds'])
            self.audit(k,t,base,refs,None,None);return out
        if k=='createItem':
            check_fields(p,['title'],['outcome','dueAt','status','holdReason','holdKind','methodScope']);status=p.get('status','active')
            if status not in ('active','suspended'):raise ValueError('invalid initial status')
            hold=p.get('holdKind','other') if status=='suspended' else None
            if status=='active' and any(p.get(x) is not None for x in ('holdReason','holdKind')):raise ValueError('active item cannot carry hold fields')
            scope=p.get('methodScope'); required_text(scope) if scope is not None else None
            i=uid();self.c.execute('INSERT INTO items(id,title,outcome,due_at,status,hold_kind,hold_reason,method_scope,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)',(i,required_text(p['title']),p.get('outcome'),date_value(p.get('dueAt')),status,hold,p.get('holdReason'),scope,t,t));self.audit(k,t,base,[{'type':'item','id':i}],None,self.one('items',i));return {'itemId':i}
        if k=='editItem':
            check_fields(p,['itemId'],['title','dueAt','outcome','progress'])
            i=required_text(p['itemId'])
            before=self.one('items',i)
            if before['status'] not in ('active','suspended') or len(p)==1:
                raise ValueError('editable existing item and changed fields required')
            title=required_text(p.get('title',before['title']))
            due=date_value(p.get('dueAt',before['due_at']))
            outcome=p.get('outcome',before['outcome'])
            if outcome is not None:
                required_text(outcome)
            progress=p.get('progress',before['progress'])
            if 'progress' in p and progress is not None:
                progress=required_text(progress)
                if len(progress)>500:raise ValueError('progress too long')
            self.c.execute('UPDATE items SET title=?,due_at=?,outcome=?,progress=?,updated_at=? WHERE id=?',
                           (title,due,outcome,progress,t,i))
            self.audit(k,t,base,[{'type':'item','id':i}],before,self.one('items',i))
            return {'itemId':i}
        if k=='setItemScope':
            check_fields(p,['itemId','scope']);i=p['itemId'];old=self.one('items',i);scope=required_text(p['scope']) if p['scope'] is not None else None
            self.c.execute('UPDATE items SET method_scope=?,updated_at=? WHERE id=?',(scope,t,i));self.audit(k,t,base,[{'type':'item','id':i}],old,self.one('items',i));return {'itemId':i}
        if k=='setMethod':
            check_fields(p,['scope','key','content']);return self.write_method(p,t,base,'user_stated','用户直接编辑')
        if k=='recordFeedback':
            check_fields(p,['decisionId','text']);d=self.one('decision_log',p['decisionId']);text=required_text(p['text']);r=uid();f=uid();j=uid()
            self.c.execute("INSERT INTO raw_inputs(id,text,source,recorded_at) VALUES(?,?,'user',?)",(r,text,t))
            self.c.execute('INSERT INTO decision_feedback(id,decision_id,response,source_input_id,created_at) VALUES(?,?,?,?,?)',(f,d['id'],'text_feedback',r,t))
            self.c.execute("INSERT INTO ai_jobs(id,input_id,scene,refs_json,available_at,created_at,updated_at) VALUES(?,?,'review_learn',?,?,?,?)",(j,r,dump([{'type':'decision','id':d['id']}]),t,t,t));return {'inputId':r,'feedbackId':f,'jobId':j}
        if k=='decompose':
            check_fields(p,['itemId','actions']);i=p['itemId'];item=self.one('items',i)
            if item['status']!='active':raise ValueError('activate item first')
            if not isinstance(p['actions'],list) or not 1<=len(p['actions'])<=MAX_DECOMPOSE_ACTIONS:raise ValueError(f'1..{MAX_DECOMPOSE_ACTIONS} actions per batch')
            ids=[]
            # Exact duplicate pending actions are almost always a replay. Distinct
            # completion criteria distinguish genuinely separate work; completed
            # tasks may legitimately recur, so do not ban them by title alone.
            norm=lambda v: ' '.join((v or '').split()).casefold()
            pending={(norm(x['title']),norm(x['completion_criterion'])) for x in self.rows("SELECT title,completion_criterion FROM actions WHERE item_id=? AND status='pending'",(i,))}
            for a in p['actions']:
                key=(norm(required_text(a['title'])),norm(a.get('completionCriterion')))
                if self.actor=='ai' and key in pending:raise ValueError('duplicate pending action; reuse or edit existing action')
                pending.add(key)
                check_fields(a,['title'],['minutes','note','completionCriterion']);x=uid();self.c.execute('INSERT INTO actions(id,item_id,title,completion_criterion,estimated_minutes,note,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)',(x,i,required_text(a['title']),a.get('completionCriterion'),minutes(a['minutes']) if a.get('minutes') is not None else None,a.get('note'),t,t));ids.append(x)
            self.audit(k,t,base,[{'type':'item','id':i}]+[{'type':'action','id':x} for x in ids],None,{'addedActionIds':ids});return {'actionIds':ids}
        if k in ('suspend','resume'):
            check_fields(p,['itemId'],['holdReason','holdKind'] if k=='suspend' else [])
            i=p['itemId'];old=self.one('items',i)
            if k=='resume':
                if old['status']!='suspended' or (self.actor=='ai' and old['hold_kind']=='user'):raise ValueError('cannot resume item')
                self.c.execute("UPDATE items SET status='active',hold_kind=NULL,hold_reason=NULL,updated_at=? WHERE id=?",(t,i))
            else:
                if old['status']!='active':raise ValueError('item not active')
                hold=p.get('holdKind','user' if self.actor=='user' else 'other')
                if self.actor=='ai' and hold=='user':raise ValueError('AI cannot assert user hold')
                self.c.execute("UPDATE items SET status='suspended',hold_kind=?,hold_reason=?,updated_at=? WHERE id=?",(hold,p.get('holdReason'),t,i))
            self.audit(k,t,base,[{'type':'item','id':i}],old,self.one('items',i));return {'itemId':i}
        if k=='schedule':
            check_fields(p,['day','actionIds'],['baseline','protection']);i=self.assign(p['day'],p['actionIds'],p.get('baseline',False),p.get('protection','normal'),t);self.audit(k,t,base,[{'type':'unit','id':i},{'type':'day','id':p['day']}]+[{'type':'action','id':x} for x in p['actionIds']],None,self.unit(i));return {'unitId':i}
        if k in ('unschedule','moveUnit'):
            check_fields(p,['unitId']+(['day'] if k=='moveUnit' else []),['baseline'] if k=='moveUnit' else []);old=self.return_unit(p['unitId'],t);refs=[{'type':'unit','id':old['id']},{'type':'day','id':old['day']}]+[{'type':'action','id':x['action_id']} for x in old['members']];out={'returnedUnitId':old['id']}
            if k=='moveUnit':
                if p['day']==old['day']:raise ValueError('same day; use reorder')
                n=self.assign(p['day'],[x['action_id'] for x in old['members'] if x['status']=='pending'],p.get('baseline',False),old['protection'],t);self.c.execute("INSERT INTO trace_edges VALUES('unit',?,'unit',?,'result_of')",(n,old['id']));refs += [{'type':'unit','id':n},{'type':'day','id':p['day']}];out['unitId']=n
            self.audit(k,t,base,refs,old,{'returned':self.unit(old['id']),**({'new':self.unit(out['unitId'])} if 'unitId'in out else {})});return out
        if k=='reorderPlan':
            check_fields(p,['day','unitIds','baselineCount']);d=day(p['day']);live=self.live(d);order=p['unitIds'];n=p['baselineCount']
            if d<self.today() or not isinstance(order,list) or len(order)!=len(set(order)) or set(order)!={x['id'] for x in live} or type(n)is not int or not 0<=n<=len(order):raise ValueError('invalid complete day order')
            check_order(self,d,n,live)
            by={x['id']:x for x in live}
            # The active slots may have gaps after returning an earlier unit.
            # Keep their identities. Compaction would move locked work too.
            slots = [unit['position'] for unit in live]
            for j,i in enumerate(order,1):
                u=by[i];locked=u['status']=='completed' or any(x['status']=='completed' for x in self.unit(i)['members']) or (self.actor=='ai' and u['protection']=='core')
                if locked and (u['position']!=slots[j-1] or u['is_baseline']!=int(j<=n)):raise ValueError('cannot reorder completed/partial/protected unit')
            offset=max([x['position'] for x in live],default=0)+len(order)+1
            self.c.execute("UPDATE plan_units SET position=position+? WHERE day=? AND status IN('scheduled','completed')",(offset,d))
            self.c.executemany('UPDATE plan_units SET position=?,is_baseline=? WHERE id=?',
                               [(slots[j-1],int(j<=n),i) for j,i in enumerate(order,1)])
            self.touch(d,t)
            self.audit(k,t,base,[{'type':'day','id':d}]+[{'type':'unit','id':i} for i in order],live,self.live(d))
            return {}
        if k=='setKnowledge' and p.get('knowledgeId') and self.one('personal_knowledge',p['knowledgeId'])['method_key'] is not None:raise ValueError('use setMethod for personal method')
        return super()._direct(k,p,t,base)
    def planning_candidates(self,as_of=None,limit=100):
        d=day(as_of or self.today());
        if type(limit)is not int or not 1<=limit<=500:raise ValueError('limit 1..500')
        own=not self.c.in_transaction
        if own:self.c.execute('BEGIN')
        try:
            specs={'active':(f"SELECT id,title,due_at,outcome,method_scope FROM items WHERE status='active' AND {PARENT} ORDER BY due_at IS NULL,due_at,id",()),'ready':('SELECT * FROM ready_action_pool ORDER BY due_at IS NULL,due_at,item_id,id',())}
            specs['overdueUnits']=("SELECT id,day,position,protection FROM plan_units WHERE status='scheduled' AND day<? ORDER BY day,position",(d,))
            out={'revision':self.rev(),'asOf':d,'truncated':{}}
            for k,(q,args) in specs.items():
                rows=self.rows(q+' LIMIT ?',(*args,limit+1));out[k]=rows[:limit];out['truncated'][k]=len(rows)>limit
            public_actions(self,out['ready'])
            return out
        finally:
            if own:self.c.execute('ROLLBACK')
    def context(self,job_id):
        self.c.execute('BEGIN')
        try:
            out=super().context(job_id)
            if out['scene']=='decompose':
                ids=set()
                for r in out['references']:
                    if r['type']=='item':ids.add(r['data']['id'])
                    elif r['type']=='action':ids.add(r['data']['item_id'])
                out['decompositionContexts']=[self.decomposition_context(i) for i in sorted(ids)]
            if out['scene']=='review_learn':
                out['feedback']=self.rows('SELECT f.id,f.decision_id,f.source_input_id FROM decision_feedback f JOIN ai_jobs j ON j.input_id=f.source_input_id WHERE j.id=?',(job_id,))
            if out['scene'] in ('decompose','plan_7days','repair'):
                out.pop('items',None)
                out['actionCandidates']=self.planning_candidates()
                out['scheduledUnits']=self.rows("SELECT * FROM scheduled_action_read WHERE day>=? ORDER BY day,unit_position,member_position LIMIT 501",(self.today(),))
                out['scheduledTruncated']=len(out['scheduledUnits'])>500;out['scheduledUnits']=out['scheduledUnits'][:500]
                out['calendar']=self.rows("SELECT * FROM calendar_events WHERE status!='cancelled' AND julianday(ends_at)>julianday(?) AND julianday(starts_at)<julianday(?, '+7 days') ORDER BY julianday(starts_at) LIMIT 501",(self.today(),self.today()))
                out['calendarTruncated']=len(out['calendar'])>500;out['calendar']=out['calendar'][:500]
            return out
        finally:self.c.execute('ROLLBACK')
    def methods_for_scope(self,scope,limit=50,*,stamp=None):
        """Read tool for a new item before it exists; explicit scope, no fuzzy generalization."""
        if scope is not None:required_text(scope)
        if type(limit) is not int or not 1<=limit<=200:raise ValueError('invalid limit')
        stamp=stamp or now();rows=self.rows("SELECT id,scope,method_key,content,certainty,version FROM personal_knowledge WHERE status='active' AND method_key IS NOT NULL AND scope IN ('all',?) AND (valid_from IS NULL OR julianday(valid_from)<=julianday(?)) AND (valid_until IS NULL OR julianday(valid_until)>julianday(?)) ORDER BY CASE WHEN scope=? THEN 0 ELSE 1 END,CASE certainty WHEN 'user_confirmed' THEN 0 WHEN 'user_stated' THEN 1 ELSE 2 END,method_key,id LIMIT ?",(scope,stamp,stamp,scope,limit+1))
        return {'methods':rows[:limit],'truncated':len(rows)>limit,'scopeMissing':scope is None}
    def decomposition_context(self,item_id,limit=50,*,stamp=None):
        """Exact scope and global methods; no full history. Caller may explicitly select a scope first."""
        if type(limit) is not int or not 1<=limit<=200:raise ValueError('invalid limit')
        own=not self.c.in_transaction
        if own:self.c.execute('BEGIN')
        try:
            i=self.one('items',item_id);m=self.methods_for_scope(i['method_scope'],limit,stamp=stamp);actions=self.rows("SELECT id,title,completion_criterion,estimated_minutes,status FROM actions WHERE item_id=? AND status!='deleted' ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END,updated_at DESC,id LIMIT ?",(item_id,limit+1))
            return {'revision':self.rev(),'item':i,'methods':m['methods'],'actions':actions[:limit],'truncated':{'methods':m['truncated'],'actions':len(actions)>limit},'scopeMissing':m['scopeMissing']}
        finally:
            if own:self.c.execute('ROLLBACK')
    def write_method(self,p,t,base,certainty,reason,input_id=None,feedback_id=None):
        scope,key,content=[required_text(p[k]) for k in ('scope','key','content')];old=self.c.execute("SELECT * FROM personal_knowledge WHERE status='active' AND scope=? AND method_key=?",(scope,key)).fetchone();old=dict(old) if old else None
        if old and certainty=='inferred' and old['certainty']!='inferred':raise ValueError('AI cannot overwrite user-confirmed method; request direct correction')
        if old and old['content']==content and old['certainty']==certainty:return {'knowledgeId':old['id'],'unchanged':True}
        i=old['id'] if old else uid();v=old['version']+1 if old else 1
        if old:self.c.execute('UPDATE personal_knowledge SET content=?,certainty=?,version=?,updated_at=? WHERE id=?',(content,certainty,v,t,i))
        else:self.c.execute("INSERT INTO personal_knowledge(id,kind,scope,method_key,content,certainty,version,updated_at) VALUES(?,'rule',?,?,?,?,?,?)",(i,scope,key,content,certainty,v,t))
        d=self.audit('setMethod',t,base,[{'type':'knowledge','id':i}],None,{'knowledgeId':i,'version':v},reason);r=uid();self.c.execute('INSERT INTO knowledge_revisions(id,knowledge_id,version,changed_at,before_json,after_json,reason,source_input_id,source_decision_id) VALUES(?,?,?,?,?,?,?,?,?)',(r,i,v,t,dump(old) if old else None,dump(self.one('personal_knowledge',i)),reason,input_id,d))
        if feedback_id:self.c.execute("INSERT INTO trace_edges VALUES('knowledge_revision',?,'feedback',?,'used')",(r,feedback_id))
        return {'knowledgeId':i,'version':v}
    def apply_feedback_job(self,job_id,lease_token,changes,reason):
        """Trusted worker supplies semantic interpretation; no-op allowed for one-off feedback."""
        required_text(reason)
        if not isinstance(changes,list) or len(changes)>8:raise ValueError('invalid changes')
        with self.tx():
            t=now();j=self.c.execute('SELECT * FROM ai_jobs WHERE id=?',(job_id,)).fetchone()
            if not j or j['scene']!='review_learn' or j['status']!='running' or j['lease_token']!=lease_token or j['lease_until']<=t:raise Conflict('lease invalid')
            if j['base_revision']!=self.rev():
                self.c.execute("UPDATE ai_jobs SET status='stale',lease_token=NULL,lease_until=NULL,updated_at=? WHERE id=?",(t,job_id));return {'status':'stale','revision':self.rev()}
            f=self.c.execute('SELECT * FROM decision_feedback WHERE source_input_id=?',(j['input_id'],)).fetchone()
            if not f:raise ValueError('feedback evidence required')
            base=self.rev();self.actor='ai'
            try:
                parent=self.audit('learnFeedback',t,base,[{'type':'decision','id':f['decision_id']}],None,{'changes':len(changes)},reason);self.parent=parent
                self.c.execute("INSERT INTO trace_edges VALUES('decision',?,'feedback',?,'used')",(parent,f['id']))
                results=[]
                for p in changes:
                    check_fields(p,['scope','key','content']);results.append(self.write_method(p,t,base,'inferred',reason,j['input_id'],f['id']))
                self.c.execute("UPDATE ai_jobs SET status='succeeded',decision_id=?,lease_token=NULL,lease_until=NULL,updated_at=? WHERE id=?",(parent,t,job_id));self.c.execute('UPDATE raw_inputs SET processed_at=?,related_decision_id=? WHERE id=?',(t,parent,j['input_id']));self.c.execute('UPDATE app_state SET revision=revision+1 WHERE id=1');return {'status':'succeeded','revision':base+1,'results':results}
            finally:self.actor='user';self.parent=None
    def apply_action_job(self,job_id,lease_token,commands,reason,evidence=(),method_version='action-v0.9'):
        """Trusted worker only: all commands commit together, not publicly exposed as HTTP."""
        required_text(reason);required_text(method_version)
        if not isinstance(commands,list) or not 1<=len(commands)<=32:raise ValueError('invalid batch')
        with self.tx():
            t=now();j=self.c.execute('SELECT * FROM ai_jobs WHERE id=?',(job_id,)).fetchone()
            if not j or j['status']!='running' or j['lease_token']!=lease_token or j['lease_until']<=t:raise Conflict('lease invalid')
            if j['base_revision']!=self.rev():
                self.c.execute("UPDATE ai_jobs SET status='stale',lease_token=NULL,lease_until=NULL,updated_at=? WHERE id=?",(t,job_id));return {'status':'stale','revision':self.rev()}
            if j['scene'] not in ('decompose','plan_7days','repair','capture','communicate'):raise ValueError('unsupported scene')
            allowed={'decompose':{'decompose','resume','suspend'},'plan_7days':AI_ALLOWED,'repair':AI_ALLOWED,'capture':{'createItem','decompose','createCalendar','setItemScope'},'communicate':{'createItem','decompose','createCalendar','setItemScope'}}[j['scene']]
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
