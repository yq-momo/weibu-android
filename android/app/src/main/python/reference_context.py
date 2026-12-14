"""Enrich explicit page references inside the caller's single read snapshot.

A reference names a subject. It never changes the command policy or the
user's words. Labels, summaries and completion supplied by a client are
not facts. A queued input may outlive the plan, date or record it cited.
"""
import datetime as dt
from zoneinfo import ZoneInfo

from growth import project_growth
from service import dump, required_text


def civil(value):
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError('invalid reference date')
    result = dt.date.fromisoformat(value)
    if result.isoformat() != value:
        raise ValueError('invalid reference date')
    return result


def reference(kind, raw):
    """Only preserve the identity and civil time needed to find the subject."""
    ident = required_text(raw.get('id'))
    result = {'type': kind, 'id': ident}
    if kind == 'day':
        day = civil(ident.removeprefix('day:')).isoformat()
        if raw.get('date', day) != day:
            raise ValueError('conflicting reference dates')
        result['date'] = day
    elif kind == 'period':
        first, last = civil(raw.get('startDate')), civil(raw.get('endDate'))
        if first > last:
            raise ValueError('invalid reference period')
        result.update(id=f'period:{first}:{last}', startDate=str(first), endDate=str(last))
    elif kind in ('action', 'calendar') and 'date' in raw:
        result['date'] = civil(raw['date']).isoformat()
    return result


def current_preferences(rows, stamp, ident=None):
    """Same live version and provenance for the reader and the conversation.

    No previous versions, raw input or adjacent conversations. A manual
    reason string in a legacy AI batch is not a statement by the user.
    """
    where = ' AND k.id=?' if ident is not None else ''
    args = (stamp, stamp, ident) if ident is not None else (stamp, stamp)
    return rows(f"""
        SELECT k.id, k.content AS title, k.certainty AS source,
               k.scope, k.version, k.valid_until AS validUntil, r.changed_at AS changedAt,
               CASE WHEN p.method_version='gateway-rc1-confirmed' THEN 1 ELSE 0 END AS confirmed,
               CASE WHEN d.actor='ai' THEN COALESCE(NULLIF(p.reason,''),
                       CASE WHEN d.kind='setMethod' THEN r.reason END)
                    WHEN d.actor='user' THEN r.reason END AS evidence
        FROM personal_knowledge k
        LEFT JOIN knowledge_revisions r ON r.knowledge_id=k.id AND r.version=k.version
        LEFT JOIN decision_log d ON d.id=r.source_decision_id
        LEFT JOIN decision_log p ON p.kind='chat_batch' AND p.status='applied' AND p.id=(
            SELECT MIN(dst_id) FROM trace_edges
            WHERE src_kind='decision' AND src_id=d.id AND dst_kind='decision'
                AND relation='result_of' HAVING COUNT(*)=1)
        WHERE k.status='active'
          AND (k.valid_from IS NULL OR julianday(k.valid_from)<=julianday(?))
          AND (k.valid_until IS NULL OR julianday(k.valid_until)>julianday(?))
          {where} ORDER BY k.id""", args)


