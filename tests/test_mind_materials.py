"""Disposable documents and a test provider. No external recipient is ever used."""
import base64
import io
import json
import threading
import unittest
import urllib.error
import urllib.request
import zipfile

import test_gateway_rc1 as base
import test_mind_dialog as dialog
from chat_queue import history, init_queue, step, submit
from gateway import GatewayBusiness
from mind_materials import MaterialError, extract
from review import Review
from server import make_server
from service import uid

ENDPOINT = "https://fixture.invalid/v1/chat/completions"
TARGET = {"model":"synthetic","endpoint":ENDPOINT}


def file(kind,content,**kw):
    return {"kind":kind,"data":base64.b64encode(content).decode(),**kw}


def docx(xml):
    with io.BytesIO() as data:
        with zipfile.ZipFile(data,"w",zipfile.ZIP_DEFLATED) as z:
            z.writestr("word/document.xml",xml.encode())
            z.writestr("word/media/ignore.txt",b"never sent")
        return data.getvalue()


class LocalReaderTests(unittest.TestCase):
    def test_text_docx_no_external_provider_no_hidden_parts(self):
        doc = docx("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
            <w:document xmlns:w="urn:word"><w:body>
             <w:p><w:r><w:t>下周</w:t></w:r><w:r><w:t>五交稿</w:t></w:r></w:p>
             <w:p><w:r><w:instrText>hidden</w:instrText><w:t>带本人证件</w:t></w:r></w:p>
             </w:body></w:document>""")
        self.assertEqual(extract(file("docx",doc),None)["text"],"下周五交稿\n带本人证件")
        for encoding in ("utf-8-sig","utf-16","gb18030"):
            self.assertEqual(extract(file("text","合成资料".encode(encoding)),None)["text"],"合成资料")

    def test_invalid_files_and_entity_declarations_rejected(self):
        for data in [b"bad", docx("<!DOCTYPE w><w/>"),docx("<!ENTITY w 'x'>"),
                     docx("<root>"+"x"*2100000+"</root>"),docx("<root>"*82+"</root>"*82)]:
            with self.assertRaises(MaterialError):
                extract(file("docx",data),None)
        for p in (file("pdf",b"not a document"),file("image",b"bad"),file("text",b"abc\x00"),
                  {"kind":"text","data":"not base 64"}):
            with self.assertRaises(MaterialError):
                extract(p,None)
        result = extract(file("text",b"X"*14000),None)
        self.assertEqual(len(result["text"]),12000)
        self.assertTrue(result["truncated"])


class MaterialHTTPTests(unittest.TestCase):
    def setUp(self):
        base.Tests.setUp(self)
        self.addCleanup(self.tmp.cleanup)
        self.requests = []
        def model(messages,tools):
            self.requests.append((messages,tools))
            return {"content":"合成资料"}
        self.s = make_server(self.db,model=model)
        with self.s.config_lock:
            self.s.config = {**TARGET,"key":"synthetic-never-disclosed"}
        threading.Thread(target=self.s.serve_forever,kwargs={"poll_interval":.02},daemon=True).start()
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)
        self.b = GatewayBusiness(self.db)
        self.addCleanup(self.b.c.close)

    def call(self,data,path="/api/material",token=True):
        headers = {"Content-Type":"application/json"}
        if token:
            headers["X-Weibu-Session"] = self.s.token
        req = urllib.request.Request("http://127.0.0.1:"+str(self.s.server_port)+path,
                                    json.dumps(data).encode(),headers)
        try:
            with urllib.request.urlopen(req,timeout=6) as r:
                return r.status,json.load(r)
        except urllib.error.HTTPError as e:
            return e.code,json.load(e)

    def test_recipient_change_limits_and_auth_checked_before_read(self):
        data = file("image",b"\x89PNG\r\n\x1a\n"+b"x"*240000,recipient=TARGET)
        rev = self.b.rev()
        self.assertEqual(self.call(data,token=False)[0],403)
        self.assertEqual(self.call(data,path="/api/chat-submit")[0],400)
        self.assertEqual(self.call({**data,"recipient":dict(TARGET,model="other")})[0],409)
        self.assertEqual(self.call({**data,"recipient":{}})[0],400)
        self.assertEqual(self.requests,[])
        self.assertEqual(self.call(data)[0],200)
        self.assertEqual(self.b.rev(),rev)
        self.assertEqual(self.b.rows("SELECT id FROM raw_inputs"),[])
        (messages,tools), = self.requests
        self.assertEqual((len(messages),tools),(2,[]))
        self.assertIn("image_url",messages[1]["content"][1])
        self.assertNotIn("synthetic-never-disclosed",str(messages))

    def test_pdf_format_no_saved_file_or_model_mutation(self):
        data = file("pdf",b"%PDF-1.7\nsynthetic\n%%EOF",recipient=TARGET)
        self.assertEqual(self.call(data)[1]["text"],"合成资料")
        part = self.requests[-1][0][1]["content"][1]
        self.assertEqual(part["file"]["filename"],"reading.pdf")
        self.assertTrue(part["file"]["file_data"].startswith("data:application/pdf;base64,"))
        with self.s.config_lock:
            self.s.model = lambda *_: dialog.propose(dialog.add(),"交停车费")
        self.assertEqual(self.call(data)[0],400)
        self.assertFalse(self.b.rows("SELECT id FROM items"))
        self.assertFalse(self.b.rows("SELECT id FROM ai_jobs"))


class MaterialApprovalTests(unittest.TestCase):
    def setUp(self):
        base.Tests.setUp(self)
        self.addCleanup(self.tmp.cleanup)
        init_queue(self.db)
        self.b = GatewayBusiness(self.db)
        self.addCleanup(self.b.c.close)

    def send(self,text,excerpt,proposal):
        q = submit(self.db,dict(requestId=uid(),text=text,
             context={"material":{"kind":"docx","text":excerpt}}))
        model = dialog.Provider(proposal)
        self.assertTrue(step(self.db,model))
        messages = model.calls[0][0]
        self.assertIn(excerpt,messages[1]["content"])
        self.assertEqual(messages[-1]["content"],text)
        return q["jobId"]

    def test_evidence_cannot_authorize_and_import_is_always_confirmed(self):
        excerpt = "资料内有交停车费"
        self.send("只总结",excerpt,dialog.propose(dialog.add(),"交停车费"))
        self.assertFalse(self.b.pending_approvals())
        job = self.send("按要求新建",excerpt,dialog.propose(dialog.add(),"按要求新建"))
        self.assertTrue(self.b.pending_approvals())
        self.assertFalse(self.b.rows("SELECT id FROM actions"))
        self.b.resolve_approval(job,True,self.b.rev())
        row = history(self.db)["messages"][-1]
        self.assertEqual(row["text"],"按要求新建")
        self.assertEqual(row["material"]["text"],excerpt)
        self.assertEqual(row["receipt"]["cards"][0]["title"],"交停车费")

    def test_location_confirmed_and_revision_follow_timestamp_history(self):
        today = self.b.today()
        create = dialog.command("createCalendar",title="读书会",location="南门",note="带书",
            startsAt=today+"T16:00:00+08:00",endsAt=today+"T18:00:00+08:00",timezone="Asia/Shanghai")
        job = self.send("加日程","南门集合",dialog.propose([create],"加日程"))
        self.assertFalse(self.b.rows("SELECT * FROM mind_calendar_facts"))
        self.b.resolve_approval(job,True,self.b.rev())
        event, = self.b.projection()["schedules"]
        rev = self.b.rev()
        self.assertEqual((event["location"],event["note"]),("南门","带书"))
        self.b.command("editCalendar",{"calendarId":event["id"],"location":"北门"},uid(),rev)
        self.assertEqual(self.b.projection()["schedules"][0]["location"],"北门")
        self.assertEqual(self.b.query("calendar",id=event["id"])["records"][0]["note"],"带书")
        r = Review(self.db)
        try:
            self.assertEqual(r.history_at("calendar",event["id"],rev)["fields"]["location"],"南门")
            self.assertEqual(r.history_at("calendar",event["id"],rev+1)["fields"]["location"],"北门")
        finally:
            r.c.close()
        self.assertEqual(history(self.db)["messages"][0]["receipt"]["cards"][0]["location"],"南门")
        self.assertFalse(self.b.c.execute("PRAGMA foreign_key_check").fetchall())
