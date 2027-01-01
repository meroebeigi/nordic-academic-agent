"""Resumable, supervised academic workflow orchestration. No network or auto-submission."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sqlite3
import sys
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"/"academic-discovery"))
sys.path.insert(0,str(ROOT/"tools"/"academic-rag"))
import reporting
import rag
from discovery import canonical_url, iso_date
from stage_gate import plan

LIMIT=30_000_000
TYPES={"phd","postdoc","masters","supervisor"}
NORDIC={"Denmark","Finland","Iceland","Norway","Sweden"}
SCHEMA="""
CREATE TABLE events (
    revision INTEGER PRIMARY KEY,
    time TEXT NOT NULL,
    action TEXT NOT NULL,
    previous_digest TEXT NOT NULL,
    digest TEXT NOT NULL,
    state TEXT NOT NULL
);
"""

def stable(data):
    return json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)

def digest(data):
    return hashlib.sha256(stable(data).encode()).hexdigest()

def exact(data, required, optional=()):
    if not isinstance(data,dict) or set(data)-set(required)-set(optional) or set(required)-set(data):
        raise ValueError("unexpected or missing fields")
    return data

def nonempty(value):
    if not isinstance(value,str) or not value.strip():
        raise ValueError("nonempty text required")
    return value

def external(path):
    return rag.external(path)

def read_json(path):
    file=Path(path).resolve(strict=True)
    if file.stat().st_size>LIMIT:
        raise ValueError("JSON exceeds size limit")
    return json.loads(file.read_text(encoding="utf-8-sig"))

def artifact(path):
    file=external(path)
    if not file.is_file() or file.stat().st_size>LIMIT:
        raise ValueError("reviewed artifact must be a private regular file within the size limit")
    return {"path":str(file),"sha256":hashlib.sha256(file.read_bytes()).hexdigest()}

def evidence_changed(item):
    try:
        return artifact(item["path"])!=item
    except (OSError,ValueError):
        return True

def new_state(brief,edition):
    exact(brief,("type","mode","scope"),("candidate_owner","target"))
    kind,mode=brief["type"],brief["mode"]
    if kind not in TYPES or mode not in {"search_only","candidate_assessment"}:
        raise ValueError("invalid discovery type or mode")
    scope=brief["scope"]
    if not isinstance(scope,dict) or not isinstance(scope.get("countries"),list) or not scope["countries"]:
        raise ValueError("confirm a country list first")
    countries=scope["countries"]
    if any(not isinstance(c,str) or not c.strip() for c in countries) or len(countries)!=len(set(countries)):
        raise ValueError("invalid country list")
    if edition=="nordic" and not set(countries)<=NORDIC:
        raise ValueError("non-Nordic scope belongs in general edition")
    if mode=="candidate_assessment":
        rag.identifier(brief.get("candidate_owner"),"candidate owner")
        nonempty(scope.get("candidate_revision"))
    elif "candidate_owner" in brief or "candidate_revision" in scope:
        raise ValueError("search-only cannot bind private candidate evidence")
    if kind=="supervisor":
        roles=scope.get("roles")
        if not isinstance(roles,list) or not roles or any(x not in {"phd","postdoc"} for x in roles) or len(roles)!=len(set(roles)):
            raise ValueError("confirm supervisor goals")
    target=brief.get("target",50 if kind in {"phd","postdoc"} else None)
    if target is not None and (type(target) is not int or target<1 or kind=="masters"):
        raise ValueError("invalid target")
    return {"schema_version":1,"session_id":uuid.uuid4().hex,"edition":edition,"brief":copy.deepcopy(brief),
            "type":kind,"mode":mode,"target":target,"brief_confirmed":True,
            "discovery_reviewed":False,"candidate_evidence_ready":False,
            "records":[],"selected_ids":[],"snapshot":None,"baseline":None,"previous_baseline":None,
            "candidate_artifact":None,"pending":None,"completed_tools":[],"run_id":None}

class Store:
    """Append-only full-state checkpoints with optimistic revision and hash chain."""
    def __init__(self,path,initial=None):
        self.path=external(path)
        if initial is not None:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with rag.private_file(self.path):
                pass
        self.db=sqlite3.connect(self.path.as_uri()+"?mode=rw",uri=True,timeout=10)
        self.db.row_factory=sqlite3.Row
        if initial is not None:
            self.db.executescript(SCHEMA)
            with self.db:
                self._append(0,"init","",initial)
        try:
            self.verify()
        except BaseException:
            self.db.close()
            raise
    def __enter__(self):
        return self
    def __exit__(self,*args):
        self.db.close()
    def _append(self,revision,action,previous,state):
        encoded=stable(state)
        if len(encoded.encode())>LIMIT:
            raise ValueError("checkpoint exceeds size limit")
        now=datetime.now(timezone.utc).isoformat()
        checksum=digest([revision,now,action,previous,state])
        self.db.execute("INSERT INTO events VALUES (?,?,?,?,?,?)",(revision,now,action,previous,checksum,encoded))
    def verify(self):
        previous=""
        count=0
        for row in self.db.execute("SELECT * FROM events ORDER BY revision"):
            state=json.loads(row["state"])
            if row["revision"]!=count or row["previous_digest"]!=previous or row["digest"]!=digest([count,row["time"],row["action"],previous,state]):
                raise ValueError("checkpoint hash chain invalid; restore a trusted backup")
            previous=row["digest"];count+=1
        if not count:
            raise ValueError("empty checkpoint")
    def current(self):
        row=self.db.execute("SELECT * FROM events ORDER BY revision DESC LIMIT 1").fetchone()
        return row["revision"],json.loads(row["state"])
    def change(self,expected,action,fn):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            row=self.db.execute("SELECT * FROM events ORDER BY revision DESC LIMIT 1").fetchone()
            if row["revision"]!=expected:
                raise ValueError("stale revision: inspect the latest checkpoint")
            state=json.loads(row["state"])
            result=fn(state)
            self._append(expected+1,action,row["digest"],state)
            self.db.commit()
            return expected+1,result
        except BaseException:
            self.db.rollback()
            raise

def idle(state):
    if state["pending"] is not None:
        raise ValueError("resolve pending tool proposal before changing workflow")

def import_discovery(state,data):
    idle(state)
    if (data.get("type"),data.get("mode"),data.get("scope"))!=(state["type"],state["mode"],state["brief"]["scope"]):
        raise ValueError("snapshot does not match confirmed brief")
    default=50 if state["type"] in {"phd","postdoc"} else None
    if data.get("target",default)!=state["target"]:
        raise ValueError("snapshot target differs from confirmed brief")
    report=reporting.build(data)
    if state["snapshot"] and data["verified_on"]<state["snapshot"]["verified_on"]:
        raise ValueError("snapshot predates current discovery")
    state["previous_baseline"]=copy.deepcopy(state["baseline"])
    state["snapshot"]=copy.deepcopy(data)
    state["run_id"]=digest(data)
    state["discovery_reviewed"]=True
    state["selected_ids"]=[]
    state["candidate_evidence_ready"]=False
    state["candidate_artifact"]=None
    # Retain only selectable delivered record IDs; all prior document/review
    # states remain in immutable history, but must be re-reviewed for new run.
    state["records"]=[]
    for ident,row in report["retained"].items():
        if row["delivery"] not in {"shortlist","conditional"}:
            continue
        role="phd" if state["type"]=="supervisor" and "phd" in (row.get("qualifying_roles") or "").split(", ") else row.get("role")
        state["records"].append({"id":ident,"delivery":row["delivery"],"availability":row["status"],
                                 "eligibility":row.get("eligibility") or "unknown","role":role,
                                 "official_url":row["official_url"],"deadline":row.get("deadline"),
                                 "reverified":False,"reviews":{}})
    return {"selectable":len(state["records"]),"complete":report["complete"]}

def select(state,ids):
    idle(state)
    if not state["discovery_reviewed"] or not isinstance(ids,list) or not ids or any(not isinstance(x,str) for x in ids) or len(set(ids))!=len(ids):
        raise ValueError("explicit nonempty unique selection required")
    available={r["id"]:r for r in state["records"]}
    if not set(ids)<=set(available):
        raise ValueError("selection contains unavailable or excluded ID")
    if state["type"]=="supervisor" and any(available[x]["role"]!="phd" for x in ids):
        raise ValueError("postdoc-only hosts cannot route to PhD outreach")
    # A changed selection requires fresh target-specific review; retain history.
    for r in state["records"]:
        if r["id"] in ids and r["id"] not in state["selected_ids"]:
            for key in ("reverified","reverified_on","contact_allowed","assistance_policy","document_type","cv_complete","narrative_approved","letter_complete","qa_complete","inquiry_confirmed"):
                r.pop(key,None)
            r["reverified"]=False;r["reviews"]={}
    state["selected_ids"]=ids[:]

def target_record(state,ident):
    if ident not in state["selected_ids"]:
        raise ValueError("target must be explicitly selected")
    return next(r for r in state["records"] if r["id"]==ident)

def stage(state,ident):
    return next((r["stage"] for r in routing(state).get("targets",[]) if r["id"]==ident),None)

def routing(state):
    # Re-check reviewed artifacts and verification date before routing.
    gate=copy.deepcopy(state)
    if gate["candidate_artifact"] and evidence_changed(gate["candidate_artifact"]):
        gate["candidate_evidence_ready"]=False
    for record in gate["records"]:
        # Clear approval markers if previously reviewed artifacts changed.
        if gate["type"]=="supervisor" and record["availability"]!="current":
            record["reverified"]=False
        if record.get("reverified_on")!=date.today().isoformat():
            record["reverified"]=False
        if record.get("deadline") not in (None,"rolling","unknown"):
            if iso_date(record["deadline"],"deadline")<date.today():
                record["reverified"]=False
        for field,item in record["reviews"].items():
            if evidence_changed(item):
                record[field]=False
                if field=="assistance_policy":
                    record[field]="unknown"
    if gate["mode"]=="search_only" and gate["selected_ids"]:
        return {"stage":"candidate_assessment_required","reason":"start a reviewed candidate-assessment session before personalized drafting",
                "targets":[],"send_allowed":False,"submit_allowed":False}
    return plan(gate)

def review(state,data):
    idle(state)
    if state["mode"]!="candidate_assessment":
        raise ValueError("personalized reviews require a candidate-assessment session")
    action=data.get("action") if isinstance(data,dict) else None
    if action=="candidate_evidence":
        exact(data,("action","artifact"))
        if not state["selected_ids"]:
            raise ValueError("select target IDs first")
        state["candidate_artifact"]=artifact(data["artifact"])
        state["candidate_evidence_ready"]=True
        # New evidence invalidates downstream review markers, preserving past revisions.
        for r in state["records"]:
            for key in ("cv_complete","narrative_approved","letter_complete","qa_complete","inquiry_confirmed"):
                r.pop(key,None);r["reviews"].pop(key,None)
        return
    if action=="reverify":
        exact(data,("action","id","source_url","checked_on","availability","artifact"))
        r=target_record(state,data["id"])
        if canonical_url(data["source_url"])!=canonical_url(r["official_url"]) or data["checked_on"]!=date.today().isoformat():
            raise ValueError("verify the same official source today")
        if data["availability"] not in {r["availability"],"closed","unknown"}:
            raise ValueError("material status change requires a new discovery snapshot")
        r["reverified"]=True;r["reverified_on"]=data["checked_on"];r["availability"]=data["availability"]
        r["reviews"]["reverified"]=artifact(data["artifact"])
        return
    if action=="policy":
        exact(data,("action","id","policy","artifact"),("document_type",))
        r=target_record(state,data["id"])
        if not r.get("reverified") or r.get("reverified_on")!=date.today().isoformat() or evidence_changed(r["reviews"]["reverified"]):
            raise ValueError("reverify target first")
        if data["policy"] not in {"permitted","restricted","unknown"}:
            raise ValueError("invalid policy")
        if state["type"]=="supervisor":
            raise ValueError("supervisor workflow uses contact review")
        if data.get("document_type") not in {"motivation_letter","statement_of_purpose","academic_cover_letter","none"}:
            raise ValueError("verify requested document type")
        r["assistance_policy"]=data["policy"];r["document_type"]=data["document_type"]
        r["reviews"]["assistance_policy"]=artifact(data["artifact"])
        for key in ("cv_complete","narrative_approved","letter_complete","qa_complete"):
            r.pop(key,None);r["reviews"].pop(key,None)
        return
    if action=="contact":
        exact(data,("action","id","allowed","artifact"))
        r=target_record(state,data["id"])
        if state["type"]!="supervisor" or r["role"]!="phd" or not r.get("reverified") or r.get("reverified_on")!=date.today().isoformat() or r["availability"]!="current":
            raise ValueError("verify a current qualifying PhD supervisor first")
        if type(data["allowed"]) is not bool:
            raise ValueError("explicit contact permission required")
        r["contact_allowed"]=data["allowed"];r["reviews"]["contact_allowed"]=artifact(data["artifact"])
        for key in ("inquiry_confirmed","qa_complete"):
            r.pop(key,None);r["reviews"].pop(key,None)
        return
    transitions={"cv":("tailor_cv","cv_complete"),"narrative":("candidate_approval","narrative_approved"),
                 "letter":("draft_motivation_letter","letter_complete"),"qa":("qa","qa_complete"),
                 "inquiry":("application_evidence","inquiry_confirmed"),"outreach_qa":("draft_outreach","qa_complete")}
    if action not in transitions:
        raise ValueError("unknown review action")
    exact(data,("action","id","artifact"))
    r=target_record(state,data["id"])
    required,field=transitions[action]
    if stage(state,r["id"])!=required:
        raise ValueError("review not permitted at current stage")
    if action in {"inquiry","outreach_qa"} and state["type"]!="supervisor":
        raise ValueError("outreach reviews require supervisor workflow")
    if action=="inquiry" and (not state["candidate_evidence_ready"] or not state["candidate_artifact"] or evidence_changed(state["candidate_artifact"])):
        raise ValueError("confirm candidate evidence before inquiry")
    r[field]=True;r["reviews"][field]=artifact(data["artifact"])

def validate_request(state,request):
    if not isinstance(request,dict):
        raise ValueError("proposal must be an object")
    tool=request.get("tool")
    if tool=="report":
        exact(request,("tool","output","compare_previous"))
        if not state["discovery_reviewed"] or state["snapshot"] is None:
            raise ValueError("review discovery first")
        if type(request["compare_previous"]) is not bool:
            raise ValueError("explicit comparison choice required")
        if request["compare_previous"] and state["previous_baseline"] is None:
            raise ValueError("no prior successful comparable baseline")
    elif tool=="retrieve":
        exact(request,("tool","output","academic_db","academic_owner","query"),("candidate_db","candidate_owner","academic_ids","candidate_ids","k","model_dir"))
        external(request["academic_db"]);rag.identifier(request["academic_owner"],"academic owner")
        nonempty(request["query"])
        if state["mode"]=="search_only" and set(request)&{"candidate_db","candidate_owner","candidate_ids"}:
            raise ValueError("search-only cannot access a candidate index")
        if state["mode"]=="candidate_assessment":
            if request.get("candidate_owner")!=state["brief"]["candidate_owner"] or not request.get("candidate_db"):
                raise ValueError("use only the explicitly bound candidate index")
            external(request["candidate_db"])
        if "model_dir" in request:
            nonempty(request["model_dir"])
        if "k" in request and (type(request["k"]) is not int or not 1<=request["k"]<=30):
            raise ValueError("invalid retrieval count")
        for field in ("candidate_ids","academic_ids"):
            if field in request:
                if not isinstance(request[field],list) or not request[field]:
                    raise ValueError("document IDs must be a nonempty list")
                for ident in request[field]: rag.identifier(ident,"document ID")
    else:
        raise ValueError("tool not allowlisted")
    output=external(request["output"])
    if output.exists():
        raise FileExistsError("choose a new output path")
    return request

def propose(state,request):
    idle(state)
    validate_request(state,request)
    # Bind approval to exact request, session, and active input snapshot.
    token=digest([state["session_id"],state["run_id"],request,uuid.uuid4().hex])
    state["pending"]={"token":token,"status":"proposed","request":copy.deepcopy(request)}
    return token

def approve(state,token):
    p=state["pending"]
    if not p or p["token"]!=token or p["status"]!="proposed":
        raise ValueError("proposal or approval token mismatch")
    p["status"]="approved"

def begin(state,token):
    p=state["pending"]
    if not p or p["token"]!=token or p["status"]!="approved":
        raise ValueError("explicit approval of this proposal is required")
    validate_request(state,p["request"])
    p["status"]="running"
    return copy.deepcopy(state)

def perform(state):
    req=state["pending"]["request"]
    if req["tool"]=="report":
        report=reporting.build(state["snapshot"])
        if req["compare_previous"]:
            reporting.compare(report,reporting.build(state["previous_baseline"]))
        reporting.export(report,external(req["output"]))
        return {"complete":report["complete"],"artifact":str(external(req["output"]))}
    from contextlib import ExitStack
    encoder=rag.LocalSentenceEncoder(req["model_dir"]) if req.get("model_dir") else rag.HashingEncoder()
    with ExitStack() as stack:
        a=stack.enter_context(rag.Index(req["academic_db"],"academic",req["academic_owner"],encoder))
        c=stack.enter_context(rag.Index(req["candidate_db"],"candidate",req["candidate_owner"],encoder)) if state["mode"]=="candidate_assessment" else None
        if c and c.revision()!=state["brief"]["scope"]["candidate_revision"]:
            raise ValueError("candidate index revision changed; reconfirm evidence in a new session")
        pack=rag.evidence_pack(a,req["query"],candidate=c,mode=state["mode"],k=req.get("k",5),
                               academic_ids=req.get("academic_ids"),candidate_ids=req.get("candidate_ids"))
        rag.write_pack(req["output"],pack)
    return {"artifact":str(external(req["output"])),"academic_count":len(pack["academic_evidence"]),
            "candidate_count":len(pack["candidate_evidence"])}

def finish(state,token,result=None,error=None):
    p=state["pending"]
    if not p or p["token"]!=token or p["status"]!="running":
        raise ValueError("running proposal mismatch")
    if error is not None:
        p["status"]="failed";p["error_type"]=error
        return
    if not isinstance(result,dict):
        raise ValueError("tool result missing")
    if p["request"]["tool"]=="report" and result["complete"]:
        state["baseline"]=copy.deepcopy(state["snapshot"])
    state["completed_tools"].append({"token":token,"tool":p["request"]["tool"],"run_id":state["run_id"],"result":result})
    state["pending"]=None

def abandon(state,token):
    p=state["pending"]
    if not p or p["token"]!=token:
        raise ValueError("pending proposal mismatch")
    state["pending"]=None
    # Never infer whether a crashed tool produced output, or overwrite it.

def execute(store,revision,token):
    running,state=store.change(revision,"begin",lambda s:begin(s,token))
    try:
        result=perform(state)
    except Exception as exc:
        store.change(running,"tool_failed",lambda s:finish(s,token,error=type(exc).__name__))
        raise
    return store.change(running,"tool_complete",lambda s:finish(s,token,result=result))

def status(store):
    rev,state=store.current()
    pending=state["pending"]
    route=routing(state)
    return {"revision":rev,"type":state["type"],"mode":state["mode"],"stage":route["stage"],
            "selectable_count":len(state["records"]),"selected_count":len(state["selected_ids"]),
            "target_stage_counts":{k:sum(r["stage"]==k for r in route.get("targets",[])) for k in sorted({r["stage"] for r in route.get("targets",[])})},
            "pending":None if pending is None else {"tool":pending["request"]["tool"],"status":pending["status"],"token":pending["token"]},
            "completed_tool_count":len(state["completed_tools"]),"successful_baseline":state["baseline"] is not None,
            "send_allowed":False,"submit_allowed":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    sub=parser.add_subparsers(dest="command",required=True)
    init=sub.add_parser("init");init.add_argument("--brief",required=True);init.add_argument("--confirm",action="store_true",required=True)
    for name in ("status","inspect"):
        p=sub.add_parser(name)
        if name=="inspect":p.add_argument("--output",required=True)
    for name in ("import","select","review","propose","approve","execute","abandon"):
        p=sub.add_parser(name);p.add_argument("--revision",type=int,required=True)
        if name in {"import","select","review","propose"}:p.add_argument("--input",required=True)
        if name in {"import","select","review","approve","abandon"}:p.add_argument("--confirm",action="store_true",required=True)
        if name in {"approve","execute","abandon"}:p.add_argument("--token",required=True)
    args=parser.parse_args()
    if args.command=="init":
        edition=read_json(ROOT/"agent"/"edition.json")["edition"]
        with Store(args.db,new_state(read_json(args.brief),edition)) as store:print(json.dumps(status(store)))
        return
    with Store(args.db) as store:
        cmd=args.command
        if cmd=="status":print(json.dumps(status(store)));return
        if cmd=="inspect":
            rev,state=store.current()
            rag.write_pack(args.output,{"revision":rev,"state":state,"routing":routing(state)})
            print("Saved private checkpoint inspection.");return
        if cmd=="execute":
            execute(store,args.revision,args.token)
        else:
            actions={"import":import_discovery,"select":select,"review":review,"propose":propose,
                     "approve":approve,"abandon":abandon}
            arg=read_json(args.input) if cmd in {"import","select","review","propose"} else args.token
            store.change(args.revision,cmd,lambda s:actions[cmd](s,arg))
        print(json.dumps(status(store)))

if __name__=="__main__":
    main()
