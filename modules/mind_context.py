"""Read the minimal structured facts needed by the local assistant. Never project this wholesale."""
import datetime as dt
import json
import re
from single_actions import PARENT, public_actions
import unicodedata

from mind_controls import targets
from mind_memory import related_context
import mind_trials
import mind_results
import mind_reference
from mind_review import adjustments, direct_count, plan_changes, plan_followup, review_counts
from mind_time import dates
from mind_relief import returned_from, scheduled_groups


def normalize(text):
    return re.sub(r"[\W_]+", " ", unicodedata.normalize("NFKC", text).casefold()).strip()


def enrich(b, stored, frame, window, draft=None):
    """Called inside the same read snapshot as the ordinary frame. No provider calls here."""
    text = stored["text"]
    frame["acceptedPlans"] = plan_followup(b,frame,text,window.stamp)
    trail = adjustments(b,frame,text)
    frame["adjustments"] = trail if trail and trail["rows"] else None
    if trail and not trail["rows"]:
        frame["noAdjustments"] = {k:trail[k] for k in ("from","to","title")}
    frame["planChanges"] = (None if any(x["type"] in ("item","action") for x in frame["refs"])
                            else plan_changes(b,frame,text))
    frame["counts"] = review_counts(b,frame,text) if frame["entry"].get("type")=="review" or re.search(
        "复盘|回看|回顾|勾|做完|完成|撤[销掉回]|有效几|算数|多少步",text) else None
    frame["simpleCount"] = direct_count(b,frame,text)
    frame["resultCheck"] = mind_results.selected(b,frame)
    if reply:=mind_results.direct_order(frame,text):
        frame["orderRead"] = (reply,mind_results.citation(frame["resultCheck"],text))
    if re.search("用时|多久|耗时|花了|实际|勾|撤[销掉回]|算数|记录|做完|完成|进度|进展|结果",text):
        frame["actionHistory"] = related_events(b,frame,text)
    if "current" not in frame:
        return
    frame["floors"] = targets(b.c, window.today)
    frame["asOfStamp"] = window.stamp
    frame["bufferTrial"] = mind_trials.active(b.c,window.stamp)
    frame["policy"] = b.permissions()
    frame["scopedKnowledge"] = related_context(b,text,frame["refs"],window.stamp)
    frame["scheduled"] = scheduled_groups(b,window.today) if frame["current"]["plans"] else {}
    # Fetch the previous turn, not an arbitrary earlier successful edit after a rejection.
    prev = b.c.execute("""
        SELECT j.status,r.body,j.updated_at,j.id FROM chat_delivery d
        JOIN ai_jobs j ON j.id=d.job_id JOIN raw_inputs x ON x.id=j.input_id
        LEFT JOIN mind_receipts r ON j.id=r.job_id WHERE x.conversation_id=?
        AND d.rowid < (SELECT rowid FROM chat_delivery WHERE job_id=?)
        ORDER BY d.rowid DESC LIMIT 1""",(stored["conversation_id"], stored["id"])).fetchone() if b.c.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='chat_delivery'").fetchone() else None
    frame["last"] = {}
    if prev and prev[0]=="succeeded" and prev[1]:
        delta = dt.datetime.fromisoformat(stored["captured_at"])-dt.datetime.fromisoformat(prev[2])
        if dt.timedelta() <= delta <= dt.timedelta(hours=2):
            frame["last"] = json.loads(prev[1])
            age = dt.datetime.fromisoformat(window.stamp)-dt.datetime.fromisoformat(prev[2])
            if dt.timedelta() <= age <= dt.timedelta(hours=2):
                frame["lastJob"] = prev[3]
            if frame["last"].get("cards"):
                frame["last"]["cards"] = [card for card in frame["last"]["cards"]
                    if card["kind"]!="knowledge" or b.query("knowledge",id=card["id"],
                        stamp=window.stamp)["records"]]
    frame["referenceEstimate"] = mind_reference.lookup(b,frame,text,draft)
    limit = 120
    linked = [r["id"] for r in frame["refs"] if r["type"] in ("action","item")]
    linked.extend(card["id"] for card in frame["last"].get("cards",[]) if card.get("id"))
    placeholders = ",".join("?" for _ in linked) or "NULL"
    try:
        mentioned = [v for _,v in dates(text,frame)][:7]
    except (ValueError, OverflowError):
        mentioned = []
    days = [r["date"] for r in frame["refs"] if r.get("type")=="day" and isinstance(r.get("date"),str)]
    frame["mentionedDays"] = list(dict.fromkeys(days or mentioned))
    day_slots = ",".join("?" for _ in frame["mentionedDays"]) or "NULL"
    rows = b.rows(f"""
        SELECT a.id, a.item_id, a.title, a.estimated_minutes, a.completion_criterion,
               i.title AS subject, i.status AS item_status,i.method_scope, i.due_at,i.progress,
               u.id AS unit_id, u.day, u.is_baseline, u.protection,
               (SELECT COUNT(*) FROM plan_unit_actions ma WHERE ma.unit_id=u.id) AS members
        FROM actions a JOIN items i ON i.id=a.item_id
        LEFT JOIN plan_unit_actions m ON m.action_id=a.id AND m.active=1
        LEFT JOIN plan_units u ON u.id=m.unit_id AND u.status='scheduled'
        WHERE a.status='pending' AND i.status NOT IN ('deleted','completed')
        ORDER BY CASE WHEN a.id IN ({placeholders}) OR i.id IN ({placeholders}) THEN 0
                 WHEN instr(?,a.title)>0 OR instr(?,i.title)>0 THEN 1
                 WHEN u.day IN ({day_slots}) THEN 2 WHEN u.day=? THEN 3 ELSE 4 END,
                 i.due_at IS NULL,i.due_at,a.updated_at DESC,a.id LIMIT ?""",
        (*linked,*linked,text,text,*frame["mentionedDays"],window.today,limit+1))
    public_actions(b,rows)
    for row in rows:
        row.setdefault("standalone",False)
    # Literal recall over all open objects. No separate model call and no write authority.
    frame["duplicates"] = b.rows(f"""
        SELECT id,title,status FROM items WHERE {PARENT} AND status IN ('active','suspended')
        AND length(trim(title)) >= 2 AND instr(?,title)>0
        ORDER BY length(title) DESC,updated_at DESC,id LIMIT 6""", (text,))
    frame["focus"] = rows[:limit]
    frame["focusOverflow"] = len(rows)>limit
    # A later correction to "that step" may follow a day of discussion. Only
    # use a unique, unchanged pending action that this same conversation created.
    if len(rows)==1 and not linked and prev and re.search("原来那一步|之前那一步|上次那一步|原先那一步",text):
        frame["threadAction"] = thread_step(b,stored,rows[0])
    # The ordinary pool is capped and sorted by deadlines. Re-read a bounded set
    # of linked or literal matches from the exact ready view, never fabricate
    # readiness from a title, a UI reference or an old receipt.
    pool = frame["current"]["candidates"]
    if pool["truncated"]["ready"]:
        known = {a["id"] for a in pool["ready"]}
        wanted = [a["id"] for a in rows[:36] if a["id"] not in known and (
            a["item_id"] in linked or a["id"] in linked or a["title"] in text or a["subject"] in text)]
        if wanted:
            slots = ",".join("?" for _ in wanted)
            extra = b.rows(f"SELECT * FROM ready_action_pool WHERE id IN ({slots})",wanted)
            public_actions(b,extra)
            pool["ready"] = extra+pool["ready"]
    returns = returned_from(b,window.today,pool["ready"])
    if returns:
        names = {a["id"]:a["title"] for a in pool["ready"]}
        frame["setAside"] = {}
        for r in returns:
            frame["setAside"].setdefault(r["day"],[]).append(r["id"])
        frame["returnedFrom"] = [{**r,"title":names[r["id"]][:80]} for r in returns[:8]]
    frame["planningKnowledge"] = b.rows("""
        SELECT id,scope,version,content,certainty,kind,valid_until FROM personal_knowledge
        WHERE status='active' AND scope='planning' AND method_key IS NULL
        AND (valid_from IS NULL OR julianday(valid_from)<=julianday(?))
        AND (valid_until IS NULL OR julianday(valid_until)>julianday(?))
        ORDER BY updated_at DESC,id LIMIT 8""",(window.stamp,window.stamp))


