"""Document extraction, assessment validation and Word output."""
import base64
import binascii
import struct
import zlib
import hashlib
import html
import io
import json
import re
import shutil
import subprocess
import tempfile
import uuid
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
TYPES = {"mcq": "Trắc nghiệm", "essay": "Tự luận"}
KINDS = {"scope": "Phạm vi", "objective": "Yêu cầu cần đạt", "book": "SGK / Ngữ liệu", "template": "Mẫu trường"}

MAX_FIGURE = 450_000
MAX_FIGURE_TOTAL = 3_000_000
PNG_HEADER = b"\x89PNG\r\n\x1a\n"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

def read_figure(f):
    if not isinstance(f, dict):
        raise ValueError("Hình minh họa không hợp lệ.")
    src,alt=f.get("data"),f.get("alt","")
    if not isinstance(src,str) or len(src)>600_000 or not isinstance(alt,str) or len(alt)>180:
        raise ValueError("Ảnh hoặc mô tả vượt giới hạn.")
    try:
        png=base64.b64decode(src,validate=True)
    except (binascii.Error,ValueError) as ex:
        raise ValueError("Dữ liệu ảnh không hợp lệ.") from ex
    if not png.startswith(PNG_HEADER) or len(png)>MAX_FIGURE:
        raise ValueError("Hãy dùng ảnh PNG dưới 450 KB.")
    index=8
    have_data=False
    size=None
    while index+12<=len(png):
        count=int.from_bytes(png[index:index+4],"big")
        kind=png[index+4:index+8]
        cap=index+12+count
        if cap>len(png) or zlib.crc32(png[index+4:cap-4])!=int.from_bytes(png[cap-4:cap],"big"):
            break
        if index==8:
            if kind!=b"IHDR" or count!=13:
                break
            size=struct.unpack_from(">II",png,index+8)
            if any(not 1<=n<=2600 for n in size):
                raise ValueError("Chiều ảnh không được vượt 2.600 pixel.")
        elif kind==b"IDAT" and count:
            have_data=True
        elif kind==b"IEND":
            if count==0 and size and have_data and cap==len(png):
                return png,*size,alt
            break
        index=cap
    raise ValueError("Ảnh PNG không đọc được. Hãy lưu lại ảnh rồi thử lại.")

def uid():
    return uuid.uuid4().hex

def source_rows(sources):
    return [
        {"source": s["id"], "kind": s["kind"], "name": s["name"], "page": p["label"],
         "line": n, "text": line.strip(), "key": f'{s["id"]}:{pidx}:{n}'}
        for s in sources for pidx, p in enumerate(s["pages"])
        for n, line in enumerate(p["text"].replace("\r\n","\n").replace("\r","\n").split("\n"), 1) if line.strip()
    ]

def analyze(sources):
    """Extract candidates with their exact text; no inferred YCCĐ are promoted."""
    results = []
    for row in source_rows(sources):
        if row["kind"] not in {"objective", "scope"}:
            continue
        txt = row["text"]
        if len(txt) < 4:
            continue
        results.append({"id": uid(), "title": txt[:300], "objective": txt[:600] if row["kind"] == "objective" else "",
                        "refs": [row["key"]], "status": "pending", "note": "", "origin": "quote"})
    return results[:150]

def xml_from_archive(z, name):
    f = z.getinfo(name)
    if f.file_size > 12_000_000:
        raise ValueError("Tài liệu Word quá lớn sau giải nén.")
    data = z.read(f)
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("Cấu trúc XML này không được hỗ trợ.")
    return ET.fromstring(data)

def tool(args, timeout=25):
    if not shutil.which(args[0]):
        raise ValueError(f"Máy chủ chưa cài {args[0]}; bạn có thể dán nội dung thay thế.")
    try:
        return subprocess.run(args, check=True, capture_output=True, timeout=timeout).stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired as ex:
        raise ValueError("Đọc tệp quá lâu. Hãy tách thành vài trang rồi thử lại.") from ex
    except subprocess.CalledProcessError as ex:
        raise ValueError("Không đọc được tệp. Kiểm tra định dạng, mật khẩu và cấu hình OCR.") from ex

