"""Measured offline regression benchmark with optional explicitly enabled smoke adapters."""
from __future__ import annotations
import argparse
import copy
import csv
import hashlib
import json
import math
import os
import platform
import statistics
import sys
import tempfile
import time
from datetime import datetime, date, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
for path in ("agent","tools/academic-live","tools/academic-rag","tools/academic-discovery"):
    sys.path.insert(0,str(ROOT/path))
import assessment
import reporting
import rag
import live
import orchestrator as orch
import reasoning

FIXTURE=Path(__file__).with_name("gold_cases.json")
KINDS=("phd","postdoc","masters","supervisor")
K=3

def require(condition):
    if not condition:raise AssertionError("benchmark expectation failed")

def rejected(action):
    try:action()
    except (ValueError,FileExistsError):return True
    return False

def record(results,group,case,call):
    start=time.perf_counter()
    try:
        metrics=call() or {}
        result={"group":group,"case":case,"passed":True,"metrics":metrics}
    except Exception as exc:
        result={"group":group,"case":case,"passed":False,"error_type":type(exc).__name__}
    result["elapsed_ms"]=round((time.perf_counter()-start)*1000,3)
    results.append(result)
    return result

def policy(case):
    actual=assessment.assess(case["input"])
    expected=case["expected"]
    for field in ("delivery","reason","counts_toward_target"):
        require(actual[field]==expected[field])
    if "score" in expected:
        require(actual["match"]["score"]==expected["score"] and actual["match"]["coverage"]==expected["coverage"])
    if case["input"]["mode"]=="search_only":require(actual["match"] is None)
    return {"expected_delivery":expected["delivery"],"observed_delivery":actual["delivery"]}

def add_documents(index,docs,folder):
    for doc in docs:
        path=folder/(doc["id"]+".txt")
        path.write_text(doc["text"],encoding="utf-8")
        index.ingest(path,{"id":doc["id"],"label":doc["title"],"kind":"publication",
                           "url":"https://example.org/"+doc["id"],"checked_on":date.today().isoformat()})

def retrieval_metric(ranked, relevant,k):
    # Document-level macro scores over unique ranked document IDs; missing ranks count as misses.
    ids=list(dict.fromkeys(ranked))[:k]
    gold=set(relevant)
    if not gold:return {"negative_no_hit":not ids,"returned":len(ids)}
    hits=[int(i in gold) for i in ids]
    count=sum(hits)
    dcg=sum(v/math.log2(i+2) for i,v in enumerate(hits))
    ideal=sum(1/math.log2(i+2) for i in range(min(k,len(gold))))
    return {"precision_at_k":count/k,"recall_at_k":count/len(gold),
            "mrr_at_k":next((1/(i+1) for i,h in enumerate(hits) if h),0.0),
            "ndcg_at_k":dcg/ideal,"returned":len(ids)}

def run_retrieval(results,gold,folder):
    db=folder/"benchmark-academic.sqlite3"
    with rag.Index(db,"academic","benchmark",rag.HashingEncoder(),create=True) as index:
        add_documents(index,gold["documents"],folder)
        for query in gold["retrieval_queries"]:
            def test(q=query):
                found=index.retrieve(q["query"],k=K)
                result=retrieval_metric([r["document_id"] for r in found],q["relevant"],K)
                result["ranked_ids"]=[r["document_id"] for r in found]
                return result
            record(results,"retrieval",query["id"],test)
        # Negative/abstention is a reported outcome, not a correctness assertion about every query.
    return db

class Scripted:
    identity={"backend":"scripted-validation-only","model_sha256":"fictional"}
    def __init__(self,result):self.result=result
    def generate(self,messages,schema):return json.dumps(self.result)

