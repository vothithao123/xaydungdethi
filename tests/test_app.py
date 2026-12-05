import io
import json
import tempfile
import threading
import unittest
import zipfile
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

import app
import core

class CoreTest(unittest.TestCase):
    def setUp(self):
        self.p=app.demo()
        self.p["questions"][0]["reviewed"]=True

    def test_grounding_points_and_answers(self):
        self.assertTrue(core.check(self.p)["ready"])
        q=self.p["questions"][0]
        q["units"][0]["ref"]="wrong"
        self.assertIn("nguồn",str(core.check(self.p)["errors"]))
        q["units"][0]["ref"]=self.p["scope"][0]["refs"][0]
        q["units"][0]["points"]=75
        self.assertIn("0,75/1",str(core.check(self.p)["errors"]))
        q["units"][0]["points"]=100
        q["units"][0]["answer"]="Z"
        self.assertIn("chữ cái",str(core.check(self.p)["errors"]))

    def test_fresh_passage_opt_in_and_scope_changes(self):
        q=self.p["questions"][0]
        q.update(passage="Đoạn mới không ở SGK.",fresh_passage=True,passage_origin="Giáo viên tự soạn")
        self.assertIn("ngữ liệu mới",str(core.check(self.p)["errors"]))
        self.p["settings"]["fresh"]=True
        self.assertFalse(core.check(self.p)["ready"],"A policy change must invalidate a scope seal.")
        self.p["scope_seal"]=core.scope_digest(self.p)
        self.assertTrue(core.check(self.p)["ready"])
        q["fresh_passage"]=False
        self.assertIn("khớp đoạn SGK",str(core.check(self.p)["errors"]))

    def test_part_count(self):
        q=self.p["questions"][0]
        first=q["units"][0]
        first.update(points=50,text="Ý thứ nhất")
        q["units"].append(dict(first,text="Ý thứ hai"))
        self.assertTrue(core.check(self.p)["ready"])
        self.p["settings"]["unit"]="part"
        self.p["scope_seal"]=core.scope_digest(self.p)
        self.assertFalse(core.check(self.p)["ready"])
        self.p["cells"][0]["count"]=2
        self.assertTrue(core.check(self.p)["ready"])

    def test_analyze_exact_scope_and_objective(self):
        sources=self.p["sources"]+[{"id":core.uid(),"kind":"objective","name":"YCCĐ","pages":[{"label":"Trang 2","text":"\nTìm thông tin được nêu trực tiếp.\n"}]}]
        candidates=core.analyze(sources)
        self.assertEqual(len(candidates),1)
        self.assertEqual(candidates[0]["status"],"pending")
        self.assertEqual(candidates[0]["objective"],"Tìm thông tin được nêu trực tiếp.")
        self.assertTrue(candidates[0]["refs"][0].endswith(":0:2"))

    def test_pending_or_unknown_reference_blocks_seal(self):
        self.p["scope"][0]["status"]="pending"
        self.assertTrue(core.scope_issues(self.p))
        self.p["scope"][0]["status"]="keep"
        self.p["scope"][0]["refs"]=["unknown"]
        self.assertTrue(any("nguồn" in x for x in core.scope_issues(self.p)))

    def test_word_archive_and_readback(self):
        for kind in ("matrix","spec","exam","answer"):
            with self.subTest(kind=kind):
                b=core.word(self.p,kind)
                with zipfile.ZipFile(io.BytesIO(b)) as z:
                    self.assertIsNone(z.testzip())
                    root=ET.fromstring(z.read("word/document.xml"))
                text=" ".join(n.text or "" for n in root.iter(f"{{{core.W}}}t"))
                if kind=="exam":
                    self.assertIn("Mai làm gì",text)
                    self.assertNotIn("A (1 điểm)",text)
                    self.assertNotIn("Đối chiếu:",text)
                if kind=="answer":
                    self.assertIn("A (1 điểm)",text)
                    self.assertIn("Đối chiếu:",text)
                self.assertTrue(core.extract("x.docx",b)[0]["text"])

    def test_utf8_and_unsupported_formats(self):
        self.assertEqual(core.extract("nguon.txt","Đề kiểm tra".encode())[0]["text"],"Đề kiểm tra")
        with self.assertRaises(ValueError):
            core.extract("bad.docx",b"invalid")
        with self.assertRaises(ValueError):
            core.extract("script.html",b"invalid")

