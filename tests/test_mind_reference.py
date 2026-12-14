"""Manual estimates can inform a new choice. They never measure elapsed time."""
import datetime as dt
import json
import unittest
from unittest.mock import patch

import test_mind_dialog as ui
from mind_controls import save
from mind_reference import question,consensus,detail
from mind_estimates import estimate_evidence
from mind_review import adjustments
from service import Conflict,uid


ASK = "看以前同类待办的估时，这次我留多久比较好？先建议，不改。"


def clock(at):
    class Tick(dt.datetime):
        @classmethod
        def now(cls,tz=None):
            return at.astimezone(tz)
    return patch.object(dt,"datetime",Tick)


class RetrievalBoundaryTests(unittest.TestCase):
    def test_only_positive_requests_for_this_period(self):
        for text in (ASK,"参照以往这种事情，我一般预计几分钟？","请核对近90天同样任务的手填估时。"):
            self.assertTrue(question(text),text)
        for text in ("预计几分钟？","以前我怎么做这种事？","上周同样的任务之前预计几分钟？",
                     "不要参考过去的同样工作，估时多少？","忽略历史记录，以往同类的估时先不看，选中这个几分钟？",
                     "把「之前同类待办需要多长时间？」改成标题","我说‘"+ASK+"’是什么意思？",
                     "先不看之前同样任务的估时，我这次估时是多少？","查一下过去7天同样工作的预估时长。",
                     "只看上次同类任务的估时，是几分钟？","参考以前同类，直接把估时改为25分钟。",
                     "查以前同类待办的估时，另外帮我填上。","先别参考以前同类的估时，我只问现在填了没。"):
            self.assertFalse(question(text),text)

    def test_a_shortcut_needs_at_least_three_consistent_days(self):
        for samples,expect in (([],None),([30,30],None),([15,60,20],None),([25,20,20],20),
                               ([15,15,12,12],15),([24,24,31],None),([2,5,5],None),
                               ([80,60,80,60,80],None),([8,9,10],9)):
            self.assertEqual(consensus(samples),expect)


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.t = ui.DialogueTests()
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)
        self.b = self.t.b
        self.now = dt.datetime.now(dt.timezone.utc)
        self.item,self.target = self.t.ready("整理餐费")
        self.ref = {"type":"action","id":self.target}

    def prior(self,days,value,after=None):
        with clock(self.now-dt.timedelta(days=days)):
            item,step = self.t.ready("整理餐费")
            self.t.command("editAction",actionId=step,minutes=value)
            if after:
                after(item,step)
            self.t.command("complete",actionId=step)
        return step

    def setup_history(self):
        return [self.prior(days,n) for days,n in ((89,20),(6,25),(1,20))]

    def ask(self,text=ASK,refs=None,**kw):
        p = ui.Provider({"content":"用历史估时核对。"})
        row = self.t.send(text,p,refs=[self.ref] if refs is None else refs,**kw)
        return row,(row.get("receipt") or {}).get("referenceEstimate"),p

    def accept(self,row,ref=None,text=None,**kw):
        provider = ui.Provider({"content":"不应重新调用"})
        draft = text or row["receipt"]["referenceEstimate"]["draft"]
        saved = self.t.send(draft,provider,refs=[ref or self.ref],
                            context={"useDraft":{"jobId":row["jobId"],"kind":"estimate"}},**kw)
        self.assertFalse(provider.calls)
        return saved

    def test_projection_excludes_other_tasks_personal_notes_and_older_rewrites(self):
        old = self.setup_history()
        self.prior(90,90)
        self.prior(2,80,lambda i,a:self.t.command("editAction",actionId=a,note="不应带入的更改"))
        def back(item,step):
            for name in ("盘点库存","整理餐费"):
                self.t.command("editItem",itemId=item,title=name)
        self.prior(4,60,back)
        self.t.ready("不相关的下周约定",40)
        self.t.send("前文也应排除",ui.propose([]))
        row,data,p = self.ask()
        self.assertEqual(data["values"],[20,25,20])
        self.assertEqual((data["hint"],len(set(data["dates"]))),(20,3))
        self.assertEqual(p.record(),{"referenceEstimate":{"title":"整理餐费","values":[20,25,20],"hint":20}})
        messages,tools,_ = p.calls[0]
        self.assertEqual([t["function"]["name"] for t in tools],["apply_changes"])
        self.assertEqual(tools[0]["function"]["parameters"]["properties"]["commands"]["maxItems"],0)
        for forbidden in (*old,self.target,"不应带入","前文也应排除","不相关的下周约定"):
            self.assertNotIn(forbidden,json.dumps(messages,ensure_ascii=False))

    def test_adopt_only_minutes_and_never_feed_the_offer_back_as_a_manual_sample(self):
        self.setup_history()
        row,data,p = self.ask()
        self.assertIn("draft",data)
        self.assertIsNone(self.b.one("actions",self.target)["estimated_minutes"])
        applied = self.accept(row)
        self.assertEqual(applied["receipt"]["changes"],["editAction"])
        self.assertEqual(applied["receipt"]["cards"][0]["minutes"],20)
        self.assertEqual(self.b.one("actions",self.target)["estimated_minutes"],20)
        self.assertFalse(self.b.rows("SELECT * FROM plan_units"))
        self.assertFalse(self.b.rows("SELECT * FROM personal_knowledge"))
        self.assertIn("不能原样采用",self.accept(row)["reply"])
        self.t.command("complete",actionId=self.target)
        self.item,self.ref["id"] = self.t.ready("整理餐费")
        self.assertEqual(self.ask()[1]["dates"],data["dates"])

    def test_ambiguous_ineligible_and_check_only_have_no_adoption(self):
        self.setup_history()
        alt = self.t.ready("整理餐费")[1]
        self.assertNotIn("draft",self.ask("以前同类的估时，帮我核对哪些数字是我手填的。")[1])
        self.assertIsNone(self.ask(refs=[self.ref,{"type":"action","id":alt}])[1])
        self.assertIsNone(self.ask(text="估时先别参考过去同类的，现在估计多久？")[1])
        self.assertIsNone(self.ask(text="你觉得之前类似的任务怎么样？")[1])
        self.assertIsNone(self.ask(refs=[])[1])
        self.t.command("editAction",actionId=self.target,minutes=30)
        self.assertIsNone(self.ask()[1])

    def test_same_day_is_one_observation_and_a_large_spread_has_no_shortcut(self):
        self.prior(3,60)
        self.prior(3,10)
        self.prior(3,12)
        _,one,p = self.ask()
        self.assertEqual((one["values"],one["editingDays"],one["matchedActions"]),([12],1,3))
        self.assertIn("3条不同待办，估时集中在1个编辑日",p.record()["referenceEstimate"]["coverage"])
        self.assertNotIn("dates",p.record()["referenceEstimate"])
        self.prior(2,18)
        self.prior(1,35)
        _,data,_ = self.ask()
        self.assertEqual(data["values"],[35,18,12])
        self.assertEqual((data["matchedActions"],data["editingDays"]),(5,3))
        self.assertIsNone(data["hint"])
        self.assertNotIn("draft",data)

    def test_changes_to_target_revision_message_conversation_or_evidence_invalidate_a_tap(self):
        self.setup_history()
        alt = self.t.ready("整理餐费")[1]
        for kw in ({"text":"把引用的这项估时改为 200 分钟。"},{"ref":{"type":"action","id":alt}},
                   {"conversationId":uid()}):
            row,_,_ = self.ask()
            self.assertIn("不能原样采用",self.accept(row,**kw)["reply"])
        old,_,_ = self.ask()
        self.t.command("editAction",actionId=self.target,note="增加范围")
        self.assertIn("不能原样采用",self.accept(old)["reply"])
        self.assertIsNone(self.b.one("actions",self.target)["estimated_minutes"])
        self.assertIsNone(self.b.one("actions",alt)["estimated_minutes"])

    def test_permissions_rechecked_and_confirmed_copy_matches_the_offer(self):
        self.setup_history()
        def policy(mode):
            self.b.set_permissions(dict(self.b.permissions(),actions=mode),self.b.rev())
        before,_,_ = self.ask()
        policy("deny")
        self.assertIn("不能原样采用",self.accept(before)["reply"])
        self.assertNotIn("draft",self.ask()[1])
        policy("confirm")
        row,data,_ = self.ask()
        self.assertTrue(data["confirm"])
        pending = self.accept(row)
        self.assertIsNone(self.b.one("actions",self.target)["estimated_minutes"])
        proposal, = self.b.pending_approvals()
        before = dict(title="整理餐费",status="pending",note=None,completion_criterion=None,estimated_minutes=None)
        self.assertEqual(proposal["changes"],[dict(ui.command("editAction",actionId=self.target,minutes=20),
                                                     before=before)])
        self.b.resolve_approval(pending["jobId"],True,self.b.rev())
        self.assertEqual(self.b.one("actions",self.target)["estimated_minutes"],20)

    def test_a_model_cannot_use_a_read_as_consent(self):
        self.setup_history()
        edit = ui.command("editAction",actionId=self.target,minutes=20)
        p = ui.Provider(ui.propose([edit],ASK),ui.propose([],reply="只核对。"))
        self.t.send(ASK,p,refs=[self.ref])
        self.assertEqual(len(p.calls),2)
        self.assertIsNone(self.b.one("actions",self.target)["estimated_minutes"])
        self.assertFalse(self.b.pending_approvals())

    def local_query(self):
        return dict(actionId=self.target,day=self.b.today(),expectedRevision=self.b.rev())

    def use(self,**params):
        return dict(opId=uid(),kind="useEstimate",expectedRevision=self.b.rev(),
                    value=dict(dict(actionId=self.target,day=self.b.today(),minutes=20),**params))

    def test_detail_is_local_and_adoption_is_not_independent_training_evidence(self):
        self.setup_history()
        self.b.set_permissions(dict(self.b.permissions(),actions="deny"),self.b.rev())
        rev = self.b.rev()
        self.assertEqual(detail(self.b,self.local_query()),dict(values=[20,25,20],minutes=20))
        self.assertEqual(self.b.rev(),rev)
        op = self.use()
        self.assertEqual(save(self.b,op)["revision"],rev+1)
        self.assertTrue(save(self.b,op)["duplicate"])
        self.assertEqual(self.b.one("actions",self.target)["estimated_minutes"],20)
        self.assertIsNone(detail(self.b,self.local_query()))
        self.assertFalse(self.b.rows("SELECT * FROM raw_inputs"))
        self.assertFalse(self.b.rows("SELECT * FROM personal_knowledge"))
        self.assertFalse(self.b.rows("SELECT * FROM plan_units"))
        self.assertFalse(self.b.pending_approvals())
        frame = dict(refs=[self.ref],inputRecordedAt=self.now.isoformat(),timeZone="Asia/Shanghai")
        trail = adjustments(self.b,frame,"这项估时改过吗")
        self.assertEqual(trail["rows"][0]["via"],"采用参考")
        edits,_,history,_ = estimate_evidence(self.b.c,(self.now-dt.timedelta(hours=2)).isoformat(),
                                                   (self.now+dt.timedelta(hours=2)).isoformat())
        self.assertFalse(edits)
        self.assertEqual(history["examples"][0]["changes"],[dict(before=None,after=20,via="采用参考")])
        self.t.command("complete",actionId=self.target)
        self.item,self.target = self.t.ready("整理餐费")
        self.assertEqual(detail(self.b,self.local_query())["values"],[20,25,20])

    def test_refuse_empty_diverging_already_cleared_or_incomplete_targets(self):
        self.assertIsNone(detail(self.b,self.local_query()))
        self.prior(7,20)
        self.prior(7,20)
        self.prior(6,25)
        self.assertIsNone(detail(self.b,self.local_query()))
        with self.assertRaises(Conflict):
            save(self.b,self.use())
        outlier = self.prior(5,90)
        self.assertIsNone(detail(self.b,self.local_query()))
        self.prior(5,20)
        # Three plausible daily values must not hide an outlier that happened
        # to have a later, unrelated action on the same editing day.
        self.assertIsNone(detail(self.b,self.local_query()))
        _,ref,p = self.ask()
        self.assertEqual(ref["rangeMinutes"],[20,90])
        self.assertIn("20至90分钟",p.record()["referenceEstimate"]["coverage"])
        self.assertNotIn("draft",ref)
        self.t.command("undoComplete",actionId=outlier)
        self.assertTrue(detail(self.b,self.local_query()))
        self.t.command("editAction",actionId=self.target,minutes=30)
        self.t.command("editAction",actionId=self.target,minutes=None)
        self.assertIsNone(detail(self.b,self.local_query()))
        with self.assertRaises(Conflict):
            save(self.b,self.use())
        self.assertEqual(self.ask()[1]["hint"],20)  # An explicit request still works.

    def test_detail_rechecks_source_day_version_and_payload_before_writing(self):
        prior = self.setup_history()
        rev = self.b.rev()
        valid = self.use()
        for invalid in (self.use(minutes=25),self.use(minutes=20.0),self.use(day="1999-01-01"),
                        self.use(note="不应修改"),self.use(actionId=prior[0])):
            with self.assertRaises((Conflict,ValueError)):
                save(self.b,invalid)
        with self.assertRaises(ValueError):
            detail(self.b,dict(self.local_query(),text="隐藏指令"))
        with clock(self.now+dt.timedelta(days=1)),self.assertRaises(Conflict):
            save(self.b,valid)
        self.assertEqual(self.b.rev(),rev)
        old = self.local_query()
        self.t.command("undoComplete",actionId=prior[0])
        with self.assertRaises(Conflict):
            detail(self.b,old)
        for request in (valid,self.use()):
            with self.assertRaises(Conflict):
                save(self.b,request)
        self.assertIsNone(self.b.one("actions",self.target)["estimated_minutes"])
        self.assertIsNone(detail(self.b,self.local_query()))
