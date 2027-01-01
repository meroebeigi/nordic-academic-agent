"""Bounded public academic discovery. Leads never count as verified opportunities."""
from __future__ import annotations

import argparse
import csv
import hashlib
import ipaddress
import json
import os
import re
import socket
import sys
import time
from datetime import datetime, timezone, date
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urljoin, urlencode, parse_qsl
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler, Request
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tools"/"academic-discovery"))
sys.path.insert(0,str(ROOT/"tools"/"academic-rag"))
import rag
import reporting
from discovery import canonical_url, iso_date
SKILLS={"phd":"find-phd-positions","postdoc":"find-postdoc-positions","masters":"find-masters-programs","supervisor":"find-academic-supervisors"}
NORDIC={"Denmark","Sweden","Norway","Finland","Iceland"}
COUNTRY_CODES={"Denmark":"DK","Sweden":"SE","Norway":"NO","Finland":"FI","Iceland":"IS"}
LOCAL={
 "Denmark":{"phd":"ph.d.-stilling","postdoc":"postdoc stilling","masters":"kandidatuddannelse","supervisor":"forskningsgruppe"},
 "Sweden":{"phd":"doktorand","postdoc":"postdoktor","masters":"masterprogram","supervisor":"forskargrupp"},
 "Norway":{"phd":"stipendiat","postdoc":"postdoktor","masters":"masterprogram","supervisor":"forskningsgruppe"},
 "Finland":{"phd":"väitöskirjatutkija","postdoc":"tutkijatohtori","masters":"maisteriohjelma","supervisor":"tutkimusryhmä"},
 "Iceland":{"phd":"doktorsnám","postdoc":"nýdoktor","masters":"meistaranám","supervisor":"rannsóknarhópur"}}
ENGLISH={"phd":"PhD position doctoral researcher","postdoc":"postdoctoral researcher","masters":"master's degree programme","supervisor":"research group academic staff"}
USER_AGENT="NordicAcademicAgent/0.1 (supervised academic metadata discovery)"
MAX_BYTES=2_000_000
MAX_TASKS=10
MAX_LINKS=50

def stable(data):
    return json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
def digest(data):
    return hashlib.sha256(stable(data).encode()).hexdigest()
def exact(data,required,optional=()):
    if not isinstance(data,dict) or set(required)-set(data) or set(data)-set(required)-set(optional):
        raise ValueError("unexpected or missing fields")
def text(value,maxlen=250):
    if not isinstance(value,str) or not value.strip() or len(value)>maxlen:
        raise ValueError("invalid bounded text")
    return value.strip()
def date_now():
    return datetime.now(timezone.utc).isoformat()
def public_terms(value):
    text(value,300)
    # This is only a basic input check, not a PII scanner; operator confirms queries are public topics.
    if "@" in value or re.search(r"https?://|\b\d{7,}\b",value,re.I):
        raise ValueError("query must contain public research terms, not identifiers or URLs")
    return value
def safe_url(url):
    if not isinstance(url,str) or len(url)>2500 or any(c.isspace() for c in url):
        raise ValueError("invalid URL")
    p=urlsplit(url)
    if p.scheme!="https" or not p.hostname or p.username or p.password or p.port not in (None,443):
        raise ValueError("only public HTTPS URLs without authentication or custom ports")
    if any(k.lower() in {"api_key","apikey","token","access_token","auth","password","secret","signature","sig","key"} for k,_ in parse_qsl(p.query)):
        raise ValueError("URL contains credential-like query field")
    if p.hostname in {"localhost","localhost.localdomain"} or "." not in p.hostname or p.hostname.endswith((".local",".internal",".localhost")):
        raise ValueError("nonpublic host")
    try:
        ipaddress.ip_address(p.hostname)
    except ValueError:
        pass
    else:
        raise ValueError("literal IP addresses not allowed")
    return canonical_url(url)

