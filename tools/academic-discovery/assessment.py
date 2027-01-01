"""Versioned deterministic compatibility, priority and delivery policy.

Inputs are reviewed evidence, not inferred facts. No network or personal data handling.
"""
from decimal import Decimal, ROUND_HALF_EVEN
import math

MODELS = {
    "phd": {"default": {"research":30,"academic":25,"technical":20,"experience":15,"other":10}},
    "postdoc": {"default": {"outputs":35,"research":25,"technical":20,"doctoral":10,"other":10}},
    "masters": {
        "balanced": {"academic":30,"curriculum":30,"career":20,"technical":15,"experience":5},
        "academic-focused": {"academic":45,"curriculum":25,"career":10,"technical":15,"experience":5},
        "career-transition": {"academic":20,"curriculum":25,"career":35,"technical":15,"experience":5},
        "research-oriented": {"academic":30,"curriculum":25,"career":10,"technical":15,"experience":20},
    },
    "supervisor": {
        "phd": {"topic":40,"academic":15,"methods":20,"direction":15,"experience":10},
        "postdoc": {"topic":25,"methods":20,"contributions":30,"direction":10,"independence":15},
    },
}
PRIORITIES = {
    "postdoc": {"research-first":{"match":65,"deadline":15,"funding":10,"country":5,"duration":5}},
    "masters": {
        "academic-first":{"match":60,"affordability":15,"scholarship":10,"deadline":10,"country":5},
        "balanced":{"match":45,"affordability":20,"scholarship":20,"deadline":10,"country":5},
        "funding-focused":{"match":30,"affordability":30,"scholarship":25,"deadline":10,"country":5},
    },
    "supervisor": {"research-first":{"match":65,"recruitment":10,"funding":10,"authority":10,"country":5}},
}
DEFAULTS = {"phd":"default","postdoc":"default","masters":"balanced"}
ELIGIBILITY = {"eligible","ineligible","unknown","not_assessed","conditional"}
def number(value, upper):
    if (isinstance(value,bool) or not isinstance(value,(int,float))
            or not math.isfinite(value) or not 0 <= value <= upper):
        raise ValueError(f"value must be a finite number in [0,{upper}] or null")
    return Decimal(str(value))

def display(value):
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)) if value is not None else None

def compatibility(kind, evidence, model=None):
    if kind not in MODELS:
        raise ValueError("unsupported discovery type")
    model = model or DEFAULTS.get(kind)
    if model not in MODELS[kind]:
        raise ValueError("select a valid compatibility model (supervisors require a role)")
    weights = MODELS[kind][model]
    if not isinstance(evidence,dict) or set(evidence)-set(weights):
        raise ValueError("unknown compatibility criterion")
    known = [(w,number(evidence[k],1)) for k,w in weights.items() if evidence.get(k) is not None]
    coverage = sum(w for w,_ in known)
    raw = 100*sum(Decimal(w)*v for w,v in known)/Decimal(coverage) if coverage else None
    return {"model":model,"weights":weights.copy(),"coverage":coverage,
            "score":display(raw) if coverage>=80 else None,
            "provisional_score":display(raw) if coverage<80 else None,
            "missing":[k for k in weights if evidence.get(k) is None]}, raw

def priority(kind, raw_match, values, not_applicable, model=None):
    if kind not in PRIORITIES:
        raise ValueError("priority model unavailable for this discovery type")
    model = model or ("balanced" if kind=="masters" else "research-first")
    if model not in PRIORITIES[kind]:
        raise ValueError("invalid priority model")
    weights = PRIORITIES[kind][model]
    required = {"match","authority"} if kind=="supervisor" else {"match","deadline"}
    if not isinstance(values,dict) or not isinstance(not_applicable,list):
        raise ValueError("priority values must be an object and not_applicable a list")
    if any(not isinstance(k,str) for k in not_applicable):
        raise ValueError("not_applicable entries must be strings")
    na=set(not_applicable)
    if na & required or na-set(weights) or set(values)-set(weights) or "match" in values or na & set(values):
        raise ValueError("invalid priority applicability or values; match is calculated")
    supplied = {k:number(v,100) if v is not None else None for k,v in values.items()}
    supplied["match"]=raw_match
    applicable = {k:w for k,w in weights.items() if k not in na}
    A=sum(applicable.values())
    known={k:w for k,w in applicable.items() if supplied.get(k) is not None}
    K=sum(known.values())
    raw=sum(Decimal(w)*supplied[k] for k,w in known.items())/Decimal(K) if K else None
    return {"model":model,"weights":weights.copy(),
            "effective_weights":{k:display(Decimal(100*w)/A) for k,w in applicable.items()},
            "coverage":display(Decimal(100*K)/A),"status":"complete" if K==A else "incomplete",
            "score":display(raw) if K==A else None,"provisional_score":display(raw) if K<A else None,
            "missing":[k for k in applicable if k not in known],"not_applicable":sorted(na)}

