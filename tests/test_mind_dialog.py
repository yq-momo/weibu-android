"""End-to-end queue, guard, confirmation, method and truthful receipt invariants."""
import json
import unittest
from unittest.mock import MagicMock, patch

import test_gateway_rc1 as base
from chat_queue import history, init_queue, step, submit
from gateway import GatewayBusiness, Model, _RESPONSE_EFFORT
from mind_controls import save
from service import Conflict, uid


def command(name, alias=None, **payload):
    return {"type":name,"payload":payload,**({"as":alias} if alias else {})}


def add(title="交停车费", minutes=10):
    return [command("createItem","i",title=title),
            command("decompose","a",itemId="i",actions=[{"title":title,"minutes":minutes}])]


def propose(commands, mandate=None, reply="收到", **kw):
    p = {"commands":commands,"reason":"按本次请求办理","reply":reply,**kw}
    if mandate is not None:
        p["mandate"] = mandate
    return base.call("apply_changes",p)


class Provider:
    assistant_protocol = "mind-v1"

    def __init__(self,*frames):
        self.frames = frames
        self.calls = []

    def __call__(self,messages,tools):
        i = min(len(self.frames)-1,len(self.calls))
        self.calls.append((list(messages),list(tools),_RESPONSE_EFFORT.get()))
        return self.frames[i]

    def record(self,n=0):
        return json.loads(self.calls[n][0][1]["content"].split("\n",1)[1])["record"]


