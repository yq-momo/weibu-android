"""User-facing evidence is assembled from the committed rows, never model JSON."""
import json

from mind_controls import installed
import mind_memory
from mind_choices import secondary_options
from mind_calendar import facts
from mind_time import unresolved_day
from read_snapshot import ReadWindow
from service import dump, now


def action_card(b,a,i):
    a_id = a["id"]
    u = b.c.execute("""SELECT u.day,u.is_baseline FROM plan_unit_actions m
        JOIN plan_units u ON m.unit_id=u.id WHERE m.action_id=? AND m.active=1
        AND u.status='scheduled'""",(a_id,)).fetchone()
    details = json.loads(i["details_json"] or "{}")
    standalone = isinstance(details,dict) and details.get("singleActionId")==a_id
    return {"id":a_id, "kind":"action", "title":a["title"],
        **({"standalone":True} if standalone else {}),
        "subject":i["title"], "minutes":a["estimated_minutes"], "criterion":a["completion_criterion"],
        "state":a["status"], "due":i["due_at"], "note":a["note"], "day":u[0] if u else None,
        "baseline":bool(u[1]) if u else False}


def event_card(b,e):
    return {"id":e["id"],"kind":"calendar","title":e["title"],
        "start":e["starts_at"],"end":e["ends_at"],"zone":e["timezone"],"state":e["status"],
        **facts(b.c,e["id"])}


def visible_cards(b, ids):
    # Never render the model's description as a saved business record. Fetch
    # the same rows as the writer, in the user's requested display order.
    rows = {}
    for key in ids:
        if key in rows:
            continue
        if b.c.execute("SELECT 1 FROM plan_units WHERE id=? AND status IN ('scheduled','completed')",
                       (key,)).fetchone():
            for member in b.unit(key)["members"]:
                a = b.one("actions",member["action_id"])
                if a["status"]!="deleted" and a["id"] not in rows:
                    rows[a["id"]] = action_card(b,a,b.one("items",a["item_id"]))
            continue
        i = b.c.execute("SELECT * FROM items WHERE id=? AND status!='deleted'",(key,)).fetchone()
        if i:
            rows[key] = {"id":i["id"],"kind":"item","title":i["title"],"state":i["status"],
                         "due":i["due_at"],"outcome":i["outcome"],"scope":i["method_scope"],"progress":i["progress"]}
            continue
        a = b.c.execute("SELECT * FROM actions WHERE id=? AND status!='deleted'",(key,)).fetchone()
        if a:
            rows[key] = action_card(b,a,b.one("items",a["item_id"]))
            continue
        e = b.c.execute("SELECT * FROM calendar_events WHERE id=? AND status!='cancelled'",(key,)).fetchone()
        if e:
            rows[key] = event_card(b,e)
            continue
        knowledge = b.query("knowledge",id=key)["records"]
        if knowledge:
            rows[key] = mind_memory.card(knowledge[0])
    # A historical/deactivated record is not a present fact. Do not turn a
    # missing optional view into a failed, retried or reconstructed answer.
    return list(rows.values())


def draft_text(plan, count):
    # A single definition for the editable text shown on the phone and checked on send.
    start = f"把引用的 {count} 项按刚才的"
    if "days" in plan:
        return start+"多日建议安排，日期、顺序和保底不变。"
    end = f"其中前 {plan['baseline']} 组作为保底。" if plan["baseline"] else "都作为进阶。"
    qualifier = "时刻仅供参考，不新增日程。" if plan.get("timeline") else ""
    return start+f"建议排到 {plan['day']}，顺序不变，"+end+qualifier


def describe(cards, suggested):
    """Plain summary for history, accessibility, and callers without a card renderer."""
    labels = []
    for card in cards[:3]:
        parts = [card["title"][:120]]
        if card["kind"]=="action":
            if card["day"]:
                parts.append(card["day"])
            n = card["minutes"]
            parts.append(f"预计 {n} 分钟" if n is not None else "用时待定")
        if card["kind"]=="calendar":
            parts.extend([card["start"],card["end"]])
            parts.extend(card[k][:120] for k in ("location","note") if card.get(k))
        labels.append("，".join(parts))
    more = f"等 {len(cards)} 条" if len(cards)>3 else ""
    phrase = "。".join(s.removesuffix("。") for s in labels)+more
    return ("建议安排，尚未执行。" if suggested else "")+phrase+("" if phrase.endswith(("？","！","?","!")) else "。")


