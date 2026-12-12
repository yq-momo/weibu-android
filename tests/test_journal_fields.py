"""Executable contracts between action trigger fields and history reads."""
import json
import unittest

import test_gateway_rc1 as base
from change_tracking import TRACKED
from gateway import GatewayBusiness
from review import Review
from service import uid


class ActionJournalFieldTests(unittest.TestCase):
    def setUp(self):
        # Uses the repository's clean seed and only adds synthetic test objects.
        base.Tests.setUp(self)
        self.addCleanup(self.tmp.cleanup)
        self.b = GatewayBusiness(self.db)
        self.addCleanup(self.b.c.close)

    def create_action(self):
        item_id = self.b.command(
            'createItem', {'title': '合成事项'}, 'synthetic-item', self.b.rev()
        )['itemId']
        action_id = self.b.command(
            'createAction',
            {'itemId': item_id, 'title': '合成行动'},
            'synthetic-action',
            self.b.rev(),
        )['actionId']
        return item_id, action_id

    def test_action_insert_trigger_fields_match_tracked_business_fields(self):
        _, action_id = self.create_action()
        row = self.b.c.execute(
            """SELECT delta_json FROM change_log
               WHERE object_kind='action' AND object_id=? AND mutation='insert'
               ORDER BY rowid DESC LIMIT 1""",
            (action_id,),
        ).fetchone()
        self.assertIsNotNone(row)

        # The object ID is stored separately; the insert delta contains only
        # the selected business fields, not created_at/updated_at transport data.
        delta = json.loads(row['delta_json'])
        self.assertEqual(set(delta['after']), set(TRACKED['actions'][2]))

    def test_action_update_trigger_fields_match_tracked_business_fields(self):
        _, action_id = self.create_action()
        other_item_id = self.b.command(
            'createItem', {'title': '另一个合成事项'}, 'synthetic-other-item', self.b.rev()
        )['itemId']
        stage_id = uid()
        with self.b.operation('user', 'syntheticStage', stage_id), self.b.tx():
            self.b.c.execute(
                'INSERT INTO stages(id,item_id,outcome) VALUES(?,?,?)',
                (stage_id, other_item_id, '合成阶段结果'),
            )
            self.b.c.execute('UPDATE app_state SET revision=revision+1 WHERE id=1')

        # Change every business field together so the persisted trigger delta
        # reveals its actual field set. The stage and item references remain valid.
        values = {
            'item_id': other_item_id,
            'stage_id': stage_id,
            'title': '更新后的合成行动',
            'completion_criterion': '完成合成验收',
            'estimated_minutes': 37,
            'prerequisites': '["synthetic-dependency"]',
            'status': 'completed',
            'note': '合成备注',
        }
        fields = TRACKED['actions'][2]
        self.assertEqual(set(values), set(fields))
        before = self.b.c.execute(
            'SELECT ' + ','.join(fields) + ' FROM actions WHERE id=?', (action_id,)
        ).fetchone()
        before_values = {field: before[field] for field in fields}
        revision = self.b.rev()
        with self.b.operation('user', 'syntheticActionFieldProbe', action_id), self.b.tx():
            self.b.c.execute(
                'UPDATE actions SET ' + ','.join(field + '=?' for field in fields)
                + ' WHERE id=?',
                (*[values[field] for field in fields], action_id),
            )
            self.b.c.execute('UPDATE app_state SET revision=revision+1 WHERE id=1')

        row = self.b.c.execute(
            """SELECT delta_json FROM change_log
               WHERE object_kind='action' AND object_id=? AND mutation='update'
               ORDER BY rowid DESC LIMIT 1""",
            (action_id,),
        ).fetchone()
        self.assertIsNotNone(row)
        delta = json.loads(row['delta_json'])
        self.assertEqual(set(delta['before']), set(fields))
        self.assertEqual(delta['before'], before_values)
        self.assertEqual(delta['after'], values)

    def test_edit_action_delta_and_history_rebuild_both_sides(self):
        _, action_id = self.create_action()
        before_revision = self.b.rev()
        result = self.b.command(
            'editAction',
            {'actionId': action_id, 'title': '修订后的合成行动'},
            'synthetic-edit',
            before_revision,
        )
        after_revision = result['revision']

        row = self.b.c.execute(
            """SELECT mutation, delta_json FROM change_log
               WHERE object_kind='action' AND object_id=? AND committed_revision=?
               ORDER BY rowid DESC LIMIT 1""",
            (action_id, after_revision),
        ).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row['mutation'], 'update')
        delta = json.loads(row['delta_json'])
        self.assertEqual(delta['before'], {'title': '合成行动'})
        self.assertEqual(delta['after'], {'title': '修订后的合成行动'})

        reader = Review(self.db)
        self.addCleanup(reader.c.close)
        previous = reader.history_at('action', action_id, before_revision)
        current = reader.history_at('action', action_id, after_revision)
        self.assertEqual(previous['fields']['title'], '合成行动')
        self.assertEqual(current['fields']['title'], '修订后的合成行动')


if __name__ == '__main__':
    unittest.main()
