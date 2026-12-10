"""Regression tests for the preview infrastructure, not product behavior."""
import sys, unittest, tempfile, sqlite3, threading, json, http.client, shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'modules'),str(ROOT/'tests')]
from private_preview_server import seed, PreviewHandler
from preview_fixtures import copy_empty_seed, build_fixture
from server import make_server
class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/'preview.sqlite'
    def test_clean_seed_and_personal_records_rejection(self):
        copy_empty_seed(self.db)
        # A separate minimal fixture avoids changing the protected real schema.
        changed=Path(self.tmp.name)/'changed.sqlite'
        with sqlite3.connect(changed) as c:
            c.execute("CREATE TABLE app_state(id INTEGER PRIMARY KEY,revision INTEGER,target_intensity TEXT,timezone TEXT)")
            c.execute("INSERT INTO app_state VALUES(1,1,NULL,NULL)")
        with self.assertRaisesRegex(RuntimeError,'Nondefault app state'):
            copy_empty_seed(Path(self.tmp.name)/'bad.sqlite', changed)
        with sqlite3.connect(self.db) as c:
            c.execute("CREATE TABLE private_notes(text TEXT)")
            c.execute("INSERT INTO private_notes VALUES('synthetic confidential marker')")
        with self.assertRaisesRegex(RuntimeError,'Nonempty seed'):
            copy_empty_seed(Path(self.tmp.name)/'bad2.sqlite', self.db)
    def test_real_http_private_preview_policy(self):
        seed(self.db)
        s=make_server(self.db,model=None,config_path=None,release_channel='')
        s.RequestHandlerClass=PreviewHandler
        s.preview_origin='https://test-8765.app.github.dev'
        threading.Thread(target=s.serve_forever,daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        def req(path,body=None,origin=None,token=True):
            h={'Content-Type':'application/json'}
            if origin is not None:h['Origin']=origin
            if token:h['X-Weibu-Session']=s.token
            c=http.client.HTTPConnection('127.0.0.1',s.server_port,timeout=5)
            try:
                c.request('POST' if body is not None else 'GET',path,json.dumps(body) if body is not None else None,h)
                r=c.getresponse();return r.status,r.read()
            finally:c.close()
        self.assertEqual(req('/',token=False)[0],403)
        self.assertEqual(req('/?session='+s.token)[0],200)
        self.assertEqual(req('/api/state',token=False)[0],403)
        code,raw=req('/api/state');self.assertEqual(code,200);state=json.loads(raw)
        cmd={'type':'setTargetIntensity','intensity':'relaxed','opId':'preview-policy-test','expectedRevision':state['revision']}
        self.assertEqual(req('/api/command',cmd,origin='https://wrong.example')[0],403)
        self.assertEqual(req('/api/command',cmd)[0],403)
        self.assertEqual(req('/api/command',cmd,origin=s.preview_origin,token=False)[0],403)
        for p in ('/api/model-config','/api/model-test','/api/version-check'):
            self.assertEqual(req(p,{},origin=s.preview_origin)[0],403)
        self.assertEqual(req('/api/command',cmd,origin=s.preview_origin)[0],200)
        self.assertEqual(json.loads(req('/api/state')[1])['planningSettings']['intensity'],'low')
        self.assertIsNone(s.model)
        self.assertIsNone(s.config_path)
        self.assertEqual(req('/preview')[0],403)
        self.assertEqual(req('/preview?session='+s.token,token=False)[0],200)
        self.assertEqual(req('/api/preview-info',token=False)[0],403)
        self.assertEqual(req('/api/preview-info')[0],200)
    def test_reusable_fixture_scenarios(self):
        for scenario,count in [('empty',0),('typical',1),('full',8)]:
            target=Path(self.tmp.name)/(scenario+'.sqlite')
            ids=build_fixture(target,scenario)['action_ids']
            self.assertEqual(len(ids),count)
            with sqlite3.connect(target) as c:
                self.assertEqual(c.execute('SELECT count(*) FROM actions').fetchone()[0],count)

    def test_android_packaging_uses_clean_seed(self):
        import subprocess
        target=Path(self.tmp.name)/'package'
        target.mkdir()
        for p in ('prepare_android.py','server.py','weibu-v0.10.sqlite','release-channel.json'):
            shutil.copyfile(ROOT/p,target/p)
        for p in ('modules','frontend'):
            shutil.copytree(ROOT/p,target/p)
        subprocess.run([sys.executable,str(target/'prepare_android.py')],check=True)
        asset=target/'android/app/src/main/assets/weibu-seed.sqlite'
        self.assertEqual(asset.read_bytes(),(ROOT/'weibu-v0.10.sqlite').read_bytes())
        copy_empty_seed(Path(self.tmp.name)/'checked-asset.sqlite',asset)
