"""Dashboard service and loopback HTTP security tests with fictional data."""
import base64
import http.client
import importlib.util
import json
import tempfile
import threading
import unittest
from pathlib import Path
from http.server import HTTPServer
from unittest.mock import patch
from app import Workspace,handler

class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.w=Workspace(Path(self.temp.name)/"workspace","nordic")
    def test_demo_all_types(self):
        for kind in ("phd","postdoc","masters","supervisor"):
            demo=self.w.create_demo(kind);v=self.w.view(demo["session"])
            self.assertTrue(v["brief"]["scope"]["fictional_demo"])
            self.assertEqual(len(v["rows"]),4)
            self.assertFalse(v["status"]["successful_baseline"])
            self.assertNotIn("Unrelated fictional topic",json.dumps(v["rows"]))
            self.assertEqual(v["status"]["mode"],"candidate_assessment")
        self.assertEqual(len(self.w.sessions()),4)
        self.assertEqual(len(self.w.profiles()),8)
    def test_retrieve_approval_and_download(self):
        demo=self.w.create_demo("phd");sid=demo["session"];v=self.w.view(sid)
        v=self.w.act({"action":"propose","session":sid,"revision":v["status"]["revision"],"confirm":True,
                      "tool":"retrieve","academic_owner":demo["academic_owner"],"query":"CFD"})
        token=v["pending"]["token"];rev=v["status"]["revision"]
        with self.assertRaises(ValueError):self.w.act({"action":"execute","session":sid,"revision":rev,"confirm":True,"token":token})
        v=self.w.act({"action":"approve","session":sid,"revision":rev,"confirm":True,"token":token})
        v=self.w.act({"action":"execute","session":sid,"revision":v["status"]["revision"],"confirm":True,"token":token})
        a=v["artifacts"][0]
        r=self.w.act({"action":"artifact","session":sid,"token":token,"name":a["files"][0]})
        pack=json.loads(base64.b64decode(r["base64"]))
        self.assertTrue(pack["academic_evidence"]);self.assertTrue(pack["candidate_evidence"])
        with self.assertRaises(ValueError):self.w.artifact_file(sid,token,"../secret")
    def test_scope_and_private_files(self):
        with self.assertRaises(ValueError):self.w.create_session({"confirm":True,"type":"phd","mode":"search_only","countries":["Germany"],"topics":["CFD"]})
        with self.assertRaises(ValueError):self.w.session("../outside")
        b=self.w.create_session({"confirm":True,"type":"phd","mode":"search_only","countries":["Denmark"],"topics":["CFD"]})
        with self.assertRaises(ValueError):self.w.act({"action":"propose","session":b,"revision":0,"confirm":True,"tool":"send_email"})
        with self.assertRaises(ValueError):self.w.act({"action":"create_index","confirm":False,"corpus":"candidate"})
    @unittest.skipUnless(importlib.util.find_spec("openpyxl"),"requires workbook library")
    def test_export(self):
        d=self.w.create_demo("masters");sid=d["session"];v=self.w.view(sid)
        v=self.w.act({"action":"propose","session":sid,"revision":v["status"]["revision"],"confirm":True,"tool":"report"})
        t=v["pending"]["token"]
        v=self.w.act({"action":"approve","session":sid,"revision":v["status"]["revision"],"confirm":True,"token":t})
        v=self.w.act({"action":"execute","session":sid,"revision":v["status"]["revision"],"confirm":True,"token":t})
        self.assertFalse(v["status"]["successful_baseline"])
        file=self.w.artifact_file(sid,t,"masters_discovery_report.xlsx")
        self.assertGreater(file.stat().st_size,0)
    def test_http_origin_and_token(self):
        server=HTTPServer(("127.0.0.1",0),handler(self.w,"fixture-token",0))
        port=server.server_port;server.RequestHandlerClass=handler(self.w,"fixture-token",port)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            def request(method,path,headers=None,data=None):
                connection=http.client.HTTPConnection("127.0.0.1",port,timeout=4)
                connection.request(method,path,body=data,headers=headers or {})
                response=connection.getresponse();body=response.read();result=(response.status,body,response.getheader("Content-Security-Policy"));connection.close()
                return result
            code,body,csp=request("GET","/")
            self.assertEqual(code,200);self.assertIn(b"fixture-token",body);self.assertIn("frame-ancestors",csp)
            data=json.dumps({"action":"list"})
            h={"Content-Type":"application/json","Origin":f"http://127.0.0.1:{port}","X-Local-Token":"fixture-token"}
            self.assertEqual(request("POST","/api",h,data)[0],200)
            self.assertEqual(request("POST","/api",{**h,"Origin":"https://untrusted.example"},data)[0],403)
            self.assertEqual(request("POST","/api",{**h,"X-Local-Token":"wrong"},data)[0],403)
            self.assertEqual(request("GET","/../../agent/orchestrator.py")[0],404)
        finally:server.shutdown();server.server_close();thread.join(timeout=3)

if __name__=="__main__":unittest.main()
