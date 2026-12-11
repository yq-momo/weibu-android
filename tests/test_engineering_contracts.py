"""Cross-module contracts for intents that are invisible to a single handler."""
import unittest

import test_gateway_rc1 as base
from change_tracking import TRACKED
from gateway import GatewayBusiness, WRITE, TOOLS
from personalized import COMMANDS
from review import Review
from server import DIRECT


class CommandSurfaces(unittest.TestCase):
    def test_separate_http_and_model_permissions(self):
        # Do not generate one allowlist from the other. New differences need review.
        self.assertEqual(DIRECT, set(COMMANDS))
        self.assertEqual(DIRECT - WRITE, {
            'capture', 'complete', 'createAction', 'recordFeedback', 'setTargetIntensity', 'undoComplete',
        })
        self.assertEqual(WRITE - DIRECT, {
            'finishItem', 'reopenItem', 'setDirection', 'waitForFeedback',
        })
        apply, = [t['function'] for t in TOOLS if t['function']['name'] == 'apply_changes']
        for command in WRITE:
            with self.subTest(command=command):
                self.assertIn(command + '(', apply['description'])


class JournalContracts(unittest.TestCase):
    def setUp(self):
        base.Tests.setUp(self)
        self.addCleanup(self.tmp.cleanup)
        self.b = GatewayBusiness(self.db)
        self.addCleanup(self.b.c.close)

    def test_tracked_tables_have_their_journal_triggers(self):
        actual = set(map(tuple, self.b.c.execute(
            "SELECT tbl_name, name FROM sqlite_master WHERE type='trigger'"
        )))
        expected = {(table, f'track_{table}_{suffix}') for table in TRACKED
                    for suffix in ('key', 'insert', 'update', 'delete')}
        self.assertEqual(expected - actual, set())

    def test_item_does_not_exist_before_creation_even_after_a_later_edit(self):
        before = self.b.rev()
        item = self.b.command('createItem', {'title': '合成事项'}, 'create', before)['itemId']
        created = self.b.rev()
        self.b.command('suspend', {'itemId': item, 'holdReason': '暂缓'}, 'pause', created)
        reader = Review(self.db)
        self.addCleanup(reader.c.close)
        def history(rev): return reader.history_at('item', item, rev)
        self.assertFalse(history(before)['exists'])
        self.assertEqual(history(created)['fields']['status'], 'active')
        self.assertEqual(history(self.b.rev())['fields']['status'], 'suspended')
