import unittest
from assessment import assess, compatibility, priority, MODELS

def sample(kind="postdoc", model=None):
    weights=MODELS[kind][model or ("balanced" if kind=="masters" else "default")]
    data=dict(schema_version=2,id="fictional-01",type=kind,mode="candidate_assessment",
              verified=True,hard_filters_met=True,relevant=True,availability="current" if kind=="supervisor" else "open",
              eligibility="eligible",candidate_evidence="private:fictional-cv",evidence=dict.fromkeys(weights,0.8))
    if model: data["model"]=model
    return data

class AssessmentTest(unittest.TestCase):
    def test_examples(self):
        p,raw=compatibility("phd",dict(research=.8,academic=1,technical=.5,experience=.7))
        self.assertEqual((p["score"],p["coverage"]),(77.22,90))
        p,raw=compatibility("postdoc",dict(outputs=.8,research=1,technical=.6,doctoral=1))
        self.assertEqual((p["score"],p["coverage"]),(83.33,90))
        p,raw=compatibility("masters",dict(academic=.8,curriculum=1,career=.6,technical=.8))
        self.assertEqual((p["score"],p["coverage"]),(82.11,95))
        p,raw=compatibility("supervisor",dict(topic=.8,academic=.6,methods=.9,direction=1),"phd")
        self.assertEqual((p["score"],p["coverage"]),(82.22,90))
        p,raw=compatibility("supervisor",dict(topic=.8,methods=.9,contributions=.7,independence=.6),"postdoc")
        self.assertEqual((p["score"],p["coverage"]),(75.56,90))
    def test_all_models_and_invalid(self):
        for kind, models in MODELS.items():
            for model, weights in models.items():
                self.assertEqual(compatibility(kind,dict.fromkeys(weights,1),model)[0]["score"],100)
                self.assertEqual(sum(weights.values()),100)
        for val in (True,-1,1.1,float("nan"),"1"):
            with self.assertRaises(ValueError): compatibility("phd",{"research":val})
        self.assertEqual(compatibility("phd",{"research":0})[0]["coverage"],30)
    def test_conditional_and_exclusions(self):
        p=sample(); p["eligibility"]="unknown"
        self.assertEqual(assess(p)["delivery"],"conditional")
        self.assertFalse(assess(p)["counts_toward_target"])
        p["eligibility"]="ineligible"
        self.assertEqual(assess(p)["delivery"],"excluded")
        p=sample("phd"); p["eligibility"]="unknown"
        self.assertEqual(assess(p)["reason"],"eligibility_unconfirmed")
        p=sample("masters"); p["availability"]="closed"
        self.assertEqual(assess(p)["delivery"],"reference")
        p=sample("supervisor","phd");p["do_not_contact"]=True
        self.assertEqual(assess(p)["delivery"],"reference")
        p=sample(); p["verified"]=False
        self.assertEqual(assess(p)["reason"],"unverified")
    def test_threshold_rounding(self):
        for kind in ("phd","postdoc","masters"):
            p=sample(kind); p["evidence"]=dict.fromkeys(p["evidence"],.59999)
            self.assertEqual(assess(p)["delivery"],"shortlist" if kind=="phd" else "excluded")
    def test_priority(self):
        p=sample();p["priority"]={"values":{"deadline":100},"not_applicable":["country","duration","funding"]}
        r=assess(p)["priority"]
        self.assertEqual((r["score"],r["coverage"],r["status"]),(83.75,100,"complete"))
        p["priority"]["not_applicable"].remove("funding")
        r=assess(p)["priority"]
        self.assertEqual((r["score"],r["provisional_score"],r["coverage"]),(None,83.75,88.89))
    def test_search_only(self):
        p=sample();p["mode"]="search_only"
        with self.assertRaises(ValueError): assess(p)
        for k in ("candidate_evidence","evidence","eligibility"): p.pop(k)
        r=assess(p)
        self.assertEqual(r["delivery"],"shortlist")
        self.assertIsNone(r["match"])

if __name__=="__main__": unittest.main()