def _date_choice(b, job, body, guidance):
    """Re-read the original input and committed rows, including after approval.

    A confirmation can outlive its original Workbench. The receipt never
    relies on the provider or the client to name a date or supply target IDs.
    """
    if (body.get("changes") not in (["createItem","decompose"],["createSingleAction"]) or body["total"]!=1 or
            not ((guidance or {}).get("unresolvedDay") or job["approval_status"]=="pending")):
        return
    card = body["cards"][0]
    if card["kind"]!="action" or card["state"]!="pending" or card.get("due"):
        return
    context = json.loads(job["context_json"])
    if (context.get("entry") or context.get("material") or json.loads(job["ui_refs"])
            or b.c.execute("SELECT 1 FROM chat_parcels WHERE input_id=?",(job["input_id"],)).fetchone()):
        return
    window = ReadWindow.capture(b.c,now())
    clue = unresolved_day(job["text"],{"inputRecordedAt":job["captured_at"],"timeZone":window.zone})
    if not clue:
        return
    label,day = clue
    action = b.one("actions",card["id"])
    subject = b.one("items",action["item_id"])
    policy = b.permissions()["actions"]
    if (policy!="deny" and subject["status"]=="active" and subject["source_input_id"]==job["input_id"]
            and not subject["due_at"] and day>=window.today):
        single = body["changes"]==["createSingleAction"]
        name = "引用待办" if single else "引用待办所属事项"
        body["dateChoice"] = dict(actionId=card["id"],itemId=None if single else subject["id"],day=day,
            revision=b.rev()+1,asOf=window.today,confirm=policy=="confirm",
            draft=f"把{name}的截止日设为 {day}。")
    return f"你提到的「{label}」还没设为截止日。"


