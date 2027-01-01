"""Offline dashboard reasoning tests with scripted local model, never a live LLM."""
import json
import tempfile
import unittest
from pathlib import Path
from app import Workspace

class Scripted:
    identity={"backend":"scripted-test","model_sha256":"fictional"}
    def __init__(self):self.calls=[];self.selection="retrieve-1";self.invalid_quote=False
    def generate(self,messages,schema):
        payload=json.loads(messages[1]["content"]);data=payload["data"];self.calls.append(data)
        if "confirmed_session" in data:
            session=data["confirmed_session"]
            return json.dumps({"workflow":session["workflow"],"mode":session["mode"],"countries":session["countries"],
                 "questions":[],"steps":[{"action":"retrieve_evidence","purpose":"Compare available sources"}],
                 "selected_option":self.selection,"summary":"Fictional research plan"})
        findings=[]
        for c in data["criteria"]:
            quotes=[]
            for corpus in ("academic","candidate") if c["kind"]=="comparison" else ("academic",) if c["kind"]=="academic_fact" else ("candidate",):
                row=next((x for x in data["evidence"] if x["corpus"]==corpus),None)
                if row:quotes.append({"citation":row["citation"],"quote":row["text"][:70] if not self.invalid_quote else "invented quote"})
            findings.append({"criterion_id":c["id"],"status":"supported" if quotes else "unknown","finding":"Fictional review","quotes":quotes})
        return json.dumps({"findings":findings})

class AssistantDashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.model=Scripted()
        self.w=Workspace(Path(self.temp.name)/"workspace","nordic",lambda:self.model)
        demo=self.w.create_demo("phd");self.sid=demo["session"];self.owner=demo["academic_owner"]
    def action(self,action,**kw):
        return self.w.act({"action":action,"session":self.sid,"revision":self.w.view(self.sid)["status"]["revision"],"confirm":True,**kw})
    def plan(self,query="CFD energy systems modelling"):
        return self.action("assistant_plan",request="Help me plan the research review",queries=[query],academic_owner=self.owner)
    def retrieve(self,query="CFD energy systems modelling"):
        p=self.plan(query);v=self.action("assistant_stage",id=p["id"]);token=v["pending"]["token"]
        self.assertEqual(v["pending"]["status"],"proposed")
        with self.assertRaises(ValueError):self.action("execute",token=token)
        self.action("approve",token=token);self.action("execute",token=token)
        return token
    def assess(self,tokens,**kwargs):
        return self.action("assistant_assess",tokens=tokens,target_id="fictional-phd-1",
                    criteria=[{"id":"methods","question":"What matching research methods are present?","kind":"comparison"}],**kwargs)
    def test_planning_and_approval_boundary(self):
        start=self.w.view(self.sid)["status"]["revision"];p=self.plan()
        self.assertEqual(self.w.view(self.sid)["status"]["revision"],start)
        self.assertNotIn(str(self.w.root),json.dumps(self.model.calls))
        self.assertEqual(p["result"]["selected_request"]["tool"],"retrieve")
        self.action("assistant_stage",id=p["id"])
        with self.assertRaises(ValueError):self.action("assistant_stage",id=p["id"])
        self.assertEqual(self.w.view(self.sid)["status"]["pending"]["status"],"proposed")
        self.assertEqual(self.action("assistant_info")["history"][0]["kind"],"research_plan")
    def test_multistep_target_and_citation_checks(self):
        first=self.retrieve();second=self.retrieve("energy modelling research")
        review=self.assess([first,second])["result"]
        self.assertEqual(review["retrieval_tokens"],[first,second])
        self.assertEqual(review["review_status"],"unreviewed")
        self.assertEqual({q["citation"].split(":")[0] for q in review["findings"][0]["quotes"]},{"academic","candidate"})
        public=[x for x in review["citation_index"].values() if x["corpus"]=="academic"]
        self.assertTrue(public)
        self.assertTrue(all(x["source_url"]=="https://example.org/fictional-phd-1" for x in public))
        self.model.invalid_quote=True
        with self.assertRaises(ValueError):self.assess([first,second])
        with self.assertRaises(ValueError):self.assess([first,first])
        other=self.w.create_demo("phd")["session"]
        with self.assertRaises(ValueError):self.w.act({"action":"assistant_assess","session":other,"revision":self.w.view(other)["status"]["revision"],"confirm":True,"tokens":[first],"target_id":"fictional-phd-1","criteria":[]})
    def test_tampered_chunk_rejected(self):
        token=self.retrieve()
        with self.w.session(self.sid) as store:
            _,state=store.current()
            path=Path(next(x["result"]["artifact"] for x in state["completed_tools"] if x["token"]==token))
        pack=json.loads(path.read_text(encoding="utf-8"))
        pack["academic_evidence"][0]["text"]="invented source excerpt"
        path.write_text(json.dumps(pack),encoding="utf-8")
        with self.assertRaises(ValueError):self.assess([token])
    def test_consent_model_and_search_only(self):
        self.model.selection="invented"
        with self.assertRaises(ValueError):self.plan()
        self.model.selection="retrieve-1"
        with self.assertRaises(ValueError):self.action("assistant_plan",request="Help",queries=[],confirm=False)
        bare=Workspace(Path(self.temp.name)/"bare","nordic")
        sid=bare.create_session({"confirm":True,"type":"phd","mode":"search_only","countries":["Denmark"],"topics":["CFD"]})
        self.assertFalse(bare.act({"action":"assistant_info","session":sid})["configured"])
        with self.assertRaises(ValueError):bare.act({"action":"assistant_plan","session":sid,"revision":0,"confirm":True,"request":"Plan","queries":[]})
        search=self.w.create_session({"confirm":True,"type":"phd","mode":"search_only","countries":["Denmark"],"topics":["CFD"]})
        r=self.w.act({"action":"assistant_plan","session":search,"revision":0,"confirm":True,"request":"Plan public research","queries":["CFD"],"academic_owner":self.owner})
        self.assertNotIn("candidate_db",r["result"]["selected_request"])
        self.assertNotIn("candidate_owner",r["result"]["selected_request"])
        self.assertEqual(self.model.calls[-1]["confirmed_session"]["mode"],"search_only")

if __name__=="__main__":unittest.main()
