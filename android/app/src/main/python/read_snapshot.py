"""SQLite snapshots last one read. The validity of the evidence spans one attempt."""
import datetime as dt
from contextlib import contextmanager
from dataclasses import dataclass
from zoneinfo import ZoneInfo


@contextmanager
def read_snapshot(connection):
    """Never complete or roll back a transaction owned by the caller."""
    own = not connection.in_transaction
    if own:
        connection.execute('BEGIN')
    try:
        yield connection
    finally:
        if own and connection.in_transaction:
            connection.execute('ROLLBACK')


@dataclass(frozen=True)
class ReadWindow:
    stamp: str
    zone: str
    today: str
    next_change: float | None

    @classmethod
    def capture(cls, connection, stamp):
        # The turn can query any active knowledge, including a scope that was
        # empty on the first read. Track only the next boundary, never its content.
        # Match the SQLite date semantics used to filter those rows.
        zone, boundary = connection.execute("""
            SELECT timezone, (SELECT min(boundary) FROM (
                SELECT julianday(valid_from) AS boundary FROM personal_knowledge
                WHERE status='active' AND valid_from IS NOT NULL
                UNION ALL
                SELECT julianday(valid_until) FROM personal_knowledge
                WHERE status='active' AND valid_until IS NOT NULL
            ) WHERE boundary > julianday(?))
            FROM app_state WHERE id=1
        """, (stamp,)).fetchone()
        zone = zone or 'Asia/Shanghai'
        day = dt.datetime.fromisoformat(stamp).astimezone(ZoneInfo(zone)).date()
        return cls(stamp, zone, day.isoformat(), boundary)

    def current(self, connection, stamp):
        zone, instant = connection.execute(
            'SELECT timezone, julianday(?) FROM app_state WHERE id=1', (stamp,)
        ).fetchone()
        if (zone or 'Asia/Shanghai') != self.zone:
            return False
        at = dt.datetime.fromisoformat(stamp)
        return (at >= dt.datetime.fromisoformat(self.stamp)
                and at.astimezone(ZoneInfo(self.zone)).date().isoformat() == self.today
                and (self.next_change is None or instant < self.next_change))
