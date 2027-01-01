import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"agent"))
from stage_gate import plan

class StageGateTest(unittest.TestCase):
    def test_selection_and_route(self):
        state=dict(schema_version=1,type="phd",brief_confirmed=True,discovery_reviewed=True)
        self.assertEqual(plan(state)["stage"],"selection")
        state.update(selected_ids=["A"],candidate_evidence_ready=True,records=[dict(
            id="A",delivery="shortlist",reverified=True,availability="open",eligibility="eligible",
            assistance_policy="permitted",cv_complete=True,document_type="motivation_letter")])
        self.assertEqual(plan(state)["targets"][0]["stage"],"candidate_approval")
        state["records"][0]["narrative_approved"]=True
        self.assertEqual(plan(state)["targets"][0]["stage"],"draft_motivation_letter")
        state["records"][0]["document_type"]="statement_of_purpose"
        self.assertEqual(plan(state)["targets"][0]["stage"],"blocked")
        self.assertFalse(plan(state)["send_allowed"])
        self.assertFalse(plan(state)["submit_allowed"])
    def test_policy_and_conditional(self):
        state=dict(schema_version=1,type="masters",brief_confirmed=True,discovery_reviewed=True,
            candidate_evidence_ready=True,selected_ids=["A"],records=[dict(
                id="A",delivery="conditional",reverified=True,availability="open",eligibility="unknown",
                cv_complete=True,document_type="none",qa_complete=True)])
        self.assertEqual(plan(state)["targets"][0]["stage"],"blocked")
        state["records"][0]["assistance_policy"]="permitted"
        self.assertEqual(plan(state)["targets"][0]["stage"],"blocked")
    def test_supervisor_role(self):
        state=dict(schema_version=1,type="supervisor",brief_confirmed=True,discovery_reviewed=True,
            candidate_evidence_ready=True,selected_ids=["A"],records=[dict(id="A",delivery="shortlist",
            role="postdoc",reverified=True,contact_allowed=True,inquiry_confirmed=True)])
        self.assertEqual(plan(state)["targets"][0]["stage"],"blocked")
        state["records"][0]["role"]="phd"
        self.assertEqual(plan(state)["targets"][0]["stage"],"draft_outreach")
    def test_unknown_selection(self):
        state=dict(schema_version=1,type="phd",brief_confirmed=True,discovery_reviewed=True,selected_ids=["X"])
        with self.assertRaises(ValueError): plan(state)

if __name__=="__main__": unittest.main()
