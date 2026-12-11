"""R1 regression: shared plan facts preserve page/model read contracts."""
import ast
import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "modules")]

from gateway import GatewayBusiness, init_db
from preview_fixtures import copy_empty_seed
from service import now, uid


def add_direction(business, item_id, day):
    stamp, direction_id = now(), uid()
    with business.operation("user", "fixtureDirection", "synthetic-direction"):
        with business.tx():
            business.c.execute(
                "INSERT OR IGNORE INTO day_plans(day,precision,updated_at) VALUES(?,'rough',?)",
                (day, stamp),
            )
            business.c.execute(
                "INSERT INTO day_directions(id,day,item_id,intended_outcome,updated_at) "
                "VALUES(?,?,?,?,?)",
                (direction_id, day, item_id, "合成方向事实", stamp),
            )
            business.c.execute("UPDATE app_state SET revision=revision+1 WHERE id=1")
    return {"id": direction_id, "date": day, "text": "合成方向事实", "itemId": item_id}


def add_past_scheduled_unit(business, day, action_id):
    stamp, unit_id = now(), uid()
    with business.operation("user", "fixturePastSchedule", "synthetic-past-plan"):
        with business.tx():
            business.c.execute(
                "INSERT INTO day_plans(day,precision,updated_at) VALUES(?,'detailed',?)",
                (day, stamp),
            )
            business.c.execute(
                "INSERT INTO plan_units(id,day,title,position,protection,created_at,is_baseline) "
                "VALUES(?,?,?,1,'normal',?,1)",
                (unit_id, day, "合成历史计划", stamp),
            )
            business.c.execute(
                "INSERT INTO plan_unit_actions(unit_id,action_id,active,member_position) "
                "VALUES(?,?,1,1)",
                (unit_id, action_id),
            )
            business.c.execute("UPDATE app_state SET revision=revision+1 WHERE id=1")
    return unit_id


def build_synthetic(path, scenario):
    copy_empty_seed(path)
    init_db(path)
    business = GatewayBusiness(path)
    tz_name = business.c.execute("SELECT timezone FROM app_state WHERE id=1").fetchone()[0]
    tz = ZoneInfo(tz_name or "Asia/Shanghai")
    today = dt.datetime.now(tz).date()
    day = lambda offset: str(today + dt.timedelta(days=offset))
    expected_plans = {}
    expected_directions = []
    expected_schedules = []

    def plan_for(date):
        return expected_plans.setdefault(
            date,
            {"date": date, "units": [], "baselineActionIds": [], "_baselinePrefix": True},
        )

    def add_schedule(date, action_ids, *, baseline=False):
        result = business.command(
            "schedule",
            {"day": date, "actionIds": action_ids, "baseline": baseline},
            uid(),
            business.rev(),
        )
        plan = plan_for(date)
        plan["units"].append({"id": result["unitId"], "actionIds": action_ids})
        if plan["_baselinePrefix"] and baseline:
            plan["baselineActionIds"].extend(action_ids)
        else:
            plan["_baselinePrefix"] = False

    try:
        item_ids = []
        action_ids = []
        if scenario == "typical":
            item_ids.append(
                business.command("createItem", {"title": "合成事项"}, uid(), business.rev())["itemId"]
            )
            action_ids.append(
                business.command(
                    "createAction",
                    {"itemId": item_ids[0], "title": "合成行动", "minutes": 25},
                    uid(),
                    business.rev(),
                )["actionId"]
            )
            add_schedule(day(0), action_ids, baseline=True)
        elif scenario == "full":
            item_ids.append(
                business.command("createItem", {"title": "合成事项"}, uid(), business.rev())["itemId"]
            )
            action_ids = [
                business.command(
                    "createAction",
                    {"itemId": item_ids[0], "title": f"合成行动 {i}", "minutes": 25},
                    uid(),
                    business.rev(),
                )["actionId"]
                for i in range(8)
            ]
            add_schedule(day(0), action_ids, baseline=True)
        elif scenario == "busy":
            item_ids.append(
                business.command("createItem", {"title": "合成事项"}, uid(), business.rev())["itemId"]
            )
            action_ids = [
                business.command(
                    "createAction",
                    {"itemId": item_ids[0], "title": f"合成行动 {i}", "minutes": 20},
                    uid(),
                    business.rev(),
                )["actionId"]
                for i in range(150)
            ]
            business.command(
                "createCalendar",
                {
                    "title": "跨午夜样本",
                    "startsAt": day(0) + "T23:40:00+08:00",
                    "endsAt": day(1) + "T00:40:00+08:00",
                    "timezone": "Asia/Shanghai",
                },
                uid(),
                business.rev(),
            )
            business.command("setKnowledge", {"content": "仅用于测试", "scope": "planning"}, uid(), business.rev())
            add_schedule(day(1), action_ids[:3], baseline=True)
            add_schedule(day(2), [action_ids[3]])
            past_day = day(-1)
            past_unit = add_past_scheduled_unit(business, past_day, action_ids[4])
            plan_for(past_day)["units"].append(
                {"id": past_unit, "actionIds": [action_ids[4]]}
            )
            plan_for(past_day)["baselineActionIds"].append(action_ids[4])
        elif scenario == "future":
            item_ids.append(
                business.command("createItem", {"title": "合成事项"}, uid(), business.rev())["itemId"]
            )
            action_ids = [
                business.command(
                    "createAction",
                    {"itemId": item_ids[0], "title": f"远期行动 {i}", "minutes": 20},
                    uid(),
                    business.rev(),
                )["actionId"]
                for i in range(14)
            ]
            for offset, action_id in zip([6, 7, *range(8, 20)], action_ids):
                add_schedule(day(offset), [action_id])
        elif scenario == "decisions":
            for i in range(100):
                item_ids.append(
                    business.command(
                        "createItem", {"title": f"等待判断 {i}"}, uid(), business.rev()
                    )["itemId"]
                )
        elif scenario != "empty":
            raise ValueError("unknown synthetic library")

        if scenario == "full":
            business.command(
                "createCalendar",
                {
                    "title": "跨午夜样本",
                    "startsAt": day(0) + "T23:40:00+08:00",
                    "endsAt": day(1) + "T00:40:00+08:00",
                    "timezone": "Asia/Shanghai",
                },
                uid(),
                business.rev(),
            )
        if scenario in ("typical", "full", "busy", "decisions"):
            direction = add_direction(business, item_ids[0], day(3))
            expected_directions.append(direction)
            plan_for(day(3))

        page_plans = [
            {key: value for key, value in plan.items() if not key.startswith("_")}
            for _, plan in sorted(expected_plans.items())
        ]
        model_plans = [
            plan
            for plan in page_plans
            if today.isoformat() <= plan["date"] <= day(6)
        ]
        if scenario in ("full", "busy"):
            event = business.c.execute(
                "SELECT id FROM calendar_events WHERE status!='cancelled' ORDER BY rowid DESC LIMIT 1"
            ).fetchone()[0]
            expected_schedules.extend(
                [
                    {"id": event, "date": day(0), "title": "跨午夜样本", "start": "23:40", "end": "24:00"},
                    {"id": event, "date": day(1), "title": "跨午夜样本", "start": "00:00", "end": "00:40"},
                ]
            )
        return {
            "today": today,
            "page": (page_plans, expected_schedules, expected_directions),
            "model": (model_plans, expected_schedules, expected_directions),
        }
    finally:
        business.c.close()