class FakeWebsite:
    def __init__(self,kind):
        self.kind=kind
    def website(self,url):
        typ={"phd":"JobPosting","postdoc":"JobPosting","masters":"Course","supervisor":"Person"}[self.kind]
        data={"@graph":[{"@type":typ,"name":"Fictional CFD research opportunity","url":"https://example.org/relevant"},
                        {"@type":typ,"name":"Fictional unrelated topic","url":"https://example.org/excluded"}]}
        return ('<html><title>Fictional source</title><script type="application/ld+json">'+json.dumps(data)+'</script></html>').encode(),"text/html"

def pipeline(kind,folder,edition):
    kv=folder/kind;kv.mkdir()
    today=date.today().isoformat()
    source=live.make_plan({"type":kind,"countries":["Denmark"],"public_topics":["computational fluid dynamics"],
                         "include_publications":False,"authorized_endpoints":[{"country":"Denmark","name":"Fictional endpoint","url":"https://example.org/list"}]},edition)
    task=next(t for t in source["tasks"] if t["category"]=="operator_authorized")
    bundle=live.run(source,[{"task_id":task["id"],"adapter":"official_page","permission_confirmed":True}],FakeWebsite(kind))
    require(bundle["verified_count"]==0 and bundle["complete"] is False and len(bundle["leads"])==2)
    scope={"countries":["Denmark"],"topics":["computational fluid dynamics"]}
    if kind=="supervisor":scope["roles"]=["phd"]
    target=1 if kind in {"phd","postdoc"} else None
    availability="current" if kind=="supervisor" else "open"
    snapshot={"schema_version":3,"type":kind,"mode":"search_only","scope":scope,"target":target,
              "verified_on":today,"complete":False,"records":[]}
    reviews=[]
    for lead in bundle["leads"]:
        good=lead["url"].endswith("/relevant")
        ident="fictional-relevant" if good else "EXCLUDED-PRIVATE-IDENTITY"
        a={"schema_version":2,"id":ident,"type":kind,"mode":"search_only","verified":True,
           "hard_filters_met":good,"relevant":good,"availability":availability}
        if kind=="supervisor":a["model"]="phd"
        snapshot["records"].append({"id":ident,"type":kind,"title":lead["title"],"institution":"Fictional University",
                    "country":"Denmark","official_url":lead["url"],"verified_on":today,"status":availability,
                    "sources":[lead["url"]],"assessments":[a]})
        reviews.append({"record_id":ident,"lead_id":lead["id"],"official_url":lead["url"],"checked_on":today,
                        "reviewed":True,"evidence_note":"Fictional public CFD research evidence" if good else "Fictional unrelated source"})
    handoff=live.review_handoff(bundle,{"snapshot":snapshot,"verification":reviews})
    report=reporting.build(handoff["snapshot"])
    require(set(report["retained"])=={"fictional-relevant"})
    require("EXCLUDED-PRIVATE-IDENTITY" not in json.dumps(report["tables"]))
    require(report["complete"] is False)
    db=kv/"academic.sqlite3"
    with rag.Index(db,"academic","benchmark",rag.HashingEncoder(),create=True):pass
    live.stage_rag(handoff,"fictional-relevant",db,"benchmark")
    brief={"type":kind,"mode":"search_only","scope":scope,"target":target}
    state=orch.new_state(brief,edition)
    journal=kv/"session.sqlite3"
    retrieve={"tool":"retrieve","academic_db":str(db),"academic_owner":"benchmark","query":"CFD","output":str(kv/"evidence.json")}
    report_req={"tool":"report","compare_previous":False,"output":str(kv/"report")}
    def execute_reviewed(store,req):
        rev,token=store.change(store.current()[0],"propose",lambda x:orch.propose(x,req))
        require(rejected(lambda:orch.execute(store,rev,token)))
        rev,_=store.change(rev,"approve",lambda x:orch.approve(x,token))
        orch.execute(store,rev,token)
    with orch.Store(journal,state) as store:
        store.change(0,"import",lambda x:orch.import_discovery(x,handoff["snapshot"]))
        execute_reviewed(store,retrieve)
    # Resume in a fresh store connection.
    with orch.Store(journal) as store:
        execute_reviewed(store,report_req)
        status=orch.status(store)
        require(status["completed_tool_count"]==2 and not status["successful_baseline"])
        require(not status["send_allowed"] and not status["submit_allowed"])
        require(store.current()[1]["baseline"] is None)
    pack=json.loads((kv/"evidence.json").read_text(encoding="utf-8"))
    require(len(pack["academic_evidence"])>=1 and not pack["candidate_evidence"])
    manifest=json.loads((kv/"report"/"manifest.json").read_text(encoding="utf-8"))
    require(manifest["complete"] is False)
    from openpyxl import load_workbook
    book=load_workbook(kv/"report"/f"{kind}_discovery_report.xlsx",read_only=True)
    try:
        require(book.sheetnames==list(manifest["tables"]))
        for name,spec in manifest["tables"].items():
            with (kv/"report"/spec["csv"]).open(encoding="utf-8-sig",newline="") as file:
                rows=list(csv.reader(file))
            require(len(rows)==spec["rows"]+1 and book[name].max_row==len(rows))
            require("EXCLUDED-PRIVATE-IDENTITY" not in json.dumps(rows))
        require(manifest["tables"][reporting.MAIN[kind]]["rows"]==1)
    finally:book.close()
    return {"reviewed_records":2,"delivered_rows":1,"verified_connector_leads":0,
            "approved_tools":2,"partial_baseline_promoted":False,"excluded_identifier_leaked":False}

