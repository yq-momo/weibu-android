"""Deterministic command routing. No model dependency. Single writer transaction."""
from service import Service, Conflict, now, uid, dump, required_text
import datetime as dt, hashlib, json
from zoneinfo import ZoneInfo

DIRECT={'editAction','complete','undoComplete','setTargetIntensity','createItem','createAction','createCalendar','editCalendar','cancelCalendar','setKnowledge','retireKnowledge'}
COMMANDS=sorted(DIRECT|{'capture'})

def check_fields(p, required, optional=()):
    if not isinstance(p,dict) or not set(required)<=p.keys() or set(p)-set(required)-set(optional): raise ValueError('invalid fields')
def minutes(v):
    if type(v) is not int or v<=0: raise ValueError('positive integer minutes required')
    return v

def date_value(v):
    if v is None: return None
    required_text(v); dt.date.fromisoformat(v) if len(v)==10 else dt.datetime.fromisoformat(v);return v

class Business(Service):
    def __init__(self,path):
        super().__init__(path)
        if self.c.execute('pragma user_version').fetchone()[0] not in (7,8,9): raise ValueError('requires v0.7')
    def one(self,table,i):
        r=self.c.execute(f'SELECT * FROM {table} WHERE id=?',(i,)).fetchone()
        if r is None: raise ValueError('object not found: '+table)
        return dict(r)
    def event(self,a,kind,stamp,delta,unit=None,reverse=None):
        i=uid();self.c.execute('INSERT INTO execution_events(id,action_id,unit_id,kind,occurred_at,snapshot_json,reverses_event_id,actor) VALUES(?,?,?,?,?,?,?,?)',(i,a,unit,kind,stamp,dump(delta),reverse,'user'));return i
    def audit(self,kind,stamp,base,refs,before,after,summary=None):
        i=uid();self.c.execute('INSERT INTO decision_log(id,kind,summary,reason,affected_json,status,created_at,scene,input_revision,applied_revision,actor) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(i,'direct_operation',summary or kind,dump({'before':before,'after':after}),dump(refs),'applied',stamp,'direct',base,base+1,'user'));return i
    def command(self,kind,payload,op_id,expected_revision,actor='user'):
        if kind=='capture':return super().command(kind,payload,op_id,expected_revision,actor)
        if actor!='user' or kind not in DIRECT:raise ValueError('unsupported command')
        required_text(op_id)
        if type(expected_revision) is not int or expected_revision<0:raise ValueError('invalid revision')
        fp=hashlib.sha256(dump([kind,payload,expected_revision,actor]).encode()).hexdigest()
        with self.tx():
            prior=self.c.execute('SELECT * FROM command_receipts WHERE op_id=?',(op_id,)).fetchone()
            if prior:
                if prior['request_fingerprint']!=fp:raise Conflict('opId reused with different request')
                return {'revision':prior['committed_revision'],'duplicate':True,'opId':op_id}
            if self.rev()!=expected_revision:raise Conflict('revision changed; refresh and retry')
            stamp=now();result=self._direct(kind,payload,stamp,expected_revision)
            new=expected_revision+1;self.c.execute('UPDATE app_state SET revision=? WHERE id=1',(new,));self.c.execute('INSERT INTO command_receipts VALUES(?,?,?,?,?,?,?)',(op_id,fp,actor,kind,expected_revision,new,stamp))
            return {'revision':new,'opId':op_id,**result}
    def _direct(self,k,p,t,base):
        if k=='editAction':
            check_fields(p,['actionId'],['title','minutes','note','completionCriterion']);a=self.one('actions',p['actionId']); ident=a['id']
            if a['status']!='pending':raise ValueError('only pending actions editable')
            mapping={'title':'title','minutes':'estimated_minutes','note':'note','completionCriterion':'completion_criterion'};v={col:p[key] for key,col in mapping.items() if key in p}
            if not v:raise ValueError('no edit')
            if 'title' in v:required_text(v['title'])
            if 'estimated_minutes' in v and v['estimated_minutes'] is not None:minutes(v['estimated_minutes'])
            if any(x is not None and not isinstance(x,str) for key,x in v.items() if key!='estimated_minutes'):raise ValueError('invalid text')
            self.c.execute('UPDATE actions SET '+','.join(col+'=?' for col in v)+',updated_at=? WHERE id=?',(*v.values(),t,ident));self.event(ident,'edited',t,{'before':{col:a[col] for col in v},'after':v});return {'actionId':ident}
        if k in ('complete','undoComplete'):
            check_fields(p,['actionId']);a=self.one('actions',p['actionId']);ident=a['id']
            unit=self.c.execute("SELECT u.* FROM plan_units u JOIN plan_unit_actions m ON m.unit_id=u.id WHERE m.action_id=? AND u.status IN('scheduled','completed') ORDER BY u.created_at DESC,u.id DESC LIMIT 1",(ident,)).fetchone()
            if k=='complete':
                if a['status']!='pending':raise ValueError('action not pending')
                if self.one('items',a['item_id'])['status']!='active':raise ValueError('item not active')
                self.c.execute("UPDATE actions SET status='completed',updated_at=? WHERE id=?",(t,ident));self.event(ident,'completed',t,{'before':'pending','after':'completed','title':a['title']},unit['id'] if unit else None)
                if unit and unit['status']=='scheduled' and not self.c.execute("SELECT 1 FROM plan_unit_actions m JOIN actions a ON a.id=m.action_id WHERE m.unit_id=? AND a.status!='completed'",(unit['id'],)).fetchone(): self.c.execute("UPDATE plan_units SET status='completed',closed_at=?,close_reason='all actions completed' WHERE id=?",(t,unit['id']))
            else:
                if a['status']!='completed':raise ValueError('action not completed')
                prev=self.c.execute("SELECT e.* FROM execution_events e WHERE e.action_id=? AND e.kind='completed' AND NOT EXISTS(SELECT 1 FROM execution_events r WHERE r.reverses_event_id=e.id) ORDER BY e.occurred_at DESC,e.id DESC LIMIT 1",(ident,)).fetchone()
                if not prev:raise ValueError('no reversible completion')
                replace_unit=unit and (unit['status']=='completed' or not self.c.execute('SELECT active FROM plan_unit_actions WHERE unit_id=? AND action_id=?',(unit['id'],ident)).fetchone()[0])
                if replace_unit:
                    # Historical unit stays closed; replacement preserves grouping and completed members.
                    self.c.execute("UPDATE plan_units SET status='returned',closed_at=?,close_reason='completion undone' WHERE id=?",(t,unit['id']))
                self.c.execute("UPDATE actions SET status='pending',updated_at=? WHERE id=?",(t,ident));self.event(ident,'undone',t,{'before':'completed','after':'pending'},prev['unit_id'],prev['id'])
                # A user reversal invalidates a previously confirmed completed item.
                if self.one('items',a['item_id'])['status']=='completed':
                    self.c.execute("UPDATE items SET status='active',updated_at=? WHERE id=?",(t,a['item_id']));self.audit('reopenAfterUndo',t,base,[{'type':'item','id':a['item_id']}],None,None)
                if replace_unit:
                    new=uid();self.c.execute("INSERT INTO plan_units(id,day,title,position,protection,created_at,is_baseline) VALUES(?,?,?,?,?,?,?)",(new,unit['day'],unit['title'],unit['position'],unit['protection'],t,unit['is_baseline']));self.c.execute("INSERT INTO plan_unit_actions(unit_id,action_id,active,member_position) SELECT ?,m.action_id,CASE WHEN a.status='pending' THEN 1 ELSE 0 END,m.member_position FROM plan_unit_actions m JOIN actions a ON a.id=m.action_id WHERE m.unit_id=?",(new,unit['id']));self.c.execute("INSERT INTO trace_edges VALUES('unit',?,'unit',?,'result_of')",(new,unit['id']))
            return {'actionId':ident}
        if k=='setTargetIntensity':
            check_fields(p,['intensity']);v=p['intensity']
            if v not in ('relaxed','balanced','ambitious'):raise ValueError('invalid intensity')
            old=self.c.execute('SELECT target_intensity FROM app_state WHERE id=1').fetchone()[0];self.c.execute('UPDATE app_state SET target_intensity=? WHERE id=1',(v,));self.audit(k,t,base,[],{'intensity':old},{'intensity':v});return {}
        if k=='createItem':
            check_fields(p,['title'],['outcome','dueAt']);i=uid();self.c.execute('INSERT INTO items(id,title,outcome,due_at,created_at,updated_at) VALUES(?,?,?,?,?,?)',(i,required_text(p['title']),p.get('outcome'),date_value(p.get('dueAt')),t,t));self.audit(k,t,base,[{'type':'item','id':i}],None,self.one('items',i));return {'itemId':i}
        if k=='createAction':
            check_fields(p,['itemId','title'],['minutes','note','completionCriterion']);item=self.one('items',p['itemId']);i=uid()
            if item['status']!='active':raise ValueError('item not active')
            self.c.execute('INSERT INTO actions(id,item_id,title,completion_criterion,estimated_minutes,note,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)',(i,item['id'],required_text(p['title']),p.get('completionCriterion'),minutes(p['minutes']) if p.get('minutes') is not None else None,p.get('note'),t,t));self.audit(k,t,base,[{'type':'item','id':item['id']},{'type':'action','id':i}],None,self.one('actions',i));return {'actionId':i}
        if k in ('createCalendar','editCalendar','cancelCalendar'):
            if k=='createCalendar':check_fields(p,['title','startsAt','endsAt','timezone']);i=uid();old=None
            else:
                check_fields(p,['calendarId'],['title','startsAt','endsAt','timezone'] if k=='editCalendar' else []);i=p['calendarId'];old=self.one('calendar_events',i)
            if k=='cancelCalendar':self.c.execute("UPDATE calendar_events SET status='cancelled' WHERE id=?",(i,))
            else:
                fields={'title':p.get('title',old['title'] if old else None),'starts_at':p.get('startsAt',old['starts_at'] if old else None),'ends_at':p.get('endsAt',old['ends_at'] if old else None),'timezone':p.get('timezone',old['timezone'] if old else None)};required_text(fields['title']);z=ZoneInfo(fields['timezone']);a,b=[dt.datetime.fromisoformat(fields[key]) for key in ('starts_at','ends_at')]
                if a.tzinfo is None or b.tzinfo is None or b<=a:raise ValueError('invalid calendar interval')
                if a.utcoffset()!=a.astimezone(z).utcoffset() or b.utcoffset()!=b.astimezone(z).utcoffset():raise ValueError('timezone offset mismatch')
                if old:self.c.execute('UPDATE calendar_events SET title=?,starts_at=?,ends_at=?,timezone=? WHERE id=?',(*fields.values(),i))
                else:self.c.execute('INSERT INTO calendar_events(id,title,starts_at,ends_at,timezone) VALUES(?,?,?,?,?)',(i,*fields.values()))
            self.audit(k,t,base,[{'type':'calendar','id':i}],old,self.one('calendar_events',i));return {'calendarId':i}
        if k in ('setKnowledge','retireKnowledge'):
            if k=='setKnowledge':check_fields(p,['content'],['knowledgeId','kind','scope','validUntil']);i=p.get('knowledgeId') or uid();old=self.one('personal_knowledge',i) if 'knowledgeId' in p else None
            else:check_fields(p,['knowledgeId']);i=p['knowledgeId'];old=self.one('personal_knowledge',i)
            version=old['version']+1 if old else 1
            if k=='retireKnowledge':self.c.execute("UPDATE personal_knowledge SET status='inactive',version=?,updated_at=? WHERE id=?",(version,t,i))
            else:
                v=(p.get('kind',old['kind'] if old else 'rule'),required_text(p['content']),p.get('scope',old['scope'] if old else 'all'),date_value(p.get('validUntil',old['valid_until'] if old else None)),version,t)
                if old:self.c.execute("UPDATE personal_knowledge SET kind=?,content=?,scope=?,valid_until=?,version=?,updated_at=?,certainty='user_stated',status='active' WHERE id=?",(*v,i))
                else:self.c.execute("INSERT INTO personal_knowledge(id,kind,content,scope,valid_until,version,updated_at,certainty) VALUES(?,?,?,?,?,?,?,'user_stated')",(i,*v))
            after=self.one('personal_knowledge',i);d=self.audit(k,t,base,[{'type':'knowledge','id':i}],None,{'knowledgeId':i,'version':version});self.c.execute('INSERT INTO knowledge_revisions(id,knowledge_id,version,changed_at,before_json,after_json,reason,source_decision_id) VALUES(?,?,?,?,?,?,?,?)',(uid(),i,version,t,dump(old) if old else None,dump(after),'用户直接修改',d));return {'knowledgeId':i}
        raise ValueError('unsupported command')
    def state(self, include_history=True):
        """R29 projection; no fixtures and no invented historical data."""
        own=not self.c.in_transaction
        if own:self.c.execute('BEGIN')
        try:
            app=dict(self.c.execute('SELECT * FROM app_state WHERE id=1').fetchone());tz=ZoneInfo(app['timezone'] or 'Asia/Shanghai');today=dt.datetime.now(tz).date();end=today+dt.timedelta(days=6);start=today.isoformat();last=end.isoformat()
            version=self.c.execute('PRAGMA user_version').fetchone()[0];v8=version>=8
            tasks=self.rows("SELECT id,title,status,due_at,outcome"+(',review_after,hold_reason,hold_kind' if version==8 else ',hold_reason,hold_kind,method_scope' if version>=9 else '')+" FROM items WHERE status!='deleted' ORDER BY id")
            actions=self.rows("SELECT id,item_id AS itemId,title,status,estimated_minutes AS minutes,note,completion_criterion AS completionCriterion FROM actions WHERE status!='deleted' ORDER BY id")
            plans=[]
            for p in self.rows("SELECT * FROM day_plans WHERE day BETWEEN ? AND ? OR (day>? AND EXISTS(SELECT 1 FROM plan_units u WHERE u.day=day_plans.day AND u.status IN ('scheduled','completed'))) OR (day<? AND EXISTS(SELECT 1 FROM plan_units u WHERE u.day=day_plans.day AND u.status='scheduled')) ORDER BY day",(start,last,last,start)):
                units=[];baseline=[];prefix=True
                for u in self.rows("SELECT * FROM plan_units WHERE day=? AND status IN('scheduled','completed') ORDER BY position",(p['day'],)):
                    ids=[r['action_id'] for r in self.rows('SELECT action_id FROM plan_unit_actions WHERE unit_id=? ORDER BY member_position IS NULL,member_position,action_id',(u['id'],))]
                    units.append({'id':u['id'],'actionIds':ids});prefix=prefix and u['is_baseline']==1
                    if prefix:baseline.extend(ids)
                plans.append({'date':p['day'],'units':units,'baselineActionIds':baseline})
            directions=self.rows("SELECT id,day AS date,intended_outcome AS text,item_id AS itemId FROM day_directions WHERE status='active' AND day BETWEEN ? AND ?",(start,last));schedules=[]
            for e in self.rows("SELECT * FROM calendar_events WHERE status!='cancelled' AND julianday(starts_at)<julianday(?) AND julianday(ends_at)>julianday(?)",(dt.datetime.combine(end+dt.timedelta(days=1),dt.time.min,tz).isoformat(),dt.datetime.combine(today,dt.time.min,tz).isoformat())):
                a,b=[dt.datetime.fromisoformat(e[k]).astimezone(tz) for k in ('starts_at','ends_at')]
                for n in range(7):
                    d=today+dt.timedelta(days=n);lo=dt.datetime.combine(d,dt.time.min,tz);hi=lo+dt.timedelta(days=1)
                    if a<hi and b>lo:schedules.append({'id':e['id'],'date':d.isoformat(),'title':e['title'],'start':max(a,lo).strftime('%H:%M'),'end':('24:00' if b>=hi else b.strftime('%H:%M'))})
            stamp=now();preferences=self.rows("SELECT id,content AS title,certainty AS source FROM personal_knowledge WHERE status='active' AND (valid_from IS NULL OR julianday(valid_from)<=julianday(?)) AND (valid_until IS NULL OR julianday(valid_until)>julianday(?)) ORDER BY id",(stamp,stamp))
            growth,awards,coverage=[],[],{}
            if version==10 and include_history:
                from growth import project_growth
                try:growth,awards,coverage=project_growth(self.c,start,str(tz))
                except (ValueError,TypeError,KeyError):coverage={'complete':False,'reason':'invalid_history'}
            overdue=self.rows("SELECT DISTINCT a.id,u.day AS originalDay,u.id AS unitId FROM plan_units u JOIN plan_unit_actions m ON m.unit_id=u.id JOIN actions a ON a.id=m.action_id WHERE u.day<? AND u.status='scheduled' AND a.status='pending' AND EXISTS(SELECT 1 FROM items i WHERE i.id=a.item_id AND i.status='active') ORDER BY u.day,a.id",(start,))
            return {'revision':app['revision'],'today':start,'targetIntensity':app['target_intensity'] or 'balanced','tasks':tasks,'actions':actions,'plans':plans,'directions':directions,'schedules':schedules,'preferences':preferences,'growthDays':growth,'achievements':awards,'growthCoverage':coverage,'overdueActions':overdue,**({'readyActionIds':[r['id'] for r in self.rows('SELECT id FROM ready_action_pool')]} if v8 else {})}
        finally:
            if own:self.c.execute('ROLLBACK')
