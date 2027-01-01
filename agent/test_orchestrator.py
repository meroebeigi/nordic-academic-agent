"""Offline orchestration regression tests; all inputs fictional."""
import copy
import importlib.util
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from orchestrator import (Store,new_state,import_discovery,select,review,routing,propose,
                          approve,begin,finish,execute,abandon,status,rag)

TODAY=date.today().isoformat()
SCOPE={"countries":["Denmark"],"topics":["fictional energy research"]}
def brief(mode="search_only"):
    b={"type":"phd","mode":mode,"scope":copy.deepcopy(SCOPE),"target":1}
    if mode=="candidate_assessment":
        b["candidate_owner"]="fictional-candidate"
        b["scope"]["candidate_revision"]="fictional-revision"
    return b

def snapshot(b,complete=True,ident="fictional-A"):
    mode=b["mode"]
    assessment={"schema_version":2,"id":ident,"type":"phd","mode":mode,"verified":True,
                "hard_filters_met":True,"relevant":True,"availability":"open"}
    if mode=="candidate_assessment":
        assessment.update(eligibility="eligible",candidate_evidence="fictional review",
                          evidence={"research":1,"academic":1,"technical":1,"experience":1,"other":1})
    source={"country":"Denmark","name":"Example","url":"https://example.org",
            "status":"searched","checked_on":TODAY}
    return {"schema_version":3,"type":"phd","mode":mode,"scope":copy.deepcopy(b["scope"]),
            "target":1,"verified_on":TODAY,"complete":complete,
            "records":[{"id":ident,"type":"phd","title":"Fictional research","institution":"Example","country":"Denmark",
                        "official_url":"https://example.org/vacancy","verified_on":TODAY,"status":"open",
                        "sources":["https://example.org/vacancy"],"assessments":[assessment]}],
            "institution_coverage":[source],"search_coverage":[source]}

class OrchestrationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.db=self.root/"session.sqlite3"
        self.art=self.root/"review.txt";self.art.write_text("Fictional reviewed evidence",encoding="utf-8")
    def test_revision_and_integrity(self):
        with Store(self.db,new_state(brief(),"general")) as s:
            rev,_=s.change(0,"import",lambda x:import_discovery(x,snapshot(brief())))
            self.assertEqual(rev,1)
            with self.assertRaises(ValueError):
                s.change(0,"select",lambda x:select(x,["fictional-A"]))
            s.change(1,"select",lambda x:select(x,["fictional-A"]))
        with Store(self.db) as s:
            self.assertEqual(s.current()[0],2)
            self.assertEqual(status(s)["stage"],"candidate_assessment_required")
            s.db.execute("UPDATE events SET digest='tampered' WHERE revision=1")
            s.db.commit()
            with self.assertRaises(ValueError):s.verify()
    def test_nordic_and_scope(self):
        b=brief();b["scope"]["countries"]=["Germany"]
        with self.assertRaises(ValueError):new_state(b,"nordic")
        state=new_state(brief(),"nordic")
        with self.assertRaises(ValueError):import_discovery(state,snapshot(b))
    def test_review_gates(self):
        b=brief("candidate_assessment");state=new_state(b,"general")
        import_discovery(state,snapshot(b));select(state,["fictional-A"])
        def do(action,**extra):return review(state,{"action":action,"id":"fictional-A","artifact":str(self.art),**extra})
        with self.assertRaises(ValueError):do("cv")
        review(state,{"action":"candidate_evidence","artifact":str(self.art)})
        do("reverify",source_url="https://example.org/vacancy",checked_on=TODAY,availability="open")
        do("policy",policy="permitted",document_type="motivation_letter")
        self.assertEqual(routing(state)["targets"][0]["stage"],"tailor_cv")
        do("cv");self.assertEqual(routing(state)["targets"][0]["stage"],"candidate_approval")
        do("narrative");do("letter");do("qa")
        self.assertEqual(routing(state)["targets"][0]["stage"],"review")
        self.assertFalse(routing(state)["send_allowed"])
        self.art.write_text("changed after review",encoding="utf-8")
        self.assertEqual(routing(state)["targets"][0]["stage"],"blocked")
    def test_allowlist_and_token(self):
        state=new_state(brief(),"general")
        with self.assertRaises(ValueError):propose(state,{"tool":"send_email","output":str(self.art)})
        with self.assertRaises(ValueError):
            propose(state,{"tool":"retrieve","academic_db":str(self.root/"a"),"academic_owner":"academic",
                           "query":"CFD","output":str(self.root/"out.json"),"candidate_db":str(self.root/"c")})
        import_discovery(state,snapshot(brief()))
        token=propose(state,{"tool":"report","output":str(self.root/"report"),"compare_previous":False})
        with self.assertRaises(ValueError):begin(state,token)
        with self.assertRaises(ValueError):approve(state,"wrong")
        approve(state,token);begin(state,token)
        with self.assertRaises(ValueError):import_discovery(state,snapshot(brief()))
        finish(state,token,error="FictionalFailure")
        self.assertEqual(state["pending"]["status"],"failed")
        abandon(state,token)
        self.assertIsNone(state["pending"])
    def test_baseline_partial_and_recovery(self):
        state=new_state(brief(),"general")
        import_discovery(state,snapshot(brief()))
        token=propose(state,{"tool":"report","output":str(self.root/"first"),"compare_previous":False})
        approve(state,token);begin(state,token);finish(state,token,{"complete":True,"artifact":"fictional"})
        old=copy.deepcopy(state["baseline"])
        import_discovery(state,snapshot(brief(),False,"fictional-B"))
        token=propose(state,{"tool":"report","output":str(self.root/"second"),"compare_previous":True})
        approve(state,token);begin(state,token);finish(state,token,{"complete":False,"artifact":"fictional"})
        self.assertEqual(state["baseline"],old)
    def test_actual_retrieval_and_resume(self):
        db=self.root/"academics.sqlite3"
        txt=self.root/"vacancy.txt";txt.write_text("Fictional CFD and fluid dynamics research.",encoding="utf-8")
        with rag.Index(db,"academic","academic",rag.HashingEncoder(),create=True) as a:
            a.ingest(txt,{"id":"fictional","label":"Example","kind":"vacancy","url":"https://example.org","checked_on":TODAY})
        out=self.root/"pack.json"
        with Store(self.db,new_state(brief(),"general")) as s:
            rev,token=s.change(0,"propose",lambda x:propose(x,{"tool":"retrieve","output":str(out),
                                  "academic_db":str(db),"academic_owner":"academic","query":"CFD"}))
            rev,_=s.change(rev,"approve",lambda x:approve(x,token))
        with Store(self.db) as s:
            execute(s,rev,token)
            self.assertTrue(out.is_file())
            self.assertEqual(status(s)["completed_tool_count"],1)
            with self.assertRaises(ValueError):execute(s,s.current()[0],token)
    @unittest.skipUnless(importlib.util.find_spec("openpyxl"),"requires openpyxl")
    def test_actual_report_and_baseline(self):
        with Store(self.db,new_state(brief(),"general")) as s:
            r,_=s.change(0,"import",lambda x:import_discovery(x,snapshot(brief())))
            r,token=s.change(r,"propose",lambda x:propose(x,{"tool":"report","output":str(self.root/"report"),"compare_previous":False}))
            r,_=s.change(r,"approve",lambda x:approve(x,token))
            execute(s,r,token)
            self.assertTrue((self.root/"report"/"phd_discovery_report.xlsx").is_file())
            self.assertTrue(status(s)["successful_baseline"])

if __name__=="__main__":
    unittest.main()