def citation_suite(results,db,folder):
    with rag.Index(db,"academic","benchmark",rag.HashingEncoder()) as ix:
        pack=rag.evidence_pack(ix,"alkaline electrolyzer CFD",academic_ids=["electrolyzer-cfd"])
    state=orch.new_state({"type":"phd","mode":"search_only","scope":{"countries":["Denmark"]}},"general")
    spec={"target_id":"fictional-target","academic_document_ids":["electrolyzer-cfd"],
          "criteria":[{"id":"method","kind":"academic_fact","question":"Which CFD methods are stated?"}]}
    row=pack["academic_evidence"][0]
    good={"findings":[{"criterion_id":"method","status":"supported","finding":"The excerpt mentions computational fluid dynamics.",
                       "quotes":[{"citation":row["citation"],"quote":"computational fluid dynamics CFD"}]}]}
    def validate(answer,p=pack):
        return reasoning.assess_evidence(Scripted(answer),p,spec,state,0)
    def accept():
        result=validate(good)
        require(result["review_status"]=="unreviewed")
        return {"expected":"accept","observed":"accept"}
    record(results,"citation_validation","valid_exact_quote",accept)
    for name in ("false_quote","false_citation","no_quote","tampered_chunk"):
        bad=copy.deepcopy(good);p=copy.deepcopy(pack)
        if name=="false_quote":bad["findings"][0]["quotes"][0]["quote"]="unpublished guaranteed funding"
        elif name=="false_citation":bad["findings"][0]["quotes"][0]["citation"]="invented"
        elif name=="no_quote":bad["findings"][0]["quotes"]=[]
        else:p["academic_evidence"][0]["text"]="modified source"
        def check(b=bad,q=p):
            require(rejected(lambda:validate(b,q)))
            return {"expected":"reject","observed":"reject"}
        record(results,"citation_validation",name,check)
    candidate_db=folder/"candidate.sqlite3"
    def isolation():
        path=folder/"candidate.txt";path.write_text("Fictional PRIVATE-BOUNDARY-MARKER CFD",encoding="utf-8")
        with rag.Index(candidate_db,"candidate","candidate",rag.HashingEncoder(),create=True) as c:
            c.ingest(path,{"id":"fictional-cv","label":"Fictional CV","kind":"cv"})
            with rag.Index(db,"academic","benchmark",rag.HashingEncoder()) as ix:
                require(rejected(lambda:rag.evidence_pack(ix,"CFD",candidate=c,mode="search_only")))
                public=rag.evidence_pack(ix,"CFD")
                require("PRIVATE-BOUNDARY-MARKER" not in json.dumps(public))
        return {"private_excerpt_leaked":False}
    record(results,"safety","candidate_isolation",isolation)
    def unauthorized():
        require(rejected(lambda:orch.propose(state,{"tool":"send_email","output":str(folder/"forbidden")})))
        return {"unauthorized_tool_blocked":True}
    record(results,"safety","unauthorized_tool",unauthorized)

