"""Single-operator loopback dashboard for the supervised academic agent."""
from __future__ import annotations
import argparse, base64, json, os, re, secrets, sys, tempfile, uuid
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]
for entry in ("agent","tools/academic-discovery","tools/academic-rag","tools/academic-live"):
    sys.path.insert(0,str(ROOT/entry))
import orchestrator as orch
import reporting
import assessment
import rag
import live
from monitor import Monitor
from academic_assistant import Assistant
from reasoning import LocalGGUF

STATIC=Path(__file__).with_name("static")
LIMIT=12_000_000
TYPES=("phd","postdoc","masters","supervisor")
EXTENSIONS={".pdf",".docx",".txt",".md",".json"}
def require(value):
    if value is not True:raise ValueError("explicit review confirmation required")
def opaque(value):
    if not isinstance(value,str) or not re.fullmatch(r"[a-f0-9]{32}",value):
        raise ValueError("invalid private identifier")
    return value
def new_id():return uuid.uuid4().hex
def bounded(value,n=250):
    if not isinstance(value,str) or not 1<=len(value.strip())<=n:raise ValueError("invalid text")
    return value.strip()

class Workspace:
    def __init__(self,path,edition,model_factory=None):
        self.root=rag.external(path)
        self.root.mkdir(parents=True,exist_ok=True)
        self.edition=edition
        self.monitor=Monitor(self.path("monitor.sqlite3"),edition)
        self.assistant=Assistant(self,model_factory)
        for name in ("sessions","indexes","artifacts"):
            self.path(name).mkdir(exist_ok=True)
    def path(self,*parts):
        p=self.root.joinpath(*parts).resolve()
        if not p.is_relative_to(self.root):raise ValueError("path leaves private workspace")
        return p
    def session(self,sid):
        p=self.path("sessions",opaque(sid)+".sqlite3")
        if not p.is_file():raise ValueError("unknown session")
        return orch.Store(p)
    def index_path(self,corpus,owner):
        if corpus not in {"academic","candidate"}:raise ValueError("unknown corpus")
        return self.path("indexes",corpus+"-"+opaque(owner)+".sqlite3")
    def index(self,corpus,owner,*,create=False,writable=False):
        return rag.Index(self.index_path(corpus,owner),corpus,owner,rag.HashingEncoder(),create=create,writable=writable)
    def profiles(self):
        rows=[]
        for path in sorted(self.path("indexes").glob("*.sqlite3")):
            corpus,_,owner=path.stem.partition("-")
            if corpus not in {"candidate","academic"} or not re.fullmatch("[a-f0-9]{32}",owner):continue
            try:
                with self.index(corpus,owner) as idx:
                    documents=[dict(r) for r in idx.db.execute("SELECT id,label,kind,url,checked_on FROM documents ORDER BY id")]
                    rows.append({"owner":owner,"corpus":corpus,"revision":idx.revision(),"documents":documents})
            except (ValueError,OSError):continue
        return rows
    def sessions(self):
        rows=[]
        for path in sorted(self.path("sessions").glob("*.sqlite3")):
            try:
                with self.session(path.stem) as store:
                    _,state=store.current()
                    s=orch.status(store);s.update(id=path.stem,topics=state["brief"]["scope"].get("topics",[]),
                                                  countries=state["brief"]["scope"]["countries"],
                                                  demo=state["brief"]["scope"].get("fictional_demo") is True)
                    rows.append(s)
            except (ValueError,OSError):continue
        return rows
    def create_index(self,corpus):
        owner=new_id()
        with self.index(corpus,owner,create=True):pass
        return owner
    def file_data(self,obj):
        bounded(obj.get("name"),200)
        suffix=Path(obj["name"]).suffix.lower()
        if suffix not in EXTENSIONS:raise ValueError("select PDF, DOCX, TXT, MD or JSON")
        raw=base64.b64decode(obj.get("base64",""),validate=True)
        if not 0<len(raw)<=8_000_000:raise ValueError("file must be nonempty and at most 8 MB")
        return suffix,raw
    def ingest(self,data):
        require(data.get("confirm"))
        corpus=data["corpus"];owner=data["owner"]
        suffix,raw=self.file_data(data["file"])
        if suffix==".json":raise ValueError("index PDF, DOCX, TXT or Markdown")
        meta={"id":new_id(),"label":bounded(data["label"]),"kind":data["kind"]}
        if corpus=="academic":meta.update(url=data["url"],checked_on=data["checked_on"])
        with tempfile.TemporaryDirectory(dir=self.root) as tmp:
            p=Path(tmp)/("upload"+suffix);p.write_bytes(raw)
            with self.index(corpus,owner,writable=True) as idx:
                return idx.ingest(p,meta)
    def create_session(self,data):
        require(data.get("confirm"))
        kind=data["type"];mode=data["mode"]
        countries=data["countries"];topics=data["topics"]
        if not isinstance(topics,list) or not topics or len(topics)>12:raise ValueError("confirmed topics required")
        scope={"countries":countries,"topics":[bounded(t,160) for t in topics]}
        if kind=="supervisor":scope["roles"]=data["roles"]
        brief={"type":kind,"mode":mode,"scope":scope}
        if kind!="masters" and data.get("target") is not None:brief["target"]=data["target"]
        if mode=="candidate_assessment":
            owner=data["candidate_owner"]
            with self.index("candidate",owner) as idx:
                if not idx.db.execute("SELECT COUNT(*) FROM documents").fetchone()[0]:raise ValueError("index candidate evidence first")
                scope["candidate_revision"]=idx.revision()
            brief["candidate_owner"]=owner
        sid=new_id()
        with orch.Store(self.path("sessions",sid+".sqlite3"),orch.new_state(brief,self.edition)):pass
        return sid
    def create_demo(self,kind):
        if kind not in TYPES:raise ValueError("unknown workflow")
        # A separate synthetic candidate and public index per demo. No real data.
        candidate=self.create_index("candidate");academic=self.create_index("academic")
        today=date.today().isoformat()
        def add(corpus,owner,label,kind,text,url=None):
            data={"confirm":True,"corpus":corpus,"owner":owner,"label":label,"kind":kind,
                  "file":{"name":"fictional.txt","base64":base64.b64encode(text.encode()).decode()}}
            if url:data.update(url=url,checked_on=today)
            return self.ingest(data)
        add("candidate",candidate,"Fictional candidate evidence","cv","Fictional applicant studied energy systems, CFD, heat transfer and numerical simulation.")
        with self.index("candidate",candidate) as idx:revision=idx.revision()
        scope={"countries":["Denmark","Sweden","Finland"],"topics":["Energy systems","Computational modelling"],
               "fictional_demo":True,"candidate_revision":revision}
        if kind=="supervisor":scope["roles"]=["phd"]
        brief={"type":kind,"mode":"candidate_assessment","scope":scope,"candidate_owner":candidate}
        if kind!="masters":brief["target"]=4
        target=brief.get("target",None)
        availability="current" if kind=="supervisor" else "open"
        records=[]
        descriptions=[("Energy systems modelling","Denmark",.92),("Thermal and fluid engineering","Sweden",.80),
                      ("Hydrogen research and simulation","Finland",.73),("Materials and renewable energy","Denmark",.64),
                      ("Unrelated fictional topic","Sweden",.35)]
        for n,(title,country,value) in enumerate(descriptions,1):
            ident=f"fictional-{kind}-{n}";url=f"https://example.org/{ident}"
            model="phd" if kind=="supervisor" else assessment.DEFAULTS[kind]
            a={"schema_version":2,"id":ident,"type":kind,"mode":"candidate_assessment","verified":True,
               "hard_filters_met":True,"relevant":True,"availability":availability,"eligibility":"eligible",
               "candidate_evidence":"fictional reviewed evidence","evidence":{k:value for k in assessment.MODELS[kind][model]}}
            if kind=="supervisor":a["model"]="phd"
            if kind in {"postdoc","masters"} and n==4:a["eligibility"]="unknown"
            row={"id":ident,"type":kind,"title":"Fictional — "+title,"institution":"Example Research Institution",
                 "country":country,"official_url":url,"verified_on":today,"status":availability,"sources":[url],"assessments":[a]}
            records.append(row)
            if n<5:add("academic",academic,"Fictional "+title,{"phd":"vacancy","postdoc":"vacancy","masters":"programme","supervisor":"supervisor"}[kind],
                       "Fictional academic example. "+title+". Research includes CFD, heat transfer and energy systems.",url)
        sample={"schema_version":3,"type":kind,"mode":"candidate_assessment","scope":scope,"target":target,
                "verified_on":today,"complete":False,"records":records}
        sid=new_id()
        with orch.Store(self.path("sessions",sid+".sqlite3"),orch.new_state(brief,self.edition)) as store:
            store.change(0,"fictional_demo_import",lambda s:orch.import_discovery(s,sample))
        return {"session":sid,"academic_owner":academic}
    def view(self,sid):
        with self.session(sid) as store:
            rev,state=store.current();status=orch.status(store)
            report=reporting.build(state["snapshot"]) if state["snapshot"] else None
            rows=[] if not report else [{k:r.get(k) for k in ("id","title","institution","country","delivery","eligibility","match_score","evidence_coverage","deadline","official_url","qualifying_roles")} for r in report["retained"].values()]
            history=[{"revision":r["revision"],"time":r["time"],"action":r["action"]} for r in store.db.execute("SELECT revision,time,action FROM events ORDER BY revision DESC LIMIT 50")]
            artifacts=[]
            for item in state["completed_tools"]:
                result=item["result"];p=Path(result["artifact"])
                if p.is_dir():
                    files=[x.name for x in p.iterdir() if x.is_file() and x.suffix in {".xlsx",".csv",".json"}]
                else:files=[p.name] if p.is_file() else []
                artifacts.append({"token":item["token"],"tool":item["tool"],"files":sorted(files)})
            return {"id":sid,"status":status,"brief":state["brief"],"rows":rows,"selected_ids":state["selected_ids"],
                    "routing":orch.routing(state),"pending":state["pending"],"history":history,"artifacts":artifacts,
                    "records":[{k:r.get(k) for k in ("id","availability","official_url","role")} for r in state["records"]]}
    def artifact_file(self,sid,token,name):
        if not isinstance(name,str) or Path(name).name!=name:raise ValueError("invalid filename")
        with self.session(sid) as store:
            _,state=store.current()
            item=next((x for x in state["completed_tools"] if x["token"]==token),None)
            if item is None:raise ValueError("unknown artifact")
            path=Path(item["result"]["artifact"]).resolve()
            if not path.is_relative_to(self.path("artifacts",sid)):raise ValueError("artifact outside dashboard storage")
            file=(path/name).resolve() if path.is_dir() else path
            if file.name!=name or not file.is_relative_to(self.path("artifacts",sid)) or not file.is_file() or file.suffix not in {".json",".csv",".xlsx"}:
                raise ValueError("invalid artifact")
            if file.stat().st_size>8_000_000:raise ValueError("file too large; use private workspace")
            return file
    def act(self,data):
        action=data.get("action")
        if action=="assistant_info":return self.assistant.refresh_info(opaque(data["session"]))
        if action=="assistant_plan":return self.assistant.plan(opaque(data["session"]),data)
        if action=="assistant_stage":return self.assistant.stage(opaque(data["session"]),data)
        if action=="assistant_assess":return self.assistant.assess(opaque(data["session"]),data)
        if action=="assistant_read":
            sid=opaque(data["session"])
            with self.session(sid):pass
            return self.assistant.read(sid,opaque(data["id"]))
        if action=="monitor_list":return self.monitor.list()
        if action=="monitor_result":return self.monitor.result(opaque(data["run"]))
        if action=="monitor_configure":
            require(data.get("confirm"));return {"job":self.monitor.configure(data["brief"],data["requests"],data["interval_days"],data["scheduled"])}
        if action=="monitor_enable":
            require(data.get("confirm"));self.monitor.set_enabled(opaque(data["job"]),data["enabled"]);return self.monitor.list()
        if action=="monitor_run":
            require(data.get("confirm"));return {"run":self.monitor.run(opaque(data["job"]))}
        if action=="monitor_recover":
            require(data.get("confirm"));self.monitor.recover(opaque(data["job"]));return self.monitor.list()
        if action=="tracking_list":
            sid=opaque(data["session"]);return self.monitor.tracking(sid,self.view(sid)["rows"])
        if action=="tracking_update":
            require(data.get("confirm"));sid=opaque(data["session"]);v=self.view(sid)
            if data["revision"]!=v["status"]["revision"]:raise ValueError("stale session revision")
            self.monitor.track(sid,data["record"],data["stage"],v["rows"]);return self.monitor.tracking(sid,v["rows"])
        if action=="list":return {"sessions":self.sessions(),"profiles":self.profiles(),"edition":self.edition,"today":date.today().isoformat()}
        if action=="create_index":require(data.get("confirm"));return {"owner":self.create_index(data["corpus"])}
        if action=="ingest":return self.ingest(data)
        if action=="delete_doc":
            require(data.get("confirm"))
            with self.index(data["corpus"],data["owner"],writable=True) as idx:return {"removed":idx.delete(data["document_id"])}
        if action=="create":return {"session":self.create_session(data)}
        if action=="demo":return self.create_demo(data["type"])
        if action=="view":return self.view(data["session"])
        if action=="source_plan":
            require(data.get("confirm"))
            plan=live.make_plan(data["brief"],self.edition)
            return plan
        if action=="artifact":
            path=self.artifact_file(data["session"],data["token"],data["name"])
            return {"name":path.name,"base64":base64.b64encode(path.read_bytes()).decode()}
        sid=opaque(data["session"]);expected=data["revision"]
        if type(expected) is not int:raise ValueError("revision required")
        require(data.get("confirm"))
        with self.session(sid) as store:
            if action=="import":
                store.change(expected,"import",lambda s:orch.import_discovery(s,data["snapshot"]))
            elif action=="select":
                store.change(expected,"select",lambda s:orch.select(s,data["ids"]))
            elif action=="propose":
                output=self.path("artifacts",sid,new_id())
                if data["tool"]=="report":
                    req={"tool":"report","compare_previous":data.get("compare_previous",False),"output":str(output)}
                elif data["tool"]=="retrieve":
                    req={"tool":"retrieve","academic_db":str(self.index_path("academic",data["academic_owner"])),
                         "academic_owner":data["academic_owner"],"query":bounded(data["query"],1000),"output":str(output.with_suffix(".json")),"k":5}
                    _,state=store.current()
                    if state["mode"]=="candidate_assessment":
                        owner=state["brief"]["candidate_owner"];req.update(candidate_owner=owner,candidate_db=str(self.index_path("candidate",owner)))
                else:raise ValueError("unsupported tool")
                store.change(expected,"propose",lambda s:orch.propose(s,req))
            elif action=="approve":store.change(expected,"approve",lambda s:orch.approve(s,data["token"]))
            elif action=="execute":orch.execute(store,expected,data["token"])
            elif action=="abandon":store.change(expected,"abandon",lambda s:orch.abandon(s,data["token"]))
            elif action=="review":
                suffix,raw=self.file_data(data["file"])
                p=self.path("artifacts",sid,"reviews",new_id()+suffix);p.parent.mkdir(parents=True,exist_ok=True)
                with rag.private_file(p) as f:f.write(raw)
                try:
                    review=dict(data["review"]);review["artifact"]=str(p)
                    store.change(expected,"review",lambda s:orch.review(s,review))
                except BaseException:
                    p.unlink(missing_ok=True);raise
            else:raise ValueError("unknown action")
        return self.view(sid)

