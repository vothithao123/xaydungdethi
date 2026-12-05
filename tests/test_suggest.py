import io
import json
import unittest

import app
import core
import suggest

class SuggestionTest(unittest.TestCase):
    def fixture(self, p, evidence="Mai tưới cây"):
        source=p["scope"][0]["refs"][0]
        return {"stem":"Mai làm gì?", "options":["Tưới cây","Đọc sách"], "answer":"A",
                "evidence":evidence, "source_ref":source}

    def test_send_only_approved_data_and_never_review_automatically(self):
        p=app.demo()
        p["sources"].append({"id":core.uid(),"name":"Không dùng","kind":"book","pages":[{"label":"Trang A","text":"private-unselected-test"}]})
        p["scope_seal"]=core.scope_digest(p)
        def provider(req,timeout):
            msg=json.loads(req.data)
            self.assertIs(msg["store"],False)
            self.assertNotIn("private-unselected-test",msg["input"])
            self.assertIn("Mai tưới cây",msg["input"])
            self.assertEqual(req.full_url,"https://api.openai.com/v1/responses")
            self.assertEqual(msg["text"]["format"]["type"],"json_schema")
            data={"output":[{"type":"message","content":[{"type":"output_text","text":json.dumps(self.fixture(p))}]}]}
            return io.BytesIO(json.dumps(data).encode())
        q=suggest.make(p,p["cells"][0]["id"],"placeholder","test-model",send=provider)
        self.assertFalse(q["reviewed"])
        self.assertTrue(q["suggested"])
        self.assertEqual(q["units"][0]["ref"],p["scope"][0]["refs"][0])

    def test_wrong_evidence_is_rejected(self):
        p=app.demo()
        data={"output":[{"type":"message","content":[{"type":"output_text","text":json.dumps(self.fixture(p,"không có trong tài liệu"))}]}]}
        with self.assertRaisesRegex(suggest.SuggestionError,"nguyên văn"):
            suggest.make(p,p["cells"][0]["id"],"placeholder","test",send=lambda *a,**k:io.BytesIO(json.dumps(data).encode()))

    def test_unsealed_does_not_contact_provider(self):
        p=app.demo()
        p["scope_seal"]=""
        with self.assertRaisesRegex(suggest.SuggestionError,"Chốt lại"):
            suggest.make(p,p["cells"][0]["id"],"placeholder","test",send=lambda *a,**k:self.fail("called provider"))
