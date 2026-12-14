"""One-off actions on the existing v0.10 journal and foreign keys.

An explicit 1:1 owner satisfies actions.item_id and the ready-pool view. It
is never an independently actionable goal. Only the creation command sets
the marker. A similar title or a single pending step proves nothing about
an existing item. No schema migration or backfill of guessed relationships.
"""

from service import dump, required_text, uid


PARENT = "json_extract(details_json,'$.singleActionId') IS NULL"


def check_parent(connection, item_id):
    if connection.execute(
        f"SELECT 1 FROM items WHERE id=? AND NOT ({PARENT})", (item_id,)
    ).fetchone():
        raise ValueError('independent action has no editable parent item')


def create_single(b, payload, stamp, base, minutes, due):
    title = required_text(payload['title'])
    criterion, note = payload.get('completionCriterion'), payload.get('note')
    if any(v is not None and not isinstance(v, str) for v in (criterion, note)):
        raise ValueError('invalid action text')
    if b.actor == 'ai':
        # One scope for pending independent work. Never match merely on
        # subject or reject a genuinely different note/deadline or repeat.
        def norm(value):
            return ' '.join((value or '').split()).casefold()

        pending = b.c.execute(
            f"""SELECT a.title,a.completion_criterion,a.note FROM actions a
                JOIN items i ON i.id=a.item_id WHERE a.status='pending'
                AND i.due_at IS ? AND NOT ({PARENT})""", (due,)
        )
        key = tuple(map(norm, (title, criterion, note)))
        if any(tuple(map(norm, row)) == key for row in pending):
            raise ValueError('duplicate pending independent action; reuse or edit existing action')

    owner, action_id = uid(), uid()
    b.c.execute(
        """INSERT INTO items(id,title,due_at,details_json,created_at,updated_at)
           VALUES(?,?,?,?,?,?)""",
        (owner, title, due, dump({'singleActionId': action_id}), stamp, stamp),
    )
    b.c.execute(
        """INSERT INTO actions(id,item_id,title,completion_criterion,estimated_minutes,
           note,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)""",
        (action_id, owner, title, criterion, minutes, note, stamp, stamp),
    )
    b.audit('createSingleAction', stamp, base, [{'type': 'action', 'id': action_id}], None, None)
    return {'actionId': action_id}


def sync_owner(connection, action_id, stamp):
    """An edit or retirement of a single action has only one public subject."""
    connection.execute(
        """UPDATE items SET title=(SELECT title FROM actions WHERE id=?),
           status=CASE WHEN EXISTS(SELECT 1 FROM actions WHERE id=? AND status='deleted')
                       THEN 'deleted' ELSE status END,updated_at=?
           WHERE id=(SELECT item_id FROM actions WHERE id=?)
             AND json_extract(details_json,'$.singleActionId')=?""",
        (action_id, action_id, stamp, action_id, action_id),
    )


def expose_actions(rows, key, owners):
    """Apply the same boundary to page data, planning candidates and model lookups."""
    for row in rows:
        owner = owners.get(row.get(key))
        if owner is not None and owner['singleActionId'] == row['id']:
            row[key] = None
            row['standalone'] = True
            row['actionDueAt'] = owner['due_at']


def public_actions(b, records):
    ids = {row['item_id'] for row in records if row.get('item_id')}
    if not ids:
        return
    # Query and planner both cap an individual page at 500 records.
    marks = ','.join('?' for _ in ids)
    rows = b.rows(
        f"""SELECT id,due_at,json_extract(details_json,'$.singleActionId') AS singleActionId
            FROM items WHERE id IN ({marks}) AND NOT ({PARENT})""", tuple(ids)
    )
    expose_actions(records, 'item_id', {i['id']: i for i in rows})