def extract(filename, data, ocr_lang="vie"):
    ext = Path(filename).suffix.lower()
    if ext in {".txt", ".md", ".csv"}:
        try:
            txt = data.decode("utf-8-sig")
        except UnicodeDecodeError as ex:
            raise ValueError("Hãy lưu tệp văn bản thành UTF-8 hoặc dán nội dung.") from ex
        return [{"label": "Văn bản", "text": txt[:120_000]}]
    if ext == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                root = xml_from_archive(z, "word/document.xml")
                paras = ["".join(t.text or "" for t in p.iter(f"{{{W}}}t")) for p in root.iter(f"{{{W}}}p")]
        except (zipfile.BadZipFile, KeyError, ET.ParseError) as ex:
            raise ValueError("Tệp Word không hợp lệ. Hãy chọn .docx hoặc dán nội dung.") from ex
        return [{"label": "Thân tài liệu", "text": "\n".join(paras)[:120_000]}]
    if ext not in {".pdf", ".png", ".jpeg", ".jpg"}:
        raise ValueError("Hỗ trợ TXT, MD, CSV, DOCX, PDF, PNG, JPG.")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / ("source" + ext)
        path.write_bytes(data)
        if ext == ".pdf":
            info = tool(["pdfinfo", str(path)])
            count = re.search(r"^Pages:\s+(\d+)", info, re.M)
            if not count or not 1 <= int(count[1]) <= 20:
                raise ValueError("Mỗi tệp PDF cần từ 1 đến 20 trang. Hãy tách tệp rồi thử lại.")
            pages = tool(["pdftotext", "-layout", str(path), "-"]).split("\f")
            pages = (pages + [""] * int(count[1]))[:int(count[1])]
            scanned = [n for n, t in enumerate(pages, 1) if not t.strip()]
            if len(scanned) > 4:
                raise ValueError("Tệp quét có hơn 4 trang ảnh. Hãy tách tệp hoặc dán văn bản.")
            for n in scanned:
                prefix = Path(folder) / f"page{n}"
                tool(["pdftoppm", "-f", str(n), "-l", str(n), "-r", "160", "-singlefile", "-png", str(path), str(prefix)])
                pages[n - 1] = tool(["tesseract", str(prefix) + ".png", "stdout", "-l", ocr_lang])
            return [{"label": f"Trang {i}", "text": t.strip()[:20_000]} for i, t in enumerate(pages, 1)]
        txt = tool(["tesseract", str(path), "stdout", "-l", ocr_lang])
        return [{"label": "Ảnh 1 (OCR)", "text": txt.strip()[:40_000]}]

def digest(p):
    record = {k: p.get(k) for k in ("title","grade","subject","period","year","duration","settings",
                                  "sources","scope","cells","questions","excluded","scope_seal")}
    return hashlib.sha256(json.dumps(record, ensure_ascii=False, sort_keys=True).encode()).hexdigest()

def scope_digest(p):
    # The source document and manually entered exclusions are part of teacher approval.
    record = [p.get(k) for k in ("grade","subject","sources","scope","excluded")] + [p.get("settings",{}).get("fresh",False)]
    return hashlib.sha256(json.dumps(record, ensure_ascii=False, sort_keys=True).encode()).hexdigest()

def blank(title, grade="3", subject="", period=""):
    return {"id":uid(),"title":title,"grade":grade,"subject":subject,"period":period,"year":"","duration":"",
            "settings":{"levels":["Mức 1","Mức 2","Mức 3"],"total":1000,"unit":"question","fresh":False},
            "sources":[],"scope":[],"excluded":"","scope_seal":"","cells":[],"questions":[],"approval":""}

def point(cents):
    return f"{cents/100:.2f}".rstrip("0").rstrip(".").replace(".", ",")