def thread_step(b,stored,only):
    rows = b.rows("""SELECT j.status,j.updated_at,r.body,a.updated_at AS changed
        FROM chat_delivery d JOIN ai_jobs j ON d.job_id=j.id JOIN raw_inputs x ON x.id=j.input_id
        JOIN actions a ON a.id=? LEFT JOIN mind_receipts r ON r.job_id=j.id
        WHERE x.conversation_id=? AND d.rowid<(SELECT rowid FROM chat_delivery WHERE job_id=?)
        ORDER BY d.rowid DESC LIMIT 6""",(only["id"],stored["conversation_id"],stored["id"]))
    for row in rows:
        if row["status"]!="succeeded":
            return None
        if not row["body"]:
            continue
        receipt = json.loads(row["body"])
        if not receipt.get("cards"):
            continue
        cards = [c for c in receipt["cards"] if c["kind"]=="action"]
        delta = dt.datetime.fromisoformat(stored["captured_at"])-dt.datetime.fromisoformat(row["updated_at"])
        if (dt.timedelta()<=delta<=dt.timedelta(hours=48) and ({"decompose","createSingleAction"} & set(receipt.get("changes",())))
                and len(cards)==1 and cards[0]["id"]==only["id"] and only["title"]==cards[0]["title"]
                and dt.datetime.fromisoformat(row["changed"])<=dt.datetime.fromisoformat(row["updated_at"])):
            return only["id"]
        return None
    return None


