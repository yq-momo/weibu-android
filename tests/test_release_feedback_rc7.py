import sys,tempfile,shutil,unittest,json,threading,urllib.request,urllib.error,io
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'modules')]
from release_info import *
from server import make_server
from gateway import GatewayBusiness

class ReleaseFeedbackTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.db=Path(self.tmp.name)/'db.sqlite';shutil.copy(ROOT/'weibu-v0.10.sqlite',self.db);self.s=make_server(self.db,version_name='0.1-rc7',version_code=7);threading.Thread(target=self.s.serve_forever,daemon=True).start();self.url=f'http://127.0.0.1:{self.s.server_port}'
 def tearDown(self):self.s.shutdown();self.s.server_close();self.tmp.cleanup()
 def req(self,path,p=None,auth=True):
  h={'Content-Type':'application/json'};h.update({'X-Weibu-Session':self.s.token} if auth else {});req=urllib.request.Request(self.url+path,json.dumps(p).encode() if p is not None else None,h);return json.loads(urllib.request.urlopen(req).read())
 def test_feedback_exact_isolated_and_idempotent(self):
  b=GatewayBusiness(self.db);rev=b.rev();b.command('createItem',{'title':'PRIVATE_TASK'},'secret',rev);rev=b.rev();b.c.close()
  self.s.config={'key':'PRIVATE_KEY'};self.s.model=lambda *a: self.fail('feedback must not call model')
  p={'id':'f1','text':'  改进\n<script>原话</script>\n  '};a=self.req('/api/product-feedback',p);self.assertEqual(a['record']['text'],p['text']);self.assertEqual(a,self.req('/api/product-feedback',p));self.assertEqual(len(self.req('/api/product-feedback')['records']),1)
  e=self.req('/api/product-feedback-export');self.assertEqual(e['count'],1);self.assertIn('0.1-rc7（7）',e['text']);self.assertIn('    <script>原话</script>',e['text']);self.assertNotIn('PRIVATE_TASK',e['text']);self.assertNotIn('PRIVATE_KEY',e['text']);b=GatewayBusiness(self.db);self.assertEqual(b.rev(),rev);self.assertEqual(b.rows('select * from raw_inputs'),[]);self.assertEqual(b.rows('select * from ai_jobs'),[]);b.c.close()
  init_feedback(self.db);self.assertEqual(feedback_rows(self.db)[0]['text'],p['text'])
 def test_feedback_validation_and_auth(self):
  for path,p in [('/api/product-feedback',{'id':'f','text':'x'}),('/api/product-feedback',None),('/api/product-feedback-export',None),('/api/version',None),('/api/version-check',{})]:
   with self.assertRaises(urllib.error.HTTPError) as e:self.req(path,p,False)
   self.assertEqual(e.exception.code,403)
  self.req('/api/product-feedback',{'id':'f','text':'x'})
  for p in [{'id':'f','text':'changed'},{'id':'bad id','text':'x'},{'id':'g','text':' '},{'id':'g','text':'x'*16001},{'id':'g','text':'x','versionCode':123}]:
   with self.assertRaises(urllib.error.HTTPError) as e:self.req('/api/product-feedback',p)
   self.assertEqual(e.exception.code,400)
  self.assertEqual(len(feedback_rows(self.db)),1)
 def test_unconfigured_and_actual_version(self):
  self.s.release_channel=''
  self.assertEqual(self.req('/api/version'),{'versionName':'0.1-rc7','versionCode':7,'channelConfigured':False})
  with patch('release_info.urllib.request.build_opener',side_effect=AssertionError('no network')):self.assertEqual(self.req('/api/version-check',{})['status'],'not_configured')
 def manifest(self,**changes):return {'schemaVersion':1,'applicationId':PACKAGE,'versionCode':8,'versionName':'0.1-rc8','notes':'修复','downloadUrl':'https://example.test/release',**changes}
 def evaluate(self,m):return check_update(self.s.version,'https://example.test/manifest.json',opener=lambda req,timeout:io.BytesIO(json.dumps(m).encode()))
 def test_available_current_and_older(self):
  a=self.evaluate(self.manifest());self.assertEqual(a['status'],'available');self.assertEqual(a['downloadUrl'],'https://example.test/release');self.assertEqual(self.evaluate(self.manifest(versionCode=7))['status'],'current');self.assertEqual(self.evaluate(self.manifest(versionCode=6))['status'],'channel_older')
 def test_bad_manifest_and_failed_network(self):
  for m in [self.manifest(applicationId='wrong'),self.manifest(versionCode=True),self.manifest(versionCode=-1),self.manifest(downloadUrl='http://example.test'),self.manifest(downloadUrl='javascript:alert(1)'),self.manifest(downloadUrl='https://user:pass@example.test'),self.manifest(notes='x'*12001),self.manifest(schemaVersion=2),self.manifest(schemaVersion=True),self.manifest(downloadUrl='https://example.test\\evil.test')]:
   a=self.evaluate(m);self.assertEqual(a['status'],'error');self.assertNotIn('downloadUrl',a)
  for raw in [b'not json',b'x'*(MAX_MANIFEST+1)]:self.assertEqual(check_update(self.s.version,'https://example.test/manifest',opener=lambda *a,**k:io.BytesIO(raw))['status'],'error')
  def fail(*a,**k):raise TimeoutError()
  self.assertEqual(check_update(self.s.version,'https://example.test/manifest',opener=fail)['status'],'error')
 def test_http_channel_no_personal_data(self):
  self.s.release_channel='https://example.test/manifest.json';self.s.config={'key':'PRIVATE_KEY'}
  def fake(req,timeout):
   self.assertEqual(req.get_method(),'GET');self.assertIsNone(req.data);self.assertNotIn('PRIVATE_KEY',str(req.headers));self.assertNotIn('Authorization',req.headers);return io.BytesIO(json.dumps(self.manifest()).encode())
  with patch('release_info.urllib.request.build_opener') as op:
   op.return_value.open=fake;self.assertEqual(self.req('/api/version-check',{})['status'],'available')
  with self.assertRaises(urllib.error.HTTPError) as e:self.req('/api/version-check',{'url':'https://other.test'})
  self.assertEqual(e.exception.code,400)
