"""Deterministic tests for commit selection and private preview supervisor."""
import sys, unittest, tempfile, os
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from preview_sync import choose_run, valid_ref, private_token, child_env, WORKFLOW
class PreviewSyncTests(unittest.TestCase):
    def test_only_exact_latest_successful_push(self):
        sha='a'*40
        base=dict(head_sha=sha,head_branch='main',event='push',path=WORKFLOW,status='completed',conclusion='success',id=1,run_number=1)
        self.assertEqual(choose_run([base],sha,'main'),(1,'CI passed'))
        for changed in (dict(head_sha='b'*40),dict(head_branch='dev/a'),dict(event='pull_request'),dict(path='other.yml')):
            self.assertIsNone(choose_run([{**base,**changed}],sha,'main')[0])
        self.assertIsNone(choose_run([base,{**base,'id':2,'run_number':2,'status':'in_progress','conclusion':None}],sha,'main')[0])
        self.assertIsNone(choose_run([base,{**base,'id':2,'run_attempt':2,'conclusion':'failure'}],sha,'main')[0])
    def test_integration_candidate_needs_its_own_passing_push(self):
        sha = 'a' * 40
        ref = 'integration/rc8'
        self.assertTrue(valid_ref(ref))
        for bad in ('integration/', 'integration/../main', 'integration/a//b',
                    'integration/rc8.lock', 'integration/a.lock/b', 'integration/x/.hidden'):
            self.assertFalse(valid_ref(bad), bad)
        candidate = dict(head_sha=sha, head_branch=ref, event='push', path=WORKFLOW,
                         status='completed', conclusion='success', id=17, run_number=1)
        self.assertEqual(choose_run([candidate], sha, ref)[0], 17)
        for change in (dict(head_branch='main'), dict(event='pull_request'),
                       dict(head_sha='b' * 40), dict(conclusion='failure')):
            self.assertIsNone(choose_run([{**candidate, **change}], sha, ref)[0])
        self.assertIsNone(choose_run([candidate, {**candidate, 'id': 18,
                          'run_number': 2, 'status': 'in_progress'}], sha, ref)[0])

    def test_refs_and_persistent_secret(self):
        self.assertTrue(valid_ref('main'));self.assertTrue(valid_ref('dev/rc8-ui'))
        for ref in ('--foo','refs/heads/main','dev/../main','dev//x','fix/test.lock','other'):
            self.assertFalse(valid_ref(ref))
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'session'
            a=private_token(p)
            self.assertEqual(a,private_token(p))
            self.assertEqual(p.stat().st_mode & 0o777,0o600)
    def test_child_environment_excludes_credentials(self):
        with patch.dict(os.environ,{'GH_TOKEN':'fake','GITHUB_TOKEN':'fake','OPENAI_API_KEY':'fake','PATH':'/bin'}):
            env=child_env('x','main','a'*40,1,Path('/tmp/status'),'empty')
            self.assertNotIn('GH_TOKEN',env);self.assertNotIn('GITHUB_TOKEN',env);self.assertNotIn('OPENAI_API_KEY',env)
            self.assertEqual(env['WEIBU_FIXTURE'],'empty')
