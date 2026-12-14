"""An obligation with a date may mean 'on' or 'by'. Only a tap can set a deadline."""
import datetime as dt
import unittest

import test_mind_dialog as ui
from service import uid


class UnassignedDay(unittest.TestCase):
    def setUp(self):
        self.t = ui.DialogueTests()
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)
        self.b = self.t.b
        self.tomorrow = str(dt.date.fromisoformat(self.t.today)+dt.timedelta(days=1))

    def capture(self,text="明天就得核对展签。帮我建任务，先拆一步，不排时间。",*,
                simple=True,due=True,subject="核对展签",conversation="main"):
        text = text.replace("核对展签",subject)
        payload = dict(title=subject,step="抽一张样稿"+subject,doneWhen="已列出差异",
                       reason="查看主要差异",reply="已设置截止日。",mandate="帮我建任务")
        values = {"dueAt":self.tomorrow} if due else {}
        if simple:
            response = ui.base.call("record_task",{**payload,**values})
        else:
            commands = ui.add(subject)
            commands[0]["payload"].update(values)
            response = ui.propose(commands,payload["mandate"],payload["reply"])
        provider = ui.Provider(response)
        row = self.t.send(text,provider,conversationId=conversation)
        return row,provider

    def use(self,source,*,action=None,text=None,conversation="main",marker=None):
        data = source["receipt"]["dateChoice"]
        ctx = {"useDraft":marker or {"kind":"deadline","jobId":source["jobId"]}}
        model = ui.Provider({"content":"不应发送这条请求"})
        row = self.t.send(text or data["draft"],model,conversationId=conversation,context=ctx,
                          refs=[{"type":"action","id":action or data["actionId"]}])
        self.assertFalse(model.calls)
        return row

    def test_commit_only_the_explicit_core_and_use_a_separate_tap(self):
        for n,(simple,due) in enumerate(((True,True),(False,True),(True,False))):
            conv = uid()
            row,p = self.capture(simple=simple,due=due,subject="核对展签"+str(n),conversation=conv)
            self.assertEqual(len(p.calls),1)
            self.assertNotIn("已设置截止日",row["reply"])
            self.assertIn("明天",row["reply"])
            receipt = row["receipt"]
            self.assertEqual(receipt["changes"],["createItem","decompose"])
            card, = receipt["cards"]
            choice = receipt["dateChoice"]
            self.assertEqual(choice["day"],self.tomorrow)
            self.assertEqual(choice["actionId"],card["id"])
            item = self.b.one("actions",card["id"])["item_id"]
            self.assertIsNone(self.b.one("items",item)["due_at"])
            accepted = self.use(row,conversation=conv)
            self.assertEqual(accepted["receipt"]["changes"],["editItem"])
            self.assertEqual(self.b.one("items",item)["due_at"],self.tomorrow)
            self.assertFalse(self.b.live(self.tomorrow))
            self.assertFalse(self.b.live(self.t.today))

    def test_fresh_task_in_conversation_binds_only_current_text_not_old_dates(self):
        self.t.send("旧活动是下周六，先不安排。",ui.propose([]))
        row,_ = self.capture()
        self.assertEqual(row["receipt"]["dateChoice"]["day"],self.tomorrow)
        for title in ("明天前必须核对展签","后天核对展签"):
            row,_ = self.capture("明天就得校对。帮我建任务，不排时间。",subject=title,conversation=uid())
            self.assertFalse(row.get("receipt"),title)
        self.assertEqual(len(self.b.rows("SELECT id FROM items")),1)

    def test_no_silent_change_when_a_proposal_is_wrong(self):
        _,other = self.t.ready("看明细")
        row,_ = self.capture()
        own = row["receipt"]["dateChoice"]["actionId"]
        self.use(row,action=other)
        self.use(row)
        for action in (other,own):
            self.assertIsNone(self.b.one("items",self.b.one("actions",action)["item_id"])["due_at"])
        for n,option in enumerate(("text","business","thread","other","marker")):
            conv = uid()
            row,_ = self.capture(conversation=conv,subject="查旧照片"+str(n))
            if option=="business":
                self.t.command("createItem",title="临时变更")
            if option=="thread":
                self.t.send("先停一下",ui.propose([]),conversationId=conv)
            self.use(row,conversation=uid() if option=="other" else conv,
                     text="把截止改为后天。" if option=="text" else None,
                     marker={"kind":"deadline","jobId":row["jobId"],"day":self.t.today} if option=="marker" else None)
            self.assertFalse(self.b.rows("SELECT id FROM items WHERE due_at IS NOT NULL"),option)

    def test_permission_controls_both_intake_and_subsequent_edit(self):
        self.b.set_permissions(dict(self.b.permissions(),intake="confirm",actions="confirm"),self.b.rev())
        row,p = self.capture()
        self.assertTrue(row["approval"])
        self.assertFalse(self.b.rows("SELECT id FROM items"))
        self.b.resolve_approval(row["jobId"],True,self.b.rev())
        row = ui.history(self.t.db)["messages"][-1]
        self.assertTrue(row["receipt"]["dateChoice"]["confirm"])
        follow = self.use(row)
        self.assertTrue(follow["approval"])
        self.assertFalse(self.b.rows("SELECT id FROM items WHERE due_at IS NOT NULL"))
        self.b.resolve_approval(follow["jobId"],True,self.b.rev())
        self.assertTrue(self.b.rows("SELECT id FROM items WHERE due_at=?",(self.tomorrow,)))
        self.b.set_permissions(dict(self.b.permissions(),intake="auto",actions="deny"),self.b.rev())
        row,_ = self.capture(conversation=uid(),subject="校对地图")
        self.assertNotIn("dateChoice",row["receipt"])
        self.assertIn("明天",row["reply"])

    def test_only_one_unquoted_obligation_without_a_clock(self):
        from mind_time import unresolved_day
        clock = {"inputRecordedAt":"2030-04-07T16:02:00Z","timeZone":"Asia/Shanghai"}
        for text,day in (("周三就得核对","2030-04-10"),("这个星期五务必当面交接","2030-04-12"),
                         ("这星期三必须拿到","2030-04-10"),("下周三要交付","2030-04-17"),
                         ("明天就要交稿","2030-04-09"),("4月15日需要归还","2030-04-15")):
            self.assertEqual(unresolved_day(text,clock)[1],day,text)
        for text in ("明天前台取件","昨天必须还","周三前要核对","周三必须核对，别设截止",
                     "周三必须核对，周四交","如果周三要核对","同事说周三得核对","明天要是下雨",
                     "周三要不要核对","明天就要开会，别提示","要是明天得赶工","明天必须核对，截止还没定",
                     "明天必须核对，上午见","明天可能要去","原来明天一定要交","明天三点要核对",
                     "明天要做，明天也要交付","「周三就得核对」","邮件写着明天必须交","今晚就得确认",
                     "7/63必须看","明天要核对吗？","这周三得去，时间到时再说"):
            self.assertIsNone(unresolved_day(text,clock),text)

    def test_never_discard_explicit_or_conflicting_requirements(self):
        for n,text in enumerate(("明天必须核对，周四再看","如果明天必须去","周三必须带设备，截止未定",
                                 "明天必须核对，别设截止","明天必须核对，今晚先看","后天就得核对",
                                 "明天必须核对，预计15分钟","明天必须核对，下午见")):
            row,p = self.capture(text+"。帮我建任务，不排时间。",conversation=uid(),subject="准备材料"+str(n))
            self.assertFalse(row.get("receipt"),text)
            self.assertFalse(self.b.rows("SELECT id FROM items"),text)
        self.assertFalse(self.b.pending_approvals())


if __name__=="__main__":
    unittest.main()