def assess(data):
    """Classify a single verified record or supervisor role under its documented policy.

    Private result: explanatory flags are retained; excluded records must never be
    included in a delivered shortlist. Supervisor role results must be deduplicated
    by researcher by the caller. No claim of independent verification is made.
    """
    if not isinstance(data,dict):
        raise ValueError("assessment must be an object")
    if type(data.get("schema_version")) is not int or data["schema_version"]!=2:
        raise ValueError("assessment schema_version must be 2")
    kind=data.get("type"); mode=data.get("mode")
    if kind not in MODELS or mode not in {"search_only","candidate_assessment"}:
        raise ValueError("invalid discovery type or mode")
    if not isinstance(data.get("id"),str) or not data["id"].strip():
        raise ValueError("stable id required")
    if any(type(data.get(k)) is not bool for k in ("verified","hard_filters_met","relevant")):
        raise ValueError("verified, hard_filters_met and relevant must be explicit booleans")
    allowed={"phd":{"open","rolling","closed","unknown"},
             "postdoc":{"open","rolling","closed","unknown"},
             "masters":{"open","rolling","upcoming","not_announced","closed","unknown"},
             "supervisor":{"current","unknown"}}[kind]
    availability=data.get("availability")
    if availability not in allowed:
        raise ValueError("invalid availability for discovery type")
    if kind=="supervisor" and data.get("model") not in MODELS[kind]:
        raise ValueError("supervisor assessment needs explicit phd or postdoc role")
    eligible=data.get("eligibility","not_assessed")
    if eligible not in ELIGIBILITY:
        raise ValueError("invalid eligibility")
    if mode=="search_only" and (any(k in data for k in ("evidence","candidate_evidence","priority","minimum_match")) or eligible!="not_assessed"):
        raise ValueError("search-only cannot include personal assessments")
    out={"schema_version":2,"id":data["id"],"type":kind,"mode":mode,
         "role":data.get("model") if kind=="supervisor" else None,
         "delivery":"excluded","counts_toward_target":False,"match":None,"priority":None}
    def finish(reason,delivery="excluded",counts=False):
        return out | {"reason":reason,"delivery":delivery,"counts_toward_target":counts}
    if not data["verified"]: return finish("unverified")
    if not data["hard_filters_met"] or not data["relevant"]: return finish("out_of_scope_or_filter_unconfirmed")
    if availability=="unknown" or (kind in {"phd","postdoc"} and availability=="closed"):
        return finish("not_verified_active")
    if mode=="search_only":
        return finish("verified_relevant", "reference" if availability=="closed" else "shortlist",
                      kind in {"phd","postdoc","supervisor"})
    if not isinstance(data.get("candidate_evidence"),str) or not data["candidate_evidence"].strip():
        raise ValueError("candidate evidence locator required")
    if "evidence" not in data: raise ValueError("explicit evidence object required")
    if eligible=="not_assessed" and kind!="supervisor":
        raise ValueError("candidate assessment requires an eligibility status")
    result, raw=compatibility(kind,data.get("evidence",{}),data.get("model"))
    out["match"]=result
    if eligible=="ineligible": return finish("ineligible")
    if kind=="phd" and eligible!="eligible": return finish("eligibility_unconfirmed")
    if result["score"] is None: return finish("insufficient_evidence")
    threshold=Decimal(60)
    if "minimum_match" in data:
        if kind!="supervisor": raise ValueError("custom minimum only supported for supervisor")
        threshold=number(data["minimum_match"],100)
        if threshold<60: raise ValueError("minimum match cannot be below 60")
    # PhD compares the displayed rounded score; the other skills compare unrounded.
    check=Decimal(str(result["score"])) if kind=="phd" else raw
    if check<threshold: return finish("below_threshold")
    if availability=="closed": return finish("closed_intake","reference")
    if kind=="supervisor" and data.get("do_not_contact") is True:
        return finish("non_actionable_reference","reference")
    conditional=kind in {"postdoc","masters"} and eligible!="eligible"
    if kind=="postdoc" and eligible=="conditional":
        raise ValueError("postdoc uses unknown for unresolved eligibility")
    if "priority" in data:
        pref=data["priority"]
        if not isinstance(pref,dict): raise ValueError("priority must be an object")
        out["priority"]=priority(kind,raw,pref.get("values",{}),pref.get("not_applicable",[]),pref.get("model"))
    return finish("conditional_eligibility" if conditional else "qualifying",
                  "conditional" if conditional else "shortlist",
                  not conditional and kind in {"phd","postdoc","supervisor"})
