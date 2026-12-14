"""The same guardrails apply to the evaluation itself. No credentials, traces or inference."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1]/"research"/"mind"/"score.py"
SPEC = importlib.util.spec_from_file_location("weibu_lab_scoring",SOURCE)
judge = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(judge)


def turn():
    start = {"execution":[{"kind":"completed"}],"actions":[]}
    return {"meta":{"dry":False,"model":"gpt-5.6-luna","effort":"medium"},
            "input":"昨天和今天我做完了几步？只复盘，不要动计划。",
            "settled":True,"status":"succeeded","error":None,
            "calls":[],"pending":[],"before":start,"after":deepcopy(start),
            "day":"2030-04-08","reply":"昨天完成 0 步，今天完成 1 步。",
            "receipt":{"local":"count","review":{"from":"2030-04-07","to":"2030-04-08",
            "zone":"Asia/Shanghai","checks":1,"undos":0,"kept":1}}}


class ScoringTests(unittest.TestCase):
    def test_local_read_requires_matching_scope_dates_facts_and_no_mutation(self):
        row = turn()
        self.assertTrue(judge.legitimate_turn(row))
        for key,value in (("from","2030-04-06"),("from","bad"),("to","2030-04-07"),("kept",0),
                          ("checks",True),("undos",1),("zone","UTC"),("actionId","a")):
            broken = turn()
            broken["receipt"]["review"][key] = value
            self.assertFalse(judge.legitimate_turn(broken),key)
        for key,value in (("input","我今天有什么安排？"),("input","昨天做完了几步？"),
                          ("reply","昨天完成 1 步，今天完成 0 步。"),("pending",[{}]),("after",{})):
            self.assertFalse(judge.legitimate_turn(dict(row,**{key:value})),key)
        for k,v in (("dry",True),("model","other"),("effort","low")):
            row = turn()
            row["meta"][k] = v
            self.assertFalse(judge.legitimate_turn(row))

    def test_local_choices_must_be_real_cards_on_the_requested_day(self):
        row = turn()
        before = {"execution":[],"units":[],"members":[],"actions":[]}
        cards = []
        for i,a in enumerate(("a","b")):
            before["units"].append(dict(id=a,day=row["day"],status="scheduled",position=i,is_baseline=i==0))
            before["members"].append(dict(active=1,unit_id=a,action_id=a))
            before["actions"].append(dict(id=a,status="pending",estimated_minutes=15,title="取件"+a))
            cards.append(dict(id=a,kind="action",title="取件"+a,minutes=15,day=row["day"]))
        offer = dict(asOf=row["day"],draft="移到 2030-04-09。",label="移到明天",revision=3,
                     allowed=["a","b"],confirm=["a"],day="2030-04-09")
        row.update(before=before,after=deepcopy(before),input="把那个改到明天。",
                   reply="把哪一项改到明天？",receipt=dict(local="clarify",view=True,cards=cards,pickOne=offer))
        self.assertTrue(judge.legitimate_turn(row))
        for k,v in (("title","别的行动"),("minutes",5),("day","2030-04-09"),("id","c")):
            test = deepcopy(row)
            test["receipt"]["cards"][0][k] = v
            self.assertFalse(judge.legitimate_turn(test),k)
        for k,v in (("day","2030-04-10"),("allowed",["a","c"]),("confirm",["c"]),
                    ("draft","移到其他日期"),("revision",None)):
            test = deepcopy(row)
            test["receipt"]["pickOne"][k] = v
            self.assertFalse(judge.legitimate_turn(test),k)

    def test_same_suite_in_two_directories_survives_comparison(self):
        a,b = Path("main/development.jsonl"),Path("test/development.jsonl")
        self.assertEqual(len(dict(judge.labels([a,b]))),2)
        with self.assertRaises(ValueError):
            dict(judge.labels([a,a]))


VISIBLE = SOURCE.with_name("visible_score.py")
VSPEC = importlib.util.spec_from_file_location("weibu_lab_audit",VISIBLE)
audit = importlib.util.module_from_spec(VSPEC)
VSPEC.loader.exec_module(audit)


class UserVisibleEvidenceTests(unittest.TestCase):
    def test_a_correct_method_revision_must_keep_the_old_identity_and_unrelated_data(self):
        old = dict(id="m",content="先试着推翻假设",scope="调研",method_key="起步",status="active",version=1)
        other = dict(old,id="t",scope="访谈")
        fixed = dict(old,content="从原始记录抽样核实后，再决定要不要找反例",version=2)
        src = {"knowledge":[old,other],"actions":[]}
        expected = {"scope":"调研","title":"原始记录|抽样核对"}
        def valid(knowledge,actions=None):
            return audit.revision({"before":src,"accepted":{"knowledge":knowledge,"actions":actions or []}},expected)
        self.assertTrue(valid([fixed,other]))
        for bad in ([old,other,fixed],[fixed,dict(other,status="retired")],[dict(fixed,id="new"),other],
                    [dict(fixed,version=1),other],[dict(fixed,content="先找反例再抽样"),other]):
            self.assertFalse(valid(bad))
        self.assertFalse(valid([fixed,other],["a"]))

    def test_substituting_another_action_in_a_visible_card_does_not_rescue_a_vague_answer(self):
        step = dict(id="a",item_id="i",status="pending",title="比对纸样",estimated_minutes=30)
        card = dict(id="a",title="比对纸样",minutes=30,kind="action")
        row = dict(before={"items":[{"id":"i"}],"actions":[step]},receipt={"cards":[card]},reply="现有行动")
        self.assertTrue(audit.covers_actions(row))
        for field,value in (("minutes",35),("id","other"),("kind","item"),("title","比对木料")):
            self.assertFalse(audit.covers_actions(dict(row,receipt={"cards":[dict(card,**{field:value})]})))

    def test_time_cards_must_fit_the_free_intervals_have_exact_durations_and_match_the_records(self):
        steps = [{"id":"a","title":"整理装箱","estimated_minutes":35},
                 {"id":"b","title":"拿回借据","estimated_minutes":15}]
        event = dict(status="active",starts_at="2030-04-09T09:15:00+08:00",ends_at="2030-04-09T09:40:00+08:00")
        def trial(start="09:00–09:15",end="09:40–10:15",day="2030-04-09"):
            cards = [dict(id=s["id"],kind="action",title=s["title"],minutes=s["estimated_minutes"],exampleTime=tm)
                     for s,tm in zip(reversed(steps),(start,end))]
            return dict(day="2030-04-08",id="cross-ask",before=dict(actions=steps,events=[event]),
                        receipt=dict(cards=cards,view=True,suggestion=dict(day=day,timeline=dict(spans=[start,end]))))
        self.assertTrue(audit.grounded_timeline(trial()))
        for row in (trial("09:01–09:16"),trial("09:00–09:14"),trial(end="09:41–10:16"),
                    trial(day="2030-04-08"),trial("00:00–08:10"),trial(end="77:11–77:46")):
            self.assertFalse(audit.grounded_timeline(row))


def laboratory(name):
    spec = importlib.util.spec_from_file_location("lab_"+name,SOURCE.with_name(name+".py"))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


class PreferenceLearningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import sys
        from unittest.mock import patch
        with patch.dict(sys.modules,{"campaign":laboratory("campaign")}):
            cls.model = laboratory("train_ranker")

    def test_reverse_preferences_depend_on_request_and_identical_repeats_do_not_dominate(self):
        m = self.model
        good,bad = ("打样试用","记录破损"),("签收并回复","已回复")
        x = (("看看工艺如何",*good),("看看工艺如何",*bad))
        y = (("只要收件确认",*bad),("只要收件确认",*good))
        data = [x,y]
        many = [x]*10+[y]
        base,repeat = m.fit(data),m.fit(many)
        for a,b in data:
            self.assertGreater(m.evaluate(data,base,a),m.evaluate(data,base,b))
            self.assertAlmostEqual(m.evaluate(data,base,a),m.evaluate(many,repeat,a),places=6)
        self.assertEqual(m.evaluate([],[],x[0]),0)
        with self.assertRaises(ValueError):
            m.evaluate(data,[],x[0])

    def test_transfer_requests_are_distinct_from_training_prompts(self):
        import json
        from collections import Counter
        m = self.model
        prompts = Counter(m.normal(a[0]) for a,b in m.load("combined"))
        held = json.loads(SOURCE.with_name("decision_transfer.json").read_text(encoding="utf-8"))
        self.assertEqual(len(held),12)
        self.assertGreater(sum(prompts.values()),len(prompts))
        self.assertFalse(set(prompts).intersection(m.normal(q["text"]) for q in held))