def stop_invalid(p):
    if not isinstance(p, dict):
        raise ValueError("Hồ sơ không hợp lệ.")
    limits = {"sources":30, "scope":250, "cells":160, "questions":200}
    for k, limit in limits.items():
        if not isinstance(p.get(k), list) or len(p[k]) > limit or any(not isinstance(x, dict) for x in p[k]):
            raise ValueError("Dữ liệu hồ sơ không hợp lệ hoặc vượt giới hạn.")
        ids = [x.get("id") for x in p[k]]
        if any(not isinstance(i,str) or len(i)>64 or not i for i in ids) or len(ids)!=len(set(ids)):
            raise ValueError("Mã mục không hợp lệ hoặc bị trùng.")
    settings=p.get("settings")
    if not isinstance(settings,dict) or settings.get("unit") not in {"question","part"} or type(settings.get("total")) is not int or not 1<=settings["total"]<=100000:
        raise ValueError("Thang điểm hoặc cách đếm không hợp lệ.")
    levels=settings.get("levels")
    if not isinstance(levels,list) or not 1<=len(levels)<=12 or any(not isinstance(v,str) or not v or len(v)>80 for v in levels) or len(levels)!=len(set(levels)):
        raise ValueError("Danh sách mức độ không hợp lệ hoặc bị trùng.")
    for s in p["sources"]:
        if s.get("kind") not in KINDS or not isinstance(s.get("name"),str) or not isinstance(s.get("pages"),list) or len(s["pages"])>20:
            raise ValueError("Nguồn tài liệu không hợp lệ.")
        if any(not isinstance(x,dict) or not isinstance(x.get("text"),str) or not isinstance(x.get("label"),str) or len(x["text"])>120000 for x in s["pages"]):
            raise ValueError("Trang nguồn không hợp lệ hoặc quá dài.")
    for item in p["scope"]:
        if item.get("status") not in {"keep","exclude","pending"} or not isinstance(item.get("refs"),list) or any(not isinstance(r,str) for r in item["refs"]):
            raise ValueError("Mục phạm vi không hợp lệ.")
        if any(not isinstance(item.get(k,""),str) for k in ("title","objective","note")):
            raise ValueError("Nội dung phạm vi không hợp lệ.")
    for c in p["cells"]:
        if any(type(c.get(k)) is not int or not 1<=c[k]<=100000 for k in ("count","points")) or not isinstance(c.get("scope"),str) or not isinstance(c.get("level"),str) or c.get("type") not in TYPES:
            raise ValueError("Ô ma trận cần số lượng và điểm dương.")
    total_figures=0
    for q in p["questions"]:
        if q.get("figure") is not None:
            total_figures+=len(read_figure(q["figure"])[0])
            if total_figures>MAX_FIGURE_TOTAL:
                raise ValueError("Tổng dung lượng hình trong hồ sơ không được vượt 3 MB.")
        if not isinstance(q.get("units"), list) or not 1 <= len(q["units"]) <= 15 or any(not isinstance(u,dict) for u in q["units"]):
            raise ValueError("Mỗi câu cần có từ 1 đến 15 phần.")
        if any(not isinstance(q.get(k,""),str) for k in ("stem","passage")):
            raise ValueError("Nội dung câu không hợp lệ.")
        for u in q["units"]:
            if (type(u.get("points")) is not int or not 1<=u["points"]<=100000 or u.get("type") not in TYPES or
                not isinstance(u.get("cell"),str) or any(not isinstance(u.get(k,""),str) for k in ("text","answer","ref")) or
                not isinstance(u.get("options",[]),list) or any(not isinstance(v,str) for v in u.get("options",[]))):
                raise ValueError("Điểm, nguồn hoặc dạng câu hỏi không hợp lệ.")

def scope_issues(p):
    keys = {r["key"]:r for r in source_rows(p["sources"])}
    issues=[]
    scope = p["scope"]
    if not any(s["status"]=="keep" for s in scope):
        issues.append("Chưa giữ mục phạm vi nào.")
    for n, item in enumerate(scope, 1):
        if item["status"]=="pending":
            issues.append(f"Mục {n} còn chờ: hãy giữ hoặc loại.")
        if item["status"]=="exclude" and not item.get("note","").strip():
            issues.append(f"Mục {n}: ghi lý do loại.")
        if item["status"]!="keep":
            continue
        if not item.get("title","").strip() or not item.get("objective","").strip():
            issues.append(f"Mục {n} cần có nội dung và YCCĐ.")
        if not item["refs"] or any(ref not in keys or keys[ref]["kind"]=="template" for ref in item["refs"]):
            issues.append(f"Mục {n} cần nguồn nội dung hợp lệ.")
        elif not any(keys[ref]["kind"]=="objective" for ref in item["refs"]) and not item.get("note","").strip():
            issues.append(f"Mục {n}: chưa có nguồn YCCĐ riêng, cần ghi căn cứ giáo viên xác nhận.")
    return issues