class APITest(unittest.TestCase):
    @contextmanager
    def service(self,auth=None):
        with tempfile.TemporaryDirectory() as folder, ThreadingHTTPServer(("127.0.0.1",0),app.Handler) as server:
            server.store=app.Store(folder);server.auth=auth;server.debug=True;server.ocr_lang="vie"
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            self.url=f"http://127.0.0.1:{server.server_port}"
            try:
                yield
            finally:
                server.shutdown();t.join(3)

    def req(self,path,method="GET",obj=None,code=200,headers=None):
        req=Request(self.url+path,method=method,headers=headers or {})
        if obj is not None:
            req.add_header("Content-Type","application/json")
            req.data=json.dumps(obj,ensure_ascii=False).encode()
        try:
            response=urlopen(req,timeout=5)
        except HTTPError as e:
            response=e
        with response:
            self.assertEqual(response.code,code)
            body=response.read()
            return json.loads(body) if response.headers.get_content_type()=="application/json" else body

    def test_full_api_with_archived_version_and_conflict(self):
        with self.service():
            a=self.req("/api/projects","POST",{"demo":True},201)
            p=a["project"];pid="/api/projects/"+p["id"]
            self.req(pid+"/export/official/all",code=409)
            r=self.req(pid+"/check","POST",{})
            self.assertFalse(r["ready"])
            p["questions"][0]["reviewed"]=True
            a=self.req(pid,"PUT",a)
            self.assertTrue(a["project"]["questions"][0]["reviewed"])
            a=self.req(pid+"/approve","POST",{"rev":a["rev"]})
            b=self.req(pid+"/export/official/all")
            with zipfile.ZipFile(io.BytesIO(b)) as z:self.assertEqual(len(z.namelist()),4)
            versions=self.req(pid+"/history")
            self.assertEqual(len(versions),1)
            self.req(pid,"PUT",dict(a,rev=1),409)
            a["project"]["questions"][0]["stem"]="Câu đã chỉnh"
            a=self.req(pid,"PUT",a)
            self.assertFalse(a["project"]["questions"][0]["reviewed"])
            self.req(pid+"/export/official/all",code=409)
            self.assertEqual(self.req(pid+"/export/"+versions[0]["id"]+"/all")[:2],b"PK")
            self.assertEqual(self.req(pid+"/export/draft/exam")[:2],b"PK")

    def test_healthcheck_reports_only_readiness_before_http_auth(self):
        with self.service(b"Basic abc"):
            self.assertEqual(self.req("/healthz"),{"ok":True})
            self.req("/api/projects",code=401)
            self.req("/",code=401)

    def test_railway_refuses_ephemeral_or_unauthenticated_public_start(self):
        data="/app/data"
        with self.assertRaisesRegex(ValueError,"ổ tạm"):
            app.validate_deployment("0.0.0.0",data,"strong-unique-example",{"RAILWAY_SERVICE_ID":"service"})
        with self.assertRaisesRegex(ValueError,"APP_PASSWORD"):
            app.validate_deployment("0.0.0.0",data,None,{"RAILWAY_SERVICE_ID":"service","RAILWAY_VOLUME_MOUNT_PATH":data})
        app.validate_deployment("0.0.0.0",data,"strong-unique-example",{"RAILWAY_SERVICE_ID":"service","RAILWAY_VOLUME_MOUNT_PATH":data})
        app.validate_deployment("127.0.0.1","data",None,{})

    def test_auth_csrf_and_original_source(self):
        import base64
        token="Basic "+base64.b64encode(b"thao:password").decode()
        with self.service(token.encode()):
            self.req("/api/projects",code=401)
            auth={"Authorization":token}
            self.req("/api/projects","POST",{"title":"test"},403,{**auth,"Origin":"https://example.org"})
            p=self.req("/api/projects","POST",{"title":"Kiểm tra"},201,auth)["project"]
            base="/api/projects/"+p["id"]
            source={"name":"yeucau.txt","kind":"objective","content":base64.b64encode("Đọc hiểu".encode()).decode()}
            s=self.req(base+"/upload","POST",source,201,auth)
            self.assertEqual(self.req(base+"/files/"+s["file"],headers=auth),"Đọc hiểu".encode())
            other=self.req("/api/projects","POST",{"title":"Hồ sơ khác"},201,auth)["project"]
            self.req("/api/projects/"+other["id"]+"/files/"+s["file"],code=404,headers=auth)

if __name__=="__main__":
    unittest.main()