class ReferenceReader:
    """All reads share the gateway's time window and connection."""

    def __init__(self, business, window):
        self.b = business
        self.window = window
        self.zone = ZoneInfo(window.zone)
        self.growth = None

    def selected(self, refs):
        objects = []
        for raw in refs:
            kind = raw['type']
            try:
                # Older saved jobs had untyped or unvalidated date strings.
                ref = reference(kind, raw)
            except (TypeError, ValueError, OverflowError):
                objects.append({'type': kind, 'unavailable': 'invalid_saved_reference'})
                continue
            if kind == 'period':
                days = self.recorded_days(ref['startDate'], ref['endDate'])
                objects.append({**ref, 'context': days})
                continue
            key = ref['date'] if kind == 'day' else ref['id']
            data = self.b.query(kind, id=key, stamp=self.window.stamp)
            obj = {**ref, 'data': data}
            records = data['records']
            if kind == 'day':
                obj['context'] = self.day(key)
            elif not records:
                obj['unavailable'] = 'no_current_record'
            elif kind == 'action':
                obj['context'] = self.action(records[0])
            elif kind == 'item':
                obj['context'] = self.item(key)
            elif kind == 'calendar':
                item = records[0]
                local = [dt.datetime.fromisoformat(item[k]).astimezone(self.zone)
                         for k in ('starts_at', 'ends_at')]
                obj['context'] = {'timeZone': self.window.zone,
                                  'localStart': local[0].isoformat(), 'localEnd': local[1].isoformat()}
            elif kind == 'knowledge':
                live = current_preferences(self.b.rows, self.window.stamp, key)[0]
                obj['context'] = {k: live[k] for k in ('source', 'confirmed', 'changedAt', 'evidence')}
            objects.append(obj)
        return objects

    def limited(self, sql, args, limit=16):
        rows = self.b.rows(sql + ' LIMIT ?', (*args, limit + 1))
        return {'records': rows[:limit], 'truncated': len(rows) > limit}

    def recorded_days(self, first, last):
        if self.growth is None:
            try:
                self.growth = project_growth(self.b.c, self.window.today, self.window.zone)[0]
            except (TypeError, ValueError, KeyError):
                self.growth = []
        days = [r for r in self.growth if first <= r['date'] <= last]
        # The date range is explicit. Do not turn an unrecorded day into a zero.
        return {'recordedDays': days[:7], 'truncated': len(days) > 7,
                'basis': 'verified_plan_day_credit_only'}

    def day(self, key):
        day = civil(key)
        out = {'localDate': key, 'timeZone': self.window.zone}
        # A day may have real events or directions and no day_plans record.
        out['orderedActions'] = self.limited("""
            SELECT u.id AS unitId,u.position,u.protection,u.is_baseline AS baseline,
                   m.member_position AS withinUnit,a.id,a.title,a.status,a.estimated_minutes AS minutes
            FROM plan_units u JOIN plan_unit_actions m ON m.unit_id=u.id
            JOIN actions a ON a.id=m.action_id
            WHERE u.day=? AND u.status IN ('scheduled','completed') AND a.status!='deleted'
            ORDER BY u.position,m.member_position IS NULL,m.member_position,a.id""", (key,), 32)
        out['directions'] = self.limited("""
            SELECT item_id AS itemId,intended_outcome AS text FROM day_directions
            WHERE status='active' AND day=? ORDER BY id""", (key,))
        start = dt.datetime.combine(day, dt.time.min, self.zone)
        end = (start + dt.timedelta(days=1) if day < dt.date.max else
               dt.datetime.combine(day, dt.time.max, self.zone))
        out['calendar'] = self.limited("""
            SELECT id,title,starts_at,ends_at,timezone,status
            FROM calendar_events WHERE status!='cancelled'
              AND julianday(starts_at)<julianday(?) AND julianday(ends_at)>julianday(?)
            ORDER BY julianday(starts_at),id""", (end.isoformat(), start.isoformat()))
        if key <= self.window.today:
            out['credit'] = self.recorded_days(key, key)
        return out

    def action(self, record):
        ident = record['id']
        out = {}
        if record.get('item_id'):
            item = self.b.query('item', id=record['item_id'], stamp=self.window.stamp)
            out['item'] = item['records'][0] if item['records'] else None
            stage = self.b.rows("""SELECT s.id,s.outcome,s.target_date,s.status
                FROM stages s JOIN actions a ON a.stage_id=s.id AND a.item_id=s.item_id
                WHERE a.id=? AND s.status!='deleted'""", (ident,))
            if stage:
                out['stage'] = stage[0]
        units = self.b.rows("""
            SELECT u.id,u.day,u.position,u.is_baseline AS baseline,u.protection,u.status
            FROM plan_units u JOIN plan_unit_actions m ON m.unit_id=u.id
            WHERE m.action_id=? AND u.status IN ('scheduled','completed')
            ORDER BY u.created_at DESC,u.id DESC LIMIT 1""", (ident,))
        out['planUnit'] = unit = units[0] if units else None
        if unit:
            unit['members'] = self.limited("""
                SELECT a.id,a.title,a.status FROM plan_unit_actions m JOIN actions a ON a.id=m.action_id
                WHERE m.unit_id=? AND a.status!='deleted'
                ORDER BY m.member_position IS NULL,m.member_position,a.id""", (unit['id'],))
        return out

    def item(self, key):
        return {
            'steps': self.limited("""
                SELECT a.id,a.title,a.status,a.estimated_minutes AS minutes,u.day,u.position
                FROM actions a LEFT JOIN plan_unit_actions m ON m.action_id=a.id AND m.active=1
                LEFT JOIN plan_units u ON u.id=m.unit_id AND u.status='scheduled'
                WHERE a.item_id=? AND a.status!='deleted'
                ORDER BY a.status='completed',u.day IS NULL,u.day,u.position,a.updated_at DESC,a.id""", (key,)),
            'directions': self.limited("""
                SELECT day,intended_outcome AS text FROM day_directions
                WHERE status='active' AND item_id=? ORDER BY day,id""", (key,)),
        }


def initial_budget(frame, limit=90000):
    """Preserve the cited subjects even if a broad context is too long.

    No silent loss of evidence. Each omitted scope is named. query_objects,
    get_context and review are still available to retrieve narrower facts.
    """
    if not frame['refs'] or len(dump(frame)) <= limit:
        return frame
    result = dict(frame, truncated=True, omitted=[])
    for field in ('current', 'linkedAdvancement', 'applicableMethodCandidates'):
        if field in result:
            result.pop(field)
            result['omitted'].append(field)
            if len(dump(result)) <= limit:
                return result
    # Extremely long free text can exceed the budget by itself. Keep every
    # identity, then allocate space to each subject without changing order.
    small = [{**ref, 'truncated': True} for ref in frame['refs']]
    result['objects'] = small
    result['omitted'].append('some_object_details')
    available = limit - len(dump(result))
    for i, obj in sorted(enumerate(frame['objects']), key=lambda pair: len(dump(pair[1]))):
        cost = len(dump(obj)) - len(dump(small[i]))
        if cost <= available:
            small[i] = obj
            available -= cost
    return result