def check(p):
    errors=[]; warnings=[]; actual={}; seen=set()
    rows={x["key"]:x for x in source_rows(p["sources"])}
    keep={x["id"]:x for x in p["scope"] if x["status"]=="keep"}
    excluded={r for x in p["scope"] if x["status"]=="exclude" for r in x["refs"]} - {r for x in keep.values() for r in x["refs"]}
    for e in scope_issues(p):
        errors.append(("scope",e))
    if p.get("scope_seal")!=scope_digest(p):
        errors.append(("scope","Phạm vi chưa chốt hoặc đã thay đổi."))
    if not p["cells"]:
        errors.append(("matrix","Chưa có ô ma trận."))
    cells={c["id"]:c for c in p["cells"]}
    signature=set()
    for n,c in enumerate(p["cells"],1):
        actual[c["id"]]={"count":0,"points":0}
        key=(c["scope"],c["level"],c["type"])
        if key in signature:
            errors.append(("matrix",f"Ô {n} trùng tổ hợp phạm vi, mức độ và dạng câu."))
        signature.add(key)
        if c["scope"] not in keep or c["level"] not in p["settings"]["levels"]:
            errors.append(("matrix",f"Ô {n} dùng phạm vi hoặc mức độ không hợp lệ."))
    target=p["settings"]["total"]
    if sum(c["points"] for c in cells.values())!=target:
        errors.append(("matrix",f"Điểm kế hoạch không bằng {point(target)}."))
    if not p["questions"]:
        errors.append(("questions","Chưa có câu hỏi."))
    for n,q in enumerate(p["questions"],1):
        if not q.get("stem","").strip() and not any(u.get("text","").strip() for u in q["units"]):
            errors.append(("questions",f"Câu {n} thiếu nội dung."))
        if not q.get("reviewed"):
            errors.append(("questions",f"Câu {n} chưa được giáo viên xác nhận nguồn và đáp án."))
        if p["settings"]["unit"]=="question" and len({u["cell"] for u in q["units"]})!=1:
            errors.append(("questions",f"Câu {n}: chế độ đếm theo câu yêu cầu các ý cùng ô."))
        for j,u in enumerate(q["units"],1):
            tag=f"Câu {n}" if len(q["units"])==1 else f"Câu {n}, ý {j}"
            c=cells.get(u["cell"])
            if not c or c["scope"] not in keep:
                errors.append(("questions",f"{tag}: chưa gắn ô hợp lệ."))
            else:
                a=actual[c["id"]]
                a["points"]+=u["points"]
                a["count"]+=int(p["settings"]["unit"]=="part" or j==1)
                if c["type"]!=u["type"]:
                    errors.append(("questions",f"{tag}: dạng câu không khớp ô."))
                accepted=keep[c["scope"]]["refs"]
                if u.get("ref") not in rows or u["ref"] in excluded or u["ref"] not in accepted:
                    errors.append(("questions",f"{tag}: nguồn phải nằm trong mục phạm vi đã chốt của ô."))
                elif rows[u["ref"]]["kind"]=="template":
                    errors.append(("questions",f"{tag}: mẫu trường không phải nguồn nội dung."))
            if len(q["units"])>1 and not u.get("text","").strip():
                errors.append(("questions",f"{tag}: thiếu nội dung ý."))
            if not u.get("answer","").strip():
                errors.append(("questions",f"{tag}: thiếu đáp án hoặc hướng dẫn chấm."))
            if u["type"]=="mcq":
                opts=u["options"]
                cleaned=[x.strip().casefold() for x in opts]
                if not 2<=len(opts)<=8 or "" in cleaned or len(set(cleaned))!=len(opts) or u.get("answer","").strip().upper() not in "ABCDEFGH"[:len(opts)] or len(u.get("answer","").strip())!=1:
                    errors.append(("questions",f"{tag}: cần phương án khác nhau và đúng một chữ cái đáp án."))
            fingerprint=" ".join((q.get("stem","")+" "+u.get("text","")).casefold().split())
            if fingerprint and fingerprint in seen:
                warnings.append(f"{tag}: nội dung giống câu đã có.")
            seen.add(fingerprint)
        if q.get("passage","").strip():
            if q.get("fresh_passage"):
                if not p["settings"].get("fresh") or not q.get("passage_origin","").strip():
                    errors.append(("questions",f"Câu {n}: ngữ liệu mới chưa được phép hoặc thiếu xuất xứ."))
            else:
                candidate=q.get("passage_ref")
                normalized=" ".join(q["passage"].split())
                if (candidate not in rows or rows[candidate]["kind"]!="book" or candidate in excluded
                    or normalized not in " ".join(rows[candidate]["text"].split())
                    or any(candidate not in keep.get(cells.get(u["cell"],{}).get("scope"),{}).get("refs",[]) for u in q["units"])):
                    errors.append(("questions",f"Câu {n}: ngữ liệu cũ cần khớp đoạn SGK đã duyệt trong phạm vi."))
    for n,c in enumerate(p["cells"],1):
        a=actual[c["id"]]
        if a["count"]!=c["count"] or a["points"]!=c["points"]:
            errors.append(("matrix",f"Ô {n}: thực tế {a['count']}/{c['count']} mục, {point(a['points'])}/{point(c['points'])} điểm."))
    return {"errors":errors,"warnings":warnings,"actual":actual,"ready":not errors}