def related_events(b,frame,text):
    """A few linked taps, not elapsed time, effort, or a reconstructed outcome."""
    ids = [x["id"] for x in frame["refs"] if x["type"] in ("action","item")]
    slots = ",".join("?" for _ in ids) or "NULL"
    rows = b.rows(f"""
        SELECT e.id, e.kind, e.occurred_at, e.action_id,
               a.title AS currentTitle, i.title AS currentItem, e.reverses_event_id,
               EXISTS(SELECT 1 FROM execution_events u WHERE u.kind='undone'
                      AND u.reverses_event_id=e.id) AS reversed
        FROM execution_events e JOIN actions a ON a.id=e.action_id
        JOIN items i ON i.id=a.item_id
        WHERE e.kind IN ('completed','undone') AND i.status!='deleted' AND a.status!='deleted'
        AND (i.id IN ({slots}) OR a.id IN ({slots})
             OR (length(i.title)>=2 AND instr(?,i.title)>0)
             OR (length(a.title)>=2 AND instr(?,a.title)>0))
        ORDER BY e.occurred_at DESC,e.rowid DESC LIMIT 7""",(*ids,*ids,text,text))
    if rows:
        return {"taps":rows[:6],"more":len(rows)>6,
                "meaning":"勾选或撤销是操作记录，没有开始计时，无法推出实际用时。标题为当前名称。"}
    return None


def explicit_targets(frame, text):
    """Trusted references win. A prior receipt can resolve a singular pronoun only."""
    refs = [x for x in frame["refs"] if x["type"] in ("item","action")]
    rows = frame.get("focus", [])
    if refs:
        return [a for a in rows if any(r["id"] == a["id" if r["type"]=="action" else "item_id"]
                                       for r in refs)]
    clean = normalize(text).replace(" ","")
    hits = []
    for a in rows:
        title, subject = [normalize(a[k]).replace(" ","") for k in ("title","subject")]
        if any(len(value)>=2 and value in clean for value in (title,subject)):
            hits.append(a)
    if hits:
        return hits
    if re.search(r"刚才|上个|上一[步项条个]|那[个项条步件]|这[个项条步件]|它|刚刚|说错|更正",text):
        cards = frame.get("last",{}).get("cards",())
        ids = {card["id"] for card in cards if card["kind"]=="action"}
        if len(ids) == 1:
            return [a for a in rows if a["id"] in ids]
    return []


def compact_facts(frame, selected):
    """A small summary of the strongest matches. The model still chooses its intended targets."""
    def short(a):
        return {k:a[k] for k in ("title","estimated_minutes","due_at","day","protection")
                if a.get(k) is not None}
    data = {"today":frame["today"]}
    if selected:
        data["selected"] = [short(a) for a in selected[:8]]
    return data