def record(b, job, commands, results, guidance=None):
    if not installed(b.c):
        return
    body = {}
    if guidance and guidance.get("trial") and not commands:
        body["trial"] = guidance["trial"]
    if guidance and guidance.get("local") and not commands:
        body["local"] = guidance["local"]
    cards = {}
    action_ids, subjects = [], []
    for cmd, result in zip(commands,results):
        kind, p = cmd["type"], cmd["payload"]
        if kind == "createItem":
            subjects.append(result["itemId"])
        elif kind in ("editItem","deleteItem","suspend","resume","finishItem","reopenItem","waitForFeedback","setItemScope"):
            i = b.one("items",result.get("itemId") or p["itemId"])
            cards["item",i["id"]] = {"id":i["id"],"kind":"item","title":i["title"],"state":i["status"],"due":i["due_at"]}
            cards["item",i["id"]].update(outcome=i["outcome"],scope=i["method_scope"],progress=i["progress"])
            if kind=="editItem" and "progress" in p and i["progress"] is None:
                cards["item",i["id"]]["progressCleared"] = True
            if kind=="waitForFeedback":
                question = b.c.execute("SELECT question FROM item_waits WHERE item_id=? ORDER BY rowid DESC LIMIT 1",
                                       (i["id"],)).fetchone()
                if question:
                    cards["item",i["id"]]["question"] = question[0]
        elif kind=="setDirection":
            d = b.one("day_directions",result["directionId"])
            cards["direction",d["id"]] = {"kind":"direction","id":d["id"],"day":d["day"],
                "title":d["intended_outcome"],"subject":b.one("items",d["item_id"])["title"]}
        elif kind=="reorderPlan":
            for u in b.live(p["day"]):
                action_ids.extend(m["action_id"] for m in b.unit(u["id"])["members"])
        elif kind in ("createCalendar","editCalendar","cancelCalendar"):
            e = b.one("calendar_events",result["calendarId"])
            cards["calendar",e["id"]] = event_card(b,e)
        elif kind in ("setMethod","setKnowledge","retireKnowledge"):
            k = b.one("personal_knowledge",result["knowledgeId"])
            cards["knowledge",k["id"]] = mind_memory.card(k)
        if "actionId" in result:
            action_ids.append(result["actionId"])
        action_ids.extend(result.get("actionIds",[]))
        action_ids.extend(result.get("deletedActionIds",[]))
        for key in ("unitId","returnedUnitId"):
            if result.get(key):
                action_ids.extend(m["action_id"] for m in b.unit(result[key])["members"])
    for a_id in dict.fromkeys(action_ids):
        a = b.one("actions",a_id)
        i = b.one("items",a["item_id"])
        if i["id"] in subjects:
            subjects.remove(i["id"])
        cards["action",a_id] = action_card(b,a,i)
    for item_id in subjects:
        i = b.one("items",item_id)
        cards["item",item_id] = {"id":item_id,"kind":"item","title":i["title"],"state":i["status"],"due":i["due_at"]}
    methods = mind_memory.record_methods(b,commands)
    if methods:
        body["methods"] = methods
    if cards:
        body["changes"] = list(dict.fromkeys(c["type"] for c in commands))
        body["cards"] = list(cards.values())[:24]
        body["total"] = len(cards)
    if guidance and not commands and guidance.get("relief"):
        relief = body["relief"] = guidance["relief"]
        groups = relief.get("returnWhole",[])
        if (relief.get("canPropose") and relief["status"]=="suggestion" and groups
                and sum(g["count"] for g in groups)<=30
                and all(g["count"]==len(g["actionIds"]) for g in groups)):
            relief["draft"] = (f"把引用的这 {len(groups)} 组从 {relief['day']} 退回待安排。"
                               "保留其他安排，不删除行动。")
    caption = _date_choice(b,job,body,guidance) if len(commands) in (1,2) else None
    if guidance and not commands and guidance.get("referenceEstimate"):
        body["referenceEstimate"] = guidance["referenceEstimate"]
    if guidance and not commands and guidance.get("resultCheck"):
        body["resultCheck"] = guidance["resultCheck"]
    if guidance and not commands and guidance.get("adjustments"):
        body["adjustments"] = guidance["adjustments"]
    if guidance and not commands and guidance.get("acceptedPlans"):
        body["acceptedPlans"] = guidance["acceptedPlans"]
    if guidance and not commands and guidance.get("planChanges"):
        body["planChanges"] = guidance["planChanges"]
    if guidance and (commands or guidance.get("show") or guidance.get("choices") or guidance.get("review")):
        if not commands and guidance.get("show"):
            visible = visible_cards(b,guidance["show"])
            if visible:
                body.update(view=True,cards=visible[:24],total=len(visible))
                if guidance.get("cardAnswer"):
                    body["cardAnswer"] = True
                    caption = describe(visible,guidance.get("suggestion"))
                if guidance.get("pickOne") and len(visible)==len(guidance["show"]):
                    body["pickOne"] = guidance["pickOne"]
                if guidance.get("suggestion") and len(visible)==len(guidance["show"])<=24:
                    plan = guidance["suggestion"]
                    extras = secondary_options(plan,len(visible),b.permissions()["planning"]=="confirm")
                    body["suggestion"] = {**plan,"draft":draft_text(plan,len(visible)),**extras}
        # Only trusted local code produces buttons. No arbitrary model action or HTML.
        if not commands and guidance.get("choices"):
            body["choices"] = guidance["choices"][:4]
        if guidance.get("facts"):
            body["facts"] = guidance["facts"][:6]
        timeline = guidance.get("timeline")
        if timeline and len(body.get("cards",[]))==len(timeline["spans"]):
            for card, example in zip(body["cards"],timeline["spans"]):
                card["exampleTime"] = example
        if guidance.get("review"):
            body["review"] = guidance["review"]
    if body:
        b.c.execute("INSERT INTO mind_receipts(job_id,body) VALUES(?,?)",(job["id"],dump(body)))
    return caption


def attach(c, messages):
    if not installed(c):
        return
    by_id = {r["jobId"]:r for r in messages if r["status"]=="succeeded"}
    # Read only the current conversation's receipts. Do not decode or scan
    # large bodies belonging to other threads when opening a short chat.
    keys = list(by_id)
    for start in range(0,len(keys),400):
        batch = keys[start:start+400]
        marks = ",".join("?" for _ in batch)
        for job_id,raw in c.execute(f"SELECT job_id,body FROM mind_receipts WHERE job_id IN ({marks})",batch):
            by_id[job_id]["receipt"] = json.loads(raw)
