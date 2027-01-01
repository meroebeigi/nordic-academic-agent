"""Local, supervised reasoning and multi-pass evidence review for Academic Atlas."""
from __future__ import annotations
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
import orchestrator as orch
import reasoning
import rag

def uid():return uuid.uuid4().hex
def opaque(value):
    if not isinstance(value,str) or not re.fullmatch(r"[a-f0-9]{32}",value):
        raise ValueError("invalid private identifier")
    return value
def confirm(data):
    if data.get("confirm") is not True:raise ValueError("confirm local use and human review")
def check_revision(store,expected):
    revision,state=store.current()
    if type(expected) is not int or expected!=revision:raise ValueError("stale session revision")
    return state

class Assistant:
    def __init__(self,workspace,model_factory=None):
        self.w=workspace
        self.factory=model_factory
        self.model=None
    def load_model(self):
        if self.factory is None:raise ValueError("start the server with an explicitly trusted local GGUF model")
        if self.model is None:self.model=self.factory()
        return self.model
    def private_path(self,sid,rid):
        return self.w.path("artifacts",opaque(sid),"reasoning",opaque(rid)+".json")
    def save(self,sid,result):
        ident=uid()
        rag.write_pack(self.private_path(sid,ident),{"created_at":datetime.now(timezone.utc).isoformat(),"result":result})
        return ident
    def read(self,sid,rid):
        p=self.private_path(sid,rid)
        if not p.is_file() or p.stat().st_size>8_000_000:raise ValueError("missing reasoning artifact")
        return json.loads(p.read_text(encoding="utf-8"))
    def refresh_info(self,sid):
        with self.w.session(sid) as store:
            rev,state=store.current()
        entries=[]
        folder=self.w.path("artifacts",sid,"reasoning")
        for p in sorted(folder.glob("*.json"),key=lambda x:x.stat().st_mtime,reverse=True)[:30]:
            try:
                entry=self.read(sid,p.stem);result=entry["result"]
                if result.get("session_id")!=state["session_id"]:continue
                entries.append({"id":p.stem,"kind":result["kind"],"created_at":entry["created_at"],
                                "revision":result["revision"],"current":result["revision"]==rev,
                                "target_id":result.get("target_id"),"can_stage":result["kind"]=="research_plan" and bool(result.get("selected_request")) and result["revision"]==rev})
            except (ValueError,KeyError,OSError):continue
        packs=[]
        with self.w.session(sid) as store:
            requests={}
            for row in store.db.execute("SELECT state FROM events WHERE action='begin'"):
                pending=json.loads(row["state"])["pending"]
                if pending:requests[pending["token"]]=pending["request"]
            for x in state["completed_tools"]:
                if x["tool"]=="retrieve" and x["run_id"]==state["run_id"]:
                    packs.append({"token":x["token"],"query":requests.get(x["token"],{}).get("query","Earlier retrieval")})
        return {"configured":self.factory is not None,"history":entries,"packs":packs}
    def options(self,sid,state,data):
        queries=data.get("queries",[])
        if not isinstance(queries,list) or len(queries)>3 or len(set(queries))!=len(queries):
            raise ValueError("provide up to three distinct retrieval choices")
        result=[]
        if queries:
            owner=opaque(data["academic_owner"])
            with self.w.index("academic",owner):pass
            for i,query in enumerate(queries):
                query=reasoning.string(query,1000)
                req={"tool":"retrieve","academic_db":str(self.w.index_path("academic",owner)),
                     "academic_owner":owner,"query":query,"k":3,
                     "output":str(self.w.path("artifacts",sid,uid()+".json"))}
                if state["mode"]=="candidate_assessment":
                    candidate=state["brief"]["candidate_owner"]
                    with self.w.index("candidate",candidate) as idx:
                        if idx.revision()!=state["brief"]["scope"]["candidate_revision"]:
                            raise ValueError("candidate evidence changed; confirm a new session")
                    req.update(candidate_owner=candidate,candidate_db=str(self.w.index_path("candidate",candidate)))
                result.append({"id":f"retrieve-{i+1}","label":"Retrieve: "+query[:275],"request":req})
        report=data.get("offer_report",False)
        if type(report) is not bool:raise ValueError("explicit report choice required")
        if report:
            result.append({"id":"report","label":"Export the reviewed discovery report",
                           "request":{"tool":"report","output":str(self.w.path("artifacts",sid,uid())),"compare_previous":False}})
        return result
    def plan(self,sid,data):
        confirm(data)
        with self.w.session(sid) as store:
            state=check_revision(store,data["revision"])
            choices=self.options(sid,state,data)
            result=reasoning.plan_request(self.load_model(),data["request"],self.w.edition,state=state,
                                          revision=data["revision"],options=choices)
            check_revision(store,data["revision"])
        ident=self.save(sid,result)
        return {"id":ident,"result":result}
    def stage(self,sid,data):
        confirm(data)
        result=self.read(sid,data["id"])["result"]
        with self.w.session(sid) as store:
            check_revision(store,data["revision"])
            reasoning.stage_proposal(store,data["revision"],result)
        return self.w.view(sid)
    def assert_chunks(self,index,rows):
        if not isinstance(rows,list) or len(rows)>30:raise ValueError("invalid retrieval rows")
        for row in rows:
            chunk=row["citation"].split(":")[-1]
            source=index.db.execute("SELECT c.document_id,c.locator,c.text,d.label,d.kind,d.url,d.checked_on,d.revision,d.digest FROM chunks c JOIN documents d ON c.document_id=d.id WHERE c.id=?",(chunk,)).fetchone()
            if not source or row["corpus"]!=index.corpus or row["citation"]!=f"{index.corpus}:{source['document_id']}:{chunk}":raise ValueError("invalid retrieval citation")
            for field,column in (("document_id","document_id"),("locator","locator"),("text","text"),("label","label"),("kind","kind"),("source_url","url"),("checked_on","checked_on"),("document_revision","revision"),("document_sha256","digest")):
                if row[field]!=source[column]:raise ValueError("retrieved evidence differs from current indexed source")
    def approved_pack(self,sid,store,state,token):
        if not isinstance(token,str) or not reasoning.HEX.fullmatch(token):raise ValueError("invalid retrieval token")
        item=next((x for x in state["completed_tools"] if x["token"]==token and x["tool"]=="retrieve" and x["run_id"]==state["run_id"]),None)
        if item is None:raise ValueError("choose a completed retrieval from this discovery run")
        request=None
        for row in store.db.execute("SELECT state FROM events WHERE action='begin' ORDER BY revision DESC"):
            prior=json.loads(row["state"]);pending=prior["pending"]
            if pending and pending["token"]==token:
                request=pending["request"];break
        if not request or request["tool"]!="retrieve":raise ValueError("retrieval approval provenance missing")
        owner=opaque(request["academic_owner"])
        if Path(request["academic_db"]).resolve()!=self.w.index_path("academic",owner):
            raise ValueError("retrieval not from dashboard index")
        path=Path(item["result"]["artifact"]).resolve()
        if path!=Path(request["output"]).resolve() or not path.is_relative_to(self.w.path("artifacts",sid)) or path.suffix!=".json" or path.stat().st_size>8_000_000:
            raise ValueError("unapproved retrieval artifact path")
        pack=json.loads(path.read_text(encoding="utf-8"))
        with self.w.index("academic",owner) as idx:
            if pack["academic_index_revision"]!=idx.revision():raise ValueError("academic index changed; repeat retrieval")
            self.assert_chunks(idx,pack["academic_evidence"])
        if state["mode"]=="candidate_assessment":
            candidate=state["brief"]["candidate_owner"]
            if request.get("candidate_owner")!=candidate or Path(request["candidate_db"]).resolve()!=self.w.index_path("candidate",candidate):
                raise ValueError("candidate binding mismatch")
            with self.w.index("candidate",candidate) as idx:
                if idx.revision()!=state["brief"]["scope"]["candidate_revision"] or pack["candidate_index_revision"]!=idx.revision():raise ValueError("candidate evidence changed; reconfirm session")
                self.assert_chunks(idx,pack["candidate_evidence"])
        return owner,pack
    def assess(self,sid,data):
        confirm(data)
        tokens=data["tokens"]
        if not isinstance(tokens,list) or not 1<=len(tokens)<=3 or len(set(tokens))!=len(tokens):
            raise ValueError("select one to three distinct completed retrievals")
        with self.w.session(sid) as store:
            state=check_revision(store,data["revision"])
            target=next((r for r in state["records"] if r["id"]==data["target_id"]),None)
            if not target:raise ValueError("choose a current reviewed opportunity")
            target_url=orch.canonical_url(target["official_url"])
            inputs=[self.approved_pack(sid,store,state,t) for t in tokens]
            owner,first=inputs[0];combined={**first,"query":" / ".join(p["query"] for _,p in inputs)}
            for key in ("academic_evidence","candidate_evidence"):combined[key]=[]
            document_ids=set()
            with self.w.index("academic",owner) as index:
                # The public document must be bound to the exact official target URL.
                for row in index.db.execute("SELECT id,url FROM documents"):
                    if orch.canonical_url(row["url"])==target_url:document_ids.add(row["id"])
            if not document_ids:raise ValueError("index evidence from the target official URL first")
            for other,pack in inputs:
                if other!=owner or any(pack[k]!=first[k] for k in ("mode","academic_index_revision","candidate_index_revision","review_status")):
                    raise ValueError("retrievals must share the same current indexes and mode")
                if state["mode"]=="search_only" and (pack["candidate_evidence"] or pack["candidate_index_revision"] is not None):
                    raise ValueError("search-only cannot read candidate excerpts")
                for corpus in ("academic_evidence","candidate_evidence"):
                    for row in pack[corpus]:
                        if corpus=="academic_evidence" and row["document_id"] not in document_ids:continue
                        if not any(r["citation"]==row["citation"] for r in combined[corpus]):combined[corpus].append(row)
            # Retain exactly the filtered target documents; do not make unsupported comparisons.
            if not combined["academic_evidence"]:raise ValueError("no target-specific academic evidence in these approved retrievals")
            spec={"target_id":target["id"],"academic_document_ids":sorted({r["document_id"] for r in combined["academic_evidence"]}),
                  "criteria":data["criteria"]}
            if len(spec["criteria"])>4:raise ValueError("review up to four criteria per request")
            result=reasoning.assess_evidence(self.load_model(),combined,spec,state,data["revision"])
            result["retrieval_tokens"]=tokens
            result["source_queries"]=[p["query"] for _,p in inputs]
            result["official_target_url"]=target["official_url"]
            check_revision(store,data["revision"])
        ident=self.save(sid,result)
        return {"id":ident,"result":result}