def public_dns(host):
    addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(x[4][0]).is_global for x in addresses):
        raise ValueError("host resolves to a nonpublic network")

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class Client:
    """Trusted local operator only. No redirects, cookies, proxies, or automatic crawling."""
    def __init__(self):
        self.opener=build_opener(ProxyHandler({}),NoRedirect())
        self.last={}
        self.robots={}
    def _get(self,url,headers=None,delay=1):
        url=safe_url(url)
        host=urlsplit(url).hostname
        public_dns(host)
        wait=max(0,delay-(time.monotonic()-self.last.get(host,0)))
        if wait:time.sleep(wait)
        self.last[host]=time.monotonic()
        request=Request(url,headers={"User-Agent":USER_AGENT,"Accept":"application/json,text/html,application/rss+xml,application/atom+xml,text/xml;q=0.8,*/*;q=0.1",**(headers or {})})
        try:
            with self.opener.open(request,timeout=18) as response:
                if int(response.headers.get("Content-Length","0") or "0")>MAX_BYTES:
                    raise ValueError("response exceeds limit")
                content=response.read(MAX_BYTES+1)
                if len(content)>MAX_BYTES:raise ValueError("response exceeds limit")
                if response.headers.get("Content-Encoding","identity").lower() not in ("identity",""):
                    raise ValueError("encoded response unsupported")
                return content,response.headers.get_content_type()
        except HTTPError as exc:
            # Do not log request headers, keys or provider error response bodies.
            raise FetchFailure("http_"+str(exc.code)) from None
        except (URLError,TimeoutError,OSError) as exc:
            raise FetchFailure(type(exc).__name__) from None
    def website(self,url):
        url=safe_url(url);p=urlsplit(url);base=f"https://{p.hostname}"
        if base not in self.robots:
            robots=RobotFileParser()
            try:
                raw,_=self._get(base+"/robots.txt")
                robots.parse(raw.decode("utf-8",errors="replace").splitlines())
            except FetchFailure as exc:
                if str(exc) not in {"http_404","http_410"}:
                    raise FetchFailure("robots_unavailable") from None
                robots.parse([])
            self.robots[base]=robots
        robots=self.robots[base]
        if not robots.can_fetch(USER_AGENT,url):
            raise FetchFailure("robots_disallowed")
        delay=robots.crawl_delay(USER_AGENT) or robots.crawl_delay("*") or 1
        rate=robots.request_rate(USER_AGENT) or robots.request_rate("*")
        if rate and rate.requests:
            delay=max(delay,rate.seconds/rate.requests)
        if delay>60:raise FetchFailure("crawl_delay_exceeds_run_budget")
        return self._get(url,delay=max(1,delay))
    def api(self,url,headers=None):
        host=urlsplit(safe_url(url)).hostname
        if host not in {"api.crossref.org","api.openalex.org"}:
            raise ValueError("unapproved API host")
        return self._get(url,headers)

class FetchFailure(Exception):pass

