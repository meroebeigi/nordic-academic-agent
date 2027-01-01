"""Deterministic, provider-neutral workflow gates. Never sends or submits anything."""
from __future__ import annotations
import argparse
import json
from pathlib import Path

TYPES={"phd","postdoc","masters","supervisor"}
DOCUMENTS={"motivation_letter","statement_of_purpose","academic_cover_letter","none"}
def plan(state):
    if not isinstance(state,dict) or state.get("type") not in TYPES:
        raise ValueError("valid discovery type required")
    if type(state.get("schema_version")) is not int or state["schema_version"]!=1:
        raise ValueError("workflow schema_version must be 1")
    kind=state["type"]
    def flag(name):
        value=state.get(name,False)
        if type(value) is not bool: raise ValueError(name+" must be boolean")
        return value
    def result(stage,reason,**extra):
        return {"stage":stage,"reason":reason,"send_allowed":False,"submit_allowed":False,**extra}
    if not flag("brief_confirmed"):
        return result("brief","confirm scope, mode, evidence requirements and hard filters")
    if not flag("discovery_reviewed"):
        return result("discovery","perform research and verify authoritative sources")
    records=state.get("records",[])
    ids=state.get("selected_ids",[])
    if not isinstance(records,list) or not isinstance(ids,list) or any(not isinstance(i,str) or not i for i in ids):
        raise ValueError("records and selected_ids must be lists; IDs must be nonempty strings")
    if len(set(ids))!=len(ids): raise ValueError("duplicate selection")
    index={}
    for record in records:
        if not isinstance(record,dict) or not isinstance(record.get("id"),str) or not record["id"] or record["id"] in index:
            raise ValueError("records must have unique stable IDs")
        index[record["id"]]=record
    if not ids: return result("selection","applicant must explicitly choose target IDs")
    if not set(ids)<=set(index): raise ValueError("selected ID missing from discovery records")
    routes=[]
    for identity in ids:
        record=index[identity]
        def route(stage,reason): return {"id":identity,"stage":stage,"reason":reason}
        if (record.get("delivery") not in {"shortlist","conditional"} or
                record.get("reverified") is not True):
            routes.append(route("blocked","target is excluded/reference or requires reverification")); continue
        if kind=="supervisor":
            if record.get("role")!="phd" or record.get("contact_allowed") is not True:
                routes.append(route("blocked","only applicant-selected verified appropriate PhD outreach routes")); continue
            if record.get("inquiry_confirmed") is not True or not flag("candidate_evidence_ready"):
                routes.append(route("application_evidence","confirm candidate evidence and inquiry")); continue
            routes.append(route("review" if record.get("qa_complete") is True else "draft_outreach",
                                "review drafts; never send")); continue
        if record.get("availability") not in {"open","rolling","upcoming","not_announced"}:
            routes.append(route("blocked","target is closed or availability unresolved")); continue
        if not flag("candidate_evidence_ready"):
            routes.append(route("application_evidence","obtain authorized candidate evidence")); continue
        if record.get("assistance_policy")!="permitted":
            routes.append(route("blocked","verify AI assistance and authorship policy; offer only permitted help")); continue
        if record.get("cv_complete") is not True:
            routes.append(route("tailor_cv","prepare a separate CV and assessment; preserve the master")); continue
        doc=record.get("document_type")
        if doc not in DOCUMENTS:
            routes.append(route("identify_document","verify actual required document")); continue
        if doc in {"statement_of_purpose","academic_cover_letter"}:
            routes.append(route("blocked","required distinct writing skill is planned, not implemented")); continue
        if doc=="motivation_letter" and record.get("narrative_approved") is not True:
            routes.append(route("candidate_approval","obtain explicit approval of narrative and scientific links")); continue
        if doc=="motivation_letter" and record.get("letter_complete") is not True:
            routes.append(route("draft_motivation_letter","prepare only permitted letter and separate assessment")); continue
        if record.get("delivery")=="conditional" or record.get("eligibility")!="eligible":
            routes.append(route("blocked","resolve mandatory eligibility before submission-ready status")); continue
        routes.append(route("review" if record.get("qa_complete") is True else "qa",
                            "applicant review only; never submit"))
    return result("selected_targets","route each explicitly selected record independently",targets=routes)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state",type=Path)
    args=parser.parse_args()
    with args.state.open(encoding="utf-8") as file:
        print(json.dumps(plan(json.load(file)),indent=2))
if __name__=="__main__":
    main()
