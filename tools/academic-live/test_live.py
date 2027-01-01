"""Offline connector tests; mocked transport, fictional leads, no network."""
import copy
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import live
import rag

TODAY=date.today().isoformat()
HTML=b'''<html><title>Fictional vacancies</title><script type="application/ld+json">
{"@type":"JobPosting","title":"Fictional PhD in CFD","url":"https://example.org/phd","validThrough":"2099-12-01"}
</script><a href="/phd">PhD position</a><a href="/staff">Research staff</a></html>'''
FEED=b'''<rss><channel><item><title>Fictional PhD</title><link>https://example.org/phd</link></item></channel></rss>'''
class FakeClient:
    def __init__(self):self.calls=[]
    def api(self,url,headers=None):
        self.calls.append((url,headers))
        if "crossref" in url:
            data={"message":{"items":[{"DOI":"10.1234/fictional","title":["CFD study"],"author":[{"given":"Alex","family":"Example"}]}]}}
        else:
            data={"results":[{"doi":"https://doi.org/10.1234/fictional","display_name":"CFD study","authorships":[]}]}
        return json.dumps(data).encode(),"application/json"
    def website(self,url):
        self.calls.append((url,None))
        return (FEED,"application/rss+xml") if "feed" in url else (HTML,"text/html")

class LiveTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.references=self.root/"references";self.references.mkdir()
        (self.references/"search-sources.md").write_text("| EURAXESS | https://euraxess.ec.europa.eu/jobs/search | Leads |\n",encoding="utf-8")
        (self.references/"nordic-institution-portals.csv").write_text(
            "country,institution,website_url,vacancy_url\nDenmark,Example University,https://example.org,https://example.org/jobs\nSweden,Other University,https://other.example,https://other.example/jobs\n",encoding="utf-8")
    def plan(self,kind="phd"):
        return live.make_plan({"type":kind,"countries":["Denmark"],"public_topics":["CFD heat transfer"],
                               "include_publications":True,"authorized_endpoints":[{"country":"Denmark","name":"Example public feed","url":"https://example.org/feed"}]},
                               "nordic",self.references)
    def test_inventory_and_languages_all_types(self):
        for kind in live.SKILLS:
            plan=self.plan(kind)
            self.assertTrue(all(x["country"]=="Denmark" for x in plan["tasks"]))
            inst=next(x for x in plan["tasks"] if x["category"]=="institution")
            self.assertIn(live.LOCAL["Denmark"][kind],inst["local_query"])
            self.assertEqual(inst["url"],"https://example.org/jobs" if kind in {"phd","postdoc"} else "https://example.org/")
            self.assertEqual(inst["status"],"unsearched")
        with self.assertRaises(ValueError):live.make_plan({"type":"phd","countries":["Germany"],"public_topics":["CFD"]},"nordic",self.references)
        with self.assertRaises(ValueError):live.make_plan({"type":"phd","countries":["Denmark"],"public_topics":["private@example.org"]},"nordic",self.references)
    def test_api_dedup_and_no_credentials(self):
        plan=self.plan();requests=[{"task_id":x["id"],"adapter":x["adapter"],"permission_confirmed":True} for x in plan["tasks"] if x["category"]=="publication"]
        client=FakeClient()
        with patch.dict("os.environ",{"OPENALEX_API_KEY":"fake-token"}):
            result=live.run(plan,requests,client)
        self.assertEqual(len(result["leads"]),1)
        self.assertEqual(len(result["leads"][0]["observations"]),2)
        self.assertEqual(result["verified_count"],0)
        self.assertFalse(result["complete"])
        self.assertNotIn("fake-token",json.dumps(result))
        self.assertIn("institutions.country_code",client.calls[1][0])
        self.assertEqual(client.calls[1][1]["Authorization"],"Bearer fake-token")
    def test_html_feed_dedup_and_manual_platform(self):
        p=self.plan()
        req=[{"task_id":x["id"],"adapter":"official_page" if x["category"]=="institution" else "public_feed",
              "permission_confirmed":True} for x in p["tasks"] if x["category"] in {"institution","operator_authorized"}]
        r=live.run(p,req,FakeClient())
        vacancy=next(x for x in r["leads"] if x["url"]=="https://example.org/phd")
        self.assertEqual(vacancy["status"],"unverified_lead")
        self.assertGreaterEqual(len(vacancy["observations"]),2)
        self.assertFalse(r["complete"])
        platform=next(x for x in p["tasks"] if x["category"]=="platform")
        with self.assertRaises(ValueError):live.run(p,[{"task_id":platform["id"],"adapter":"official_page","permission_confirmed":True}],FakeClient())
        with self.assertRaises(ValueError):live.run(p,[{"task_id":platform["id"],"adapter":"manual","permission_confirmed":False}],FakeClient())
    def test_public_url_dns_and_robots(self):
        for value in ("http://example.org","https://127.0.0.1","https://localhost","https://user:pass@example.org","https://example.org/?token=private"):
            with self.assertRaises(ValueError):live.safe_url(value)
        with patch("socket.getaddrinfo",return_value=[(None,None,None,None,("10.0.0.1",443))]):
            with self.assertRaises(ValueError):live.public_dns("example.org")
        client=live.Client()
        with patch.object(client,"_get",return_value=(b"User-agent: *\nDisallow: /jobs\n","text/plain")) as call:
            with self.assertRaisesRegex(live.FetchFailure,"robots_disallowed"):client.website("https://example.org/jobs")
            self.assertEqual(call.call_count,1)
    def test_blocked_partial(self):
        p=self.plan()
        t=next(x for x in p["tasks"] if x["category"]=="institution")
        client=FakeClient()
        with patch.object(client,"website",side_effect=live.FetchFailure("http_429")):
            r=live.run(p,[{"task_id":t["id"],"adapter":"official_page","permission_confirmed":True}],client)
        self.assertEqual(r["events"][0]["status"],"inaccessible")
        self.assertFalse(r["complete"])
        self.assertEqual(r["verified_count"],0)
    def test_review_handoff_and_rag(self):
        p=self.plan()
        t=next(x for x in p["tasks"] if x["category"]=="institution")
        bundle=live.run(p,[{"task_id":t["id"],"adapter":"official_page","permission_confirmed":True}],FakeClient())
        lead=next(x for x in bundle["leads"] if x["url"]=="https://example.org/phd")
        s={"schema_version":3,"type":"phd","mode":"search_only","scope":{"countries":["Denmark"]},
           "target":1,"verified_on":TODAY,"complete":False,"records":[
           {"id":"demo","type":"phd","title":"Fictional CFD PhD","institution":"Example University","country":"Denmark",
            "official_url":lead["url"],"verified_on":TODAY,"status":"open","sources":[lead["url"]],
            "assessments":[{"schema_version":2,"id":"demo","type":"phd","mode":"search_only","verified":True,
                            "hard_filters_met":True,"relevant":True,"availability":"open"}]}]}
        r={"snapshot":s,"verification":[{"record_id":"demo","lead_id":lead["id"],"official_url":lead["url"],"checked_on":TODAY,
                "reviewed":True,"evidence_note":"Fictional reviewed public CFD evidence"}]}
        h=live.review_handoff(bundle,r)
        self.assertFalse(h["complete"])
        db=self.root/"academic.sqlite3"
        with rag.Index(db,"academic","demo",rag.HashingEncoder(),create=True):pass
        live.stage_rag(h,"demo",db,"demo")
        with rag.Index(db,"academic","demo",rag.HashingEncoder()) as ix:
            evidence=ix.retrieve("CFD")
            self.assertTrue(evidence)
            self.assertIn("Fictional reviewed public CFD evidence",evidence[0]["text"])
        bad=copy.deepcopy(r);bad["snapshot"]["complete"]=True
        with self.assertRaises(ValueError):live.review_handoff(bundle,bad)
        bad=copy.deepcopy(r);bad["verification"][0]["reviewed"]=False
        with self.assertRaises(ValueError):live.review_handoff(bundle,bad)
        h["verification"][0]["evidence_note"]="changed"
        with self.assertRaises(ValueError):live.stage_rag(h,"demo",db,"demo")

if __name__=="__main__":
    unittest.main()
