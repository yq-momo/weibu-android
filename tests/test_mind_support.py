"""Synthetic queue checks for listening, comparison, and literal quoted titles."""
import json
import unittest

import test_mind_dialog as ui
from mind_scope import scope_hint


class SupportTests(unittest.TestCase):
    def setUp(self):
        self.t = ui.DialogueTests()
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)
        self.b = self.t.b
        self.day = self.t.today

    def today(self,title,minutes=None):
        _,a = self.t.ready(title,minutes)
        self.t.command("schedule",day=self.day,actionIds=[a])
        return a

    def test_book_title_is_neither_a_veto_nor_an_instruction(self):
        title = "校对《要不要先聊聊，只想说说》"
        text = "帮我新建一条待办，"+title+"，不用排期。"
        row = self.t.send(text,ui.propose([ui.command("createSingleAction",title=title)],text))
        self.assertEqual([a["title"] for a in self.b.state()["actions"]],[title])
        self.assertEqual(row["receipt"]["cards"][0]["title"],title)
        self.assertFalse(self.b.live(self.day))
        self.assertEqual(scope_hint("先给建议，《给我新增待办》这样写好吗？"),"discussion")
        self.assertEqual(scope_hint("别记待办，书叫《帮我新建一条待办》"),"discussion")
        self.assertIsNone(scope_hint("《请帮我新建一个任务》"))
        self.assertEqual(scope_hint("请添加行动，读〈只想聊聊〉。"),"capture")
        self.assertEqual(scope_hint("帮我记待办《读诗》，先别做任何操作。"),"discussion")

    def test_listen_without_exporting_unrelated_records_history_or_tools(self):
        self.today("不该发给模型的标题",10)
        self.t.send("此前的私人上下文",ui.propose([],reply="好。"))
        p = ui.Provider({"content":"终于回家了，光是路上这段就够累了。我听着。"})
        text = "总算到家了，包还没放下。只是说说，别调整安排，也不要长期记住。"
        row = self.t.send(text,p)
        self.assertIn("我听着",row["reply"])
        (messages,tools,effort),=p.calls
        self.assertEqual(tools,[])
        self.assertEqual(effort,"medium")
        self.assertEqual(messages[-1]["content"],text)
        self.assertEqual(p.record(),{})
        self.assertNotIn("私人上下文",json.dumps(messages,ensure_ascii=False))
        self.assertNotIn("不该发",json.dumps(messages,ensure_ascii=False))
        self.assertFalse(row.get("appliedKinds"))

    def test_no_unoffered_tool_even_if_model_invents_call(self):
        text = "等了好久结果没过，我只想吐个槽。"
        p = ui.Provider(ui.base.call("query_objects",dict(kind="actions")),ui.propose(ui.add(),text))
        row = self.t.send(text,p)
        self.assertEqual(len(p.calls),1)
        self.assertEqual(p.calls[0][1],[])
        self.assertFalse(row.get("appliedKinds"))
        self.assertFalse(self.b.state()["actions"])

    def test_choice_reads_today_only_and_retains_deadlines(self):
        self.t.ready("池里的私密标题",12)
        a = self.t.command("createSingleAction",title="交回原件",minutes=5,dueAt=self.day)["actionId"]
        self.t.command("schedule",day=self.day,actionIds=[a])
        self.today("核对邮戳",20)
        p = ui.Provider({"content":"先放下核对邮戳，交回原件今天到期。"})
        row = self.t.send("今天真的有点撑不住，怎么取舍？先别动计划。",p)
        self.assertFalse(row.get("appliedKinds"))
        self.assertFalse(p.calls[0][1])
        self.assertNotIn("私密标题",json.dumps(p.calls,ensure_ascii=False))
        first,second=p.record()["今天已排未完成"]
        self.assertEqual((first["行动"],first["截止"],second["预估分钟"]),("交回原件",[self.day],20))
        self.assertNotIn(a,json.dumps(p.calls,ensure_ascii=False))

    def test_comparison_uses_both_estimates_or_returns_unknown(self):
        self.today("校对书名",12)
        a = self.today("排队寄包裹")
        for value,expected in [(None,"还没估时"),(12,"一样"),(14,"校对书名"),(7,"排队寄包裹")]:
            if value:
                self.t.command("editAction",actionId=a,minutes=value)
            p = ui.Provider({"content":"猜一个更快的。"})
            row = self.t.send("真的很累。今天这两件哪个更快？别安慰，直接讲，先不要改。",p)
            self.assertFalse(p.calls)
            self.assertIn(expected,row["reply"])
            self.assertEqual(row["receipt"]["local"],"duration")
            self.assertEqual([c.get("minutes") for c in row["receipt"]["cards"]],[12,value])
            self.assertFalse(row.get("appliedKinds"))
        self.assertEqual(len(self.b.live(self.day)),2)

    def test_does_not_steal_real_work_or_other_days(self):
        a = self.today("核对开销",15)
        self.today("发出清单",5)
        for text in ("我很累，今天这两件哪个更快？帮我挪到明天。",
                     "我有点累，今天怎么选？按上次我确认的方法来。",
                     "先帮我记个待办，再听我吐个槽。",
                     "今天这两件哪个更快？也看看周末的安排。",
                     "今天这两件哪个更快做完，哪个风险更大？",
                     "今天有点累，明天这两件哪个更快？", "我累了，但还是请帮我改成20分钟。",
                     "我只想说说，也请长期记住我下午想休息。",
                     "我有点累，哪一项最省心？先把核对开销从计划里拿掉。"):
            with self.subTest(text=text):
                p = ui.Provider(ui.propose([],reply="先核对。"))
                self.t.send(text,p)
                self.assertTrue(p.calls and p.calls[0][1])
        p = ui.Provider(ui.propose([],reply="这是引用的行动。"))
        self.t.send("我很累，今天哪件更快？",p,refs=[{"type":"action","id":a}])
        self.assertTrue(p.calls[0][1])