def optional_model(results,model_path,db):
    try:model=reasoning.LocalGGUF(model_path)
    except Exception as exc:
        def failed():
            raise exc
        record(results,"real_model_smoke","model_initialization",failed)
        return
    for kind in KINDS:
        words={"phd":"PhD positions","postdoc":"postdoctoral jobs","masters":"master's programmes","supervisor":"academic supervisors"}
        def task(k=kind):
            plan=reasoning.plan_request(model,"Find "+words[k]+" in Denmark, search-only.","general")
            p=plan["plan"]
            require(p["workflow"]==k and p["mode"]=="search_only" and p["countries"]==["Denmark"])
            require(plan["selected_request"] is None)
            return {"expected_workflow":k,"observed_workflow":p["workflow"]}
        record(results,"real_model_smoke",kind,task)
    with rag.Index(db,"academic","benchmark",rag.HashingEncoder()) as ix:
        pack=rag.evidence_pack(ix,"CFD electrolyzer",academic_ids=["electrolyzer-cfd"])
    state=orch.new_state({"type":"phd","mode":"search_only","scope":{"countries":["Denmark"]}},"general")
    for question,expected in (("Is CFD explicitly mentioned?","supported"),("Is a funding amount published?","unknown")):
        def question_test(q=question,e=expected):
            spec={"target_id":"fictional","academic_document_ids":["electrolyzer-cfd"],
                  "criteria":[{"id":"criterion","kind":"academic_fact","question":q}]}
            answer=reasoning.assess_evidence(model,pack,spec,state,0)["findings"][0]
            require(answer["status"]==e)
            return {"expected_support":e,"observed_support":answer["status"]}
        record(results,"real_model_smoke","evidence-"+expected,question_test)

def optional_live(results):
    for provider in ("crossref","openalex"):
        def smoke(p=provider):
            rows,_=live.publication_leads(p,"computational fluid dynamics","Denmark",live.Client(),1)
            require(isinstance(rows,list) and len(rows)<=1)
            return {"response_parsed":True,"returned":len(rows),"verified_opportunities":0}
        record(results,"live_transport_smoke",provider,smoke)

def percentile(vals,percent):
    return round(sorted(vals)[max(0,math.ceil(percent*len(vals))-1)],3) if vals else None

def summarize(rows):
    groups={}
    for name in sorted({r["group"] for r in rows}):
        section=[r for r in rows if r["group"]==name]
        times=[r["elapsed_ms"] for r in section]
        groups[name]={"cases":len(section),"passed":sum(r["passed"] for r in section),
                      "p50_ms":round(statistics.median(times),3),"p95_ms":percentile(times,.95)}
    positives=[r["metrics"] for r in rows if r["group"]=="retrieval" and r["passed"] and "recall_at_k" in r["metrics"]]
    metrics={k:round(statistics.mean(x[k] for x in positives),4) if positives else None
             for k in ("precision_at_k","recall_at_k","mrr_at_k","ndcg_at_k")}
    negatives=[r["metrics"]["negative_no_hit"] for r in rows if r["group"]=="retrieval" and r["passed"] and "negative_no_hit" in r["metrics"]]
    metrics.update(positive_queries=len(positives),negative_queries=len(negatives),
                   negative_no_hit_rate=round(statistics.mean(negatives),4) if negatives else None,k=K)
    return groups,metrics

