"""Offline tests for recurring public leads, status persistence and scheduling isolation."""
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch
from app import Workspace
from monitor import Monitor
import live

class FakeClient:
    def website(self,url):
        return b'<html><a href="/phd/one">PhD energy research</a></html>',"text/html"

class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.w=Workspace(Path(self.temp.name)/"workspace","nordic")
        self.time=datetime(2027,1,1,tzinfo=timezone.utc)
        self.m=Monitor(self.w.path("monitor.sqlite3"),"nordic",FakeClient,lambda:self.time)
        self.brief={"type":"phd","countries":["Denmark"],"public_topics":["energy"],
                    "authorized_endpoints":[{"country":"Denmark","name":"Example public source","url":"https://example.org/vacancies"}]}
        plan=live.make_plan(self.brief,"nordic")
        self.request={"task_id":next(t["id"] for t in plan["tasks"] if t["category"]=="operator_authorized"),"adapter":"official_page","permission_confirmed":True}
    def configure(self,enabled=True):
        return self.m.configure(self.brief,[self.request],7,enabled)
    def test_schedule_dedup_persistence(self):
        job=self.configure()
        first=self.m.run()
        self.assertTrue(first)
        self.assertEqual(len(self.m.result(first)["new_ids"]),1)
        self.assertIsNone(self.m.run())
        self.time+=timedelta(days=7)
        second=self.m.run()
        self.assertEqual(self.m.result(second)["new_ids"],[])
        self.assertEqual(self.m.result(second)["bundle"]["verified_count"],0)
        self.assertFalse(self.m.result(second)["bundle"]["complete"])
        reopened=Monitor(self.w.path("monitor.sqlite3"),"nordic",FakeClient,lambda:self.time)
        self.assertEqual(len(reopened.list()["runs"]),2)
        reopened.set_enabled(job,False)
        self.time+=timedelta(days=7)
        self.assertIsNone(reopened.run())
    def test_manual_and_permission(self):
        with self.assertRaises(ValueError):self.m.configure(self.brief,[{**self.request,"permission_confirmed":False}],7,True)
        with self.assertRaises(ValueError):self.m.configure(self.brief,[self.request,self.request],7,True)
        with self.assertRaises(ValueError):self.m.configure({**self.brief,"public_topics":["private@example.org"]},[self.request],7,True)
        job=self.configure(False)
        self.assertIsNone(self.m.run())
        self.assertTrue(self.m.run(job))
        self.assertFalse(self.m.list()["jobs"][0]["enabled"])
    def test_run_failure_pauses_and_recovery(self):
        job=self.configure()
        with patch("live.run",side_effect=RuntimeError("test failure")):
            with self.assertRaises(RuntimeError):self.m.run(job)
        self.assertFalse(self.m.list()["jobs"][0]["enabled"])
        with self.m.db() as db:
            db.execute("UPDATE jobs SET running='old' WHERE id=?",(job,))
            db.execute("INSERT INTO runs VALUES ('old',?,'2027-01-01',NULL,'running',NULL)",(job,))
        with self.assertRaises(ValueError):self.m.run(job)
        self.m.recover(job)
        self.assertIsNone(self.m.list()["jobs"][0]["running"])
        self.assertEqual(self.m.list()["runs"][0]["state"],"interrupted")
    def test_inaccessible_sources_pause(self):
        job=self.configure()
        class Blocked:
            def website(self,url):raise live.FetchFailure("robots_disallowed")
        self.m.client_factory=Blocked
        rid=self.m.run(job)
        self.assertEqual(self.m.result(rid)["bundle"]["events"][0]["status"],"inaccessible")
        self.assertFalse(self.m.list()["jobs"][0]["enabled"])
    def test_tracking_separation_and_deadline(self):
        rows=[{"id":"a","deadline":"2027-01-04","delivery":"shortlist"},{"id":"b","deadline":None,"delivery":"conditional"},{"id":"c","delivery":"reference"}]
        self.assertEqual(self.m.tracking("session1",rows)[0]["alert"],"Due within 3 days")
        self.m.track("session1","a","submitted",rows)
        self.assertEqual(self.m.tracking("session1",rows)[0]["application_stage"],"submitted")
        self.assertEqual(self.m.tracking("session2",rows)[0]["application_stage"],"not_started")
        self.assertEqual(len(self.m.tracking("session1",rows)),2)
        with self.assertRaises(ValueError):self.m.track("session1","c","submitted",rows)
        d=self.w.create_demo("phd");sid=d["session"];v=self.w.view(sid)
        row=next(r for r in v["rows"] if r["delivery"]!="reference")
        updated=self.w.act({"action":"tracking_update","session":sid,"revision":v["status"]["revision"],"record":row["id"],"stage":"preparing","confirm":True})
        self.assertEqual(next(r for r in updated if r["id"]==row["id"])["application_stage"],"preparing")
        self.assertEqual(self.w.view(sid)["status"]["revision"],v["status"]["revision"])

if __name__=="__main__":unittest.main()
