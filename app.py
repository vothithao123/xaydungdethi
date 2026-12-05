"""Single-workspace HTTP service. Run python app.py --help."""
import argparse
import base64
import binascii
import hmac
import json
import mimetypes
import os
import re
import sqlite3
import threading
import zipfile
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from urllib.parse import quote, urlsplit

import core
import suggest

ROOT=Path(__file__).parent
ID=r"[a-f0-9]{32}"
LIMIT=13_000_000
MAX_UPLOAD=8_000_000

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

class Store:
    def __init__(self,folder):
        self.folder=Path(folder)
        self.folder.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.db=self.folder/"app.sqlite3"
        self.lock=threading.RLock()
        with self.open() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, rev INTEGER NOT NULL, body TEXT NOT NULL, updated TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS versions (id TEXT PRIMARY KEY, project TEXT NOT NULL, rev INTEGER NOT NULL, body TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(project, rev));
            CREATE TABLE IF NOT EXISTS files (id TEXT PRIMARY KEY, project TEXT NOT NULL, name TEXT NOT NULL, data BLOB NOT NULL);""")

    def open(self):
        return sqlite3.connect(self.db,timeout=10)

    def healthy(self):
        try:
            with self.open() as db:
                db.execute("SELECT 1 FROM projects LIMIT 1").fetchone()
            return True
        except sqlite3.Error:
            return False

    def list(self):
        with self.open() as db:
            result=[]
            for rev, data, updated in db.execute("SELECT rev,body,updated FROM projects ORDER BY updated DESC"):
                p=json.loads(data)
                result.append(dict({k:p.get(k,"") for k in ("id","title","subject","grade","period","archived")},rev=rev,updated=updated,
                                   stage="Đã duyệt" if p.get("approval") else "Đã chốt phạm vi" if p.get("scope_seal") else "Nháp"))
            return result

    def create(self,p):
        with self.open() as db:
            db.execute("INSERT INTO projects VALUES(?,?,?,?)",(p["id"],1,json.dumps(p,ensure_ascii=False),now()))
        return {"rev":1,"project":p}

    def get(self,pid):
        with self.open() as db:
            row=db.execute("SELECT rev,body FROM projects WHERE id=?",(pid,)).fetchone()
        if not row:
            raise HTTPError(404,"Không tìm thấy hồ sơ.")
        return {"rev":row[0],"project":json.loads(row[1])}

    def change(self,pid,rev,fn,version=False):
        with self.lock:
            record=self.get(pid)
            if rev!=record["rev"]:
                raise HTTPError(409,"Hồ sơ đã đổi ở tab khác. Sao lưu phần đang sửa rồi tải lại.")
            p=fn(record["project"])
            nr=rev+1
            body=json.dumps(p,ensure_ascii=False)
            with self.open() as db:
                db.execute("UPDATE projects SET rev=?, body=?, updated=? WHERE id=?",(nr,body,now(),pid))
                if version:
                    db.execute("INSERT INTO versions VALUES(?,?,?,?,?)",(core.uid(),pid,nr,body,now()))
            return {"rev":nr,"project":p}

    def history(self,pid):
        self.get(pid)
        with self.open() as db:
            return [{"id":vid,"rev":rev,"created":ts} for vid,rev,ts in db.execute(
                "SELECT id,rev,created FROM versions WHERE project=? ORDER BY rev DESC",(pid,))]

    def version(self,pid,vid):
        with self.open() as db:
            r=db.execute("SELECT body FROM versions WHERE id=? AND project=?",(vid,pid)).fetchone()
        if not r:
            raise HTTPError(404,"Không tìm thấy phiên bản.")
        return json.loads(r[0])

    def add_file(self,pid,name,data):
        self.get(pid)
        fid=core.uid()
        with self.open() as db:
            db.execute("INSERT INTO files VALUES(?,?,?,?)",(fid,pid,name,data))
        return fid

    def file(self,pid,fid):
        with self.open() as db:
            r=db.execute("SELECT name,data FROM files WHERE id=? AND project=?",(fid,pid)).fetchone()
        if not r:
            raise HTTPError(404,"Không tìm thấy tệp.")
        return r

class HTTPError(Exception):
    def __init__(self,status,message):
        self.status=status
        self.message=message

def package(p, kind, draft):
    names={"exam":"de-kiem-tra","answer":"dap-an-huong-dan-cham","matrix":"ma-tran","spec":"dac-ta"}
    prefix="nhap-" if draft else ""
    if kind!="all":
        if kind not in names:
            raise HTTPError(404,"Không tìm thấy loại tệp.")
        return prefix+names[kind]+".docx",core.word(p,kind,draft),"application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    out=BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        for k,name in names.items():
            z.writestr(prefix+name+".docx",core.word(p,k,draft))
    return prefix+"bo-de.zip",out.getvalue(),"application/zip"

def demo():
    p=core.blank("Bộ minh họa đọc hiểu","3","Tiếng Việt","Đợt minh họa")
    s=core.uid()
    p["sources"]=[{"id":s,"name":"Văn bản minh họa tự soạn","kind":"book",
                   "pages":[{"label":"Đoạn 1","text":"Sau giờ học, Mai tưới cây cùng bạn Lan. Hai bạn hẹn ngày mai sẽ nhặt lá quanh bồn hoa."}]}]
    p["scope"]=[{"id":core.uid(),"title":"Tìm chi tiết nêu trực tiếp","objective":"Tìm một hành động của nhân vật được nêu trực tiếp.",
                 "refs":[f"{s}:0:1"],"note":"YCCĐ minh họa do giáo viên xác nhận.","origin":"manual","status":"keep"}]
    p["settings"]["total"]=100
    p["cells"]=[{"id":core.uid(),"scope":p["scope"][0]["id"],"level":"Mức 1","type":"mcq","count":1,"points":100}]
    p["scope_seal"]=core.scope_digest(p)
    p["questions"]=[{"id":core.uid(),"stem":"Sau giờ học, Mai làm gì cùng Lan?","passage":p["sources"][0]["pages"][0]["text"],
                     "passage_ref":f"{s}:0:1","fresh_passage":False,"reviewed":False,
                     "units":[{"text":"","type":"mcq","cell":p["cells"][0]["id"],"options":["Tưới cây","Đọc sách","Vẽ tranh"],"answer":"A","points":100,"ref":f"{s}:0:1"}]}]
    return p

class Handler(BaseHTTPRequestHandler):
    server_version="DeTieuHoc"
    sys_version=""

    def log_message(self,fmt,*args):
        # Log status only, without paths, document names or query parameters.
        if len(args)>=2 and str(args[1]).isdigit():
            print(f"HTTP {args[1]}",flush=True)

    def respond(self,code,body,ctype,extra=None):
        self.send_response(code)
        self.send_header("Content-Type",ctype)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'")
        for k,v in (extra or {}).items():
            self.send_header(k,v)
        self.end_headers()
        self.wfile.write(body)

    def answer(self,obj,status=200):
        self.respond(status,json.dumps(obj,ensure_ascii=False).encode(),"application/json; charset=utf-8")

    def data(self):
        if self.headers.get_content_type()!="application/json":
            raise HTTPError(415,"Yêu cầu cần dùng JSON.")
        try:
            size=int(self.headers.get("Content-Length","-1"))
            if not 0<=size<=LIMIT:
                raise HTTPError(413,"Dữ liệu vượt giới hạn.")
            x=json.loads(self.rfile.read(size))
            if not isinstance(x,dict):
                raise ValueError
            return x
        except (ValueError,UnicodeError) as e:
            raise HTTPError(400,"Dữ liệu gửi lên không hợp lệ.") from e

    def dispatch(self,method):
        try:
            if method=="GET" and self.path=="/healthz":
                ok=self.server.store.healthy()
                return self.answer({"ok":ok},200 if ok else 503)
            auth=self.server.auth
            if auth is not None and not hmac.compare_digest(self.headers.get("Authorization","").encode(),auth):
                return self.respond(401,b"Authentication required","text/plain; charset=utf-8",
                                    {"WWW-Authenticate":'Basic realm="Ra de tieu hoc", charset="UTF-8"'})
            if method!="GET":
                origin=self.headers.get("Origin")
                if origin and (urlsplit(origin).netloc!=self.headers.get("Host") or urlsplit(origin).scheme not in ("http","https")):
                    raise HTTPError(403,"Nguồn gửi yêu cầu không hợp lệ.")
            self.route(method,urlsplit(self.path).path)
        except HTTPError as e:
            self.answer({"error":e.message},e.status)
        except (ValueError,TypeError,KeyError,AttributeError,binascii.Error):
            self.answer({"error":"Dữ liệu không hợp lệ hoặc thiếu trường cần thiết."},400)
        except (BrokenPipeError,ConnectionResetError):
            return
        except Exception:
            self.answer({"error":"Máy chủ gặp lỗi. Bản lưu trước không bị thay đổi."},500)
            if self.server.debug:
                import traceback
                traceback.print_exc()

    def do_GET(self):
        self.dispatch("GET")
    def do_POST(self):
        self.dispatch("POST")
    def do_PUT(self):
        self.dispatch("PUT")

    def route(self,method,path):
        store=self.server.store
        static={"/":"index.html","/app.js":"app.js","/style.css":"style.css"}
        if method=="GET" and path in static:
            f=ROOT/"static"/static[path]
            return self.respond(200,f.read_bytes(),mimetypes.guess_type(f.name)[0]+"; charset=utf-8")
        if method=="GET" and path=="/api/settings":
            return self.answer({"suggest":bool(getattr(self.server,"ai_key","") and getattr(self.server,"ai_model",""))})
        if path=="/api/projects":
            if method=="GET":
                return self.answer(store.list())
            if method=="POST":
                d=self.data()
                if d.get("demo") is True:
                    return self.answer(store.create(demo()),201)
                title=str(d.get("title","")).strip()
                if not title or len(title)>180:
                    raise HTTPError(400,"Nhập tên hồ sơ từ 1 đến 180 ký tự.")
                return self.answer(store.create(core.blank(title,str(d.get("grade","3"))[:20],str(d.get("subject",""))[:100],str(d.get("period",""))[:100])),201)
        match=re.fullmatch(r"/api/projects/("+ID+r")(?:/(.*))?",path)
        if not match:
            raise HTTPError(404,"Không tìm thấy đường dẫn.")
        pid,action=match.groups()
        if method=="GET" and action is None:
            return self.answer(store.get(pid))
        if method=="GET" and action=="history":
            return self.answer(store.history(pid))
        if method=="GET" and action and re.fullmatch("files/"+ID,action):
            name,data=store.file(pid,action.split("/")[-1])
            return self.respond(200,data,"application/octet-stream",{"Content-Disposition":"attachment; filename*=UTF-8''"+quote(name,safe="")})
        if method=="GET" and action and action.startswith("export/"):
            parts=action.split("/")
            if len(parts)!=3:
                raise HTTPError(404,"Không tìm thấy bản xuất.")
            mode,kind=parts[1:]
            p=store.get(pid)["project"] if mode in {"draft","official"} else store.version(pid,mode)
            draft=mode=="draft"
            if not draft and (p.get("approval")!=core.digest(p) or not core.check(p)["ready"]):
                raise HTTPError(409,"Hồ sơ chưa được duyệt hoặc còn lỗi chặn.")
            name,b,ctype=package(p,kind,draft)
            return self.respond(200,b,ctype,{"Content-Disposition":f'attachment; filename="{name}"'})
        if method=="POST" and action=="upload":
            d=self.data()
            if d.get("kind") not in core.KINDS:
                raise HTTPError(400,"Chọn loại nguồn hợp lệ.")
            name=Path(str(d.get("name",""))).name[:150]
            raw=base64.b64decode(d.get("content",""),validate=True)
            if not raw or len(raw)>MAX_UPLOAD:
                raise HTTPError(413,"Tệp phải từ 1 byte đến 8 MB.")
            store.get(pid)
            try:
                pages=core.extract(name,raw,self.server.ocr_lang)
            except ValueError as ex:
                raise HTTPError(422,str(ex)) from ex
            if not any(x["text"].strip() for x in pages):
                raise HTTPError(422,"Không tìm được nội dung. Thử tài liệu rõ hơn hoặc dán văn bản.")
            fid=store.add_file(pid,name,raw)
            return self.answer({"id":core.uid(),"name":name,"kind":d["kind"],"file":fid,"pages":pages},201)
        if method=="POST" and action=="suggest":
            d=self.data(); stored=store.get(pid)
            if d.get("rev")!=stored["rev"]:
                raise HTTPError(409,"Lưu hoặc tải lại hồ sơ trước khi gợi ý.")
            if d.get("consent") is not True:
                raise HTTPError(400,"Cần xác nhận gửi đoạn ngữ liệu đã chọn tới dịch vụ AI.")
            try:
                q=suggest.make(stored["project"],d.get("cell"),getattr(self.server,"ai_key",""),getattr(self.server,"ai_model",""))
            except suggest.SuggestionError as ex:
                raise HTTPError(422,str(ex)) from ex
            return self.answer({"question":q})
        if method=="POST" and action=="analyze":
            d=self.data()
            stored=store.get(pid)
            if d.get("rev")!=stored["rev"]:
                raise HTTPError(409,"Lưu hoặc tải lại hồ sơ trước khi phân tích.")
            p=stored["project"]
            return self.answer({"candidates":core.analyze(p["sources"]),"rows":len(core.source_rows(p["sources"]))})
        if method=="POST" and action in {"check","seal","approve","duplicate"}:
            d=self.data()
            if action=="check":
                return self.answer(core.check(store.get(pid)["project"]))
            if action=="duplicate":
                p=store.get(pid)["project"]
                p.update(id=core.uid(),title=(p["title"][:172]+" (bản sao)"),scope_seal="",approval="",archived=False)
                # Original uploads stay private to their original record.
                for s in p["sources"]:
                    s.pop("file",None)
                for q in p["questions"]:
                    q["reviewed"]=False
                return self.answer(store.create(p),201)
            def change(p):
                if action=="seal":
                    issues=core.scope_issues(p)
                    if issues:
                        raise HTTPError(422," ".join(issues[:7]))
                    p["scope_seal"]=core.scope_digest(p)
                    p["approval"]=""
                else:
                    results=core.check(p)
                    if not results["ready"]:
                        raise HTTPError(422,"Còn lỗi chặn; xem màn hình kiểm tra.")
                    p["approval"]=core.digest(p)
                return p
            return self.answer(store.change(pid,d.get("rev"),change,version=action=="approve"))
        if method=="PUT" and action is None:
            d=self.data(); p=d.get("project")
            core.stop_invalid(p)
            if p.get("id")!=pid or not isinstance(p.get("title"),str) or not p["title"].strip() or len(p["title"])>180:
                raise HTTPError(400,"Tên hoặc mã hồ sơ không hợp lệ.")
            for key in ("grade","subject","period","year","duration","excluded"):
                if not isinstance(p.get(key),str):
                    raise HTTPError(400,"Thông tin hồ sơ không hợp lệ.")
            def update(old):
                p["approval"]=old.get("approval","") if core.digest(old)==core.digest(p) else ""
                p["scope_seal"]=old.get("scope_seal","") if core.scope_digest(old)==core.scope_digest(p) else ""
                # Ignore client claims of a seal/approval and maintain review after changed question content.
                by_id={q["id"]:q for q in old["questions"]}
                for q in p["questions"]:
                    before=by_id.get(q["id"])
                    if q.get("reviewed") and (not before or any(before.get(k)!=q.get(k) for k in q if k!="reviewed")):
                        q["reviewed"]=False
                if core.digest(old)!=core.digest(p):
                    p["approval"]=""
                return p
            return self.answer(store.change(pid,d.get("rev"),update))
        raise HTTPError(404,"Không tìm thấy thao tác.")

def validate_deployment(host,data,password,environ):
    railway=bool(environ.get("RAILWAY_SERVICE_ID") or environ.get("RAILWAY_ENVIRONMENT_ID"))
    if railway and (not environ.get("RAILWAY_VOLUME_MOUNT_PATH") or
                    Path(environ["RAILWAY_VOLUME_MOUNT_PATH"]).resolve()!=Path(data).resolve()):
        raise ValueError("Railway cần Volume gắn đúng APP_DATA. Không khởi động trên ổ tạm.")
    if (railway or host not in {"127.0.0.1","localhost","::1"}) and (
            not password or len(password)<12 or password.lower() in {"changeme123456","your-password"}):
        raise ValueError("Khi mở web qua mạng cần APP_PASSWORD mạnh, ít nhất 12 ký tự, và proxy HTTPS.")


def main():
    parser=argparse.ArgumentParser(description="Web ra đề tiểu học")
    parser.add_argument("--host",default=os.getenv("APP_HOST","127.0.0.1"))
    parser.add_argument("--port",type=int,default=int(os.getenv("PORT","8080")))
    parser.add_argument("--data",default=os.getenv("APP_DATA","data"))
    parser.add_argument("--debug",action="store_true")
    args=parser.parse_args()
    user=os.getenv("APP_USER","giaovien")
    password=os.getenv("APP_PASSWORD")
    try:
        validate_deployment(args.host,args.data,password,os.environ)
    except ValueError as e:
        parser.error(str(e))
    with ThreadingHTTPServer((args.host,args.port),Handler) as service:
        service.store=Store(args.data)
        service.ocr_lang=os.getenv("OCR_LANG","vie")
        service.auth=b"Basic "+base64.b64encode(f"{user}:{password}".encode()) if password else None
        service.ai_key=os.getenv("OPENAI_API_KEY","")
        service.ai_model=os.getenv("OPENAI_MODEL","")
        service.debug=args.debug
        print(f"Web sẵn sàng: http://{args.host}:{service.server_port}",flush=True)
        service.serve_forever()

if __name__=="__main__":
    main()