def word(p, kind, draft=False):
    def esc(t):
        return html.escape("".join(c for c in str(t) if c in "\t\n\r" or ord(c)>=32),quote=False)
    def para(value,bold=False,follow=False):
        lines=str(value).split("\n")
        parts="<w:br/>".join(f'<w:t xml:space="preserve">{esc(s)}</w:t>' for s in lines)
        return '<w:p>'+('<w:pPr><w:keepNext/></w:pPr>' if follow else '')+'<w:r>'+("<w:rPr><w:b/></w:rPr>" if bold else "")+parts+"</w:r></w:p>"
    pictures=[]
    def picture(f):
        png,wide,high,alt=read_figure(f)
        n=len(pictures)+1
        pictures.append(png)
        factor=min(5520000/wide,1920000/high,6350)
        x,y=int(wide*factor),int(high*factor)
        label=html.escape("".join(c for c in alt if c in "\t\n\r" or ord(c)>=32),quote=True)
        return (f'<w:p><w:pPr><w:jc w:val="center"/><w:keepNext/></w:pPr><w:r><w:drawing>'
            f'<wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">'
            f'<wp:extent cx="{x}" cy="{y}"/><wp:docPr id="{n}" name="Figure {n}" descr="{label}"/>'
            f'<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            f'<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            f'<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            f'<pic:nvPicPr><pic:cNvPr id="{n}" name="figure-{n}.png"/><pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip xmlns:r="{REL}" r:embed="rIdImage{n}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{x}" cy="{y}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
            f'</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>')
    def table(rows):
        paras=[]
        for i,row in enumerate(rows):
            paras.append("<w:tr>"+"".join("<w:tc>"+para(v,i==0)+"</w:tc>" for v in row)+"</w:tr>")
        width=9000//len(rows[0])
        return ('<w:tbl><w:tblPr><w:tblBorders>'+''.join(f'<w:{side} w:val="single" w:sz="4"/>' for side in ("top","left","bottom","right","insideH","insideV"))+
                '</w:tblBorders></w:tblPr><w:tblGrid>'+f'<w:gridCol w:w="{width}"/>'*len(rows[0])+'</w:tblGrid>'+''.join(paras)+'</w:tbl>')
    names={"exam":"ĐỀ KIỂM TRA","answer":"ĐÁP ÁN VÀ HƯỚNG DẪN CHẤM","matrix":"MA TRẬN ĐỀ KIỂM TRA","spec":"BẢN ĐẶC TẢ ĐỀ KIỂM TRA"}
    if kind not in names:
        raise ValueError("Loại tệp xuất không hợp lệ.")
    body=[para(("BẢN NHÁP — " if draft else "")+names[kind],True),para(p["title"],True),
          para(" • ".join(x for x in [p.get("subject",""),"Khối "+p["grade"],p.get("period",""),p.get("year",""),
                                    f'{p["duration"]} phút' if p.get("duration") else ""] if x))]
    keep={i["id"]:i for i in p["scope"]}
    cells={c["id"]:c for c in p["cells"]}
    rows={x["key"]:x for x in source_rows(p["sources"])}
    if kind=="matrix":
        header=["Nội dung","Mức độ","Dạng","Số lượng","Điểm"]
        body.append(table([header]+[[keep.get(c["scope"],{}).get("title",""),c["level"],TYPES[c["type"]],c["count"],point(c["points"])] for c in p["cells"]]))
        body.append(para(f"Tổng: {sum(c['count'] for c in p['cells'])} mục, {point(sum(c['points'] for c in p['cells']))} điểm",True))
    if kind=="spec":
        header=["Nội dung / YCCĐ","Mức / Dạng","Số lượng / Điểm","Nguồn"]
        matrix_rows=[]
        for c in p["cells"]:
            scope=keep.get(c["scope"],{})
            refs=[rows[r] for r in scope.get("refs",[]) if r in rows]
            matrix_rows.append([scope.get("title","")+"\n"+scope.get("objective",""),c["level"]+" / "+TYPES[c["type"]],
                str(c["count"])+" / "+point(c["points"]),"; ".join(f'{r["name"]}, {r["page"]}, dòng {r["line"]}' for r in refs)])
        body.append(table([header]+matrix_rows))
    if kind=="exam":
        body.append(para("Họ và tên: ..............................................    Lớp: ............"))
    if kind in {"exam","answer"}:
        for n,q in enumerate(p["questions"],1):
            if kind=="exam" and q.get("passage"):
                body.append(para(q["passage"]))
            body.append(para(f"Câu {n} ({point(sum(u['points'] for u in q['units']))} điểm)" +
                             (f': {q.get("stem","")}' if kind=="exam" else ""),True,kind=="exam"))
            if kind=="exam" and q.get("figure") is not None:
                body.append(picture(q["figure"]))
            for j,u in enumerate(q["units"]):
                label=f"{chr(97+j)}) " if len(q["units"])>1 and j<26 else ""
                if kind=="exam":
                    if u.get("text",""):
                        body.append(para(label+u["text"]))
                    if u["type"]=="mcq":
                        body.extend(para(f"    {chr(65+i)}. {opt}") for i,opt in enumerate(u["options"]))
                    else:
                        body.append(para("................................................................................................."))
                else:
                    cell=cells.get(u["cell"],{})
                    r=rows.get(u.get("ref"),{})
                    location=f'{r.get("name","")}, {r.get("page","")}, dòng {r.get("line","")}' if r else ""
                    body.append(para(f'{label}{u.get("answer","")} ({point(u["points"])} điểm)'))
                    body.append(para("Đối chiếu: "+" | ".join(filter(None,[keep.get(cell.get("scope"),{}).get("objective"),cell.get("level"),location]))))
    doc=(f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="{W}"><w:body>'+''.join(body)+
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:left="1134" w:bottom="1134" w:right="1134"/></w:sectPr></w:body></w:document>')
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",'''<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>''')
        z.writestr("_rels/.rels",'''<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>''')
        z.writestr("word/document.xml",doc.encode())
        if pictures:
            rels=''.join(f'<Relationship Id="rIdImage{n}" Type="{REL}/image" Target="media/figure-{n}.png"/>' for n in range(1,len(pictures)+1))
            z.writestr("word/_rels/document.xml.rels",'<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+rels+'</Relationships>')
            for n,png in enumerate(pictures,1):
                z.writestr(f"word/media/figure-{n}.png",png)
    return buffer.getvalue()