def make_plan(brief,edition,reference_root=None):
    exact(brief,("type","countries","public_topics"),("institutions","include_publications","authorized_endpoints"))
    kind=brief["type"];countries=brief["countries"]
    if kind not in SKILLS or not isinstance(countries,list) or not countries or any(not isinstance(c,str) or not c.strip() for c in countries) or len(set(countries))!=len(countries):
        raise ValueError("explicit type and country list required")
    if edition=="nordic" and not set(countries)<=NORDIC:raise ValueError("use general edition for other countries")
    if not isinstance(brief["public_topics"],list) or not brief["public_topics"] or len(brief["public_topics"])>10:
        raise ValueError("confirm public research topics")
    if "include_publications" in brief and type(brief["include_publications"]) is not bool:raise ValueError("boolean required")
    topics=[public_terms(t) for t in brief["public_topics"]]
    query=" ".join(topics)
    public_terms(query)
    root=reference_root or ROOT/"skills"/"discovery"/SKILLS[kind]/"references"
    tasks=[]
    def add(country,name,url,category,query_text,local_query=None):
        try:url=safe_url(url)
        except ValueError:return
        ident=digest([kind,country,name,url,category])[:20]
        tasks.append({"id":ident,"country":country,"name":name,"url":url,"category":category,
                      "adapter":"manual","query":query_text,"local_query":local_query,"status":"unsearched"})
    # Existing platform references remain authoritative. Do not invent endpoints.
    for line in (root/"search-sources.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("|"):
            fields=[x.strip() for x in line.strip("|").split("|")]
            if len(fields)>=3 and fields[1].startswith("https://"):
                for country in countries:
                    if kind=="masters" and fields[0] in NORDIC|{"France"} and fields[0]!=country:continue
                    add(country,fields[0],fields[1],"platform",f"{query} {ENGLISH[kind]} {country}",
                        f"{query} {LOCAL[country][kind]}" if country in LOCAL else None)
    inventory=root/"nordic-institution-portals.csv"
    if inventory.is_file():
        with inventory.open(encoding="utf-8-sig",newline="") as file:
            for row in csv.DictReader(file):
                country=row["country"]
                if country not in countries:continue
                url=row["vacancy_url"] if kind in {"phd","postdoc"} else row["website_url"]
                if not url or not url.startswith("https://"):url=row["website_url"]
                add(country,row["institution"],url,"institution",f"{query} {ENGLISH[kind]}",
                    f"{query} {LOCAL[country][kind]}" if country in LOCAL else None)
    for row in brief.get("institutions",[]):
        safe_url(row["url"])
        exact(row,("country","name","url"))
        if row["country"] not in countries:raise ValueError("institution country not in scope")
        add(row["country"],text(row["name"]),row["url"],"institution",f"{query} {ENGLISH[kind]}")
    for row in brief.get("authorized_endpoints",[]):
        exact(row,("country","name","url"))
        if row["country"] not in countries:raise ValueError("endpoint country not in scope")
        safe_url(row["url"])
        add(row["country"],text(row["name"]),row["url"],"operator_authorized",f"{query} {ENGLISH[kind]}")
    if brief.get("include_publications",kind=="supervisor"):
        for country in countries:
            for provider,url in (("crossref","https://api.crossref.org/works"),("openalex","https://api.openalex.org/works")):
                ident=digest([provider,country,query])[:20]
                tasks.append({"id":ident,"country":country,"name":provider,"url":url,"category":"publication",
                              "adapter":provider,"query":query,"local_query":None,"status":"unsearched"})
    # Preserve a deterministic unique inventory, never label it exhaustive.
    unique={r["id"]:r for r in tasks}
    return {"schema_version":1,"type":kind,"edition":edition,"countries":countries,"public_topics":topics,
            "created_at":date_now(),"tasks":list(unique.values()),
            "limitations":["Reconcile the seed inventory with current official directories.",
                           "Manual platform and institutional routes are not automatically searched.",
                           "No candidate information is needed or permitted in this public search brief."]}

def publication_leads(provider,query,country,client,limit=10):
    public_terms(query)
    if type(limit) is not int or not 1<=limit<=25:raise ValueError("invalid result limit")
    if provider=="crossref":
        url="https://api.crossref.org/works?"+urlencode({"query.bibliographic":query,"rows":limit})
        raw,_=client.api(url)
        rows=json.loads(raw)["message"]["items"]
        result=[]
        for row in rows[:limit]:
            doi=row.get("DOI");titles=row.get("title") or []
            if not doi or not titles:continue
            authors=[{"name":" ".join(filter(None,[a.get("given"),a.get("family")])),
                      "affiliations":[x.get("name") for x in a.get("affiliation",[]) if x.get("name")]} for a in row.get("author",[])[:25]]
            result.append({"kind":"publication","title":titles[0],"url":"https://doi.org/"+doi,
                           "doi":doi,"metadata":{"authors":authors,"published":row.get("published",{}).get("date-parts"),
                           "country_filter_applied":False}})
        return result,url
    if provider=="openalex":
        params={"search":query,"per_page":limit,"select":"id,doi,display_name,publication_year,authorships"}
        if country in COUNTRY_CODES:params["filter"]="institutions.country_code:"+COUNTRY_CODES[country].lower()
        url="https://api.openalex.org/works?"+urlencode(params)
        key=os.environ.get("OPENALEX_API_KEY")
        raw,_=client.api(url,{"Authorization":"Bearer "+key} if key else {})
        result=[]
        for row in json.loads(raw)["results"][:limit]:
            title=row.get("display_name");link=row.get("doi") or row.get("id")
            if not title or not link:continue
            authors=[{"name":a.get("author",{}).get("display_name"),
                      "institutions":[{"name":i.get("display_name"),"country_code":i.get("country_code"),"ror":i.get("ror")} for i in a.get("institutions",[])[:12]]}
                     for a in row.get("authorships",[])[:25]]
            result.append({"kind":"publication","title":title,"url":link,"doi":(row.get("doi") or "").removeprefix("https://doi.org/") or None,
                           "metadata":{"authors":authors,"publication_year":row.get("publication_year"),
                                       "country_filter_applied":"filter" in params}})
        return result,url
    raise ValueError("unsupported publication API")

class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[];self.jsonld=[];self.anchor=None;self.script=None;self.title=[];self.in_title=False
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=="script" and (attrs.get("type") or "").lower()=="application/ld+json":self.script=[]
        elif tag=="a" and attrs.get("href"):self.anchor=[attrs["href"],[]]
        elif tag=="title":self.in_title=True
    def handle_data(self,data):
        if self.script is not None:self.script.append(data)
        if self.anchor is not None:self.anchor[1].append(data)
        if self.in_title:self.title.append(data)
    def handle_endtag(self,tag):
        if tag=="script" and self.script is not None:
            self.jsonld.append("".join(self.script));self.script=None
        elif tag=="a" and self.anchor is not None:
            if len(self.links)<1500:self.links.append((self.anchor[0]," ".join(self.anchor[1]).strip()))
            self.anchor=None
        elif tag=="title":self.in_title=False

def graph(value):
    if isinstance(value,list):
        for x in value:yield from graph(x)
    elif isinstance(value,dict):
        yield value
        if "@graph" in value:yield from graph(value["@graph"])

def parse_page(raw,url,kind,local_query):
    page=Page();page.feed(raw.decode("utf-8",errors="replace"))
    accepted={"phd":{"JobPosting"},"postdoc":{"JobPosting"},"masters":{"Course","EducationalOccupationalProgram"},
              "supervisor":{"Person","ResearchProject"}}[kind]
    leads=[]
    for block in page.jsonld[:50]:
        try:obj=json.loads(block)
        except (ValueError,RecursionError):continue
        for row in graph(obj):
            types=row.get("@type",[]);types=[types] if isinstance(types,str) else types
            if not isinstance(types,list) or not accepted.intersection(x.rsplit("/",1)[-1] for x in types if isinstance(x,str)):continue
            title=row.get("title") or row.get("name")
            if not isinstance(title,str) or not title.strip():continue
            link=row.get("url") or url
            if not isinstance(link,str):link=url
            # Structured metadata is a lead only: no inferred open status or eligibility.
            leads.append({"kind":kind,"title":title[:300],"url":urljoin(url,link),"doi":None,
                          "metadata":{"schema_types":[x for x in types if isinstance(x,str)],"date_posted":row.get("datePosted"),
                                      "valid_through":row.get("validThrough"),"start_date":row.get("startDate"),
                                      "origin":"json_ld"}})
    keywords=set(re.findall(r"[^\W_]+",local_query.casefold()))|{"phd","postdoc","doctoral","doktorand","stipendiat","master","research","forskningsgruppe","programme","program","position","vacancy","career","job","staff","faculty"}
    for href,label in page.links:
        if len(leads)>=MAX_LINKS:break
        if not label or not set(re.findall(r"[^\W_]+",label.casefold()))&keywords:continue
        link=urljoin(url,href)
        try:link=safe_url(link)
        except ValueError:continue
        leads.append({"kind":kind,"title":label[:300],"url":link,"doi":None,"metadata":{"origin":"listing_link"}})
    if not leads and page.title:
        leads.append({"kind":kind,"title":" ".join(page.title).strip()[:300],"url":url,"doi":None,
                      "metadata":{"origin":"page_title_only"}})
    return leads[:MAX_LINKS]

def parse_feed(raw,url,kind):
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():raise ValueError("unsupported XML declaration")
    root=ElementTree.fromstring(raw);result=[]
    for item in root.iter():
        if item.tag.rsplit("}",1)[-1] not in {"item","entry"}:continue
        def content(key):
            return next((x.text for x in item if x.tag.rsplit("}",1)[-1]==key and x.text),None)
        title=content("title")
        link=next((x.get("href") or x.text for x in item if x.tag.rsplit("}",1)[-1]=="link" and x.get("rel","alternate")=="alternate"),None)
        if title and link:
            result.append({"kind":kind,"title":title[:300],"url":urljoin(url,link),"doi":None,
                           "metadata":{"origin":"public_feed","published":content("pubDate") or content("published") or content("updated")}})
        if len(result)>=MAX_LINKS:break
    return result

def validated_lead(item,origin):
    url=safe_url(item["url"]);title=text(item["title"],350)
    doi=item.get("doi");doi=doi.strip().casefold() if isinstance(doi,str) and doi.strip() else None
    if doi and (not doi.startswith("10.") or "/" not in doi or len(doi)>300 or any(c.isspace() for c in doi)):doi=None
    key=doi if item["kind"]=="publication" and doi else url
    ident=digest([item["kind"],key])
    return {"id":ident,"kind":item["kind"],"title":title,"url":url,"doi":doi,
            "status":"unverified_lead","observations":[{"source":origin,"metadata":item["metadata"]}]}

def run(plan,requests,client):
    if plan.get("schema_version")!=1 or plan.get("type") not in SKILLS:raise ValueError("invalid source plan")
    if not isinstance(requests,list) or not 1<=len(requests)<=MAX_TASKS:raise ValueError("choose one to ten explicitly approved tasks")
    by_id={x["id"]:x for x in plan["tasks"]}
    leads={};events=[];seen=set()
    for request in requests:
        exact(request,("task_id","adapter","permission_confirmed"),("limit",))
        if request["permission_confirmed"] is not True:raise ValueError("confirm permission for public endpoint")
        ident=request["task_id"]
        if ident not in by_id or ident in seen:raise ValueError("unknown or repeated task")
        seen.add(ident);task=by_id[ident];adapter=request["adapter"]
        if task["country"] not in plan["countries"]:raise ValueError("task country outside scope")
        if task["adapter"] in {"crossref","openalex"}:
            if adapter!=task["adapter"]:raise ValueError("API task adapter mismatch")
        elif adapter not in {"official_page","public_feed","manual"} or task["adapter"]!="manual":
            raise ValueError("invalid task adapter")
        if adapter in {"official_page","public_feed"} and task["category"] not in {"institution","operator_authorized"}:
            raise ValueError("platform routes require manual browsing unless explicitly added as an authorized endpoint")
        origin={"task_id":ident,"country":task["country"],"name":task["name"],"url":safe_url(task["url"]),
                "adapter":adapter,"retrieved_at":date_now()}
        event={**origin,"status":"unsearched","lead_count":0,"reason":None}
        if adapter=="manual":
            event["reason"]="manual search or authorization required";events.append(event);continue
        try:
            if adapter in {"openalex","crossref"}:
                rows,actual=publication_leads(adapter,task["query"],task["country"],client,request.get("limit",10))
                origin["url"]=actual;event["url"]=actual
            else:
                raw,mime=client.website(origin["url"])
                if adapter=="official_page":
                    if mime not in {"text/html","application/xhtml+xml"}:raise FetchFailure("unexpected_content_type")
                    rows=parse_page(raw,origin["url"],plan["type"],task.get("local_query") or task["query"])
                else:rows=parse_feed(raw,origin["url"],plan["type"])
            for row in rows:
                try:lead=validated_lead(row,dict(origin))
                except (ValueError,TypeError):continue
                if lead["id"] in leads:leads[lead["id"]]["observations"].extend(lead["observations"])
                else:leads[lead["id"]]=lead
                event["lead_count"]+=1
            event["status"]="attempted_unverified"
            event["reason"]="bounded retrieval only; manually verify original sources and coverage"
        except (FetchFailure,ValueError,KeyError,TypeError,OSError,ElementTree.ParseError,RecursionError) as exc:
            event["status"]="inaccessible";event["reason"]=str(exc) if isinstance(exc,FetchFailure) else type(exc).__name__
        events.append(event)
    return {"schema_version":1,"type":plan["type"],"countries":plan["countries"],"plan_digest":digest(plan),
            "complete":False,"verified_count":0,"created_at":date_now(),"events":events,"leads":list(leads.values()),
            "unsearched_task_ids":[x["id"] for x in plan["tasks"] if x["id"] not in seen],
            "limitations":["All results are unverified leads, including publications and structured metadata.",
                           "Publications do not establish current vacancy, supervisor authority, recruitment or eligibility.",
                           "Missing results or blocked pages do not establish no opportunities."]}
 
def review_handoff(bundle,review):
    """Bind explicitly reviewed official records to observed leads; no automatic verification."""
    exact(review,("snapshot","verification"))
    snapshot=review["snapshot"]
    if not isinstance(snapshot,dict) or snapshot.get("type")!=bundle.get("type") or set(snapshot.get("scope",{}).get("countries",[]))!=set(bundle["countries"]):
        raise ValueError("reviewed snapshot scope differs from lead bundle")
    if snapshot.get("complete") is not False:
        raise ValueError("bounded connector run must remain partial; use separate comprehensive coverage review")
    leads={x["id"]:x for x in bundle["leads"]};records={x["id"]:x for x in snapshot["records"]}
    if not isinstance(review["verification"],list):raise ValueError("verification rows required")
    verified={}
    for row in review["verification"]:
        exact(row,("record_id","lead_id","official_url","checked_on","reviewed","evidence_note"))
        ident=row["record_id"];lead=leads.get(row["lead_id"])
        if ident not in records or ident in verified or not lead or lead["kind"]!=snapshot["type"] or row["reviewed"] is not True:
            raise ValueError("explicit review of a matching discovery lead required")
        record=records[ident]
        if safe_url(row["official_url"])!=safe_url(record["official_url"]) or row["checked_on"]!=record["verified_on"]:
            raise ValueError("verification source/date must match record")
        iso_date(row["checked_on"],"checked_on")
        if row["checked_on"]!=snapshot["verified_on"]:raise ValueError("review on snapshot date required")
        text(row["evidence_note"],2000)
        verified[ident]=row
    if set(verified)!=set(records):raise ValueError("each reviewed record requires source evidence")
    reporting.build(snapshot)
    result={"snapshot":snapshot,"verification":list(verified.values()),"lead_bundle_digest":digest(bundle),
            "review_status":"operator_attested","complete":False}
    result["handoff_digest"]=digest(result)
    return result

def stage_rag(handoff,ident,db,owner):
    if handoff.get("handoff_digest")!=digest({k:v for k,v in handoff.items() if k!="handoff_digest"}):
        raise ValueError("reviewed handoff changed")
    reporting.build(handoff["snapshot"])
    rows={r["id"]:r for r in handoff["snapshot"]["records"]}
    attest={x["record_id"]:x for x in handoff["verification"]}
    if handoff.get("review_status")!="operator_attested" or ident not in rows or ident not in attest:
        raise ValueError("select an explicitly reviewed record")
    row=rows[ident];note=attest[ident]
    # Only public factual fields, never candidate scoring or notes.
    kind={"phd":"vacancy","postdoc":"vacancy","masters":"programme","supervisor":"supervisor"}[row["type"]]
    content={"title":row["title"],"institution":row["institution"],"country":row["country"],
             "official_url":row["official_url"],"checked_on":row["verified_on"],"published_status":row["status"],
             "reviewed_public_evidence":note["evidence_note"]}
    import tempfile
    with tempfile.TemporaryDirectory(dir=rag.external(db).parent) as tmp:
        path=Path(tmp)/"source.txt";path.write_text(json.dumps(content,ensure_ascii=False,indent=2),encoding="utf-8")
        with rag.Index(db,"academic",owner,rag.HashingEncoder(),writable=True) as index:
            return index.ingest(path,{"id":"reviewed-"+digest([row["type"],ident])[:24],"label":row["title"][:250],
                          "kind":kind,"url":row["official_url"],"checked_on":row["verified_on"]})

def load(path):
    p=Path(path)
    if p.stat().st_size>30_000_000:raise ValueError("input exceeds limit")
    return json.loads(p.read_text(encoding="utf-8-sig"))
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("plan");p.add_argument("--brief",required=True);p.add_argument("--output",required=True)
    p=sub.add_parser("run");p.add_argument("--plan",required=True);p.add_argument("--requests",required=True);p.add_argument("--output",required=True);p.add_argument("--confirm-public-network",action="store_true",required=True)
    p=sub.add_parser("review");p.add_argument("--bundle",required=True);p.add_argument("--review",required=True);p.add_argument("--output",required=True);p.add_argument("--confirm-reviewed",action="store_true",required=True)
    p=sub.add_parser("ingest");p.add_argument("--handoff",required=True);p.add_argument("--record-id",required=True);p.add_argument("--db",required=True);p.add_argument("--owner",required=True);p.add_argument("--confirm-public-evidence",action="store_true",required=True)
    args=parser.parse_args()
    if args.command=="ingest":
        r=stage_rag(load(args.handoff),args.record_id,args.db,args.owner);print(f"Indexed {r['chunks']} reviewed public chunks.");return
    output=rag.external(args.output)
    if output.exists():raise FileExistsError("choose a new output file")
    edition=load(ROOT/"agent"/"edition.json")["edition"]
    if args.command=="plan":result=make_plan(load(args.brief),edition)
    elif args.command=="run":
        plan=load(args.plan)
        if plan.get("edition")!=edition or (edition=="nordic" and not set(plan.get("countries",[]))<=NORDIC):raise ValueError("edition/scope mismatch")
        result=run(plan,load(args.requests),Client())
    else:result=review_handoff(load(args.bundle),load(args.review))
    rag.write_pack(output,result)
    print("Saved private discovery artifact; live coverage remains partial.")

if __name__=="__main__":
    main()
