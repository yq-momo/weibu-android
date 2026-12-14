"""Manual wall clocks remain distinct from model proposals and display slices."""
import datetime as dt
import unittest

import test_mind_dialog as ui
from mind_calendar import manual_interval, facts
from service import Conflict


class LocalClockTests(unittest.TestCase):
    def test_civil_clocks_and_non_whole_hour_offset(self):
        form = {"timezone":"Asia/Kathmandu","title":"灯光排练","location":"小剧场",
                "startsLocal":"2031-08-07T23:45","endsLocal":"2031-08-08T00:30"}
        result = manual_interval(form)
        self.assertEqual(result["startsAt"],"2031-08-07T23:45:00+05:45")
        self.assertEqual(result["endsAt"],"2031-08-08T00:30:00+05:45")
        self.assertNotIn("startsLocal",result)
        self.assertNotIn("startsAt",form)
        self.assertIs(manual_interval(result),result)
        for bad in ({"endsAt":result["endsAt"]},{"startsLocal":"2030-02-29T02:00"},
                    {"startsLocal":"2030-02-01T02:00+08:00"},{"startsLocal":"0001-01-01T00:00"}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                manual_interval({**form,**bad})
        with self.assertRaises(Conflict):
            manual_interval({**form,"endsLocal":form["startsLocal"]})

    def test_clocks_do_not_guess_a_fold_or_gap(self):
        def local(starts,ends):
            return manual_interval(dict(timezone="America/New_York",startsLocal=starts,endsLocal=ends))
        with self.assertRaisesRegex(Conflict,"跳过"):
            local("2025-03-09T02:30","2025-03-09T03:30")
        with self.assertRaisesRegex(Conflict,"回拨"):
            local("2025-11-02T01:15","2025-11-02T02:00")
        shifted=local("2025-03-09T01:30","2025-03-09T03:30")
        self.assertTrue(shifted["startsAt"].endswith("-05:00"))
        self.assertTrue(shifted["endsAt"].endswith("-04:00"))
        self.assertEqual(dt.datetime.fromisoformat(shifted["endsAt"])-dt.datetime.fromisoformat(shifted["startsAt"]),
                         dt.timedelta(hours=1))

    def test_origin_and_versioned_details_survive_text_only_edit(self):
        t=ui.DialogueTests()
        t.setUp()
        self.addCleanup(t.doCleanups)
        day=t.today
        original=dict(title="电台访谈",timezone="Asia/Tokyo",location="甲馆",note="带回执",
                      startsAt=day+"T14:05:45+09:00",endsAt=day+"T15:10:33+09:00")
        event=t.command("createCalendar",**original)["calendarId"]
        old=t.b.rev()
        t.command("editCalendar",calendarId=event,location="乙馆",note=None)
        view,=t.b.projection()["schedules"]
        self.assertEqual([view[k] for k in ("start","end","location","note")],["13:05","14:10","乙馆",None])
        self.assertNotIn("startAt",view)
        full=t.b.projection()["mind"]["eventIntervals"][event]
        self.assertEqual((full["startAt"],full["endAt"],full["timeZone"]),
                         (original["startsAt"],original["endsAt"],original["timezone"]))
        self.assertEqual(facts(t.b.c,event,old),{"location":"甲馆","note":"带回执"})
        self.assertEqual(facts(t.b.c,event),{"location":"乙馆","note":None})
        self.assertNotIn("startAt",t.b.projection(include_history=False)["schedules"][0])
        rev=t.b.rev()
        with self.assertRaises(ValueError):
            t.command("editCalendar",calendarId=event,title="失败",note="事"*2001)
        self.assertEqual(t.b.rev(),rev)
        self.assertEqual(t.b.projection()["schedules"][0]["title"],original["title"])
        t.command("cancelCalendar",calendarId=event)
        self.assertFalse(t.b.projection()["schedules"])
        self.assertFalse(t.b.rows("SELECT id FROM ai_jobs"))
