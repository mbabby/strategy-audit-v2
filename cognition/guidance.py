"""One conservative contract: annual USD capex guidance vs reported PP&E cash purchases."""
import re
from statistics import fmean
from .archive import CAP,PLAN,digest

AMOUNT=re.compile(r"\$\s*(\d[\d,]*(?:\.\d+)?)\s*(million|billion)?"
    r"(?:\s*(?:to|through|and|[-–—])\s*\$?\s*(\d[\d,]*(?:\.\d+)?)\s*(million|billion)?)?",re.I)
EXCLUDE=re.compile(r"\b(?:excluding|excludes?|net of|at least|less than|up to|not exceed|more than|"
    r"remainder|remaining|cumulative|quarter|segment|portion|incremental|over the next|respectively|"
    r"per year|joint venture|subsidiar\w*|domestic|international|of which|reduction|decrease by|increase by|"
    r"division|exclusive of|related to (?:this|the) (?:facility|plant|project)|business unit|remediation)\b|%",re.I)


def parse(text,year):
    if not (CAP.search(text) and PLAN.search(text)) or EXCLUDE.search(text):
        return
    if set(re.findall(r"\b20\d{2}\b",text))!={str(year)}:
        return
    hits=list(AMOUNT.finditer(text))
    if len(hits)!=1 or re.search(r"\b(?:euro|yen|canadian|australian|pounds?)\b",text,re.I):
        return
    # Require the amount to qualify the capex noun phrase, not its financing or a sub-budget.
    before=text[:hits[0].start()].lower()
    cap=list(CAP.finditer(before))
    if not cap or not PLAN.search(before):
        return
    prefix=before[:cap[-1].start()].strip().split()
    if prefix and prefix[-1] not in {
            str(year),"expect","expects","estimate","estimates","anticipate","anticipates",
            "project","projects","making","incur","our","its","the","total","that","cash",
            "expected","projected","anticipated","budgeted","consolidated","annual","gross"}:
        return
    allowed=set(("for in fiscal year the of to be between range from approximate approximately "
        "are estimated is expected at will total about currently planned around budgeted projected "
        "anticipate expects we expect spend amount expenditures during and forecast "+str(year)).split())
    if set(re.findall(r"[a-z0-9]+",before[cap[-1].end():]))-allowed:
        return
    if re.search(r"\b(?:environmental|safety|financing|debt|net capital|funding|maintenance capital|"
                 r"expansion|oil and gas|lease|equipment only|regulatory|remediation)\b",before):
        return
    a,u,b,v=hits[0].groups()
    if not (v or u) or (b and not v):
        return
    def dollars(value,unit):
        return round(float(value.replace(",",""))*(1e9 if unit.lower()=="billion" else 1e6))
    low=dollars(a,u or v)
    high=dollars(b,v) if b else low
    if 1e6<=low<=high<=2e11 and high<=2*low:
        return (low,high)


def contracts(f,passages):
    due=int(f["end"][:4])+1
    plans=passages["plans"]
    valid={}
    for p in plans:
        span=parse(p["text"],due)
        if span:
            valid[span]=p
    if len(valid)!=1:
        return dict(status="conflict" if valid else "unsupported",candidates=len(plans))
    (lo,hi),p=next(iter(valid.items()))
    return dict(status="guidance",due=due,low=lo,high=hi,section=p["section"],
                evidence=digest(p),candidates=len(plans))


def settle(contract,next_filing):
    if contract["status"]!="guidance":
        return dict(status=contract["status"])
    if not next_filing or int(next_filing["end"][:4])!=contract["due"]:
        return dict(status="missing")
    v=next_filing["years"][0].get("capex")
    if v is None or v<0:
        return dict(status="missing")
    lo,hi=contract["low"],contract["high"]
    # Report literal range and +/-10% tolerance separately, including point estimates.
    return dict(status="resolved",actual=v,inside=lo<=v<=hi,near=.9*lo<=v<=1.1*hi,
                error=v/((lo+hi)/2)-1,reported=next_filing["filed"],target=next_filing["acc"])


def known(ledger,cik,day):
    hits=[x for x in ledger if x["cik"]==cik and x["status"]=="resolved" and x["reported"]<day]
    return dict(n=len(hits),near=sum(x["near"] for x in hits),
                last=max((x["reported"] for x in hits),default=None),
                bias=fmean(x["error"] for x in hits) if hits else 0.)