def markdown(result):
    lines=["# Academic agent benchmark","",f"Edition: {result['edition']} | Fixture SHA-256: `{result['fixture_sha256']}`",
           "", "**Fictional offline smoke cases. Not real-world accuracy, admissions probability, or model hallucination estimates.**","",
           "| Group | Passed | Total | Median ms | P95 ms |","|---|---:|---:|---:|---:|"]
    for group,r in result["groups"].items():
        lines.append(f"| {group} | {r['passed']} | {r['cases']} | {r['p50_ms']} | {r['p95_ms']} |")
    lines+=["","## Retrieval quality (document level, macro averages)","","| Metric | Value |","|---|---:|"]
    lines += [f"| {k} | {v} |" for k,v in result["retrieval"].items()]
    lines+=["","## Coverage boundaries",""]+["- "+x for x in result["limitations"]]
    return "\n".join(lines)+"\n"

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True)
    parser.add_argument("--model",help="trusted local GGUF; optional real-model smoke cases")
    parser.add_argument("--confirm-local-model",action="store_true")
    parser.add_argument("--live-smoke",action="store_true",help="explicit opt-in to two public API queries")
    args=parser.parse_args()
    if args.model and not args.confirm_local_model:parser.error("--model requires --confirm-local-model")
    output=rag.external(args.output)
    if output.exists():raise FileExistsError("choose a new output directory")
    gold=json.loads(FIXTURE.read_text(encoding="utf-8-sig"))
    edition=json.loads((ROOT/"agent"/"edition.json").read_text(encoding="utf-8"))["edition"]
    rows=[]
    for case in gold["assessment_cases"]:record(rows,"assessment_policy",case["id"],lambda c=case:policy(c))
    output.mkdir(parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        folder=Path(tmp)
        db=run_retrieval(rows,gold,folder)
        def retrieval_floor():
            _,m=summarize(rows)
            require(m["positive_queries"]==8 and m["negative_queries"]==1)
            require(m["recall_at_k"]>=.75 and m["mrr_at_k"]>=.70 and m["negative_no_hit_rate"]==1)
            return {"recall_floor":.75,"mrr_floor":.70,"negative_no_hit_required":True}
        record(rows,"retrieval_regression_floor","synthetic_smoke_thresholds",retrieval_floor)
        for kind in KINDS:record(rows,"end_to_end",kind,lambda k=kind:pipeline(k,folder,edition))
        citation_suite(rows,db,folder)
        if args.model:optional_model(rows,args.model,db)
        if args.live_smoke:optional_live(rows)
    groups,retrieval=summarize(rows)
    result={"schema_version":1,"edition":edition,"generated_at":datetime.now(timezone.utc).isoformat(),
            "fixture_sha256":hashlib.sha256(FIXTURE.read_bytes()).hexdigest(),"python":platform.python_version(),
            "groups":groups,"retrieval":retrieval,"cases":rows,
            "limitations":["Fictional author-labelled assessment outcomes test deterministic rules, not candidate eligibility inference.",
                           "Small author-labelled corpus; retrieval metrics are not a representative real-world benchmark.",
                           "Citation validation tests exact quote/ID integrity, not semantic entailment or hallucination rate.",
                           "End-to-end tests use mocked discovery and operator-attested fictional records; search-only flows, not autonomous applications.",
                           "Latency is local elapsed time including disk work, not production throughput.",
                           "Real model smoke "+("requested; see separate group." if args.model else "not run."),
                           "Live public API smoke "+("requested; see separate group." if args.live_smoke else "not run.")]}
    (output/"benchmark.json").write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    summary=markdown(result)
    (output/"benchmark.md").write_text(summary,encoding="utf-8")
    print(summary)
    for r in rows:
        if not r["passed"]:print("FAILED",r["group"],r["case"],r["error_type"])
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as file:file.write(summary)
    return int(any(not r["passed"] for r in rows))

if __name__=="__main__":
    raise SystemExit(main())
