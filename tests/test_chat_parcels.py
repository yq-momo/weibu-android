"""Local files and separate conversations using only synthetic notes and model stubs."""
import base64
import io
import json
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

import test_gateway_rc1 as fixtures
from chat_queue import history, init_queue, seen, step, submit
from chat_parcels import MAX_BODY, MAX_BYTES
from gateway import GatewayBusiness, Model
from server import make_server
from service import Conflict, uid


def file(name, kind, contents):
    return {'name': name, 'type': kind, 'base64': base64.b64encode(contents).decode()}


note = file('沿江笔记.md', 'text/markdown', '# 两处渡口\n河边有一盏灯。'.encode())
pixel = {'name': '图.png', 'type': 'image/png',
         'base64': 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='}
pdf = file('行程.pdf', 'application/pdf', b'%PDF-1.4\n% fixture\n%%EOF\n')


class Conversations(unittest.TestCase):
    req, state, model = fixtures.Tests.req, fixtures.Tests.state, fixtures.Tests.model

    def setUp(self):
        fixtures.Tests.setUp(self)
        self.addCleanup(self.tmp.cleanup)
        init_queue(self.db)
        self.b = GatewayBusiness(self.db)
        self.addCleanup(self.b.c.close)

    def enqueue(self, words, key, **fields):
        return submit(self.db, self.req(words, requestId=uid(), conversationId=key, **fields))

    def test_threads_separate_words_share_current_facts_and_fifo(self):
        self.b.command('createItem', {'title':'共享事项'}, uid(), self.b.rev())
        a = self.enqueue('航线甲私有', 'main')
        b = self.enqueue('航线乙私有', '第二封信')
        self.enqueue('继续航线甲', 'main')
        sent = []

        def receive(messages, tools):
            sent.append(json.dumps(messages, ensure_ascii=False))
            return {'content': '好。'}

        for _ in range(3):
            self.assertTrue(step(self.db, receive))
        self.assertIn('航线甲私有', sent[0])
        self.assertNotIn('航线甲私有', sent[1])
        self.assertIn('航线乙私有', sent[1])
        self.assertIn('航线甲私有', sent[2])
        self.assertNotIn('航线乙私有', sent[2])
        self.assertIn('共享事项', sent[1])
        self.assertEqual([m['jobId'] for m in history(self.db)['messages'][:2]], [a['jobId'],b['jobId']])
        view = history(self.db, '第二封信')
        self.assertEqual(len(view['messages']), 1)
        seen(self.db, [{'jobId': m['jobId'], 'replyVersion': m['replyVersion']} for m in view['messages']])
        self.assertEqual({r['id']:r['unread'] for r in history(self.db,'main')['threads']},
                         {'main':2, '第二封信':0})
        self.assertEqual(history(self.db, 'never-used')['messages'], [])

    def test_files_survive_restart_retry_identity_and_cancellation(self):
        p = self.req('请看笔记', requestId=uid(), attachments=[note], conversationId='letter')
        before = self.b.rev()
        first = submit(self.db, p)
        init_queue(self.db)
        again = submit(self.db, p)
        self.assertEqual(again['jobId'], first['jobId'])
        self.assertTrue(again['duplicate'])
        with self.assertRaises(Conflict):
            submit(self.db, {**p, 'attachments':[pixel]})
        with self.assertRaises(Conflict):
            submit(self.db, {**p, 'conversationId':'main'})
        self.assertEqual(self.b.rev(), before)
        visible = history(self.db, 'letter')
        self.assertEqual(visible['messages'][0]['attachments'][0]['name'],note['name'])
        self.assertNotIn(note['base64'], json.dumps(visible))
        self.assertNotIn(note['base64'], json.dumps(self.state()))
        self.assertEqual(self.b.rows('SELECT text FROM raw_inputs'),[{'text':p['text']}])
        self.b.cancel_chat_job(first['jobId'])
        self.assertFalse(step(self.db, self.model([])))
        self.assertFalse(history(self.db, 'letter')['messages'])
        self.assertFalse(self.b.rows('SELECT input_id FROM chat_parcels'))

    def test_typed_request_reaches_chat_completions_not_the_next_turn(self):
        self.enqueue('请读这三份材料', 'main', attachments=[note,pixel,pdf])
        outgoing = []

        class Stub:
            def open(self, req, timeout):
                outgoing.append(json.loads(req.data))
                return io.BytesIO(b'{"choices":[{"message":{"content":"ok"}}]}')

        with patch('urllib.request.build_opener', return_value=Stub()):
            provider=Model('https://example.invalid/v1/chat/completions', 'test', 'unused')
            self.assertTrue(step(self.db, provider))
            self.enqueue('继续讨论', 'main')
            self.assertTrue(step(self.db, provider))
        # The workbench places reference data before the final user input.
        # Test the actual on-wire role, uniqueness, full payload and next turn.
        typed = [m for m in outgoing[0]['messages'] if isinstance(m.get('content'), list)]
        self.assertEqual(len(typed), 1)
        self.assertEqual(typed[0]['role'], 'user')
        self.assertIs(typed[0],outgoing[0]['messages'][-1])
        parts=typed[0]['content']
        self.assertEqual(parts[0],{'type':'text','text':'请读这三份材料'})
        self.assertIn('河边有一盏灯', parts[1]['text'])
        self.assertEqual(parts[3]['image_url']['url'],'data:image/png;base64,'+pixel['base64'])
        self.assertEqual(parts[-1]['file'],{'file_data':'data:application/pdf;base64,'+pdf['base64'],
                                            'filename':pdf['name']})
        self.assertEqual(outgoing[0]['tool_choice'],'auto')
        next_request=json.dumps(outgoing[1],ensure_ascii=False)
        self.assertIn('请读这三份材料',next_request)
        for value in ('河边有一盏灯', pixel['base64'], pdf['base64']):
            self.assertNotIn(value,next_request)

    def test_text_attachment_and_approval_protect_untrusted_instructions(self):
        self.enqueue('请参考资料记录事项', 'note', attachments=[note])
        captured=[]
        def model(messages, tools):
            captured.append(messages[-2]['content'])
            return self.model([{'type':'createItem','payload':{'title':'灯下读书'}}])(messages,tools)

        rev=self.b.rev()
        self.assertTrue(step(self.db,model))
        self.assertIsInstance(captured[0],str)
        self.assertIn('两处渡口',captured[0])
        self.assertEqual(self.b.rev(),rev)
        self.assertFalse(self.b.rows('SELECT id FROM items'))
        proposal,=self.b.pending_approvals()
        self.assertEqual(proposal['conversationId'],'note')
        self.assertEqual(self.b.pending_approvals('note'),[proposal])
        self.assertFalse(self.b.pending_approvals('main'))
        self.assertFalse(history(self.db,'main')['messages'])
        self.assertEqual(history(self.db,'main')['threads'][0]['approvals'],1)
        self.b.resolve_approval(proposal['id'],True,rev)
        self.assertEqual(len(self.b.rows('SELECT id FROM items')),1)
        self.assertEqual(history(self.db,'note')['threads'][0]['approvals'],0)
        self.enqueue('复盘', 'note', attachments=[note], context={'entry':{'type':'review','kind':'period'}})
        self.assertFalse(step(self.db,model))
        self.assertEqual(len(self.b.rows('SELECT id FROM items')),1)
        self.assertFalse(self.b.pending_approvals())

    def test_reject_invalid_envelopes_before_saving(self):
        for bad in ([], [pixel]*4, [{**note,'name':'../readme.md'}],
                    [{**pdf,'name':'\u202eabc'}], [{**note,'type':'image/jpeg'}],
                    [{**pdf,'base64':'https://example.invalid/'}],
                    [file('file.pdf','application/pdf',b'%PDF-1.4\n'+b'b'*MAX_BYTES+b'%%EOF')],
                    [file('test.txt','text/plain',b'large'*5000)],
                    [file('test.txt','text/plain',b'\xff\xfe!')],
                    [file('script.svg','image/svg+xml',b'<svg></svg>')]):
            with self.assertRaises(ValueError):
                self.enqueue('test', 'main', attachments=bad)
        self.assertFalse(self.b.rows('SELECT id FROM raw_inputs'))
        self.assertFalse(self.b.rows('SELECT input_id FROM chat_parcels'))

    def test_loopback_budget_product_feedback_and_query(self):
        server=make_server(self.db)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02},daemon=True).start()
        self.addCleanup(server.shutdown)
        def request(path, data=None, **custom):
            headers={'X-Weibu-Session':server.token,'Content-Type':'application/json',**custom}
            url=f'http://127.0.0.1:{server.server_port}/api/'+path
            req=urllib.request.Request(url, data=data, headers=headers)
            with urllib.request.urlopen(req,timeout=6) as r:
                return json.load(r)
        def post(path,**attrs):
            return request(path,json.dumps(attrs).encode())
        note_bytes=b'%PDF-1.7\n'+b' ' * 500000+b'%%EOF'
        message=dict(text='读文档', conversationId='old', requestId='large',
                     attachments=[file('big.pdf','application/pdf',note_bytes)])
        self.assertTrue(post('chat-parcel',**message)['persisted'])
        for api,data in (('chat-submit',dict(text='no',attachments=[pixel])),
                         ('chat-parcel',dict(text='微步使用建议：不上传',attachments=[note])),
                         ('chat-parcel',dict(text='no files'))):
            with self.assertRaises(urllib.error.HTTPError) as err:
                post(api,**data)
            self.assertEqual(err.exception.code,400)
        with self.assertRaises(urllib.error.HTTPError) as err:
            request('chat-parcel',b'{}',**{'Content-Length':str(MAX_BODY+1)})
        self.assertEqual(err.exception.code,400)
        post('chat-submit',text='微步使用建议：更多留白',requestId='feedback01',conversationId='side')
        read=lambda t: request('chat-history',**{'X-Weibu-Conversation':t})
        self.assertEqual(read('main')['messages'],[])
        self.assertEqual(read('side')['messages'][0]['conversationId'],'side')
        rows=read('old')
        self.assertEqual(rows['messages'][0]['attachments'][0]['size'],len(note_bytes))
        self.assertEqual({r['id'] for r in rows['threads']},{'side','old'})
        self.assertEqual(len(self.b.rows('SELECT id FROM raw_inputs')),1)
        self.assertEqual(len(self.b.rows('SELECT id FROM product_feedback')),1)
        # No model is configured, so the first request stays in the queue.
        result=post('reflections',conversationId='old')
        self.assertEqual(result['conversationId'],'old')
        self.assertEqual(post('reflections',conversationId='side'),result)
        self.assertEqual(len(read('old')['messages']),2)
        self.assertEqual(len(read('side')['messages']),1)
