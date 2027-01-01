"""Private, explicitly configured public discovery monitoring and application tracking."""
from __future__ import annotations
import json
import sqlite3
import uuid
from contextlib import contextmanager, closing
from datetime import datetime, timezone, timedelta, date

import live

INTERVALS={1,7,14,30}
STAGES=("not_started","preparing","submitted","interview","offer","rejected","withdrawn")
def now():return datetime.now(timezone.utc)
def stamp(value):return value.isoformat(timespec="seconds")
def identifier():return uuid.uuid4().hex

class Monitor:
    def __init__(self,path,edition,client_factory=live.Client,clock=now):
        self.path=path
        self.edition=edition
        self.client_factory=client_factory
        self.clock=clock
        with self.db() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, config TEXT NOT NULL,
                enabled INTEGER NOT NULL, next_due TEXT NOT NULL, running TEXT);
            CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, job TEXT NOT NULL,
                started TEXT NOT NULL, finished TEXT, state TEXT NOT NULL, result TEXT);
            CREATE TABLE IF NOT EXISTS seen(job TEXT NOT NULL, lead TEXT NOT NULL,
                first_seen TEXT NOT NULL, PRIMARY KEY(job,lead));
            CREATE TABLE IF NOT EXISTS tracking(session TEXT NOT NULL, record TEXT NOT NULL,
                stage TEXT NOT NULL, changed TEXT NOT NULL, PRIMARY KEY(session,record));
            CREATE TABLE IF NOT EXISTS tracking_history(session TEXT NOT NULL, record TEXT NOT NULL,
                stage TEXT NOT NULL, changed TEXT NOT NULL);
            """)
    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path,timeout=10)) as db:
            db.row_factory=sqlite3.Row
            with db:yield db
    def configure(self,brief,requests,interval,scheduled):
        # Rebuild plans on the server. Never accept arbitrary plans or candidate data.
        if type(interval) is not int or interval not in INTERVALS or type(scheduled) is not bool:
            raise ValueError("invalid monitoring cadence")
        plan=live.make_plan(brief,self.edition)
        if not isinstance(requests,list) or not 1<=len(requests)<=3:
            raise ValueError("approve one to three source routes")
        by_id={t["id"]:t for t in plan["tasks"]}
        used=set()
        for request in requests:
            live.exact(request,("task_id","adapter","permission_confirmed"))
            task=by_id.get(request["task_id"])
            if not task or request["task_id"] in used or request["permission_confirmed"] is not True:
                raise ValueError("each route requires distinct approval")
            adapter=request["adapter"]
            if task["adapter"] in {"crossref","openalex"}:
                if adapter!=task["adapter"]:raise ValueError("API adapter mismatch")
            elif adapter not in {"official_page","public_feed"} or task["category"] not in {"institution","operator_authorized"}:
                raise ValueError("select an authorized public endpoint, not a platform route")
            used.add(request["task_id"])
        job=identifier()
        config={"plan":plan,"requests":requests,"interval_days":interval}
        with self.db() as db:
            db.execute("INSERT INTO jobs VALUES (?,?,?,?,NULL)",(job,live.stable(config),int(scheduled),stamp(self.clock())))
        return job
    def list(self):
        with self.db() as db:
            jobs=[]
            for row in db.execute("SELECT * FROM jobs ORDER BY rowid DESC"):
                cfg=json.loads(row["config"]);p=cfg["plan"]
                approved={r["task_id"]:r["adapter"] for r in cfg["requests"]}
                jobs.append({"id":row["id"],"enabled":bool(row["enabled"]),"next_due":row["next_due"],
                             "running":row["running"],"type":p["type"],"countries":p["countries"],
                             "topics":p["public_topics"],"interval_days":cfg["interval_days"],
                             "sources":[{"name":t["name"],"url":t["url"],"country":t["country"],"adapter":approved[t["id"]]}
                                        for t in p["tasks"] if t["id"] in approved]})
            runs=[]
            for row in db.execute("SELECT id,job,started,finished,state,result FROM runs ORDER BY rowid DESC LIMIT 20"):
                result=json.loads(row["result"]) if row["result"] else None
                runs.append({**{k:row[k] for k in ("id","job","started","finished","state")},
                             "lead_count":len(result["bundle"]["leads"]) if result else 0,
                             "new_count":len(result["new_ids"]) if result else 0,
                             "inaccessible":sum(x["status"]=="inaccessible" for x in result["bundle"]["events"]) if result else 0})
            return {"jobs":jobs,"runs":runs}
    def set_enabled(self,job,enabled):
        if type(enabled) is not bool:raise ValueError("boolean required")
        with self.db() as db:
            if db.execute("UPDATE jobs SET enabled=? WHERE id=?",(int(enabled),job)).rowcount!=1:
                raise ValueError("unknown monitoring job")
    def recover(self,job):
        # Operator must confirm the earlier worker has actually stopped.
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT running FROM jobs WHERE id=?",(job,)).fetchone()
            if not row or not row["running"]:raise ValueError("no interrupted run")
            db.execute("UPDATE runs SET state='interrupted',finished=? WHERE id=? AND state='running'",(stamp(self.clock()),row["running"]))
            db.execute("UPDATE jobs SET running=NULL,enabled=0 WHERE id=?",(job,))
    def run(self,job=None):
        started=self.clock()
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if job is None:
                row=db.execute("SELECT * FROM jobs WHERE enabled=1 AND running IS NULL AND next_due<=? ORDER BY next_due,id LIMIT 1",(stamp(started),)).fetchone()
                if not row:return None
            else:
                row=db.execute("SELECT * FROM jobs WHERE id=?",(job,)).fetchone()
                if not row or row["running"]:raise ValueError("unknown or already running job")
            job=row["id"];cfg=json.loads(row["config"]);rid=identifier()
            db.execute("UPDATE jobs SET running=?,next_due=? WHERE id=?",(rid,stamp(started+timedelta(days=cfg["interval_days"])),job))
            db.execute("INSERT INTO runs VALUES (?,?,?,NULL,'running',NULL)",(rid,job,stamp(started)))
        try:
            bundle=live.run(cfg["plan"],cfg["requests"],self.client_factory())
            if bundle["verified_count"]!=0 or bundle["complete"] is not False:
                raise ValueError("monitor may only return unverified leads")
            with self.db() as db:
                db.execute("BEGIN IMMEDIATE")
                current=db.execute("SELECT running FROM jobs WHERE id=?",(job,)).fetchone()
                if not current or current["running"]!=rid:raise ValueError("run lease no longer active")
                fresh=[]
                for lead in bundle["leads"]:
                    if db.execute("INSERT OR IGNORE INTO seen VALUES (?,?,?)",(job,lead["id"],stamp(started))).rowcount:
                        fresh.append(lead["id"])
                result={"bundle":bundle,"new_ids":fresh}
                db.execute("UPDATE runs SET finished=?,state='completed',result=? WHERE id=?",(stamp(self.clock()),live.stable(result),rid))
                if bundle["events"] and all(e["status"]=="inaccessible" for e in bundle["events"]):
                    db.execute("UPDATE jobs SET running=NULL,enabled=0 WHERE id=?",(job,))
                else:
                    db.execute("UPDATE jobs SET running=NULL WHERE id=?",(job,))
        except Exception:
            with self.db() as db:
                db.execute("UPDATE runs SET finished=?,state='failed' WHERE id=? AND state='running'",(stamp(self.clock()),rid))
                db.execute("UPDATE jobs SET running=NULL,enabled=0 WHERE id=? AND running=?",(job,rid))
            raise
        return rid
    def result(self,rid):
        with self.db() as db:
            row=db.execute("SELECT result FROM runs WHERE id=? AND state='completed'",(rid,)).fetchone()
            if not row:raise ValueError("no completed result")
            return json.loads(row["result"])
    def tracking(self,session,rows):
        with self.db() as db:
            existing={r["record"]:dict(r) for r in db.execute("SELECT record,stage,changed FROM tracking WHERE session=?",(session,))}
            result=[]
            for r in rows:
                if r.get("delivery")=="reference":continue
                stage=existing.get(r["id"],{});days=None
                try:days=(date.fromisoformat(r["deadline"])-self.clock().date()).days
                except (ValueError,TypeError,KeyError):pass
                alert="Unknown deadline" if days is None else ("Past deadline" if days<0 else next((f"Due within {n} days" for n in (3,7,14,30) if days<=n),"Later"))
                result.append({**r,"application_stage":stage.get("stage","not_started"),"changed":stage.get("changed"),"days_left":days,"alert":alert})
            return result
    def track(self,session,record,stage,rows):
        if stage not in STAGES or not any(r["id"]==record and r.get("delivery")!="reference" for r in rows):
            raise ValueError("select a current reviewed opportunity and valid tracking status")
        changed=stamp(self.clock())
        with self.db() as db:
            db.execute("INSERT INTO tracking VALUES (?,?,?,?) ON CONFLICT(session,record) DO UPDATE SET stage=excluded.stage,changed=excluded.changed",(session,record,stage,changed))
            db.execute("INSERT INTO tracking_history VALUES (?,?,?,?)",(session,record,stage,changed))
