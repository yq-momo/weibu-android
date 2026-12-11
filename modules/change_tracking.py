"""v0.10: one provenance journal for committed business changes.
Persistent SQLite triggers capture values; application supplies trusted operation context.
No model dependency. No replay needed for ordinary reads.
"""
import sqlite3,json
from contextlib import contextmanager
from personalized import ActionBusiness as V9, check_fields
from service import now,uid,dump,required_text

# Stable identifiers and deliberately selected business fields. No transport noise.
TRACKED={
 'items':('item',['id'],['title','outcome','due_at','status','progress','hold_reason','hold_kind','last_reviewed_at','activation_requested_at','source_input_id','details_json','method_scope']),
 'stages':('stage',['id'],['item_id','outcome','target_date','estimated_minutes','status']),
 'actions':('action',['id'],['item_id','stage_id','title','completion_criterion','estimated_minutes','prerequisites','status','note']),
 'day_plans':('day',['day'],['capacity_minutes','baseline_minutes','precision','notes','capacity_basis']),
 'plan_units':('unit',['id'],['day','title','position','protection','status','closed_at','close_reason','is_baseline']),
 'plan_unit_actions':('membership',['unit_id','action_id'],['active','member_position']),
 'day_directions':('direction',['id'],['day','item_id','stage_id','intended_outcome','estimated_minutes','status']),
 'calendar_events':('calendar',['id'],['title','starts_at','ends_at','timezone','status','source','source_input_id','external_id']),
 'personal_knowledge':('knowledge',['id'],['kind','content','scope','certainty','valid_from','valid_until','status','version','method_key']),
 'general_rules':('rule',['id'],['content','scope','version','active']),
 'app_state':('setting',['id'],['target_intensity','timezone']),
}

class TrackedBusiness(V9):
    def __init__(self,path):
        # Bypass V9's exact-version guard, not its business methods.
        from service import Service
        Service.__init__(self,path)
        if self.c.execute('pragma user_version').fetchone()[0]!=10:raise ValueError('requires v0.10')
        self.actor='user';self.parent=None;self._operation=None;self._ctx=None;self._audit_ids=[];self._exec_ids=[]
        self.c.create_function('wb_context',0,self._context_json)
        self.c.create_function('wb_delta',2,self._delta)
    def _context_json(self):
        if self._ctx is None:raise ValueError('tracked write requires business transaction')
        return self._ctx_encoded
    @staticmethod
    def _delta(before,after):
        a,b=json.loads(before),json.loads(after)
        if a is None:return dump({'after':b})
        return dump({'before':{k:a[k] for k in a if a[k]!=b[k]},'after':{k:b[k] for k in b if a[k]!=b[k]}})
    @contextmanager
    def operation(self,actor,kind,reference):
        if self._operation is not None:raise RuntimeError('nested operation')
        self._operation=(actor,kind,reference)
        try:yield
        finally:self._operation=None
    @contextmanager
    def tx(self):
        with super().tx():
            # Untracked runtime operations, e.g. worker claim, do not need an archive entry.
            if not self._operation:
                yield;return
            actor,kind,ref=self._operation
            self._ctx={'tx':uid(),'actor':actor,'command':kind,'reference':ref,'base':self.rev(),'at':now()};self._audit_ids=[];self._exec_ids=[];self._ctx_encoded=dump(self._ctx)
            try:
                yield
                self._finish_trace()
            finally:self._ctx=None;self._audit_ids=[];self._exec_ids=[]
    def command(self,kind,payload,op_id,expected_revision,actor='user'):
        with self.operation(actor,kind,op_id):return super().command(kind,payload,op_id,expected_revision,actor)
    def _require_legacy_job(self,job_id):
        # Older v10 databases may not have the chat extension. A legacy capture
        # can also use scene=communicate. The persisted context identifies chat.
        if not self.c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='chat_context'").fetchone():
            return
        if self.c.execute("SELECT 1 FROM ai_jobs j JOIN chat_context c ON c.input_id=j.input_id WHERE j.id=?",(job_id,)).fetchone():
            raise ValueError('chat jobs must use commit_proposal')
    def apply_capture(self,job_id,lease_token,result,method_version='capture-v0.1'):
        self._require_legacy_job(job_id)
        with self.operation('ai','applyCapture',job_id):return super().apply_capture(job_id,lease_token,result,method_version)
    def apply_action_job(self,job_id,lease_token,commands,reason,evidence=(),method_version='action-v0.10'):
        self._require_legacy_job(job_id)
        with self.operation('ai','applyActionJob',job_id):return super().apply_action_job(job_id,lease_token,commands,reason,evidence,method_version)
    def apply_feedback_job(self,job_id,lease_token,changes,reason):
        with self.operation('ai','applyFeedbackJob',job_id):return super().apply_feedback_job(job_id,lease_token,changes,reason)
    def audit(self,kind,stamp,base,refs,before,after,summary=None):
        # New entries retain action identity / meaning, not a second copy of row deltas.
        i=super().audit(kind,stamp,base,refs,None,None,summary)
        self._audit_ids.append(i);return i
    def event(self,a,kind,stamp,delta,unit=None,reverse=None):
        if kind=='edited':return None # ordinary edits now live in change_log, not execution_events
        i=super().event(a,kind,stamp,delta,unit,reverse);self._exec_ids.append(i);return i
    def _finish_trace(self):
        x=self._ctx;tx=x['tx']
        changes=self.rows('SELECT id,object_kind,object_id FROM change_log WHERE tx_id=? ORDER BY rowid',(tx,))
        if not changes:return
        if self.rev()!=x['base']+1:raise RuntimeError('business changes must advance revision exactly once')
        # Explicit job receipt, never infer causality from timestamps.
        root=None
        if x['actor']=='ai':
            j=self.c.execute('SELECT decision_id FROM ai_jobs WHERE id=?',(x['reference'],)).fetchone();root=j[0] if j else None
        # Attach to the actual decision and execution events from this transaction.
        for ch in changes:
            i,k,obj=ch['id'],ch['object_kind'],ch['object_id']
            for d in set(self._audit_ids+([root] if root else [])):
                if d==root or self.c.execute("SELECT 1 FROM trace_edges WHERE src_kind='decision' AND src_id=? AND dst_kind=? AND dst_id=?",(d,k,obj)).fetchone() or len(self._audit_ids)==1:
                    self.c.execute("INSERT OR IGNORE INTO trace_edges VALUES('change',?,'decision',?,'result_of')",(i,d))
            for e in self._exec_ids:
                if self.c.execute("SELECT 1 FROM trace_edges WHERE src_kind='execution' AND src_id=? AND dst_kind=? AND dst_id=?",(e,k,obj)).fetchone():
                    self.c.execute("INSERT OR IGNORE INTO trace_edges VALUES('change',?,'execution',?,'records')",(i,e))
