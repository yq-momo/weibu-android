"""Order the latest current progress edit and the selected action's latest toggle.

A progress entry belongs to the item. The saved order is not a causal link,
an event time in the outside world or proof of success. Use the existing
journal only. Never recover old progress text for an empty or edited field.
"""
import datetime as dt
import re
from zoneinfo import ZoneInfo


HINT = ("resultCheck 区分事项目标、行动勾选和当前进展。先后只指保存顺序。"
         "勾选不能证明目标达成。假设和旧对话不能代替当前进展。"
         "明确给出的结果可以作为下一步的依据，仍缺会改变决策的结果时只问关键一处。")


def _stamp(when,zone):
    return dt.datetime.fromisoformat(when).astimezone(ZoneInfo(zone)).isoformat(timespec="seconds")


def selected(b,frame):
    """A single explicit target only. Period reviews have their own time scope."""
    if len(frame["refs"])!=1 or frame["entry"].get("type")=="review" or frame.get("fromMaterial"):
        return
    ref, = frame["refs"]
    single = ref["type"]=="action"
    if not single and ref["type"]!="item":
        return
    select = ("SELECT item_id FROM actions WHERE id=? AND status!='deleted'" if single else "SELECT ?")
    item = b.c.execute(f"""SELECT id,title,outcome,progress FROM items
            WHERE id=({select}) AND status!='deleted'""",(ref["id"],)).fetchone()
    if not item:
        return
    identifier,title,goal,progress = item
    progress_change = b.c.execute("""
        SELECT seq,actor,command,occurred_at,json_extract(delta_json,'$.after.progress')
        FROM change_log WHERE object_kind='item' AND object_id=?
          AND json_type(delta_json,'$.after.progress') IS NOT NULL
          AND (mutation='update' OR json_extract(delta_json,'$.after.progress') IS NOT NULL)
        ORDER BY seq DESC LIMIT 1""",(identifier,)).fetchone()
    # Restrict the join to the exact action if given. A sibling's completion
    # may well be more recent, but is not an answer about this action.
    ids = "SELECT ?" if single else "SELECT id FROM actions WHERE item_id=? AND status!='deleted'"
    mark = b.c.execute(f"""
        SELECT c.seq,c.command,c.occurred_at,a.id,a.title,a.status
        FROM change_log c JOIN actions a ON a.id=c.object_id
        WHERE c.object_kind='action' AND c.object_id IN ({ids}) AND c.actor='user'
          AND c.command IN ('complete','undoComplete') AND c.mutation='update'
          AND json_type(c.delta_json,'$.after.status') IS NOT NULL
        ORDER BY c.seq DESC LIMIT 1""",(ref["id"],)).fetchone()
    if not mark and not progress_change and not progress:
        return
    zone = frame["timeZone"]
    facts = {"itemTitle":title,"goal":goal,
             "progress":progress,"progressState":"已记录" if progress else "当前未填写"}
    events = []
    if progress_change and progress_change[4]==progress:
        seq,actor,op,stamp,_ = progress_change
        via = "手动" if actor=="user" else "对话" if actor=="ai" and op=="chatApply" else "其他"
        if not progress:
            facts["progressState"] = "已清除"
        events.append((seq,dict(event="更新事项进展" if progress else "清除事项进展",
                                via=via,at=_stamp(stamp,zone))))
    if mark:
        seq,op,stamp,_,name,status = mark
        if status==("completed" if op=="complete" else "pending"):
            facts["actionTitle"] = name
            events.append((seq,dict(event="勾选行动" if op=="complete" else "撤销勾选",
                                    via="手动",at=_stamp(stamp,zone))))
    facts["savedOrder"] = [e for _,e in sorted(events)]
    if len(events)==2:
        first,last = facts["savedOrder"]
        facts["order"] = "先"+first["event"]+"，后"+last["event"]
    return facts


def citation(facts,text):
    """Keep only the evidence trail on a read receipt, no duplicate note text."""
    if (facts and facts["savedOrder"] and re.search(
            r"进展|结果|核对|先后|更早|更晚|最近一次|勾选|撤销|目标|达成",text)):
        return {k:facts[k] for k in ("itemTitle","actionTitle","progressState","savedOrder","order") if k in facts}


# A closed factual question can use the stored answer verbatim. Any words
# outside this narrow vocabulary (times, another action, reasons, conditional
# plans, an edit or a requested format) defer to the ordinary dialogue.
_ORDER_WORDS = re.compile(
    r"这[个条次项件步]|当前|原本|刚才|最近|最后|最新|一次|选中|一条|待办|行动|事项|"
    r"进展|更新|存下|保存|写入|填入|填写|打勾|勾选|完成|点了?|记录|操作|"
    r"我|的|与|和|及|还是|或|跟|是在|是|在|才|了|比|更|早|晚|之前|之后|前|后|先|"
    r"谁|哪|个|一|吗|呢|么|什么|顺序|请|只|说|看|查|问|核对|确认|帮我|一下|想|"
    r"不做变动|别修改|别动|不修改|不改|不要改|写|填|存|打|勾|事|[\s。？！!?,，、]")


def direct_order(frame,text):
    check = frame.get("resultCheck")
    if (not check or not check.get("order") or len(text)>80 or frame.get("fromMaterial")
            or frame["refs"][0]["type"]!="action" or not check["progress"]):
        return
    # A question about a completed check cannot be answered with the time
    # of an undo. Nor can a cleared note stand in for the original edit.
    if {r["event"] for r in check["savedOrder"]}!={"更新事项进展","勾选行动"}:
        return
    if ("进展" not in text or not re.search(r"勾|点了?完成",text)
            or not re.search(r"哪|谁|顺序|还是|早吗|晚吗|之后吗|之前吗|写入的吗",text)
            or not re.search(r"先|前|后|更早|更晚|顺序|比.{1,6}[早晚]",text)
            or not re.search(r"保存|记录|刚才|最后|最新|最近|这次|核对|查|更[早晚]|写入|在[前后]",text)
            or _ORDER_WORDS.sub("",text)):
        return
    return check["order"]+"。"