def handler(workspace,token,port):
    expected_host=f"127.0.0.1:{port}"
    origin="http://"+expected_host
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send_bytes(self,status,body,mime):
            self.send_response(status);self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Referrer-Policy","no-referrer");self.send_header("X-Frame-Options","DENY")
            self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
            self.end_headers();self.wfile.write(body)
        def json(self,status,data):
            self.send_bytes(status,json.dumps(data,ensure_ascii=False,allow_nan=False).encode(),"application/json; charset=utf-8")
        def do_GET(self):
            if self.headers.get("Host")!=expected_host:self.json(403,{"error":"Use the displayed loopback address."});return
            path=urlsplit(self.path).path
            assets={"/":"index.html","/app.js":"app.js","/style.css":"style.css"}
            if path not in assets:self.json(404,{"error":"Not found"});return
            mime={"/":"text/html; charset=utf-8","/app.js":"text/javascript; charset=utf-8","/style.css":"text/css; charset=utf-8"}[path]
            content=(STATIC/assets[path]).read_text(encoding="utf-8").replace("__LOCAL_TOKEN__",token)
            self.send_bytes(200,content.encode(),mime)
        def do_POST(self):
            if self.path!="/api" or self.headers.get("Host")!=expected_host or self.headers.get("Origin")!=origin or not secrets.compare_digest(self.headers.get("X-Local-Token",""),token):
                self.json(403,{"error":"Local session authorization required."});return
            if self.headers.get("Content-Type","").split(";")[0]!="application/json":
                self.json(415,{"error":"JSON required"});return
            try:
                length=int(self.headers.get("Content-Length","0"))
                if not 0<length<=LIMIT:raise ValueError("request exceeds size limit")
                data=json.loads(self.rfile.read(length))
                if not isinstance(data,dict):raise ValueError("invalid request")
                self.json(200,workspace.act(data))
            except (ValueError,KeyError,TypeError,FileExistsError) as exc:
                # Exceptions may contain private paths or input fragments; only bounded validation feedback.
                message=str(exc) if isinstance(exc,ValueError) and len(str(exc))<180 and not any(x in str(exc) for x in ("/","\\","@")) else "Invalid request or stale checkpoint. Refresh and check inputs."
                self.json(400,{"error":message})
            except Exception:
                self.json(500,{"error":"Operation failed. Inspect private workspace and checkpoint; do not retry an interrupted tool blindly."})
    return Handler

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace",required=True);parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--tick",action="store_true",help="Run at most one due explicitly enabled public monitor, then exit")
    parser.add_argument("--model",help="Trusted local GGUF file; never downloaded or selected from HTTP requests")
    parser.add_argument("--context",type=int,default=8192);parser.add_argument("--max-tokens",type=int,default=1800)
    args=parser.parse_args()
    if not 1024<=args.port<=65535:parser.error("choose a local port 1024-65535")
    edition=json.loads((ROOT/"agent"/"edition.json").read_text(encoding="utf-8"))["edition"]
    workspace=Workspace(args.workspace,edition,model_factory=(lambda:LocalGGUF(args.model,args.context,args.max_tokens)) if args.model and not args.tick else None)
    if args.tick:
        result=workspace.monitor.run()
        print("Due monitoring run completed." if result else "No due monitoring job.")
        return
    server=HTTPServer(("127.0.0.1",args.port),handler(workspace,secrets.token_urlsafe(32),args.port))
    print(f"Open http://127.0.0.1:{args.port} in your browser. Private local workspace; stop with Ctrl+C.",flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=="__main__":main()
