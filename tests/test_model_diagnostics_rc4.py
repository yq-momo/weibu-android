import sys,tempfile,shutil,unittest,json,threading,urllib.request,urllib.error,io,socket,ssl
from unittest.mock import patch
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'modules')]
from gateway import Model,GatewayBusiness,ModelError
from server import make_server

class FakeResponse(io.BytesIO): pass
class ModelDiagnostics(unittest.TestCase):
 def setUp(self): self.m=Model('https://example.invalid/v1/chat/completions','mock-model','fake-key-never-real')
 def reply(self,message):return FakeResponse(json.dumps({'choices':[{'message':message}]}).encode())
 def call(self):return {'content':None,'tool_calls':[{'type':'function','id':'test','function':{'name':'weibu_probe','arguments':'{"marker":"weibu_connection_ok"}'}}]}
 def test_success_isolated_probe(self):
  with patch('gateway.urllib.request.build_opener') as op:
   op.return_value.open.return_value=self.reply(self.call());self.assertTrue(self.m.probe()['ok']);req=op.return_value.open.call_args.args[0];data=json.loads(req.data);self.assertEqual([t['function']['name'] for t in data['tools']],['weibu_probe']);self.assertEqual(len(data['messages']),1);self.assertNotIn('fake-key',req.data.decode());self.assertEqual(op.return_value.open.call_args.kwargs['timeout'],20)
 def test_plain_text_not_success(self):
  with patch('gateway.urllib.request.build_opener') as op:
   op.return_value.open.return_value=self.reply({'content':'连接成功'});self.assertEqual(self.m.probe()['code'],'tools_unverified')
 def test_wrong_tool_arguments(self):
  with patch('gateway.urllib.request.build_opener') as op:
   m=self.call();m['tool_calls'][0]['function']['arguments']='{"marker":"wrong"}';op.return_value.open.return_value=self.reply(m);self.assertEqual(self.m.probe()['code'],'tools_unverified')
 def test_http_errors(self):
  for status,code in [(401,'auth'),(403,'auth'),(404,'not_found'),(429,'rate_limit'),(302,'redirect'),(400,'request_rejected'),(503,'provider_error')]:
   with self.subTest(status=status),patch('gateway.urllib.request.build_opener') as op:
    op.return_value.open.side_effect=urllib.error.HTTPError(self.m.endpoint,status,'fake-key-never-real',{},io.BytesIO(b'private provider error'));r=self.m.probe();self.assertEqual(r['code'],code);self.assertNotIn('fake-key',json.dumps(r));self.assertNotIn('private provider',json.dumps(r))
 def test_network_errors(self):
  for cause,code in [(socket.gaierror('internal info'),'dns'),(ssl.SSLError('internal info'),'tls'),(TimeoutError('internal info'),'timeout'),(ConnectionRefusedError('internal info'),'network')]:
   with self.subTest(code=code),patch('gateway.urllib.request.build_opener') as op:
    op.return_value.open.side_effect=urllib.error.URLError(cause);self.assertEqual(self.m.probe()['code'],code)
 def test_malformed_and_oversize(self):
  for raw in [b'not-json',b'{"choices":[]}',b'x'*2_000_001]:
   with patch('gateway.urllib.request.build_opener') as op:
    op.return_value.open.return_value=FakeResponse(raw);self.assertEqual(self.m.probe()['code'],'response_format')
 def test_http_probe_no_persistence_and_config_recovery(self):
  with tempfile.TemporaryDirectory() as td:
   db=Path(td)/'db';shutil.copy(ROOT/'weibu-v0.10.sqlite',db);conf=Path(td)/'config.json';conf.write_text('invalid json');s=make_server(db,config_path=conf);threading.Thread(target=s.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{s.server_port}'
   def req(path,p=None,auth=True):
    headers={'Content-Type':'application/json'};headers.update({'X-Weibu-Session':s.token} if auth else {});r=urllib.request.Request(url+path,json.dumps(p).encode() if p is not None else None,headers);return json.loads(urllib.request.urlopen(r).read())
   try:
    self.assertTrue(req('/api/model-config')['configError']);self.assertFalse(req('/api/model-config')['configured']);self.assertEqual(req('/api/state')['tasks'],[])
    p={'endpoint':self.m.endpoint,'model':self.m.model,'key':self.m.key}
    with self.assertRaises(urllib.error.HTTPError) as e:req('/api/model-test',p,False)
    self.assertEqual(e.exception.code,403)
    with patch.object(Model,'probe',return_value={'ok':True,'code':'tool_roundtrip','message':'通过'}) as probe:
     self.assertTrue(req('/api/model-test',p)['ok']);self.assertEqual(probe.call_count,1);self.assertEqual(conf.read_text(),'invalid json');self.assertFalse(req('/api/model-config')['configured'])
    self.assertTrue(req('/api/model-config',p)['ok']);self.assertFalse(req('/api/model-config')['configError']);self.assertNotIn('key',req('/api/model-config'))
    with patch.object(Model,'probe',return_value={'ok':True}):self.assertTrue(req('/api/model-test',{**p,'key':''})['ok'])
    with self.assertRaises(urllib.error.HTTPError) as e:req('/api/model-test',{**p,'endpoint':'https://different.invalid','key':''})
    self.assertEqual(e.exception.code,400)
    b=GatewayBusiness(db);self.assertEqual(b.rows('select * from raw_inputs'),[]);self.assertEqual(b.rows('select * from ai_jobs'),[]);b.c.close()
   finally:s.shutdown();s.server_close()
if __name__=='__main__':unittest.main()
