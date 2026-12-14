"""Optional, versioned event facts. Keep legacy timestamps and audited seed intact."""

import datetime as dt
import re
from zoneinfo import ZoneInfo

from service import Conflict, required_text


def install(c):
    c.execute("""CREATE TABLE IF NOT EXISTS mind_calendar_facts(
        decision_id TEXT PRIMARY KEY REFERENCES decision_log(id),
        calendar_id TEXT NOT NULL REFERENCES calendar_events(id),
        revision INTEGER NOT NULL, location TEXT, note TEXT)""")
    c.execute("""CREATE INDEX IF NOT EXISTS mind_calendar_versions
        ON mind_calendar_facts(calendar_id, revision)""")


def facts(c, event_id, revision=None):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='mind_calendar_facts'").fetchone():
        return {}
    row = c.execute("""SELECT location,note FROM mind_calendar_facts
        WHERE calendar_id=? AND revision<=? ORDER BY revision DESC,rowid DESC LIMIT 1""",
        (event_id,revision if revision is not None else 2**63-1)).fetchone()
    return {"location":row[0],"note":row[1]} if row else {}


def annotate(c, events, *, intervals=None):
    if not events or not c.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='mind_calendar_facts'").fetchone():
        return
    # A day-spanning event can create several slices; read only once per event.
    ids = list(dict.fromkeys(event["id"] for event in events))
    by_id = {}
    for start in range(0,len(ids),500):
        batch = ids[start:start+500]
        slots = ",".join("?" for _ in batch)
        for key,start,end,zone,version,place,note in c.execute(f"""
            SELECT e.id,e.starts_at,e.ends_at,e.timezone,f.revision,f.location,f.note
            FROM calendar_events e LEFT JOIN mind_calendar_facts f ON f.rowid=(
              SELECT rowid FROM mind_calendar_facts other WHERE other.calendar_id=e.id
              ORDER BY other.revision DESC,other.rowid DESC LIMIT 1)
            WHERE e.id IN ({slots})""",batch):
            if intervals is not None:
                # A day may show only a slice of a longer event. Preserve
                # read_week's exact row format and send one interval per event.
                intervals[key] = {"startAt":start,"endAt":end,"timeZone":zone}
            if version is not None:
                by_id[key] = {"location":place,"note":note}
    for event in events:
        event.update(by_id.get(event["id"],{}))


def store(b, event_id, values, revision):
    if not values:
        return
    for key,limit in (("location",300),("note",2000)):
        if values.get(key) is not None and len(required_text(values[key]))>limit:
            raise ValueError("calendar detail too long")
    previous = facts(b.c,event_id)
    merged = {**previous,**values}
    if previous != merged:
        b.c.execute("INSERT INTO mind_calendar_facts VALUES(?,?,?,?,?)",
                    (b._audit_ids[-1],event_id,revision,merged.get("location"),merged.get("note")))


def manual_interval(values):
    """Only the manual HTTP form can submit local times. Resolve on the
    business server, which also owns the timezone database. Preserve every
    timestamp the user did not edit, including seconds and the DST fold.
    """
    fields = (("startsLocal","startsAt"),("endsLocal","endsAt"))
    if not any(key in values for key,_ in fields):
        return values
    if any(at in values for _,at in fields):
        raise ValueError("mixed calendar time formats")
    zone = ZoneInfo(required_text(values["timezone"]))
    result = dict(values)
    for key,at in fields:
        if key not in result:
            continue
        local = required_text(result.pop(key))
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]{1,6})?)?",local):
            raise ValueError("invalid local timestamp")
        value = dt.datetime.fromisoformat(local).replace(tzinfo=zone)
        if not 1000<=value.year<=9998:
            raise ValueError("invalid calendar year")
        if value.utcoffset()!=value.replace(fold=1).utcoffset():
            if value.astimezone(dt.timezone.utc).astimezone(zone).replace(tzinfo=None)!=value.replace(tzinfo=None):
                raise Conflict("时钟在这里向前跳过了这个时间，请重新选择。")
            raise Conflict("时钟回拨时这个时间会出现两次，请换个时间，或在对话中指明时差。")
        result[at] = value.isoformat()
    if "startsAt" in result and "endsAt" in result and (
            dt.datetime.fromisoformat(result["endsAt"]) <= dt.datetime.fromisoformat(result["startsAt"])):
        raise Conflict("结束时间要晚于开始时间。")
    return result
