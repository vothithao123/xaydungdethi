import base64
import io
import struct
import unittest
import zipfile
import zlib
from xml.etree import ElementTree as ET

import app
import core

def png(width=1, height=1):
    def chunk(tag,b):
        data=tag+b
        return struct.pack(">I",len(b))+data+struct.pack(">I",zlib.crc32(data))
    return (core.PNG_HEADER+chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,2,0,0,0))+
            chunk(b"IDAT",zlib.compress(bytes(4)))+chunk(b"IEND",b""))

class FigureTest(unittest.TestCase):
    def test_picture_in_exam_not_answer_with_matching_rels(self):
        p=app.demo()
        raw=png()
        p["questions"][0]["figure"]={"data":base64.b64encode(raw).decode(),"alt":'Sơ đồ <mẫu> "A"'}
        self.assertEqual(core.read_figure(p["questions"][0]["figure"])[1:3],(1,1))
        core.stop_invalid(p)
        for kind in ("exam","answer"):
            with zipfile.ZipFile(io.BytesIO(core.word(p,kind,draft=True))) as z:
                self.assertIsNone(z.testzip())
                xml=ET.fromstring(z.read("word/document.xml"))
                children=list(xml.iter())
                if kind=="exam":
                    self.assertEqual(z.read("word/media/figure-1.png"),raw)
                    self.assertIn("word/_rels/document.xml.rels",z.namelist())
                    rr=ET.fromstring(z.read("word/_rels/document.xml.rels"))[0]
                    self.assertEqual(rr.attrib["Target"],"media/figure-1.png")
                    pic=next(e for e in children if e.tag.endswith("}docPr"))
                    self.assertEqual(pic.get("descr"),'Sơ đồ <mẫu> "A"')
                else:
                    self.assertFalse(any("word/media/" in f for f in z.namelist()))
    def test_rejects_malformed_and_large_dimensions(self):
        for raw in (b"<svg/>",png()[:-2],png(10000,10000),png()+b"trailer",png()[:-10]+b"broken-crc"):
            with self.subTest(raw=len(raw)),self.assertRaises(ValueError):
                core.read_figure({"data":base64.b64encode(raw).decode(),"alt":""})