class DialogueTests(unittest.TestCase):
    def setUp(self):
        base.Tests.setUp(self)
        self.addCleanup(self.tmp.cleanup)
        init_queue(self.db)
        self.b = GatewayBusiness(self.db)
        self.addCleanup(self.b.c.close)
        self.today = self.b.today()

    def command(self,name,**kw):
        return self.b.command(name,kw,uid(),self.b.rev())

    def setting(self,kind,**kw):
        return save(self.b,{"opId":uid(),"kind":kind,"value":kw,"expectedRevision":self.b.rev()})

    def send(self,text,model,**kw):
        if isinstance(model,dict):
            model = Provider(model)
        req = submit(self.db,dict(text=text,requestId=uid(),**kw))
        self.assertTrue(step(self.db,model))
        return next(m for m in history(self.db)["messages"] if m["jobId"]==req["jobId"])

    def ready(self,title,minutes=None):
        i = self.command("createItem",title=title)["itemId"]
        a = self.command("decompose",itemId=i,actions=[{"title":title,"minutes":minutes}])["actionIds"][0]
        return i,a

    def test_actual_receipt_recalls_last_action_and_keeps_its_old_version(self):
        a = self.send("交停车费",propose(add(),"交停车费",reply=""))
        card, = a["receipt"]["cards"]
        self.assertEqual((card["kind"],card["minutes"]),("action",10))
        edit = command("editAction",actionId=card["id"],minutes=15)
        provider = Provider(propose([edit],"它改成15分钟"))
        b = self.send("它改成15分钟",provider)
        self.assertEqual(provider.record()["previousReceipt"][0]["id"],card["id"])
        self.assertEqual(b["receipt"]["cards"][0]["minutes"],15)
        self.assertEqual(history(self.db)["messages"][0]["receipt"]["cards"],[card])
        other = Provider(propose([]))
        self.send("它是什么？",other,conversationId="other")
        self.assertNotIn("previousReceipt",other.record())

    def test_no_authorization_from_history_or_unknown_id_and_queue_moves_on(self):
        self.send("只是在讨论交停车费",propose([]))
        s = self.send("两种办法呢？",propose(add(),"交停车费"))
        self.assertNotIn("receipt",s)
        self.assertFalse(self.b.rows("SELECT id FROM items"))
        s = self.send("更正",propose([command("editAction",actionId="invented",minutes=1)],"更正"))
        self.assertIn("未修改业务数据",s["reply"])
        self.assertEqual(self.send("交停车费",propose(add(),"交停车费"))["status"],"succeeded")
        self.assertEqual(len(self.b.rows("SELECT id FROM items")),1)

    def test_readonly_works_even_when_model_requests_a_write(self):
        for mode in ("discuss","review"):
            provider = Provider(propose(add(),"交停车费"))
            row = self.send("交停车费",provider,context={"entry":{"type":mode,"kind":"period"}})
            self.assertTrue(provider.record()["readOnly"])
            self.assertEqual(len(provider.calls),1)
            self.assertIn("只读",row["reply"])
            self.assertNotIn("preview_day",[t["function"]["name"] for t in provider.calls[0][1]])
            self.assertIn("未修改业务数据",row["reply"])
        self.assertFalse(self.b.rows("SELECT id FROM items"))

    def test_repair_is_atomic_with_no_hidden_first_attempt(self):
        bad = add()+[command("schedule",day="2020-01-01",actionIds=["a:0"])]
        provider = Provider(propose(bad,"交停车费"),propose(add(),"交停车费"))
        row = self.send("交停车费",provider)
        self.assertEqual(len(provider.calls),2)
        self.assertFalse(json.loads(provider.calls[1][0][-1]["content"])["executed"])
        self.assertEqual(len(row["receipt"]["cards"]),1)
        self.assertEqual(self.b.rows("SELECT title FROM items"),[{"title":"交停车费"}])
        self.assertEqual(len(self.b.rows("SELECT id FROM decision_log WHERE kind='direct_operation' AND summary='createItem' AND actor='ai'")),1)
        self.assertFalse(self.b.rows("SELECT id FROM plan_units"))
        self.assertEqual(len(self.b.rows("SELECT id FROM decision_log WHERE kind='chat_batch'")),1)
        self.assertEqual(len(self.b.rows("SELECT id FROM change_log WHERE object_kind='item' AND mutation='insert'")),1)

    def test_manual_completion_protection_and_denial_are_inviolable(self):
        item,a = self.ready("传照片",15)
        unit = self.command("schedule",day=self.today,actionIds=[a],protection="core")["unitId"]
        for cmd in (command("complete",actionId=a),command("finishItem",itemId=item),
                    command("unschedule",unitId=unit)):
            r = self.send("试试",propose([cmd],"试试"))
            self.assertFalse(r["approval"])
            self.assertNotIn("receipt",r)
        self.assertEqual(self.b.unit(unit)["status"],"scheduled")
        self.assertEqual(self.b.one("actions",a)["status"],"pending")
        self.b.set_permissions({**self.b.permissions(),"planning":"deny"},self.b.rev())
        r = self.send("交停车费",propose(add()+[command("schedule",day=self.today,actionIds=["a:0"])],"交停车费"))
        self.assertIn("禁止",r["reply"])
        self.assertNotIn("receipt",r)
        self.assertEqual(self.b.rows("SELECT title FROM items"),[{"title":"传照片"}])

    def test_offer_is_issued_this_turn_and_overflow_has_no_write(self):
        self.setting("day",day=self.today,capacityMinutes=30,floorCount=0)
        self.ready("打印材料",25)
        self.ready("找参考",None)
        self.assertNotIn("receipt",self.send("安排",propose([],"安排",planId="P99")))
        r = self.send("安排",propose([],"安排",planId="P1"))
        card, = r["receipt"]["cards"]
        self.assertEqual((card["title"],card["baseline"],card["day"]),("打印材料",False,self.today))
        self.assertIn("25",r["receipt"]["facts"][0])
        self.assertNotIn("receipt",self.send("再排",propose([],"再排",planId="P1")))
        self.assertEqual(len(self.b.live(self.today)),1)

    def test_confirm_mixed_write_simulates_all_then_revalidates(self):
        self.setting("day",day=self.today,capacityMinutes=15,floorCount=1)
        schedule = command("schedule",day=self.today,actionIds=["a:0"])
        remember = command("setMethod",scope="跑步",key="准备",content="先热身")
        before = self.b.rows("SELECT id FROM change_log")
        text = "交停车费，并记住跑步要先热身"
        row = self.send(text,propose(add()+[schedule,remember],text))
        self.assertTrue(row["approval"])
        self.assertNotIn("receipt",row)
        self.assertFalse(self.b.rows("SELECT id FROM items"))
        self.assertFalse(self.b.rows("SELECT id FROM personal_knowledge"))
        self.assertEqual(before,self.b.rows("SELECT id FROM change_log"))
        approval, = self.b.pending_approvals()
        self.assertTrue(approval["changes"][2]["payload"]["baseline"])
        self.b.resolve_approval(row["jobId"],True,self.b.rev())
        updated, = history(self.db)["messages"]
        self.assertEqual({c["kind"] for c in updated["receipt"]["cards"]},{"knowledge","action"})
        self.assertEqual(len(self.b.rows("SELECT id FROM items")),1)
        self.assertTrue(self.b.resolve_approval(row["jobId"],True,self.b.rev())["duplicate"])

    def test_unestimated_or_over_budget_cannot_hide_inside_approval(self):
        self.setting("day",day=self.today,capacityMinutes=10,floorCount=1)
        for cost in (None,11):
            schedule = command("schedule",day=self.today,actionIds=["a:0"])
            batch = add(minutes=cost)+[schedule,command("setMethod",scope="跑步",key="要点",content="热身")]
            r = self.send("跑步",propose(batch,"跑步"))
            self.assertFalse(r["approval"])
            self.assertNotIn("receipt",r)
        self.assertFalse(self.b.rows("SELECT id FROM items"))
        self.assertFalse(self.b.pending_approvals())

    def test_current_method_id_and_scope_not_unrelated_content(self):
        k = self.command("setMethod",scope="校对",key="开始",content="先检查专有名词")["knowledgeId"]
        self.command("setMethod",scope="跑步",key="开始",content="先鞋带后热身")
        item = self.command("createItem",title="校对初稿",methodScope="校对")["itemId"]
        plan = command("decompose",itemId=item,actions=[{"title":"检查初稿中人名"}],
                       methodRefs=[{"id":k,"version":1}])
        provider = Provider(propose([plan],"校对初稿"))
        self.send("校对初稿",provider,refs=[{"type":"item","id":item}])
        self.assertNotIn("先鞋带后热身",str(provider.calls))
        self.assertIn("先检查专有名词",str(provider.calls))
        self.assertEqual(self.b.rows("SELECT knowledge_id,version FROM decision_method_uses"),
                         [{"knowledge_id":k,"version":1}])
        self.command("setMethod",scope="校对",key="开始",content="先核日期")
        stale = self.send("校对初稿",propose([plan],"校对初稿"))
        self.assertNotIn("receipt",stale)
        self.assertEqual(len(self.b.rows("SELECT id FROM actions")),1)

    def test_old_proposal_cannot_override_new_goal(self):
        row = self.send("记住跑步",propose([command("setMethod",scope="跑步",key="甲",content="放松")],"记住跑步"))
        self.setting("day",day=self.today,capacityMinutes=10,floorCount=1)
        with self.assertRaises(Conflict):
            self.b.resolve_approval(row["jobId"],True,self.b.rev())
        self.b.resolve_approval(row["jobId"],False,self.b.rev())
        self.assertFalse(self.b.rows("SELECT content FROM personal_knowledge"))

    def test_malformed_call_does_not_block_fifo_or_expose_errors(self):
        bad = {"content":None,"tool_calls":[{"id":"a","function":{"name":"preview_day","arguments":"["}}]}
        provider = Provider(bad,propose([]))
        self.assertIn("未修改",self.send("排一下",provider)["reply"])
        self.assertNotIn("Traceback",str(provider.calls))
        for malformed in (["oops"],[{"id":"a","function":42}],{"call":None}):
            r = self.send("问问",{"content":None,"tool_calls":malformed})
            self.assertIn("未修改",r["reply"])
        self.assertEqual(self.send("再问",propose([]))["status"],"succeeded")

    def test_choices_are_drafts_not_commands(self):
        r = self.send("还没想好",propose([],choices=["先留想法","先留想法","<b>拆一步</b>"]))
        self.assertEqual(r["receipt"]["choices"],["先留想法","<b>拆一步</b>"])
        self.assertFalse(self.b.rows("SELECT id FROM items"))

    def test_clocks_and_preferences_do_not_leak_between_requests(self):
        for value,expected in (("adaptive","medium"),("light","low"),("deep","high"),("classic",None)):
            self.setting("assistant",effort=value,voice="brief")
            provider = Provider(propose([]))
            self.send("聊聊",provider)
            self.assertEqual(provider.calls[0][2],expected)
            self.assertIsNone(_RESPONSE_EFFORT.get())
            names = [t["function"]["name"] for t in provider.calls[0][1]]
            self.assertEqual("preview_day" in names,expected is not None)

    def test_chat_completions_wire_uses_effort_only_when_compatible(self):
        for host,model,expected in (("api.openai.com","gpt-5.6-luna","medium"),
                                    ("api.openai.com","legacy",None),
                                    ("example.invalid","gpt-5.6-luna",None)):
            opener = MagicMock()
            opener.open.return_value.__enter__.return_value.read.return_value = json.dumps(
                {"choices":[{"message":propose([])}]}).encode()
            with patch("gateway.urllib.request.build_opener",return_value=opener):
                self.send("讨论",Model("https://"+host+"/v1/chat/completions",model,"synthetic"))
            payload = json.loads(opener.open.call_args.args[0].data)
            self.assertEqual(payload.get("reasoning_effort"),expected)
            self.assertEqual(payload["tool_choice"],"auto")
            self.assertIsNone(_RESPONSE_EFFORT.get())

    def test_suggestion_has_no_write_until_current_turn_accepts_exact_version(self):
        a = self.ready("对比星期三的车票",15)[1]
        self.setting("day",day=self.today,capacityMinutes=20,floorCount=1)
        provider = Provider(propose([],suggestPlanId="P1"))
        preview = self.send("今天试排看看，先别改",provider,context={"entry":{"type":"discuss"}})
        receipt = preview["receipt"]
        self.assertTrue(receipt["view"])
        self.assertEqual(receipt["suggestion"]["revision"],self.b.rev())
        self.assertEqual(receipt["cards"][0]["id"],a)
        self.assertIsNone(receipt["cards"][0]["day"])
        self.assertFalse(self.b.live(self.today))
        consent = Provider(propose([],"就按这份排",planId="previous"))
        self.send("就按这份排",consent,refs=[{"type":"action","id":a}])
        self.assertEqual(consent.record()["previousSuggestion"]["orderedIds"],[a])
        self.assertNotIn("previousReceipt",consent.record())
        live, = self.b.live(self.today)
        self.assertTrue(live["is_baseline"])
        self.assertEqual(self.b.unit(live["id"])["members"][0]["action_id"],a)

    def test_changed_capacity_invalidates_earlier_suggestion(self):
        self.ready("试乘",10)
        self.send("今天试排",propose([],suggestPlanId="P1"))
        self.setting("day",day=self.today,capacityMinutes=0,floorCount=0)
        consent = Provider(propose([],"就按这份排",planId="previous"))
        result = self.send("就按这份排",consent)
        self.assertTrue(consent.record()["previousSuggestion"]["stale"])
        self.assertNotIn("receipt",result)
        self.assertFalse(self.b.live(self.today))

    def test_mention_day_discussion_sees_real_target_and_shows_current_records(self):
        a = self.ready("整理借条",20)[1]
        self.command("schedule",day=self.today,actionIds=[a])
        self.setting("day",day=self.today,capacityMinutes=10,floorCount=0)
        provider = Provider(propose([],showIds=[a]))
        result = self.send("帮我看看这天，先不改",provider,
            context={"entry":{"type":"discuss","kind":"day"}},
            refs=[{"type":"date","id":"day:"+self.today,"date":self.today}])
        self.assertTrue(provider.record()["dayFacts"][0]["knownExceedsConfiguredCapacity"])
        self.assertEqual(provider.record()["references"][0]["data"]["records"][0]["capacity_minutes"],10)
        self.assertNotIn("changes",result["receipt"])
        self.assertTrue(result["receipt"]["view"])
        self.assertEqual(result["receipt"]["cards"][0]["day"],self.today)
        invalid = self.send("再看一眼",propose([],showIds=["not-seen"]))
        self.assertNotIn("receipt",invalid)

    def test_discussion_can_try_the_remaining_budget_but_never_write(self):
        book = self.ready("给旧书店发书单",20)[1]
        self.ready("给书架刷漆",40)
        self.setting("day",day=self.today,capacityMinutes=25,floorCount=1)
        discuss = {"entry":{"type":"discuss","kind":"period"}}
        trial = Provider(propose([],suggestPlanId="P1"))
        row = self.send("今天只能拿出 25 分钟，按我的保底目标试排一下，给我看方案。",trial,context=discuss)
        self.assertIn("preview_day",[t["function"]["name"] for t in trial.calls[0][1]])
        self.assertEqual(trial.record()["optionalPlan"]["steps"][0]["id"],book)
        self.assertEqual([a["id"] for a in row["receipt"]["cards"]],[book])
        self.assertTrue(row["receipt"]["suggestion"]["draft"])
        smaller = base.call("preview_day",{"day":self.today,"availableMinutes":15})
        query = Provider(smaller,propose([],reply="至少要留 20 分钟。"))
        self.send("今天有空的话，15 分钟可以吗？",query,context=discuss)
        self.assertNotIn("optionalPlan",query.record())
        self.assertFalse(json.loads(query.calls[1][0][-1]["content"]).get("steps"))
        requested = Provider(base.call("preview_day",{"day":self.today,"availableMinutes":23}),
                             propose([],"安排",planId="P1"))
        refused = self.send("剩 23 分钟，帮我安排",requested,context=discuss)
        self.assertIn("只读",refused["reply"])
        self.assertFalse(self.b.live(self.today))

    def test_simple_count_reads_local_days_and_completion_snapshot_not_last_title(self):
        a = self.ready("标出关键片段",10)[1]
        self.command("complete",actionId=a)
        no_model = Provider()
        request = {"entry":{"type":"review","kind":"period"}}
        reply = self.send("昨天和今天我做完了几步？只复盘，不要动计划。",no_model,context=request)
        self.assertIn("昨天完成 0 步，今天完成 1 步",reply["reply"])
        self.assertIn("标出关键片段",reply["reply"])
        self.assertEqual(reply["receipt"]["review"]["kept"],1)
        self.assertEqual(reply["receipt"]["local"],"count")
        self.command("undoComplete",actionId=a)
        after = self.send("今天我完成了几项？",no_model)
        self.assertIn("今天完成 0 步",after["reply"])
        self.assertNotIn("标出关键片段",after["reply"])
        self.assertEqual([after["receipt"]["review"][k] for k in ("checks","undos","kept")],[1,1,0])
        self.assertFalse(no_model.calls)
        p = Provider(propose([],reply="只看这件事。"))
        self.send("今天完成了几项？",p,refs=[{"type":"action","id":a}],context=request)
        self.send("今天完成了几项？按项目分一下。",p,context=request)
        self.assertEqual(len(p.calls),2)

    def test_review_separates_clicks_from_still_valid_completions(self):
        a = self.ready("试乘",10)[1]
        for command in ("complete","undoComplete","complete"):
            self.command(command,actionId=a)
        provider = Provider(propose([],reply="看下面的记录。"))
        result = self.send("今天有效几次？",provider,context={"entry":{"type":"review"}})
        review = result["receipt"]["review"]
        self.assertEqual(review["from"],self.today)
        self.assertEqual([review[k] for k in ("checks","undos","kept")],[2,1,1])
        self.assertEqual(provider.record()["periodSummary"],review)
        self.assertNotIn("activeSteps",provider.record())

    def test_quiet_week_skips_inference_and_never_uses_reflections_as_user_feedback(self):
        from reflection_skill import MODE,DISPLAY_TEXT
        p = Provider(base.call("finish_reflection",{"reply":"那份展签还没决定尺寸。"}))
        for _ in range(3):
            result = self.send(DISPLAY_TEXT,p,context={"entry":{"type":MODE}})
            self.assertEqual(result["status"],"succeeded")
            self.assertEqual(len(p.calls),0)
            self.assertIn("没有",result["reply"])
            self.assertFalse(self.b.rows("SELECT * FROM personal_knowledge"))
        self.send("展签用多大合适？",propose([],reply="先量一下柜台。"))
        result = self.send(DISPLAY_TEXT,p,context={"entry":{"type":MODE}})
        self.assertEqual(result["status"],"succeeded")
        self.assertEqual(len(p.calls),1)
        evidence = json.loads(p.calls[0][0][-1]["content"])["firstPages"]
        self.assertEqual([r["text"] for r in evidence["conversation"]["records"]],["展签用多大合适？"])
        self.assertLessEqual(len(evidence["decisions"]["records"]),1)
        self.assertNotIn("这七天还没有",json.dumps(evidence,ensure_ascii=False))

    def test_reflection_only_counts_verified_net_manual_edits_within_same_week(self):
        from reflection_skill import MODE
        from mind_review import revised_estimates
        # A number entered through chat may have been dictated verbatim.
        def enter(title,cost):
            return self.send(f"帮我记待办{title}，{cost}分钟",propose(add(title,cost),title))["receipt"]["cards"][0]["id"]
        def change(a,cost):
            self.command("editAction",actionId=a,minutes=cost)
        a = enter("取书",15)
        change(a,20)
        change(a,30)
        self.command("editAction",actionId=a,title="刚改的标题")
        b = enter("拆包装",20)
        change(b,15)
        c = enter("量书架",10)
        change(c,30)
        change(c,10)
        d = self.ready("另一个手动录入",12)[1]
        change(d,24)
        e = enter("发邀请",15)
        self.send("发邀请改成20分钟",propose([command("editAction",actionId=e,minutes=20)],"改成20分钟"))
        change(e,25)
        p = Provider(base.call("finish_reflection",{"reply":"下次排之前先核对手动调整的估时。"}))
        result = self.send("协作反思",p,context={"entry":{"type":MODE}})
        report = result["receipt"]["review"]["estimateChanges"]
        self.assertEqual(report,json.loads(p.calls[0][0][-1]["content"])["activity"]["estimateChanges"])
        self.assertEqual((report["longer"],report["shorter"],report["limited"]),(1,1,False))
        self.assertCountEqual(report["examples"],[{"atEntry":"取书","original":15,"adjusted":30},
                                                  {"atEntry":"拆包装","original":20,"adjusted":15}])
        self.assertIsNone(revised_estimates(self.b.c,"2020-01-01","2020-01-07"))
        self.assertFalse(self.b.rows("SELECT * FROM personal_knowledge"))
        self.assertFalse(self.b.rows("SELECT * FROM execution_events"))

    def test_reflection_provides_seven_sources_in_one_request_with_real_counts(self):
        from reflection_skill import SOURCES, MODE
        self.setting("assistant",effort="deep",voice="brief")
        a = self.ready("翻阅原稿",15)[1]
        self.command("complete",actionId=a)
        self.command("undoComplete",actionId=a)
        self.send("只聊聊原稿",propose([],reply="先看最费解的那句。"))
        provider = Provider(base.call("finish_reflection",{"reply":"先保留原稿，不用猜测撤销的原因。"}))
        result = self.send("协作反思",provider,context={"entry":{"type":MODE}})
        messages, tools, effort = provider.calls[0]
        self.assertEqual(effort,"high")
        self.assertEqual({t["function"]["name"] for t in tools},{"finish_reflection","read_reflection_evidence"})
        payload = json.loads(messages[-1]["content"])
        self.assertEqual(set(payload["firstPages"]),set(SOURCES))
        self.assertEqual(payload["firstPages"]["conversation"]["records"][0]["text"],"只聊聊原稿")
        self.assertEqual(len(provider.calls),1)
        self.assertEqual(result["receipt"]["review"],payload["activity"])
        self.assertEqual(payload["activity"]["kept"],0)
        self.assertFalse(self.b.rows("SELECT * FROM personal_knowledge"))

    def test_validity_boundary_applies_to_available_scopes(self):
        result = self.command("setMethod",scope="纺织",key="材料",content="保存一片样布")
        with self.b.operation("user","fixtureExpiredMethod",uid()),self.b.tx():
            self.b.c.execute("UPDATE personal_knowledge SET valid_from=NULL,valid_until='1998-01-01' WHERE id=?",
                             (result["knowledgeId"],))
            self.b.c.execute("UPDATE app_state SET revision=revision+1 WHERE id=1")
        provider = Provider(propose([]))
        self.send("纺织方法还有效吗？",provider)
        self.assertNotIn("纺织",provider.record().get("scopesAvailable",[]))
        self.assertNotIn("保存一片样布",str(provider.record()))

    def test_period_hints_have_distinct_calendar_and_rolling_boundaries(self):
        from mind_review import requested_period
        frame = {"timeZone":"Asia/Shanghai","inputRecordedAt":"2030-04-07T17:00:00+00:00"}
        for text,expected in (
            ("今天做完了吗",("2030-04-08","2030-04-08")),
            ("本周",("2030-04-08","2030-04-08")),
            ("最近一周",("2030-04-02","2030-04-08")),
            ("上周",("2030-04-01","2030-04-07")),
            ("上周五",("2030-04-05","2030-04-05")),
            ("最近十四天，不含今天",("2030-03-25","2030-04-07")),
            ("上个月",("2030-03-01","2030-03-31")),
            ("只看昨天，别把今天算进去",("2030-04-07","2030-04-07")),
            ("昨天和今天",("2030-04-07","2030-04-08")),
            ("本月",("2030-04-01","2030-04-08")),
        ):
            with self.subTest(text=text):
                self.assertEqual(tuple(map(str,requested_period(frame,text))),expected)
        self.assertIsNone(requested_period(frame,"上次做了什么"))
        self.assertIsNone(requested_period(frame,"最近400天"))

    def test_real_model_readback_of_unit_and_member_is_one_card(self):
        a = self.ready("归还钥匙",10)[1]
        u = self.command("schedule",day=self.today,actionIds=[a])["unitId"]
        provider = Provider(propose([],showIds=[u,a],reply="今天还钥匙。"))
        result = self.send("今天怎么安排的？",provider)
        self.assertEqual(len(provider.calls),1)
        self.assertIn("今天还钥匙",result["reply"])
        self.assertEqual([c["id"] for c in result["receipt"]["cards"]],[a])
        self.assertEqual(result["receipt"]["total"],1)

    def test_unambiguous_cited_method_inherits_scope_only_for_new_item(self):
        k = self.command("setMethod",scope="踏勘",key="开始",content="先确认能否入场")["knowledgeId"]
        first = command("decompose",itemId="t",actions=[{"title":"确认能否入场"}],
                        methodRefs=[{"id":k,"version":1}])
        new = command("createItem","t",title="踏勘码头")
        frames = Provider(propose([new,first],"按踏勘方法"))
        self.send("按踏勘方法新建踏勘码头",frames)
        self.assertEqual(len(frames.calls),1)
        self.assertEqual(self.b.rows("SELECT method_scope FROM items"),[{"method_scope":"踏勘"}])
        self.assertEqual(self.b.rows("SELECT version FROM decision_method_uses"),[{"version":1}])
        existing = self.command("createItem",title="登记影展")["itemId"]
        first["payload"]["itemId"] = existing
        self.send("按踏勘方法补一步",propose([first],"按踏勘方法"),refs=[{"type":"item","id":existing}])
        self.assertIsNone(self.b.one("items",existing)["method_scope"])
        self.assertFalse(self.b.rows("SELECT id FROM actions WHERE item_id=?",(existing,)))

    def test_legal_command_enum_and_correction_on_a_deferred_idea(self):
        from gateway import WRITE
        saved = self.send("先记想法",propose([command("createItem",title="去公园录鸟声",status="suspended")],
                                             "先记想法"))
        item = saved["receipt"]["cards"][0]["id"]
        steps = command("decompose",itemId=item,actions=[{"title":"手机试录并回听"}])
        frames = Provider(propose([command("resumeItem",itemId=item),steps],"恢复"),
                          propose([command("resume",itemId=item),steps],"恢复"))
        self.send("恢复上个想法，试试手机录音",frames)
        self.assertEqual(len(frames.calls),2)
        final = next(t["function"] for t in frames.calls[0][1] if t["function"]["name"]=="apply_changes")
        enum = final["parameters"]["properties"]["commands"]["items"]["properties"]["type"]["enum"]
        self.assertEqual(set(enum),WRITE)
        self.assertIn("resume",frames.calls[1][0][-1]["content"])
        self.assertEqual(len(self.b.rows("SELECT id FROM actions")),1)

    def test_compact_frame_keeps_readable_high_priority_reference_and_no_hidden_offer(self):
        from mind_dialog import _brief_frame
        value = {"today":self.today,"references":[{"id":f"id{i}","type":"action","data":"x"*1000}
                                                 for i in range(30)],
                 "activeSteps":[{"id":"primary","title":"y"*900}]*24,
                 "personalMethods":[{"methods":[{"content":"z"*900}]*50}]*11,
                 "optionalPlan":{"planId":"P1"}}
        frame = _brief_frame(value)
        self.assertEqual(frame["activeSteps"][0]["id"],"primary")
        self.assertEqual(len(frame["refs"]),30)
        self.assertTrue(frame["moreSteps"])
        self.assertNotIn("optionalPlan",frame)
        self.assertLessEqual(len(json.dumps(frame,ensure_ascii=False,separators=(",",":"))),20000)

    def test_progress_is_exact_scoped_user_evidence_not_completion_or_memory(self):
        item,a = self.ready("和场地方确认日期",10)
        progress = "对方只剩周四有空"
        refs = [{"type":"action","id":a}]
        command1 = command("editItem",itemId=item,progress=progress)
        result = self.send("记一笔，"+progress,propose([command1],"记一笔"),refs=refs)
        self.assertEqual(result["receipt"]["cards"][0]["progress"],progress)
        self.assertEqual(self.b.one("items",item)["progress"],progress)
        self.assertEqual(self.b.one("actions",a)["status"],"pending")
        self.assertFalse(self.b.rows("SELECT * FROM personal_knowledge"))
        other = Provider(propose([]))
        self.send("看看反馈，怎么继续？",other,refs=refs,conversationId="next-week")
        self.assertEqual(other.record()["linkedProgress"][0]["item"]["progress"],progress)
        hallucinated = command("editItem",itemId=item,progress="以后每周四都可以")
        bad = self.send("记一笔，仍在沟通",propose([hallucinated],"记一笔"),refs=refs)
        self.assertFalse(bad["approval"])
        self.assertEqual(self.b.one("items",item)["progress"],progress)
        self.assertEqual(self.b.projection()["tasks"][0]["progress"],progress)
        fix = command("editItem",itemId=item,progress="周四也没空了")
        waiting = self.send("更新进展，周四也没空了",propose([fix],"更新进展"),refs=refs)
        self.assertTrue(waiting["approval"])
        change, = self.b.pending_approvals()[0]["changes"]
        self.assertEqual(change["before"]["progress"],progress)
        self.b.resolve_approval(waiting["jobId"],False,self.b.rev())
        self.assertEqual(self.b.one("items",item)["progress"],progress)
        self.command("editItem",itemId=item,progress=None)
        self.assertIsNone(self.b.one("items",item)["progress"])

    def test_progress_invalidates_only_the_related_feedback_wait(self):
        first = self.command("createItem",title="谈场地")["itemId"]
        second = self.command("createItem",title="借器材")["itemId"]
        task = [command("waitForFeedback",itemId=i,question="对方回复了吗？") for i in (first,second)]
        self.send("等待反馈",propose(task,"等待反馈"),refs=[{"type":"item","id":i} for i in (first,second)])
        states = lambda:{x["id"]:x["status"] for x in self.b.next_decisions()["items"]}
        self.assertEqual(states(),{first:"waiting_feedback",second:"waiting_feedback"})
        self.command("editItem",itemId=first,progress="可以借用两天")
        self.assertEqual(states(),{first:"needs_decision",second:"waiting_feedback"})

    def test_system_traces_targets_and_method_without_generating_evidence_ids(self):
        k = self.command("setMethod",scope="采访",key="联系",content="先问能否录音")["knowledgeId"]
        i = self.command("createItem",title="采访场地负责人",methodScope="采访")["itemId"]
        provider = Provider(propose([command("decompose",itemId=i,actions=[{"title":"联系场地负责人征求录音同意"}],
                                              methodRefs=[{"id":k,"version":1}])],"拆第一步"))
        self.send("拆第一步",provider,refs=[{"type":"item","id":i}])
        final = next(t["function"] for t in provider.calls[0][1] if t["function"]["name"]=="apply_changes")
        self.assertNotIn("evidence",final["parameters"]["properties"])
        recorded = json.loads(self.b.rows("SELECT evidence_json FROM decision_log WHERE kind='chat_batch'")[0]["evidence_json"])
        self.assertEqual(recorded,[{"type":"item","id":i},{"type":"knowledge","id":k}])

    def test_tap_history_does_not_conflate_duration_with_action_evidence(self):
        i,a = self.ready("备份照片",15)
        self.command("complete",actionId=a)
        self.command("undoComplete",actionId=a)
        provider = Provider(propose([],reply="有两次操作，但没有计时。"))
        self.send("我备份照片实际用了多久？",provider)
        record = provider.record()["actionHistory"]
        self.assertEqual([r["kind"] for r in record["taps"]],["undone","completed"])
        self.assertEqual(record["taps"][0]["reverses_event_id"],record["taps"][1]["id"])
        self.assertTrue(record["taps"][1]["reversed"])
        self.assertNotIn("实际用时15",str(record))
        self.assertFalse(record["more"])

    def test_reduction_is_a_proposal_and_goal_release_requires_approval(self):
        a = self.ready("冲洗照片",20)[1]
        x = self.command("schedule",day=self.today,actionIds=[a])["unitId"]
        self.setting("day",day=self.today,capacityMinutes=10,floorCount=1)
        model = Provider(propose([],reply="计划比能安排的时间多了十分钟。"))
        row = self.send("先商量一下",model,context={"entry":{"type":"discuss","kind":"day"}})
        data = row["receipt"]["relief"]
        self.assertEqual(data["releaseMinutes"],20)
        self.assertTrue(data["affectsBaseline"])
        self.assertEqual(data["returnWhole"][0]["actionIds"],[a])
        self.assertEqual(data["revision"],self.b.rev())
        self.assertEqual(self.b.live(self.today)[0]["id"],x)
        release = self.send("把它退回待安排",propose([command("unschedule",unitId=x)],"退回待安排"),
                            refs=[{"type":"action","id":a}])
        self.assertTrue(release["approval"])
        change, = self.b.pending_approvals()[0]["changes"]
        self.assertEqual(change["before"]["userFloor"],1)
        self.assertEqual(change["before"]["actions"][0]["title"],"冲洗照片")
        self.assertEqual(self.b.live(self.today)[0]["id"],x)
        self.b.resolve_approval(release["jobId"],True,self.b.rev())
        self.assertFalse(self.b.live(self.today))
        self.assertEqual(self.b.projection()["mind"]["days"][0]["floorCount"],1)
        self.assertEqual(self.b.one("actions",a)["status"],"pending")

    def test_partial_group_and_protected_work_cannot_make_an_overbooked_day_fit(self):
        a = self.ready("去取快递",12)[1]
        b = self.ready("验货",20)[1]
        c = self.ready("送回样品",15)[1]
        self.command("schedule",day=self.today,actionIds=[a,b])
        self.command("schedule",day=self.today,actionIds=[c],protection="core")
        self.command("complete",actionId=a)
        self.setting("day",day=self.today,capacityMinutes=40,floorCount=0)
        model = Provider(propose([]))
        row = self.send("试算",model,context={"entry":{"type":"discuss","kind":"day"}})
        data = row["receipt"]["relief"]
        self.assertEqual(data["status"],"blocked")
        self.assertEqual(data["fixedMinutes"],35)
        self.assertEqual(data["remainingBudget"],28)
        self.assertEqual(data["unavoidableShortfall"],7)
        later = Provider(propose([]))
        self.send("只剩20分钟，怎么办？",later)
        self.assertEqual(later.record()["reduction"]["remainingBudget"],20)
        self.assertIn("仅当",later.record()["reduction"]["condition"])
        self.assertEqual(len(self.b.live(self.today)),2)

    def test_optional_card_does_not_discard_verified_writes(self):
        a = self.ready("备份",15)[1]
        u = self.command("schedule",day=self.today,actionIds=[a])["unitId"]
        row = self.send("把备份退回待安排",propose([command("unschedule",unitId=u)],"退回待安排",
                                                 showIds=[a]))
        self.assertEqual(row["receipt"]["changes"],["unschedule"])
        self.assertFalse(self.b.live(self.today))

    def test_combined_time_correction_cannot_silently_leave_an_old_deadline(self):
        import datetime as dt
        first = str(dt.date.fromisoformat(self.today)+dt.timedelta(days=3))
        last = str(dt.date.fromisoformat(self.today)+dt.timedelta(days=2))
        i = self.command("createItem",title="归还钥匙",dueAt=first)["itemId"]
        a = self.command("decompose",itemId=i,actions=[{"title":"归还钥匙","minutes":15}])["actionIds"][0]
        wrong = command("editAction",actionId=a,minutes=10)
        due = command("editItem",itemId=i,dueAt=last)
        text = "刚才说错了，是后天前，估时改为十分钟。"
        refs = [{"type":"action","id":a}]
        for incomplete in ([wrong],[due]):
            row = self.send(text,propose(incomplete,text,reply="时间和估时都会更新。"),refs=refs)
            self.assertIn("未修改",row["reply"])
            self.assertEqual(self.b.one("items",i)["due_at"],first)
            self.assertEqual(self.b.one("actions",a)["estimated_minutes"],15)
        provider = Provider(propose([wrong],text),propose([wrong,due],text))
        row = self.send(text,provider,refs=refs)
        self.assertEqual(len(provider.calls),2)
        self.assertIn("截止日",provider.calls[1][0][-1]["content"])
        self.assertEqual(self.b.one("items",i)["due_at"],last)
        self.assertEqual(self.b.one("actions",a)["estimated_minutes"],10)
        self.assertEqual({c["due"] for c in row["receipt"]["cards"]},{last})

    def test_timing_guard_does_not_infer_dates_from_negation_or_a_planned_day(self):
        from mind_time import timing_requirements
        frame = {"timeZone":"Asia/Shanghai","inputRecordedAt":"2030-04-07T17:00:00+00:00"}
        self.assertEqual(timing_requirements("改为周三做，估时改为一刻钟",frame),{"minutes":15})
        self.assertEqual(timing_requirements("周三前的截止别动，只改一下名称",frame),{})
        self.assertEqual(timing_requirements("原来周三截止，改为周四截止",frame),{})
        self.assertEqual(timing_requirements("把截止改为下周三，估时改为半小时",frame),
                         {"itemDueAt":"2030-04-17","minutes":30})

    def test_gap_before_locked_work_does_not_move_it_on_reorder(self):
        ids = [self.ready("行动"+str(i),15)[1] for i in range(4)]
        units = [self.command("schedule",day=self.today,actionIds=[a])["unitId"] for a in ids]
        self.command("complete",actionId=ids[1])
        self.command("unschedule",unitId=units[0])
        self.command("reorderPlan",day=self.today,unitIds=[units[1],units[3],units[2]],baselineCount=0)
        self.assertEqual([(u["id"],u["position"]) for u in self.b.live(self.today)],
                         [(units[1],2),(units[3],3),(units[2],4)])
        with self.assertRaises(ValueError):
            self.command("reorderPlan",day=self.today,unitIds=units[1:][::-1],baselineCount=0)

    def test_capture_is_not_a_rewrite_of_a_similar_existing_action(self):
        item, action = self.ready("去书店预订绘本",10)
        text = "加个新待办，去书店取绘本，预计二十分钟，别动原来的。"
        overwrite = command("editAction",actionId=action,title="去书店取绘本",minutes=20)
        first = Provider(propose([overwrite],text),propose(add("去书店取绘本",20),text))
        row = self.send(text,first)
        self.assertEqual(self.b.one("actions",action)["title"],"去书店预订绘本")
        self.assertEqual(len(first.calls),2)
        self.assertIn("新增",first.calls[1][0][-1]["content"])
        i2,a2 = self.b.rows("SELECT item_id,id FROM actions WHERE id<>?",(action,))[0].values()
        self.assertNotEqual(item,i2)
        self.assertEqual(row["receipt"]["cards"][0]["id"],a2)

    def test_unanchored_edit_needs_review_and_a_wrong_quoted_target_is_blocked(self):
        _,a = self.ready("核对第一版校样",15)
        _,b = self.ready("核对第二版校样",20)
        wrong = command("editAction",actionId=b,minutes=5)
        row = self.send("只把这条改成五分钟",propose([wrong],"改成五分钟"),refs=[{"type":"action","id":a}])
        self.assertIn("未修改",row["reply"])
        self.assertEqual(self.b.one("actions",b)["estimated_minutes"],20)
        row = self.send("把那条改成五分钟",propose([wrong],"改成五分钟"))
        self.assertEqual(row["status"],"retry")
        self.assertEqual(self.b.one("actions",b)["estimated_minutes"],20)
        self.b.resolve_approval(row["jobId"],False,self.b.rev())
        self.assertEqual(self.b.one("actions",a)["estimated_minutes"],15)

    def test_current_utterance_can_forbid_side_effects_despite_a_literal_quote(self):
        _,a = self.ready("核对校样",15)
        edit = command("editAction",actionId=a,minutes=8)
        for text in ("只讨论怎么改成八分钟，先别动。","只是说说，别改计划，也别改行动。"):
            row = self.send(text,propose([edit],text),refs=[{"type":"action","id":a}])
            self.assertIn("未修改",row["reply"])
        self.assertEqual(self.b.one("actions",a)["estimated_minutes"],15)
        self.assertFalse(self.b.pending_approvals())

    def test_explicit_whole_batch_baseline_combines_with_program_offer(self):
        ids = [self.ready(name,time)[1] for name,time in [("检查车票",20),("核对行李",15)]]
        text = "我有三十五分钟，把检查车票、核对行李这两件一起放进今天的保底。"
        provider = Provider(base.call("preview_day",{"day":self.today,"availableMinutes":35,
                                                     "only":ids,"priority":ids,"maxNew":2}),
                            propose([],text,planId="P1"))
        row = self.send(text,provider)
        self.assertEqual([u["is_baseline"] for u in self.b.live(self.today)],[1,1])
        self.assertEqual([c["baseline"] for c in row["receipt"]["cards"]],[True,True])
        self.assertFalse(self.b.rows("SELECT day FROM mind_days"))

    def test_explicit_floor_conflict_does_not_partially_schedule_or_replace_preference(self):
        self.setting("day",day=self.today,capacityMinutes=50,floorCount=1)
        ids = [self.ready("任务"+str(n),10)[1] for n in range(2)]
        text = "要把这两项都列为今天的保底。"
        row = self.send(text,propose([command("schedule",day=self.today,actionIds=[a]) for a in ids],text))
        self.assertIn("未修改",row["reply"])
        self.assertFalse(self.b.live(self.today))
        self.assertEqual(self.b.projection()["mind"]["days"][0]["floorCount"],1)
        from mind_scope import baseline_batch_size
        for prompt in ("不要把这两项都列为保底","两项都安排，第一项保底，第二项进阶","都可以，保底怎么排？","两项都放到明天"):
            self.assertIsNone(baseline_batch_size(prompt))

    def test_earlier_step_requires_same_thread_and_no_intervening_replacement(self):
        card = self.send("交停车费",propose(add(),"交停车费"))["receipt"]["cards"][0]
        self.send("有点麻烦，先讨论",propose([]))
        edit = command("editAction",actionId=card["id"],title="去扫码付款")
        text = "把原来那一步改为去扫码付款"
        row = self.send(text,propose([edit],text))
        self.assertEqual(row["receipt"]["cards"][0]["title"],"去扫码付款")
        other = command("editAction",actionId=card["id"],title="线上支付")
        row = self.send("把原来那一步改为线上支付",propose([other],"改为线上支付"),conversationId="other")
        self.assertTrue(row["approval"])
        self.assertEqual(self.b.one("actions",card["id"])["title"],"去扫码付款")

    def test_duplicate_schedule_and_offer_must_be_the_same_atomic_effect(self):
        _,a = self.ready("给录音标时间",12)
        _,b = self.ready("替照片加注释",13)
        self.setting("day",day=self.today,capacityMinutes=30,floorCount=1)
        refs = [{"type":"action","id":a}]
        text = "把引用的这一条安排到今天"
        actual = command("schedule",day=self.today,actionIds=[a])
        for wrong in [[command("schedule",day=self.today,actionIds=[b])],
                      [command("schedule",day=self.today,actionIds=[a],baseline=False)],
                      [command("schedule",day=self.today,actionIds=[a],baseline=1)],
                      [command("schedule",day=self.today,actionIds=[a],protection="core")],
                      [actual,actual],[actual,command("editAction",actionId=b,minutes=1)]]:
            row = self.send(text,propose(wrong,text,planId="P1"),refs=refs)
            self.assertIn("未修改",row["reply"])
            self.assertFalse(self.b.live(self.today))
        row = self.send(text,propose([actual],text,planId="P1",reply="。"),refs=refs)
        self.assertNotEqual(row["reply"],"。")
        self.assertEqual(len(self.b.live(self.today)),1)
        self.assertEqual(row["receipt"]["changes"],["schedule"])
        self.assertTrue(row["receipt"]["cards"][0]["baseline"])

    def test_a_referenced_empty_day_is_explicit_even_when_there_is_a_suggestion(self):
        self.ready("给杂志封面题字",10)
        self.ready("记录寄送地址",None)
        provider = Provider(propose([]))
        self.send("我明天做什么？",provider)
        data = provider.record()
        target = data["optionalPlan"]["day"]
        actual = next(r for r in data["dayFacts"] if r["day"]==target)
        self.assertEqual(actual["scheduledGroups"],0)
        self.assertEqual(data["optionalPlan"]["withoutEstimate"],["记录寄送地址"])

    def two_days(self):
        import datetime as dt
        tomorrow = str(dt.date.fromisoformat(self.today)+dt.timedelta(days=1))
        self.setting("day",day=self.today,floorCount=0,capacityMinutes=40)
        self.setting("day",day=tomorrow,floorCount=1,capacityMinutes=20)
        for j,n in enumerate([25,15,20]):
            self.ready("作品复核"+str(j),n)
        return tomorrow,base.call("preview_days",{"days":[{"day":self.today},{"day":tomorrow}]})

    def test_multiple_days_first_preview_then_accept_one_atomic_proposal(self):
        tomorrow,preview = self.two_days()
        provider = Provider(preview,propose([],suggestPlanId="W1",reply="两天这样排可以全部放下。"))
        row = self.send("今明两天怎么分配？先给建议",provider,context={"entry":{"type":"discuss"}})
        self.assertEqual(len(provider.calls),2)
        self.assertIn("preview_days",[t["function"]["name"] for t in provider.calls[0][1]])
        self.assertFalse(self.b.rows("SELECT * FROM plan_units"))
        info = row["receipt"]
        groups = info["suggestion"]["days"]
        self.assertEqual([(g["day"],g["count"],g["baseline"]) for g in groups],
                         [(self.today,2,0),(tomorrow,1,1)])
        refs = [{"type":"action","id":c["id"]} for c in info["cards"]]
        self.assertEqual(len(refs),3)
        submitter = Provider(propose([],"按试排",planId="previous"))
        row = self.send("按试排全部安排",submitter,refs=refs)
        self.assertEqual(submitter.record()["previousSuggestion"]["days"],groups)
        self.assertEqual([(c["day"],c["baseline"]) for c in row["receipt"]["cards"]],
                         [(self.today,False),(self.today,False),(tomorrow,True)])
        self.assertEqual([c["id"] for c in row["receipt"]["cards"]],[r["id"] for r in refs])
        self.assertEqual(len(self.b.live(tomorrow)),1)
        self.assertEqual(len(self.b.live(self.today)),2)

    def test_accepting_one_step_cannot_commit_an_entire_multi_day_offer(self):
        tomorrow,preview = self.two_days()
        row = self.send("今明两天试排",Provider(preview,propose([],suggestPlanId="W1")))
        first = row["receipt"]["cards"][0]["id"]
        row = self.send("只排第一个",propose([],"只排第一个",planId="previous"),
                        refs=[{"type":"action","id":first}])
        self.assertIn("未修改",row["reply"])
        self.assertFalse(self.b.live(self.today))
        self.assertFalse(self.b.live(tomorrow))

    def test_joint_scheduling_does_not_bypass_permissions_or_change_on_confirmation(self):
        tomorrow,preview = self.two_days()
        self.b.set_permissions({**self.b.permissions(),"planning":"confirm"},self.b.rev())
        text = "安排今明两天，照各自可用时间放入计划"
        row = self.send(text,Provider(preview,propose([],text,planId="W1")))
        self.assertFalse(self.b.rows("SELECT * FROM plan_units"))
        self.assertEqual(len(self.b.pending_approvals()[0]["changes"]),3)
        self.b.resolve_approval(row["jobId"],True,self.b.rev())
        self.assertEqual([len(self.b.live(d)) for d in (self.today,tomorrow)],[2,1])
        self.assertTrue(self.b.resolve_approval(row["jobId"],True,self.b.rev())["duplicate"])

    def test_uncertain_calendar_cannot_silently_create_an_alternative_task(self):
        text = "后天有场陶艺课，帮我加进日程。上课几点我还没确定，等通知。"
        row = self.send(text,propose(add("核实陶艺课时间"),text))
        self.assertFalse(self.b.rows("SELECT * FROM items"))
        self.assertFalse(self.b.pending_approvals())
        self.assertIn("时间",row["reply"])
        self.assertTrue(row["receipt"]["choices"])
        allowed = "上课几点还没定，暂不加日程，先记个待办核实陶艺课时间"
        self.send(allowed,propose(add("核实陶艺课时间"),allowed))
        self.assertEqual(len(self.b.rows("SELECT * FROM items")),1)

    def test_today_possible_is_not_scheduling_consent(self):
        for text,title in (("帮我加一个今天能做的小行动，试读10页","试读10页"),
                           ("只记个待办，借两本书，不用安排时间","借两本书")):
            steps = add(title)
            plus = steps+[command("schedule",actionIds=["a:0"],day=self.today)]
            provider = Provider(propose(plus,text),propose(steps,text))
            row = self.send(text,provider)
            self.assertFalse(self.b.live(self.today))
            self.assertEqual(len(provider.calls),2)
            self.assertIsNone(row["receipt"]["cards"][0]["day"])

    def test_explain_due_priority_once_and_leave_lengths_on_the_offer(self):
        import datetime as dt
        soon = str(dt.date.fromisoformat(self.today)+dt.timedelta(days=2))
        for title,minutes,due in (("核完展签",30,self.today),("备份照片",15,soon)):
            item,_ = self.ready(title,minutes)
            self.command("editItem",itemId=item,dueAt=due)
        self.setting("day",day=self.today,capacityMinutes=45,floorCount=1)
        verbose = "建议核完展签花30分钟，备份照片15分钟，总共需要45分钟。"
        for answer in (verbose,""):
            row = self.send("今天先做什么比较好？给个建议。",propose([],reply=answer,suggestPlanId="P1"),conversationId=uid())
            self.assertIn("展签",row["reply"])
            self.assertIn("今天",row["reply"])
            self.assertIn("截止",row["reply"])
            self.assertNotIn("分钟",row["reply"])
            self.assertFalse(row["receipt"].get("cardAnswer"))
            self.assertEqual([c["minutes"] for c in row["receipt"]["cards"]],[30,15])
            self.assertFalse(self.b.live(self.today))
        for question in ("今天的安排总共几分钟？","我要是很累，今天先做什么？","请详细解释今天先做什么。"):
            row = self.send(question,propose([],reply=verbose,suggestPlanId="P1"),conversationId=uid())
            self.assertIn(verbose,row["reply"])

    def test_creation_omits_unset_scope_preserves_due_precision_and_confirmed_voice(self):
        import datetime as dt
        self.setting("assistant",voice="warm",effort="adaptive")
        self.assertEqual(self.b.projection()["mind"]["assistant"],{"voice":"warm","effort":"adaptive"})
        tomorrow = str(dt.date.fromisoformat(self.today)+dt.timedelta(days=1))
        for title,text,end in (("取回样书","一刻钟，明天截止",""),("交展签","明晚23:59截止","T23:59:00+08:00")):
            ask = f"帮我记一条待办，{title}，{text}。"
            cmds = add(title,15)
            cmds[0]["payload"].update(methodScope="",dueAt=tomorrow+"T23:59:00+08:00")
            p = Provider(propose(cmds,ask))
            row = self.send(ask,p)
            self.assertEqual(row["receipt"]["cards"][0]["due"],tomorrow+end)
            self.assertIsNone(self.b.c.execute("SELECT method_scope FROM items WHERE title=?",(title,)).fetchone()[0])
            self.assertEqual(p.calls[0][2],"medium")
            self.assertIn("体贴模式",p.calls[0][0][0]["content"])
            self.assertEqual(len(p.calls),1)
        self.assertEqual(len(self.b.rows("SELECT id FROM items")),2)
        self.assertFalse(self.b.rows("SELECT * FROM personal_knowledge"))

    def test_reference_card_tap_is_bound_to_object_date_revision_and_original_choices(self):
        import datetime as dt
        day = (dt.date.fromisoformat(self.today)+dt.timedelta(days=1)).isoformat()
        names = ["核对展签","填写借据","修好唱针"]
        ids = [self.ready(name,15)[1] for name in names]
        for index,a in enumerate(ids):
            self.command("schedule",day=self.today,actionIds=[a],baseline=index==0)
        no_model = Provider()
        for bad in ("otherJob","payload","wrongText","wrongKind","changedSettings","otherThread","extra"):
            prompt = self.send("把那个改到明天。",no_model)
            self.assertIn("哪",prompt["reply"])
            choice = prompt["receipt"]["pickOne"]
            self.assertEqual(choice["day"],day)
            self.assertCountEqual([v["id"] for v in prompt["receipt"]["cards"]],ids)
            more = self.quick_choice(prompt,"pick",[ids[1]])
            if bad=="otherJob":more["context"]["useDraft"]["jobId"]=uid()
            if bad=="payload":more["context"]["useDraft"]["day"]=self.today
            if bad=="wrongText":more["text"]+="再加一条"
            if bad=="wrongKind":more["context"]["useDraft"]["kind"]="swap"
            if bad=="changedSettings":
                self.setting("assistant",effort="adaptive",voice="brief")
            if bad=="otherThread":more["conversationId"]="notes"
            if bad=="extra":more["refs"].append({"type":"action","id":ids[2]})
            result = self.send(**more,model=no_model)
            self.assertFalse(self.b.live(day))
            self.assertEqual(result["status"],"succeeded")
            self.assertIn("不能",result["reply"])
        prompt = self.send("那个挪到明天",no_model)
        follow = self.quick_choice(prompt,"pick",[ids[1]])
        result = self.send(**follow,model=no_model)
        self.assertEqual(result["status"],"succeeded")
        self.assertEqual([x["id"] for x in result["receipt"]["cards"]],[ids[1]])
        self.assertEqual(result["receipt"]["cards"][0]["day"],day)
        self.assertEqual((len(self.b.live(day)),len(self.b.live(self.today))),(1,2))
        self.assertIn("不能",self.send(**follow,model=no_model)["reply"])
        self.assertFalse(no_model.calls)

    @staticmethod
    def quick_choice(row,kind,ids):
        body = row["receipt"]
        text = (body["pickOne"]["draft"] if kind=="pick" else body["suggestion"][kind+"Draft"])
        return dict(text=text,refs=[{"type":"action","id":i} for i in ids],
                    context={"useDraft":{"kind":kind,"jobId":row["jobId"]}})

    def test_tap_can_resolve_a_single_duration_but_not_an_unrelated_action(self):
        a,b = [self.ready(v,30)[1] for v in ("琵琶课","绘本课")]
        other = self.ready("去听音乐会",30)[1]
        for k in (a,b):
            self.command("editAction",actionId=k,title="联系老师")
        ask = "那条联系老师，估时改成十分钟"
        provider = Provider()
        row = self.send(ask,provider)
        self.assertEqual(row["receipt"]["pickOne"]["minutes"],10)
        bad = self.send(**self.quick_choice(row,"pick",[other]),model=provider)
        self.assertIn("不能",bad["reply"])
        row = self.send(ask,provider)
        result = self.send(**self.quick_choice(row,"pick",[b]),model=provider)
        self.assertEqual(result["receipt"]["cards"][0]["id"],b)
        self.assertEqual([self.b.one("actions",i)["estimated_minutes"] for i in (a,b,other)],[30,10,30])
        self.assertFalse(provider.calls)

    def test_pick_cannot_split_a_group_bypass_confirmation_or_repurpose_other_words(self):
        self.b.set_permissions({**self.b.permissions(),"planning":"confirm"},self.b.rev())
        a,b,c,d = [self.ready(title,15)[1] for title in ("寄信","问路","买票","看站台")]
        for group in ([a],[b],[c,d]):
            self.command("schedule",actionIds=group,day=self.today)
        provider = Provider()
        ask = "把那个改到明天"
        row = self.send(ask,provider)
        choice = row["receipt"]["pickOne"]
        self.assertCountEqual(choice["allowed"],[a,b])
        self.assertCountEqual(choice["confirm"],[a,b])
        result = self.send(**self.quick_choice(row,"pick",[c]),model=provider)
        self.assertIn("不能",result["reply"])
        row = self.send(ask,provider)
        pending = self.send(**self.quick_choice(row,"pick",[a]),model=provider)
        self.assertTrue(pending["approval"])
        self.assertEqual(len(self.b.live(self.today)),3)
        self.b.resolve_approval(pending["jobId"],False,self.b.rev())
        self.assertFalse(provider.calls)
        for text in ("如果把那个改到明天，会怎么样？","同事说‘把那个改到明天’，我还没定。",
                     "把那个改到明天？还是算了。","别把那个改到明天。","把那个改到明天，顺便把海报删除"):
            trial = Provider(propose([],reply="我只核对这句话。"))
            answer = self.send(text,trial)
            self.assertTrue(trial.calls)
            self.assertNotIn("pickOne",answer.get("receipt") or {})
        self.assertEqual(len(self.b.live(self.today)),3)

    def test_swap_is_a_fresh_preview_then_first_only_is_a_single_safe_write(self):
        ids = [self.ready(t,m)[1] for t,m in [("给布料编号",15),("画裁片",20)]]
        self.setting("day",day=self.today,floorCount=1,capacityMinutes=35)
        first = self.send("只给建议，今天做什么？",propose([],suggestPlanId="P1"))
        shown = [a["id"] for a in first["receipt"]["cards"]]
        self.assertCountEqual(shown,ids)
        provider = Provider()
        preview = self.send(**self.quick_choice(first,"swap",shown),model=provider)
        self.assertFalse(self.b.live(self.today))
        swapped = [a["id"] for a in preview["receipt"]["cards"]]
        self.assertEqual(swapped,list(reversed(shown)))
        self.assertEqual(preview["receipt"]["suggestion"]["baseline"],1)
        one = self.send(**self.quick_choice(preview,"first",swapped[:1]),model=provider)
        self.assertEqual([v["id"] for v in one["receipt"]["cards"]],swapped[:1])
        self.assertEqual(len(self.b.live(self.today)),1)
        self.assertTrue(one["receipt"]["cards"][0]["baseline"])
        self.assertFalse(provider.calls)

    def test_first_means_first_even_if_client_passes_a_different_card(self):
        for t in ("核对证件","取件"):
            self.ready(t,10)
        for mutation in ("other","all","extra","text"):
            row = self.send("试排今天的事",propose([],suggestPlanId="P1"))
            shown = [a["id"] for a in row["receipt"]["cards"]]
            self.assertEqual(len(shown),2)
            request = self.quick_choice(row,"first",shown[:1])
            if mutation=="other":request["refs"][0]["id"]=shown[1]
            if mutation=="all":request["refs"].append({"type":"action","id":shown[1]})
            if mutation=="extra":request["context"]["useDraft"]["baseline"]=False
            if mutation=="text":request["text"]=row["receipt"]["suggestion"]["draft"]
            answer = self.send(**request,model=Provider())
            self.assertIn("不能",answer["reply"])
            self.assertFalse(self.b.live(self.today))

    @staticmethod
    def accept(row, kind="suggestion"):
        data = row["receipt"][kind]
        ids = ([c["id"] for c in row["receipt"]["cards"]] if kind=="suggestion"
               else [i for u in data["returnWhole"] for i in u["actionIds"]])
        return dict(text=data["draft"],refs=[{"type":"action","id":i} for i in ids],
                    context={"useDraft":{"kind":kind,"jobId":row["jobId"]}})

    def test_window_checked_before_persisting_and_after_acceptance(self):
        import datetime as dt
        day = (dt.date.fromisoformat(self.today)+dt.timedelta(days=1)).isoformat()
        self.command("createCalendar",title="报备",startsAt=day+"T09:15:00+08:00",
                     endsAt=day+"T09:40:00+08:00",timezone="Asia/Shanghai")
        a = self.ready("导出分镜",35)[1]
        b = self.ready("寄出样带",15)[1]
        c = self.ready("通读样稿",50)[1]
        text = "明天我从9点到10点15分有空，帮我按空档试排。"
        for change in ([command("schedule",actionIds=[c],day=day)],
                       [command("createCalendar",title="空档",startsAt=day+"T09:00:00+08:00",
                                endsAt=day+"T10:15:00+08:00",timezone="Asia/Shanghai")]):
            row = self.send(text,propose(change,text))
            self.assertFalse(self.b.live(day))
            self.assertEqual(len(self.b.projection()["schedules"]),1)
        p = Provider(propose([],suggestPlanId="P1"))
        row = self.send(text,p,context={"entry":{"type":"discuss","kind":"day"}})
        self.assertEqual(p.record()["window"]["longestSpans"],["09:40–10:15"])
        self.assertEqual([(x["id"],x["exampleTime"]) for x in row["receipt"]["cards"]],
                         [(b,"09:00–09:15"),(a,"09:40–10:15")])
        self.assertFalse(self.b.live(day))
        adopted = self.send(model=Provider(),**self.accept(row))
        self.assertIn("已按试排",adopted["reply"])
        self.assertEqual([x["exampleTime"] for x in adopted["receipt"]["cards"]],["09:00–09:15","09:40–10:15"])
        self.assertEqual(len(self.b.live(day)),2)
        self.assertEqual(len(self.b.projection()["schedules"]),1)

    def test_local_acceptance_replays_visible_order_without_a_model_or_new_authority(self):
        tomorrow,preview = self.two_days()
        self.b.set_permissions({**self.b.permissions(),"planning":"confirm"},self.b.rev())
        first = self.send("试排今明两天",Provider(preview,propose([],suggestPlanId="W1")))
        request = self.accept(first)
        model = Provider()
        row = self.send(**request,model=model)
        self.assertEqual(model.calls,[])
        self.assertTrue(row["approval"])
        self.assertFalse(self.b.rows("SELECT id FROM plan_units"))
        self.b.resolve_approval(row["jobId"],True,self.b.rev())
        units = self.b.live(self.today)+self.b.live(tomorrow)
        self.assertEqual([x["is_baseline"] for x in units],[False,False,True])
        self.assertEqual([self.b.unit(u["id"])["members"][0]["action_id"] for u in units],
                         [ref["id"] for ref in request["refs"]])
        duplicate = self.send(**request,model=model)
        self.assertIn("未修改",duplicate["reply"])
        self.assertEqual(model.calls,[])
        self.assertEqual(len(self.b.rows("SELECT id FROM plan_units")),3)

    def test_draft_is_not_a_capability_on_text_reference_origin_or_date_changes(self):
        self.ready("校对地址",10)
        self.ready("写明邮编",15)
        model = Provider()
        for change in ("refs","order","origin","text","day","entry","conversation","stale","scope"):
            with self.subTest(change=change):
                row = self.send("今天怎么排",propose([],suggestPlanId="P1"))
                req = self.accept(row)
                self.assertEqual(len(req["refs"]),2)
                if change=="refs":req["refs"].pop()
                if change=="order":req["refs"].reverse()
                if change=="origin":req["context"]["useDraft"]["jobId"]=uid()
                if change=="text":req["text"]+="只要第一件。"
                if change=="entry":req["context"]["entry"]={"type":"discuss"}
                if change=="conversation":req["conversationId"]="other"
                if change=="day":
                    self.b.c.execute("UPDATE ai_jobs SET updated_at=datetime(updated_at,'-3 hours')||'+00:00' WHERE id=?",
                                     (row["jobId"],))
                if change=="stale":
                    self.setting("day",day=self.today,capacityMinutes=35,floorCount=0)
                if change=="scope":
                    req["context"]["useDraft"]["commands"]=[command("suspend",itemId=req["refs"][0]["id"])]
                result = self.send(**req,model=model)
                self.assertIn("未修改",result["reply"])
                self.assertFalse(self.b.live(self.today))
                self.assertFalse(self.b.pending_approvals())
                self.assertEqual(model.calls,[])

    def test_whole_reduction_draft_respects_user_baseline_and_all_members(self):
        steps = [self.ready("图册"+str(j),15)[1] for j in range(2)]
        self.command("schedule",day=self.today,actionIds=steps,baseline=True)
        self.setting("day",day=self.today,capacityMinutes=10,floorCount=1)
        result = self.send("今天计划减量",propose([]),context={"entry":{"type":"discuss","kind":"day"}})
        req = self.accept(result,"relief")
        model = Provider()
        pending = self.send(**req,model=model)
        self.assertEqual(model.calls,[])
        self.assertTrue(pending["approval"])
        self.assertEqual(len(self.b.live(self.today)),1)
        self.assertEqual(len(self.b.pending_approvals()[0]["changes"][0]["before"]["actions"]),2)
        self.b.resolve_approval(pending["jobId"],True,self.b.rev())
        self.assertFalse(self.b.live(self.today))
        self.assertTrue(all(self.b.one("actions",a)["status"]=="pending" for a in steps))

    def test_tight_deadline_omission_is_surfaced_even_with_an_empty_caption(self):
        import datetime as dt
        tomorrow = str(dt.date.fromisoformat(self.today)+dt.timedelta(days=1))
        for subject,n,deadline in [("回信",15,self.today),("唱片整理",20,tomorrow)]:
            i = self.command("createItem",title=subject,dueAt=deadline)["itemId"]
            self.command("decompose",itemId=i,actions=[{"title":subject,"minutes":n}])
        preview = base.call("preview_days",{"days":[{"day":self.today,"availableMinutes":10},
                            {"day":tomorrow,"availableMinutes":20}]})
        text = "今明两天直接安排，放不下的告诉我"
        submit = Provider(preview,propose([],text,reply="",planId="W1"))
        result = self.send(text,submit)
        self.assertIn("回信",result["reply"])
        self.assertIn("未排下",result["reply"])
        self.assertEqual(result["receipt"]["cards"][0]["title"],"唱片整理")
        self.assertEqual(len(self.b.live(tomorrow)),1)
        self.assertFalse(self.b.live(self.today))

    def test_personal_rule_requires_approval_has_typed_source_and_real_expiry(self):
        text = "记住这条短期安排，去排练室先到前台签到，限到下周"
        import datetime as dt
        expiry = (dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=6)).isoformat(timespec="seconds")
        rule = command("setKnowledge",scope="排练室",kind="context",content="先到前台签到",validUntil=expiry)
        row = self.send(text,propose([rule],text))
        self.assertTrue(row["approval"])
        self.assertEqual(self.b.projection()["preferences"],[])
        self.b.resolve_approval(row["jobId"],True,self.b.rev())
        pref, = self.b.projection()["preferences"]
        self.assertEqual((pref["source"],pref["scope"],pref["validUntil"],pref["version"]),
                         ("user_confirmed","排练室",expiry,1))
        record, = self.b.rows("SELECT * FROM knowledge_revisions")
        self.assertEqual(record["source_input_id"],self.b.chat_job(row["jobId"])["input_id"])
        self.assertEqual(json.loads(record["after_json"])["certainty"],"user_confirmed")
        self.assertNotIn("直接修改",record["reason"])
        q = Provider(propose([],showIds=[pref["id"]]))
        answer = self.send("排练室要先做什么？",q,conversationId="elsewhere")
        self.assertIn("先到前台签到",str(q.record()["scopedKnowledge"]))
        self.assertEqual(answer["receipt"]["cards"][0]["validUntil"],expiry)
        self.assertEqual(answer["receipt"]["cards"][0]["kind"],"knowledge")
        q = Provider(propose([]))
        self.send("去咖啡馆有什么要注意的？",q,conversationId="third")
        self.assertNotIn("先到前台签到",str(q.calls))

    def test_literal_scope_beyond_first_hundred_and_exact_historical_method_readback(self):
        for i in range(102):
            self.command("setMethod",scope="A%03d"%i,key="入门",content="无关方法"+str(i))
        k = self.command("setMethod",scope="调研",key="起手",content="先列一个反例")["knowledgeId"]
        self.command("setKnowledge",scope="调研",kind="context",content="失效的规则",
                     validUntil="2000-01-01T00:00:00+08:00")
        text = "帮我拆调研的第一步"
        actions = add("找一个和假设冲突的例子")
        actions[1]["payload"]["methodRefs"] = [{"id":k,"version":1}]
        test = Provider(propose(actions,text))
        row = self.send(text,test)
        self.assertNotIn("无关方法",str(test.calls))
        self.assertNotIn("失效的规则",str(test.calls))
        self.assertIn("先列一个反例",str(test.calls))
        method, = row["receipt"]["methods"]
        self.assertEqual((method["title"],method["scope"],method["version"],method["source"]),
                         ("先列一个反例","调研",1,"user_stated"))
        self.command("setMethod",scope="调研",key="起手",content="先看两张问卷")
        same = history(self.db)["messages"][0]["receipt"]
        self.assertEqual(same["methods"],[method])
        self.assertEqual(self.b.one("personal_knowledge",k)["version"],2)
        self.assertNotIn("先看两张问卷",str(same))

    def test_prohibited_memory_is_not_proposed_even_with_an_exact_user_quote(self):
        for text in ("我今天想安静，不要记住。","只这一次，别把这个记成长期习惯。","今天累，不用更新我的偏好。"):
            with self.subTest(text=text):
                p = Provider(propose([command("setKnowledge",content="偏爱安静")],text),
                             propose([],reply="先给今天留点空。"))
                row = self.send(text,p)
                self.assertFalse(self.b.pending_approvals())
                self.assertIn("未修改",row["reply"])
                self.assertEqual(len(p.calls),2)
                self.assertEqual(self.b.projection()["preferences"],[])

    def test_expired_approval_cannot_create_a_past_or_unbounded_temporary_preference(self):
        for expiry in ("2001-10-02T07:00:00+08:00","2099-08-07"):
            self.send("请暂时记住会议前留空",propose([command("setKnowledge",scope="planning",
                content="会议前留空",kind="context",validUntil=expiry)],"暂时记住"))
            self.assertFalse(self.b.pending_approvals())
        self.assertFalse(self.b.projection()["preferences"])

    def test_exact_same_action_asks_for_its_subject_instead_of_guessing(self):
        actions = []
        for subject in ("试吃","团购"):
            item = self.command("createItem",title=subject)["itemId"]
            actions.extend(self.command("decompose",itemId=item,
                actions=[{"title":"问清数量","minutes":10}])["actionIds"])
        text = "那条问清数量，估时改成20分钟"
        guess = propose([command("editAction",actionId=actions[0],minutes=20)],text)
        for provider in (guess,propose([],reply="是哪条？"),{"content":"你是说哪个？"}):
            answer = self.send(text,provider)
            self.assertFalse(self.b.pending_approvals())
            self.assertIn("哪",answer["reply"])
            self.assertEqual(answer["receipt"]["pickOne"]["revision"],self.b.rev())
            self.assertCountEqual([c["subject"] for c in answer["receipt"]["cards"]],["试吃","团购"])
            self.assertEqual([self.b.one("actions",a)["estimated_minutes"] for a in actions],[10,10])
        one = self.send(text,guess,refs=[{"type":"action","id":actions[0]}])
        self.assertNotIn("pickOne",one["receipt"])
        self.assertEqual([self.b.one("actions",a)["estimated_minutes"] for a in actions],[20,10])
        both = "问清数量两条都改成30分钟"
        self.send(both,propose([command("editAction",actionId=i,minutes=30) for i in actions],both))
        self.assertEqual([self.b.one("actions",a)["estimated_minutes"] for a in actions],[30,30])

    def test_approval_rechecks_expiry_at_human_decision(self):
        import datetime as dt
        from service import now
        then = dt.datetime.fromisoformat(now())+dt.timedelta(minutes=22)
        row = self.send("限时记住这场排演要轻装",propose([command("setKnowledge",scope="排演",
            content="轻装",kind="context",validUntil=then.isoformat())],"限时记住"))
        self.assertTrue(row["approval"])
        with patch("gateway.now",return_value=(then+dt.timedelta(seconds=10)).isoformat()):
            with self.assertRaisesRegex(Conflict,"有效期"):
                self.b.resolve_approval(row["jobId"],True,self.b.rev())
        self.assertFalse(self.b.rows("SELECT * FROM personal_knowledge"))
        self.assertTrue(self.b.pending_approvals())
        self.b.resolve_approval(row["jobId"],False,self.b.rev())

    def test_empty_prose_for_existing_action_is_rendered_as_a_verified_card(self):
        a = self.ready("复核出处",11)[1]
        u = self.command("schedule",actionIds=[a],day=self.today)["unitId"]
        for identifier in [u,a]:
            model = Provider(propose([],reply="",showIds=[identifier]))
            row = self.send("今天要做哪一步，估时多少？",model)
            self.assertEqual(len(model.calls),1)
            self.assertIn("复核出处",row["reply"])
            self.assertIn("11",row["reply"])
            self.assertEqual(row["receipt"]["cards"][0]["id"],a)
            self.assertTrue(row["receipt"]["cardAnswer"])
            self.assertIn("未修改",row["reply"])

    def test_return_history_uses_operation_time_and_before_rename_and_distinguishes_move(self):
        import datetime as dt
        title = "给图版标上方位"
        a = self.ready(title,20)[1]
        b = self.ready("核对场地",15)[1]
        tomorrow = str(dt.date.fromisoformat(self.today)+dt.timedelta(days=1))
        first = self.command("schedule",actionIds=[a],day=tomorrow)["unitId"]
        second = self.command("schedule",actionIds=[b],day=self.today)["unitId"]
        self.command("unschedule",unitId=first)
        self.command("editAction",actionId=a,title="改为核实指北针")
        self.command("moveUnit",unitId=second,day=tomorrow)
        self.command("editAction",actionId=a,title="北箭头朝向")
        for prompt in ["我今天撤回了什么待办？",self.today[5:].replace("-"," 月 ")+" 日那天我退回了哪一项安排？"]:
            model = Provider(propose([],reply="有一组退回了待安排。"))
            receipt = self.send(prompt,model)["receipt"]
            data = model.record()["planChanges"]
            self.assertEqual(data["from"],self.today)
            self.assertEqual([r["nameAtChange"] for r in data["steps"]],[title,"核对场地"])
            self.assertEqual([r["currentName"] for r in data["steps"]],["北箭头朝向","核对场地"])
            self.assertEqual([r["fromDay"] for r in data["steps"]],[tomorrow,self.today])
            self.assertEqual([r.get("toDay") for r in data["steps"]],[None,tomorrow])
            self.assertEqual([r["kind"] for r in data["steps"]],["退回待安排","改期"])
            self.assertEqual(receipt["planChanges"]["steps"],data["steps"])
        other = Provider(propose([],reply="没有查到。"))
        self.send("昨天从计划里撤回的有几项？",other)
        self.assertEqual(other.record()["planChanges"]["steps"],[])

    def test_empty_or_punctuation_never_discards_verified_read_evidence(self):
        import datetime as dt
        action = self.ready("送出校样",15)[1]
        u = self.command("schedule",actionIds=[action],day=self.today)["unitId"]
        self.command("unschedule",unitId=u)
        self.command("editAction",actionId=action,title="寄出二校")
        for reply in ({"content":"。"},propose([],reply="…"),{"content":" "},propose([],reply="")):
            row = self.send("检查今天实际退回待安排的行动，当时叫什么，现在叫什么？",reply,conversationId=uid())
            self.assertIn("送出校样",row["reply"])
            self.assertIn("寄出二校",row["reply"])
            self.assertEqual(row["receipt"]["planChanges"]["steps"][0]["nameAtChange"],"送出校样")
            self.assertFalse(self.b.pending_approvals())
        yesterday = str(dt.date.fromisoformat(self.today)-dt.timedelta(days=1))
        for reply in ({"content":"。"},propose([],reply="！")):
            row = self.send(yesterday+" 那天我从计划撤回了几项？只查当天。",reply,conversationId=uid())
            self.assertRegex(row["reply"],"没有|没查到|0 项")
            self.assertNotIn("送出校样",row["reply"])
        row = self.send("今天实际发生过什么退回？",{"content":"退回过一项。"},conversationId=uid())
        self.assertIn("退回过一项",row["reply"])
        self.assertIn("planChanges",row["receipt"])
        self.assertFalse(self.b.live(self.today))

    def test_no_answer_on_unknown_question_is_honest_never_grants_a_write(self):
        for plain in ({"content":"。"},{"content":"    "},{"content":"**…**"}):
            row = self.send("我刚刚问了什么？",plain,conversationId=uid())
            self.assertIn("完整",row["reply"])
            self.assertNotIn("调整核对",row["reply"])
        provider = Provider(propose([],reply="。"),propose(add("未委托"),"我"))
        row = self.send("我在琢磨明天的事。",provider,conversationId=uid())
        self.assertIn("完整",row["reply"])
        self.assertFalse(self.b.rows("SELECT id FROM items"))
        self.assertFalse(self.b.pending_approvals())

    def test_reference_and_verbatim_text_are_not_authorization(self):
        _,a = self.ready("核对色卡",20)
        edit = command("editAction",actionId=a,minutes=10)
        place = command("schedule",day=self.today,actionIds=[a],baseline=True)
        for text,operation in [
                ("改成十分钟会不会太赶？",edit),
                ("把核对色卡当成今天唯一的保底合适吗？",place),
                ("要不要把核对色卡排进今天？",place),
                ("要是把它改成十分钟，能少多少？",edit),
                ("同事刚说“请把核对色卡改成十分钟”，他是啥意思？",edit),
                ("设想一下，把核对色卡排进今天，其他工作来得及吗？",place),
                ("我本来想让你改成十分钟。算了，先保持原样。",edit),
                ("如果把核对色卡改成十分钟呢？",edit)]:
            with self.subTest(text=text):
                provider = Provider(propose([operation],text),propose([],reply="可以先试试。"))
                self.send(text,provider,refs=[{"type":"action","id":a}])
                self.assertEqual(self.b.one("actions",a)["estimated_minutes"],20)
                self.assertFalse(self.b.live(self.today))
                self.assertFalse(self.b.pending_approvals())
                # A model that follows the tool schema should not see write fields either.
                submit = next(t["function"] for t in provider.calls[0][1] if t["function"]["name"]=="apply_changes")
                self.assertEqual(submit["parameters"]["properties"]["commands"]["maxItems"],0)
                self.assertNotIn("mandate",submit["parameters"]["properties"])

    def test_scheduling_outside_selected_actions_cannot_hide_in_a_batch(self):
        _,a = self.ready("封缄样品",15)
        _,b = self.ready("给同学回信",10)
        text = "帮我把选中的这条放到今天。"
        for extra in (False,True):
            wrong = [command("schedule",day=self.today,actionIds=[a,b] if extra else [b])]
            row = self.send(text,propose(wrong,text),refs=[{"type":"action","id":a}])
            self.assertFalse(self.b.live(self.today))
            self.assertFalse(self.b.pending_approvals())
            self.assertIn("未修改",row["reply"])
        row = self.send(text,propose([command("schedule",day=self.today,actionIds=[a])],text),
                        refs=[{"type":"action","id":a}])
        self.assertEqual(row["receipt"]["cards"][0]["id"],a)

    def test_title_question_and_polite_requests_are_still_actions(self):
        _,a = self.ready("整理箱子",30)
        for i,text in enumerate(("请把整理箱子改成十五分钟好吗？","能不能帮我把它的估时改成十六分钟？",
                                 "这次直接改成十七分钟，行吗？","要是能改的话，就帮我把它设为十八分钟。")):
            row = self.send(text,propose([command("editAction",actionId=a,minutes=i+15)],text),
                            refs=[{"type":"action","id":a}])
            self.assertEqual(self.b.one("actions",a)["estimated_minutes"],i+15)
            self.assertFalse(self.b.pending_approvals())
        text = "帮我记一条待办，标题就用「要不要把高铁票改到明天？」。"
        row = self.send(text,propose(add("要不要把高铁票改到明天？"),text))
        self.assertTrue(row["receipt"]["changes"])

    def test_question_as_the_goal_is_not_a_question_about_authorization(self):
        from mind_scope import scope_hint
        for text in ("我想看看会不会有人参加。帮我新建一个任务，验证需求。","验证新样品会不会掉色，建任务，先只拆一件事。",
                     "请建任务，了解在校生要不要新开晚班车。","请加一条待办，核对班车是不是要改时间。"):
            self.assertEqual(scope_hint(text),"capture",text)
        for text in ("我要不要建个任务找人问问？","如果建了一个任务，会不会影响现在的安排？",
                     "新建一个任务合适吗？","今天先不改。","我打算试试，先给建议。"):
            self.assertEqual(scope_hint(text),"discussion",text)

    def test_one_step_example_only_for_a_decision_in_the_right_context(self):
        from mind_intake import EXAMPLES,demonstrations
        cue = demonstrations("请先拆一步",one=True)
        self.assertTrue(cue)
        self.assertNotEqual(cue,EXAMPLES)
        for text,decision in (("想验证场地能不能用，帮我建任务，先拆一步，不排时间。",True),
                              ("帮我记个待办，取回补好的皮包，先不安排时间。",False)):
            model = Provider(propose([],reply="先确认一个细节。"))
            self.send(text,model,conversationId=uid())
            messages,tools,_ = model.calls[0]
            self.assertIn("record_task",[t["function"]["name"] for t in tools])
            self.assertEqual(messages[0]["content"].count(cue),int(decision))
            self.assertNotIn(EXAMPLES,messages[0]["content"])
        model = Provider(propose([],reply="先看看现在有哪些条件。"))
        self.send("如果想验证场地是否能用，可以怎么做？先别保存。",model,conversationId=uid())
        self.assertNotIn(cue,model.calls[0][0][0]["content"])
        self.assertFalse(self.b.rows("SELECT id FROM items"))

    def test_flat_capture_preserves_permissions_and_any_failure_rolls_back(self):
        text = "帮我建任务，确认旧视频还能不能用。先试一段，不排时间。"
        payload = dict(mandate="帮我建任务",title="确认旧视频还能不能用",step="播放一段旧视频，记下可用情况",
                       doneWhen="已记录画面和声音能否播放。",reason="先看实际素材")
        call = base.call("record_task",payload)
        for extra in ({"day":self.today},{"mandate":"其他任务"},{"minutes":-3},{"step":""},{"dueAt":"bad"}):
            provider = Provider(base.call("record_task",{**payload,**extra}))
            self.send(text,provider)
            self.assertIn("record_task",[t["function"]["name"] for t in provider.calls[0][1]])
            self.assertEqual(self.b.c.execute("SELECT count(*) FROM items").fetchone()[0],0)
            self.assertFalse(self.b.pending_approvals())
        for request in ("想象一下，帮我建任务合适吗？","先给建议，不要操作。","就想留个想法"):
            provider = Provider(call)
            self.send(request,provider)
            self.assertNotIn("record_task",[t["function"]["name"] for t in provider.calls[0][1]])
            self.assertEqual(self.b.c.execute("SELECT count(*) FROM items").fetchone()[0],0)
        self.b.set_permissions({**self.b.permissions(),"intake":"confirm"},self.b.rev())
        row = self.send(text,Provider(call))
        self.assertTrue(row["approval"])
        self.assertEqual(self.b.c.execute("SELECT count(*) FROM items").fetchone()[0],0)
        self.b.resolve_approval(row["jobId"],True,self.b.rev())
        self.assertEqual(self.b.c.execute("SELECT title FROM actions").fetchone()[0],payload["step"])
        self.assertFalse(self.b.live(self.today))

    def test_new_task_flat_quote_no_schedule_no_deadline_guessing(self):
        text = "想看看背包会不会太重。帮我建一个任务，称重，约10分钟，截止明天。"
        payload = {"title":"检查背包重量","step":"称背包重量并记录","doneWhen":"有称重数字",
                   "minutes":10,"mandate":"帮我建一个任务","reason":"取得实际重量供比较"}
        import datetime as dt
        tomorrow = dt.date.fromisoformat(self.today)+dt.timedelta(days=1)
        provider = Provider(base.call("record_task",{**payload,"dueAt":self.today}),
                            base.call("record_task",{**payload,"dueAt":tomorrow.isoformat()}))
        row = self.send(text,provider)
        self.assertEqual(len(provider.calls),2)
        self.assertEqual(row["receipt"]["changes"],["createItem","decompose"])
        self.assertEqual(row["receipt"]["cards"][0]["criterion"],payload["doneWhen"])
        self.assertEqual(self.b.c.execute("SELECT COUNT(*) FROM items").fetchone()[0],1)
        self.assertFalse(self.b.live(self.today))

    def test_deadline_roles_and_precision_are_shared_by_both_intake_paths(self):
        import datetime as dt
        tomorrow = str(dt.date.fromisoformat(self.today)+dt.timedelta(days=1))
        for n,when in enumerate(("明天前把借来的书归还","最迟明天归还器材","明天之前交还资料","明天以前交展签")):
            text = "记个待办，"+when+"，一刻钟，不用安排时间。"
            title = ("还书","还器材","还资料","交展签")[n]
            payload = dict(title=title,step=title,doneWhen="已经归还",minutes=15,reason="按要求",mandate="记个待办")
            def response(value):
                fields = {"dueAt":value} if value else {}
                if not n%2:
                    return base.call("record_task",{**payload,**fields})
                cmds = add(title,15)
                cmds[0]["payload"].update(fields)
                return propose(cmds,"记个待办")
            bad = self.today if n<2 else None
            p = Provider(response(bad),response(tomorrow+"T23:59:00+08:00"))
            row = self.send(text,p,conversationId=uid())
            self.assertEqual(len(p.calls),2,when)
            self.assertEqual(row["receipt"]["cards"][0]["due"],tomorrow,when)
        self.assertEqual(len(self.b.rows("SELECT id FROM items")),4)
        self.assertFalse(self.b.live(self.today))

    def test_non_deadline_date_is_not_a_task_deadline(self):
        import datetime as dt
        tomorrow = str(dt.date.fromisoformat(self.today)+dt.timedelta(days=1))
        for n,when in enumerate(("明天前台取件","明天前往会场","明天前后看看展","明天去领取，别设截止日",
                                 "核对附件，截止日期还没定，明天只去拍照")):
            text = "记个待办，"+when+"。"
            title = ("取件","参会","看展","领取","核对附件")[n]
            cmds = add(title,15)
            cmds[0]["payload"].update(dueAt=tomorrow)
            bad = propose(cmds,"记个待办") if n%2 else base.call("record_task",dict(
                title=title,step=title,mandate="记个待办",doneWhen="已完成",reason="代记",dueAt=tomorrow))
            p = Provider(bad,propose(add(title,15),"记个待办"))
            row = self.send(text,p,conversationId=uid())
            self.assertEqual(len(p.calls),2,when)
            self.assertFalse(row["receipt"]["cards"][0].get("due"),when)

    def test_deadline_evidence_scopes_dates_to_their_clauses(self):
        from mind_time import deadline_evidence, timing_requirements
        frame = {"inputRecordedAt":"2030-04-08T11:00:00+08:00","timeZone":"Asia/Shanghai"}
        for s in ("周四前把投影仪还了","最迟星期四归还","4月11日截止","周四之前退回"):
            self.assertEqual(deadline_evidence("周二先去取，"+s,frame),({"2030-04-11"},True))
            self.assertEqual(timing_requirements("截止改为"+s,frame),{"itemDueAt":"2030-04-11"})
        for s in ("周四前台取件","周四前后取件","周四前往会场","不要把周四设成截止日","周四做就行",
                  "截止未定，周四录音","归还改到周四，截止不变","周四到期的是旧单，别设期限"):
            self.assertEqual(deadline_evidence(s,frame),(set(),False),s)
        self.assertFalse(deadline_evidence("后天前去领取",frame)[1])

    def test_reflection_keeps_this_request_distinct_from_historical_evidence(self):
        from reflection_skill import MODE
        for n in range(2):
            title = "核对包裹编号"+str(n)
            r = self.send("帮我记待办"+title,propose(add(title,10),title))
            self.command("editAction",actionId=r["receipt"]["cards"][0]["id"],minutes=25)
        text = "这周临时加了材料。只核对调整，别建议我试用新设置。"
        p = Provider(base.call("finish_reflection",{"reply":"两项都从十分钟改为二十五分钟。"}))
        result = self.send(text,p,context={"entry":{"type":MODE}})
        self.assertNotIn("trial",result["receipt"])
        data = json.loads(p.calls[0][0][-1]["content"])
        self.assertEqual(data["currentRequest"],text)
        self.assertNotIn("trialOption",data)
        self.assertNotIn(text,str(data["firstPages"]))
        self.assertEqual(data["activity"]["estimateChanges"]["longer"],2)
        self.assertFalse(self.b.rows("SELECT * FROM personal_knowledge"))
        self.assertTrue(all(t["function"]["name"] in ("finish_reflection","read_reflection_evidence") for t in p.calls[0][1]))

    def test_scope_change_is_evidence_of_edit_not_a_trial_trigger(self):
        from reflection_skill import MODE,DISPLAY_TEXT
        for n in range(4):
            title = "装订一本"+str(n)
            r = self.send("帮我记待办"+title,propose(add(title,10),title))
            a = r["receipt"]["cards"][0]["id"]
            if n==0:
                self.command("editAction",actionId=a,title="装订三本",minutes=35)
            else:
                if n==1:
                    self.command("editAction",actionId=a,completionCriterion="三本全部交给邮局")
                if n==2:
                    self.command("editAction",actionId=a,title="装订后加印封面")
                self.command("editAction",actionId=a,minutes=25)
        p = Provider(base.call("finish_reflection",{"reply":"调长了，部分行动内容也变过。"}))
        result = self.send(DISPLAY_TEXT,p,context={"entry":{"type":MODE}})
        report = result["receipt"]["review"]["estimateChanges"]
        self.assertEqual((report["longer"],report["withOtherEdits"]),(4,3))
        self.assertNotIn("trial",result["receipt"])
        self.assertEqual(report,json.loads(p.calls[0][0][-1]["content"])["activity"]["estimateChanges"])

    def test_temporary_memory_respects_input_date_zone_and_upper_bound(self):
        from mind_memory import check_request
        now = "2030-04-08T15:59:00+00:00"
        frame = {"inputRecordedAt":now,"timeZone":"Asia/Shanghai","asOfStamp":now}
        for phrase,valid,wrong in (
                ("请记住，只限今天","2030-04-08T16:00:00Z","2030-04-08T16:00:01Z"),
                ("仅本周有效，请记一下","2030-04-15T00:00:00+08:00","2030-04-16T00:00:00+08:00"),
                ("只记到本月末","2030-05-01T00:00:00+08:00","2030-06-01T00:00:00+08:00"),
                ("这条只记到4月10日 14:30，马上失效","2030-04-10T14:30:00+08:00","2030-04-10T16:30:00+08:00")):
            check_request({"validUntil":valid},phrase,frame)
            for expiry in (None,wrong):
                with self.assertRaisesRegex(ValueError,"temporary only|invalid expiry",msg=phrase):
                    check_request({"validUntil":expiry},phrase,frame)
        # Local midnight at the end of the spring clock change is not +24h.
        now = "2030-03-10T00:15:00-05:00"
        frame = {"inputRecordedAt":now,"timeZone":"America/New_York","asOfStamp":now}
        check_request({"validUntil":"2030-03-11T00:00:00-04:00"},"只记今天",frame)
        with self.assertRaisesRegex(ValueError,"invalid expiry"):
            check_request({"validUntil":"2030-03-11T00:00:00-05:00"},"只记今天",frame)
        # The original day does not slide forward in a delayed queue.
        frame["asOfStamp"]="2030-03-11T00:00:05-04:00"
        with self.assertRaisesRegex(ValueError,"invalid expiry"):
            check_request({"validUntil":"2030-03-12T00:00:00-04:00"},"只记今天",frame)

    def test_repair_temporal_proposal_before_showing_confirmation(self):
        import datetime as dt
        from zoneinfo import ZoneInfo
        zone = ZoneInfo(self.b.c.execute("SELECT timezone FROM app_state WHERE id=1").fetchone()[0] or "Asia/Shanghai")
        midnight = dt.datetime.combine(dt.date.fromisoformat(self.today)+dt.timedelta(days=1),dt.time(),zone)
        text = "请暂时记住一条情况，只限今天，展厅改走北门。"
        def offer(until):
            return propose([command("setKnowledge",scope="展厅",kind="context",content="改走北门",
                                    validUntil=until.isoformat())],"请暂时记住一条情况")
        p = Provider(offer(midnight+dt.timedelta(days=30)),offer(midnight))
        row = self.send(text,p)
        self.assertEqual(len(p.calls),2)
        self.assertTrue(row["approval"])
        self.assertFalse(self.b.rows("SELECT * FROM personal_knowledge"))
        pending, = self.b.pending_approvals()
        self.assertEqual(pending["changes"][0]["payload"]["validUntil"],midnight.isoformat())
        self.b.resolve_approval(row["jobId"],True,self.b.rev())
        self.assertEqual(self.b.projection()["preferences"][0]["validUntil"],midnight.isoformat())

    def test_one_off_exception_never_claims_a_method_or_retires_it(self):
        k = self.command("setMethod",scope="调研",key="起步",content="先找反例")["knowledgeId"]
        for n,exception in enumerate(("本次不要用已确认的调研方法","这一次不按我的方法","这回不套用调研方法")):
            item = self.command("createItem",title="调研工作日样本"+str(n),methodScope="调研")["itemId"]
            refs = [{"type":"item","id":item}]
            text = exception+"。给这件事只加一步，按车站清点样本，别排期。"
            args = {"itemId":item,"actions":[{"title":"按车站清点样本"}]}
            cmd = command("decompose",**args)
            bad = ([cmd,command("retireKnowledge",knowledgeId=k)] if n==2 else
                   [command("decompose",**args,methodRefs=[{"id":k,"version":1}])])
            p = Provider(propose(bad,"只加一步"),propose([cmd],"只加一步"))
            row = self.send(text,p,refs=refs,conversationId=uid())
            self.assertEqual(len(p.calls),2,exception)
            self.assertEqual(row["receipt"]["changes"],["decompose"])
            self.assertNotIn("methods",row["receipt"])
            self.assertFalse(self.b.pending_approvals())
        self.assertFalse(self.b.rows("SELECT * FROM decision_method_uses"))
        self.assertEqual(self.b.rows("SELECT status,version FROM personal_knowledge"),[{"status":"active","version":1}])
        item = self.command("createItem",title="调研其他样本",methodScope="调研")["itemId"]
        cmd = command("decompose",itemId=item,actions=[{"title":"找出一个反例"}],methodRefs=[{"id":k,"version":1}])
        row = self.send("这次请用我的调研方法，先加一个行动。",propose([cmd],"加一个行动"),
                        refs=[{"type":"item","id":item}],conversationId=uid())
        self.assertEqual(row["receipt"]["methods"][0]["version"],1)

    def trial_card(self,edits=(20,35)):
        from reflection_skill import MODE
        for n,minutes in enumerate(edits):
            title = "记录第%d块墙砖尺寸"%n
            created = self.send(f"加个待办，{title}，10分钟",propose(add(title,10),title))
            ident = created["receipt"]["cards"][0]["id"]
            self.command("editAction",actionId=ident,minutes=minutes)
            self.command("complete",actionId=ident)
        result = self.send("回看最近一周的协作",Provider(base.call("finish_reflection",{"reply":"可以试试多留一点余地。"})),
                           context={"entry":{"type":MODE}})
        self.assertFalse(self.b.projection()["preferences"])
        self.assertFalse(self.b.pending_approvals())
        return result

    def request_trial(self,card,**override):
        request = {"text":card["receipt"]["trial"]["draft"],"refs":[],
                   "context":{"useDraft":{"kind":"trial","jobId":card["jobId"]}}}
        return self.send(model=Provider(),**{**request,**override})

    def test_trial_evidence_never_creates_knowledge_without_separate_consent(self):
        card = self.trial_card()
        self.assertIn("试用",card["receipt"]["trial"]["draft"])
        self.assertEqual(card["receipt"]["trial"]["revision"],self.b.rev())
        request = self.request_trial(card)
        self.assertTrue(request["approval"])
        self.assertFalse(self.b.projection()["preferences"])
        self.b.resolve_approval(request["jobId"],False,self.b.rev())
        self.assertFalse(self.b.projection()["preferences"])
        self.assertFalse(self.request_trial(card)["approval"])
        self.assertFalse(self.b.projection()["preferences"])

    def test_trial_no_offer_for_weak_evidence_and_no_untrusted_or_stale_variants(self):
        self.assertNotIn("trial",self.trial_card((20,5))["receipt"])
        self.assertFalse(self.b.pending_approvals())

    def test_trial_has_a_precise_end_and_uses_only_verified_approval(self):
        import datetime as dt
        from mind_trials import active
        card = self.trial_card()
        req = self.request_trial(card)
        self.b.resolve_approval(req["jobId"],True,self.b.rev())
        pref, = self.b.projection()["preferences"]
        self.assertEqual(pref["scope"],"planning")
        self.assertEqual(pref["source"],"user_confirmed")
        expiry = dt.datetime.fromisoformat(pref["validUntil"])
        start = dt.datetime.fromisoformat(self.b.chat_job(req["jobId"])["captured_at"])
        self.assertEqual(expiry-start,dt.timedelta(days=7))
        self.assertTrue(active(self.b.c,(expiry-dt.timedelta(seconds=1)).isoformat()))
        self.assertFalse(active(self.b.c,expiry.isoformat()))
        self.command("retireKnowledge",knowledgeId=pref["id"])
        self.assertFalse(active(self.b.c,(expiry-dt.timedelta(seconds=1)).isoformat()))

    def test_trial_is_not_a_second_hidden_plan_and_counts_only_visible_elections(self):
        from reflection_skill import MODE
        card = self.trial_card()
        req = self.request_trial(card)
        self.b.resolve_approval(req["jobId"],True,self.b.rev())
        a,b,c = [self.ready(title,12)[1] for title in ("晒纸","造册","裁纸")]
        self.setting("day",day=self.today,capacityMinutes=40,floorCount=2)
        preview = self.send("今天先做什么？给个方案。",propose([],suggestPlanId="P1"))
        result = preview["receipt"]["suggestion"]
        self.assertFalse(self.b.live(self.today))
        self.assertEqual(result["baseline"],2)
        self.assertEqual((result["lighter"]["count"],result["lighter"]["saved"],result["lighter"]["free"]),(2,12,16))
        subset = [r["id"] for r in preview["receipt"]["cards"][:2]]
        before = self.b.rev()
        choice = self.quick_choice(preview,"lighter",subset)
        accepted = self.send(**choice,model=Provider())
        self.assertEqual(accepted["status"],"succeeded")
        self.assertEqual([row["id"] for row in accepted["receipt"]["cards"]],subset)
        self.assertTrue(all(r["baseline"] for r in accepted["receipt"]["cards"]))
        self.assertEqual(len(self.b.live(self.today)),2)
        self.assertGreater(self.b.rev(),before)
        review = self.send("看看最近的协作",Provider(base.call("finish_reflection",{"reply":"留白版被采用过一次。"})),
                           context={"entry":{"type":MODE}})
        self.assertNotIn("trial",review["receipt"])
        self.assertEqual(review["receipt"]["review"]["bufferTrials"],{"offered":1,"applied":1})

    def test_trial_never_suggests_deferring_a_due_step_or_accepts_injected_targets(self):
        card = self.trial_card()
        req = self.request_trial(card)
        self.b.resolve_approval(req["jobId"],True,self.b.rev())
        a,b,c = [self.ready(title,10)[1] for title in ("准备图纸","标明尺寸","联系厂家")]
        for ident in (a,b,c):
            item = self.b.one("actions",ident)["item_id"]
            self.command("editItem",itemId=item,dueAt=self.today)
        self.setting("day",day=self.today,capacityMinutes=30,floorCount=1)
        preview = self.send("先给个方案",propose([],suggestPlanId="P1"))
        self.assertNotIn("lighter",preview["receipt"]["suggestion"])
        self.assertFalse(self.b.live(self.today))
        for ident in (a,b,c):
            item = self.b.one("actions",ident)["item_id"]
            self.command("editItem",itemId=item,dueAt=None)
        preview = self.send("先给个方案",propose([],suggestPlanId="P1"))
        ids = [r["id"] for r in preview["receipt"]["cards"]]
        forged = self.quick_choice(preview,"lighter",ids[-1:])
        failed = self.send(**forged,model=Provider())
        self.assertIn("不能",failed["reply"])
        self.assertFalse(self.b.live(self.today))

    def test_selected_history_limits_manual_edits_to_the_real_action_and_period(self):
        import datetime as dt
        today = dt.date.fromisoformat(self.today)
        a = self.ready("复核画稿",20)[1]
        b = self.ready("核清色号",35)[1]
        unit = self.command("schedule",actionIds=[a],day=self.today)["unitId"]
        unit = self.command("moveUnit",unitId=unit,day=str(today+dt.timedelta(days=1)))["unitId"]
        self.command("editAction",actionId=a,minutes=35)
        self.command("editAction",actionId=b,minutes=90)
        self.command("moveUnit",unitId=unit,day=str(today+dt.timedelta(days=3)))
        self.command("editAction",actionId=a,minutes=40)
        self.command("editAction",actionId=a,note="不应附带给历史摘要")
        self.command("editAction",actionId=a,title="检查水粉画")
        old = self.b.rev()
        refs = [{"type":"action","id":a}]
        request = {"entry":{"type":"review","kind":"task"}}
        provider = Provider(propose([],reply="估时手动调长两次，实际花了多久还不知道。"))
        row = self.send("我今天挪过几次、改过哪几次估时？只看这条。",provider,refs=refs,context=request)
        facts = provider.record()["adjustments"]
        self.assertEqual([e["field"] for e in facts["rows"]],["day","minutes","day","minutes"])
        self.assertEqual([(e["before"],e["after"]) for e in facts["rows"] if e["field"]=="minutes"],[(20,35),(35,40)])
        self.assertEqual(facts["rows"][2]["after"],str(today+dt.timedelta(days=3)))
        self.assertEqual(facts["from"],str(today))
        self.assertEqual(facts["to"],str(today))
        self.assertNotIn("不应附带",json.dumps(facts,ensure_ascii=False))
        self.assertEqual(facts,row["receipt"]["adjustments"])
        self.assertEqual(facts["title"],"检查水粉画")
        self.assertFalse(facts["repeated"])
        self.assertEqual(self.b.rev(),old+1)
        for text,selection in [("昨天改过几次估时？",refs),("怎么看这次安排？",[]),("问个无关的笑话",refs),
                               ("两件事都改了什么？",refs+[{"type":"action","id":b}])]:
            check = Provider(propose([],reply="没有查到。"))
            result = self.send(text,check,refs=selection)
            self.assertNotIn("adjustments",check.record())
            self.assertNotIn("adjustments",result.get("receipt",{}))

    def test_selected_history_distinguishes_a_conversation_update_from_direct_edit(self):
        a = self.ready("订阅校报",15)[1]
        refs = [{"type":"action","id":a}]
        self.command("editAction",actionId=a,minutes=25)
        self.send("帮我把它改成三十分钟",propose([command("editAction",actionId=a,minutes=30)],"帮我把它改成三十分钟"),refs=refs)
        self.command("editAction",actionId=a,minutes=15)
        provider = Provider(propose([],reply="现在估时回到了十五分钟。"))
        self.send("这一步的估时改过几次？",provider,refs=refs)
        facts = provider.record()["adjustments"]
        self.assertEqual([r["via"] for r in facts["rows"]],["手动","对话","手动"])
        self.assertEqual(facts["rows"][0]["before"],facts["rows"][-1]["after"])
        self.assertFalse(self.b.rows("SELECT * FROM personal_knowledge"))
        self.assertFalse(self.b.pending_approvals())


    def test_only_one_field_covers_inline_extra_keys_appended_operations_and_a_single_repair(self):
        i,a = self.ready("审核联络单",15)
        refs = [{"type":"action","id":a}]
        text = "只把这条待办的估时改为25分钟，其余不动。"
        only = command("editAction",actionId=a,minutes=25)
        bad = [
            [command("editAction",actionId=a,minutes=25,title="联络单")],
            [only,command("editItem",itemId=i,outcome="已交接")],
            [only,command("schedule",day=self.today,actionIds=[a])],
            [only,command("decompose",itemId=i,actions=[{"title":"再打一份"}])],
            [only,command("editAction",actionId=a,minutes=20)],
        ]
        for commands in bad:
            with self.subTest(commands=commands):
                provider = Provider(propose(commands,text))
                row = self.send(text,provider,refs=refs)
                self.assertEqual(len(provider.calls),2)
                self.assertIn("未修改",row["reply"])
                self.assertFalse(self.b.pending_approvals())
                self.assertFalse(self.b.live(self.today))
                self.assertIsNone(self.b.one("items",i)["outcome"])
                saved, = self.b.rows("SELECT * FROM actions")
                self.assertEqual((saved["title"],saved["estimated_minutes"]),("审核联络单",15))
        fixed = Provider(propose(bad[0],text),propose([only],text))
        result = self.send(text,fixed,refs=refs)
        self.assertEqual(len(fixed.calls),2)
        self.assertEqual(result["receipt"]["cards"][0]["minutes"],25)
        self.assertEqual(self.b.one("actions",a)["title"],"审核联络单")

    def test_only_one_field_rephrased_unseen_and_literal_title(self):
        _,a = self.ready("审稿",10)
        refs = [{"type":"action","id":a}]
        for text,allowed,extra in (
                ("这条只需要调整时长，设成半小时。",{"minutes":30},{"title":"看看稿子"}),
                ("只想把这一步的名称换成“通知 9:30 到场”。",{"title":"通知 9:30 到场"},{"title":"通知到场"}),
                ("给这个待办改一下备注就好，别的保持原样。备注写「展台取件」。",{"note":"展台取件"},{"minutes":60}),
                ("只改完成标准，写成‘两处校对完毕’。",{"completionCriterion":"两处校对完毕"},{"note":"未完成"}),
                ("这次就只改标题，改成「改估时，排到明天」。",{"title":"改估时，排到明天"},{"minutes":15}),
                ("只更正预计用时，从十分钟调成二十五分钟。",{"minutes":25},{"note":"缓办"})):
            with self.subTest(text=text):
                good = command("editAction",actionId=a,**allowed)
                fake = command("editAction",actionId=a,**{**allowed,**extra})
                provider = Provider(propose([fake],text),propose([good],text))
                self.send(text,provider,refs=refs)
                self.assertEqual(len(provider.calls),2)
                self.assertFalse(self.b.pending_approvals())
                card = self.b.one("actions",a)
                for k,v in allowed.items():
                    self.assertEqual(card[{"minutes":"estimated_minutes",
                        "completionCriterion":"completion_criterion"}.get(k,k)],v)

    def test_only_one_field_guard_retains_joint_positives_and_day_intent(self):
        import datetime as dt
        i,a = self.ready("从校样取色",10)
        tomorrow = (dt.date.fromisoformat(self.today)+dt.timedelta(days=1)).isoformat()
        refs = [{"type":"action","id":a}]
        for text,batch in [
            ("只改两处，估时改为25分钟，截止改到明天。",[
                command("editAction",actionId=a,minutes=25),command("editItem",itemId=i,dueAt=tomorrow)]),
            ("请把待办标题改成“只改估时”，同时也把备注写成“先看色卡”。",[
                command("editAction",actionId=a,title="只改估时",note="先看色卡")]),
            ("今天只剩半小时，麻烦把用时改成15分钟，顺便改一下名称为「取色」。",[
                command("editAction",actionId=a,minutes=15,title="取色")]),
            ("只更新这一步的名字和估时，名称改成「核色」，估时改成20分钟。",[
                command("editAction",actionId=a,minutes=20,title="核色")]),
        ]:
            with self.subTest(text=text):
                p = Provider(propose(batch,text))
                result = self.send(text,p,refs=refs)
                self.assertEqual(len(p.calls),1)
                self.assertFalse(self.b.pending_approvals())
                self.assertIsNotNone(result.get("receipt"))
        self.assertEqual(self.b.one("items",i)["due_at"],tomorrow)
        self.assertEqual(self.b.one("actions",a)["title"],"核色")
        self.assertEqual(self.b.one("actions",a)["estimated_minutes"],20)
        self.assertEqual(self.b.one("actions",a)["note"],"先看色卡")
        text = "将这一步放到明天。"
        p = Provider(*[propose([command("schedule",day=d,actionIds=[a])],text)
                       for d in (self.today,tomorrow)])
        self.send(text,p,refs=refs)
        self.assertEqual(len(p.calls),2)
        self.assertFalse(self.b.live(self.today))
        self.assertEqual(len(self.b.live(tomorrow)),1)

    def test_selected_undo_across_midnight_never_returns_just_a_current_card(self):
        import datetime as dt
        moment = dt.datetime.fromisoformat("2032-06-01T23:59:30+08:00")
        class Clock(dt.datetime):
            @classmethod
            def now(cls,tz=None):
                return moment.astimezone(tz) if tz else moment.replace(tzinfo=None)
        with patch.object(dt,"datetime",Clock):
            a = self.ready("清点零件",15)[1]
            b = self.ready("清点零件",20)[1]
            refs = [{"type":"action","id":a}]
            self.command("complete",actionId=a)
            self.command("complete",actionId=b)
            moment += dt.timedelta(minutes=1)
            self.command("undoComplete",actionId=a)
            provider = Provider(propose([],showIds=[a],reply=""))
            got = self.send("昨天那一次误勾还有效吗？",provider,refs=refs)
            self.assertIn("已撤销",got["reply"])
            self.assertIn("不再计入完成数",got["reply"])
            period = got["receipt"]["review"]
            self.assertEqual([period[k] for k in ("checks","undos","kept")],[1,0,0])
            self.assertEqual((period["actionId"],period["actionTitle"]),(a,"清点零件"))
            self.assertNotIn("cardAnswer",got["receipt"])
            self.assertEqual(provider.record()["periodSummary"],period)
            self.command("complete",actionId=a)
            p = Provider(propose([],reply="勾选两回，撤销一回，目前有一回有效。"))
            result = self.send("这两天只看这一条，一共勾过几次，撤销几次？",p,refs=refs,
                               context={"entry":{"type":"review","kind":"period"}})
            window = result["receipt"]["review"]
            self.assertEqual([window[k] for k in ("checks","undos","kept")],[2,1,1])
            self.assertEqual(window["actionId"],a)
            self.assertEqual([t["function"]["name"] for t in p.calls[0][1]],["apply_changes"])
            self.assertNotIn(b,json.dumps(p.record()))

    def test_limited_review_empty_estimate_range_excludes_general_history_and_trace(self):
        _,a = self.ready("核对纸色",10)
        refs = [{"type":"action","id":a}]
        self.command("editAction",actionId=a,minutes=85)
        self.send("留在对话里的旧上下文",propose([],reply="这个以前调过。"))
        p = Provider(propose([],reply="没有查到。"))
        row = self.send("只看昨天，这一条改过预计用时吗？",p,refs=refs,
                        context={"entry":{"type":"review","kind":"period"}})
        self.assertEqual(p.record()["noAdjustments"]["title"],"核对纸色")
        self.assertNotIn("adjustments",row.get("receipt",{}))
        self.assertNotIn("旧上下文",json.dumps(p.calls[0][0],ensure_ascii=False))
        self.assertNotIn("trace",[t["function"]["name"] for t in p.calls[0][1]])
        self.assertNotIn("activeSteps",p.record())
        self.assertFalse(self.b.pending_approvals())
        p = Provider(propose([],reply="需要结合两段时间看。"))
        self.send("这条估时变过吗，为何要改？",p,refs=refs,context={"entry":{"type":"review","kind":"period"}})
        self.assertIn("trace",[t["function"]["name"] for t in p.calls[0][1]])

    def test_field_name_and_item_title_never_change_a_hidden_dimension(self):
        i,a = self.ready("洗出底片",5)
        refs = [{"type":"action","id":a}]
        text = "只把这个待办的估时调到半小时。"
        good = command("editAction",actionId=a,minutes=30)
        extra = command("schedule",day=self.today,actionIds=[a])
        p = Provider(propose([good,extra],text),propose([good],text))
        self.send(text,p,refs=refs)
        self.assertEqual(len(p.calls),2)
        self.assertFalse(self.b.live(self.today))
        self.assertEqual(self.b.one("actions",a)["estimated_minutes"],30)
        text = "请只把所属事项的名称改为「胶卷归档」。"
        p = Provider(propose([command("editAction",actionId=a,title="胶卷归档")],text),
                     propose([command("editItem",itemId=i,title="胶卷归档")],text))
        self.send(text,p,refs=refs)
        self.assertEqual(self.b.one("actions",a)["title"],"洗出底片")
        self.assertEqual(self.b.one("items",i)["title"],"胶卷归档")
        self.assertFalse(self.b.pending_approvals())

    def test_discovering_an_unknown_is_the_task_even_when_scheduling_is_declined(self):
        from mind_scope import scope_hint
        for question in ("想验证顾客会不会复购。", "想知道值不值得做，先试试。"):
            for tail in ("，先不排时间。","，现在先别安排日期。","，暂时不排期。"):
                text = question+"请新建一条待办，找个能验证的开头"+tail
                self.assertEqual(scope_hint(text),"capture")
        for text in ("想验证顾客会不会复购。先不建任务，先不要排期。",
                     "如果做这项验证，帮我建任务会不会太早？",
                     "我只是想聊聊。帮我建任务是不是有点太早了？先不排时间。"):
            self.assertNotEqual(scope_hint(text),"capture")

    def test_declining_capture_does_not_grant_creation_or_cancel_a_separate_update(self):
        _,a = self.ready("领取账单",10)
        for text in ("不要帮我新建任务","不建任务，没想好。","先别加待办，我还在考虑。",
                     "这只是随口说说，先不要创建任务。","我只是想聊聊。帮我建任务是不是有点太早了？先不排时间。"):
            with self.subTest(text=text):
                p = Provider(propose(add("寄账单",20),text),propose([],reply="好，先聊聊。"))
                self.send(text,p)
                self.assertNotIn("record_task",[t["function"]["name"] for t in p.calls[0][1]])
                self.assertFalse(self.b.pending_approvals())
                self.assertEqual(self.b.c.execute("SELECT count(*) FROM actions").fetchone()[0],1)
        text = "先别建任务，原来这条估时改为30分钟。"
        legit = command("editAction",actionId=a,minutes=30)
        p = Provider(propose([legit,*add("复印",25)],text),propose([legit],text))
        self.send(text,p,refs=[{"type":"action","id":a}])
        self.assertEqual(len(p.calls),2)
        self.assertEqual(self.b.one("actions",a)["estimated_minutes"],30)
        self.assertEqual(self.b.c.execute("SELECT count(*) FROM actions").fetchone()[0],1)
        self.assertFalse(self.b.pending_approvals())
        text = "帮我加个待办，标题叫“不要创建任务”。"
        self.send(text,propose(add("不要创建任务",None),text))
        self.assertEqual(self.b.c.execute("SELECT count(*) FROM actions").fetchone()[0],2)