class WeekReadsR1(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_six_synthetic_libraries_match_three_projections(self):
        for scenario in ("empty", "typical", "full", "busy", "future", "decisions"):
            with self.subTest(library=scenario):
                path = self.root / f"{scenario}.sqlite"
                expected = build_synthetic(path, scenario)
                business = GatewayBusiness(path)
                try:
                    ui = business.projection()
                    self.assertEqual(
                        (ui["plans"], ui["schedules"], ui["directions"]), expected["page"]
                    )
                    for scene in ("intake", "plan"):
                        context = business.context_for(scene)
                        self.assertEqual(
                            (context["plans"], context["schedules"], context["directions"]),
                            expected["model"],
                        )
                    if scenario == "future":
                        self.assertEqual(len(ui["plans"]), 14)
                        self.assertEqual(
                            [plan["date"] for plan in business.context_for("plan")["plans"]],
                            [(expected["today"] + dt.timedelta(days=6)).isoformat()],
                        )
                    if scenario == "busy":
                        self.assertEqual(ui["plans"][0]["date"], (expected["today"] - dt.timedelta(days=1)).isoformat())
                        self.assertNotIn(
                            (expected["today"] - dt.timedelta(days=1)).isoformat(),
                            [plan["date"] for plan in business.context_for("plan")["plans"]],
                        )
                    self.assertFalse(business.c.in_transaction)
                finally:
                    business.c.close()

    def test_intake_and_plan_ignore_broken_page_projection(self):
        path = self.root / "projection_failure.sqlite"
        expected = build_synthetic(path, "busy")
        business = GatewayBusiness(path)
        try:
            with patch.object(
                business,
                "projection",
                side_effect=RuntimeError("page projection unavailable"),
            ):
                for scene in ("intake", "plan"):
                    context = business.context_for(scene)
                    self.assertEqual(
                        (context["plans"], context["schedules"], context["directions"]),
                        expected["model"],
                    )
            self.assertFalse(business.c.in_transaction)
        finally:
            business.c.close()

    def test_week_reader_does_not_import_gateway(self):
        source = (ROOT / "modules" / "week_reads.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = {
            alias.name.split(".", 1)[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        }
        imported.update(
            node.module.split(".", 1)[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module
        )
        self.assertNotIn("gateway", imported)


if __name__ == "__main__":
    unittest.main()
