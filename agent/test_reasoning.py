"""Offline reasoning tests with scripted model responses and fictional sources."""
import copy
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

import orchestrator as orch
import rag
from reasoning import (LocalGGUF,plan_request,stage_proposal,assess_evidence,parse_json)


class Scripted:
    identity={"backend":"scripted-test","model_sha256":"fictional"}
    def __init__(self,result):
        self.result=result
        self.messages=None
    def generate(self,messages,schema):
        self.messages=messages
        return json.dumps(self.result)

def plan(mode="search_only",option=""):
    return {"workflow":"phd","mode":mode,"countries":["Denmark"],"questions":[],
            "steps":[{"action":"research_official_sources","purpose":"Verify relevant opportunities"}],
            "selected_option":option,"summary":"Fictional research plan"}

def brief(mode="search_only",revision=None):
    value={"type":"phd","mode":mode,"scope":{"countries":["Denmark"],"topics":["fictional energy"]}}
    if mode=="candidate_assessment":
        value["candidate_owner"]="candidate-demo"
        value["scope"]["candidate_revision"]=revision
    return value

class ReasoningTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
    def test_request_routing_and_clarification(self):
        model=Scripted(plan())
        result=plan_request(model,"Find Danish PhDs in energy","nordic")
        self.assertEqual(result["review_status"],"unreviewed")
        self.assertIsNone(result["selected_request"])
        unknown=plan();unknown.update(workflow="unknown",countries=[])
        with self.assertRaises(ValueError):plan_request(Scripted(unknown),"Help","general")
        unknown["questions"]=["Which programme and country?"]
        self.assertEqual(plan_request(Scripted(unknown),"Help","general")["plan"]["questions"],unknown["questions"])
        foreign=plan();foreign["countries"]=["Germany"]
        self.assertFalse(plan_request(Scripted(foreign),"Germany","nordic")["edition_compatible"])
    def test_option_stage_only_and_revision_binding(self):
        db=self.root/"session.sqlite3"
        with orch.Store(db,orch.new_state(brief(),"general")) as store:
            rev,state=store.current()
            option={"id":"retrieval-A","label":"retrieve academic snapshot","request":{"tool":"retrieve",
                    "academic_db":str(self.root/"academic.sqlite3"),"academic_owner":"academic-demo",
                    "query":"CFD","output":str(self.root/"result.json")}}
            model=Scripted(plan(option="retrieval-A"))
            result=plan_request(model,"Retrieve public evidence","general",state=state,revision=rev,options=[option])
            # Model sees options' IDs, labels, tool names, not paths or parameters.
            self.assertNotIn(str(self.root),str(model.messages))
            next_rev,token=stage_proposal(store,rev,result)
            self.assertEqual(orch.status(store)["pending"]["status"],"proposed")
            with self.assertRaises(ValueError):orch.execute(store,next_rev,token)
            with self.assertRaises(ValueError):stage_proposal(store,next_rev,result)
            self.assertFalse((self.root/"result.json").exists())
    def test_reject_tool_mutation_and_wrong_scope(self):
        state=orch.new_state(brief(),"general")
        for a in (plan(option="invented"),plan(mode="candidate_assessment")):
            with self.assertRaises(ValueError):plan_request(Scripted(a),"request","general",state=state,revision=0)
        bad={"id":"send","label":"Send email","request":{"tool":"send_email","output":str(self.root/"out")}}
        with self.assertRaises(ValueError):plan_request(Scripted(plan()),"request","general",state=state,revision=0,options=[bad])
        personal=plan();personal["steps"]=[{"action":"review_candidate_evidence","purpose":"Read CV"}]
        with self.assertRaises(ValueError):plan_request(Scripted(personal),"request","general")
    def packs(self):
        encoder=rag.HashingEncoder()
        paths=[self.root/"academic.sqlite3",self.root/"candidate.sqlite3"]
        with rag.Index(paths[0],"academic","academic-demo",encoder,create=True) as a, rag.Index(paths[1],"candidate","candidate-demo",encoder,create=True) as c:
            p=self.root/"academic.txt";p.write_text("CFD research requires heat transfer and computational modelling.",encoding="utf-8")
            a.ingest(p,{"id":"vacancy-A","label":"Fictional vacancy","kind":"vacancy","url":"https://example.org/vacancy","checked_on":date.today().isoformat()})
            q=self.root/"cv.txt";q.write_text("Fictional applicant completed CFD research with heat transfer. PRIVATE-MARKER",encoding="utf-8")
            c.ingest(q,{"id":"cv-A","label":"Fictional candidate","kind":"cv"})
            public=rag.evidence_pack(a,"CFD heat transfer")
            private=rag.evidence_pack(a,"CFD heat transfer",candidate=c,mode="candidate_assessment")
            return public,private,c.revision()
    def test_exact_quote_comparison_and_unsupported_claims(self):
        _,pack,rev=self.packs()
        state=orch.new_state(brief("candidate_assessment",rev),"general")
        spec={"target_id":"fictional-target","academic_document_ids":["vacancy-A"],"criteria":[{"id":"methods","question":"What method evidence exists?","kind":"comparison"}]}
        a=pack["academic_evidence"][0];c=pack["candidate_evidence"][0]
        answer={"findings":[{"criterion_id":"methods","status":"supported","finding":"Both supplied excerpts mention CFD and heat transfer.",
                 "quotes":[{"citation":a["citation"],"quote":"CFD research requires heat transfer"},
                           {"citation":c["citation"],"quote":"CFD research with heat transfer"}]}]}
        result=assess_evidence(Scripted(answer),pack,spec,state,0)
        self.assertEqual(result["kind"],"evidence_review_draft")
        self.assertEqual(result["review_status"],"unreviewed")
        self.assertNotIn("match_score",result)
        for variant in ("invented_quote","invented_citation","missing_candidate","tampered_pack"):
            altered=copy.deepcopy(answer);p=copy.deepcopy(pack)
            if variant=="invented_quote":altered["findings"][0]["quotes"][0]["quote"]="unpublished claim"
            elif variant=="invented_citation":altered["findings"][0]["quotes"][0]["citation"]="invalid"
            elif variant=="missing_candidate":altered["findings"][0]["quotes"].pop()
            else:p["academic_evidence"][0]["text"]="tampered"
            with self.assertRaises(ValueError):assess_evidence(Scripted(altered),p,spec,state,0)
    def test_search_only_isolation_and_unknown(self):
        public,private,rev=self.packs()
        state=orch.new_state(brief(),"general")
        spec={"target_id":"fictional","academic_document_ids":["vacancy-A"],
              "criteria":[{"id":"funding","question":"Is funding evidenced?","kind":"academic_fact"}]}
        answer={"findings":[{"criterion_id":"funding","status":"unknown","finding":"No funding evidence in the excerpts.","quotes":[]}]}
        result=assess_evidence(Scripted(answer),public,spec,state,0)
        self.assertNotIn("PRIVATE-MARKER",json.dumps(result))
        with self.assertRaises(ValueError):assess_evidence(Scripted(answer),private,spec,state,0)
        spec["criteria"][0]["kind"]="candidate_fact"
        with self.assertRaises(ValueError):assess_evidence(Scripted(answer),public,spec,state,0)
    def test_json_strict(self):
        for text in ('{"x":1,"x":2}','{"x":NaN}','```json {} ```'):
            with self.assertRaises(ValueError):parse_json(text)
    def test_local_adapter_contract_without_model(self):
        path=self.root/"mock.gguf";path.write_bytes(b"GGUF-fake")
        class MockLlama:
            def __init__(self,**kw):self.kw=kw
            def tokenize(self,*a,**kw):return [1,2]
            def create_chat_completion(self,**kw):
                self.call=kw;return {"choices":[{"finish_reason":"stop","message":{"content":"{}"}}]}
        with patch.dict("sys.modules",{"llama_cpp":SimpleNamespace(Llama=MockLlama)}):
            model=LocalGGUF(path)
            self.assertEqual(model.generate([{"role":"user","content":"test"}],{"type":"object"}),"{}")
            self.assertEqual(model.model.call["response_format"]["type"],"json_object")
            self.assertEqual(model.model.kw["model_path"],str(path.resolve()))
            self.assertEqual(model.identity["backend"],"llama-cpp-python-local")

if __name__=="__main__":
    unittest.main()
