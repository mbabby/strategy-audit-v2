"""Return scenarios for unverified terminal proceeds."""
from compound31.study import FRICTION
from math import prod
from decision27 import DOC,connect
from compound31.market import settle,prices
from compound31.rights import RIGHTS,apply
from winner30.archive import read
from rank28.extension import snapshots
from .inputs import panel,PLAN
from .policy import target
from winner30.inputs import archive

TAPE=DOC/"v32-outcomes.json.gz"
# Terms and evidence links in docs/v32-exits.md. Stock is liquidated at event close.
# CIK, effective date, USD cash, successor security, exchange ratio
DEALS={
    "LO-201506":(1424847,"2015-06-12",50.50,"RAI-201707",.2909),
    "DTV-201507":(1465112,"2015-07-24",28.50,"T",1.892),
    "SIAL-201511":(90185,"2015-11-18",140,None,0),
    "GAS-201606":(1004155,"2016-07-01",66,None,0),
    "TE-201606":(350563,"2016-07-01",27.55,None,0),
    "RHT":(1087423,"2019-07-09",190,None,0),
    "VAR":(203527,"2021-04-15",177.50,None,0),
    "KSU":(54480,"2021-12-14",90,"CP",2.884),
    "NLSN":(1492633,"2022-10-11",28,None,0),
    "SRCL":(861878,"2024-11-04",62,None,0),
    "IPG":(51644,"2025-11-26",0,"OMC",.344),
    "SEE":(1012100,"2026-04-09",42.15,None,0)}
CANCEL={"FTR":(20520,"2021-04-30"),"WIN":(1282266,"2020-09-21")}


def payout(r,flat=False):
    if r["state"]=="unknown":
        return float(flat)
    if r["state"]=="cash":
        return 1.
    return r["gross"]*FRICTION


def patch(old,new):
    if old["state"]!="unknown" or new["state"] not in {"priced","deal","cancelled"}:
        raise ValueError("invalid terminal revision")
    old.update(new)


def quote_data(ps):
    dates={d for p in ps for t in p["outcomes"].values() for d in (p["start"],t["stop"])}
    with connect() as db:
        _,_,_,splits,raw,_=snapshots(db)
        wide,_=prices(db,dates|{"2021-12-14"})
        old={s:{d:(a,px) for d,(_,a,px,_) in q.items()} for s,q in raw.items()}
        terms={}
        for s,(i,day,cash,symbol,ratio) in DEALS.items():
            mark=0.
            if symbol=="CP":
                mark=wide[symbol][day][1]
            elif symbol:
                mark,src=db.execute("""select close,source from quotes where ticker=? and
                   date::date=?::date and volume>0 and source not like 'carried%'""",[symbol,day]).fetchone()
                if src=="yahoo":
                    mark*=prod(k for d,k in splits[symbol] if d>day)
            terms[s]=[day,round(cash+mark*ratio,6)]
    return terms,wide,old


def revised(x,start,stop,terms,wide,old):
    s=x["s"]
    i=x["cik"]
    if s in DEALS and i==DEALS[s][0] and start<terms[s][0]<=stop and x["source"]=="legacy":
        r=settle(old[s],start,stop,terms[s],[])
        if r["state"]=="deal":
            return r
    if s in CANCEL and i==CANCEL[s][0] and start<CANCEL[s][1]<=stop:
        return dict(state="cancelled",gross=0.)
    if s=="ATUS" and i==1702780 and start<"2025-11-19"<=stop:
        if wide["OPTU"][start][1]==wide[s][start][1]:
            return settle(wide["OPTU"],start,stop,None,[])
    if s=="A" and i==1090872:
        a=settle(wide[s],start,stop,None,[])
        b=settle(old[s],start,stop,None,[])
        if a["state"]==b["state"]=="priced" and abs(a["gross"]-b["gross"])<.01:
            return b


def build():
    ps=panel()
    apply(ps,read(RIGHTS))
    design=read(PLAN)
    _,fs,_=archive()
    terms,wide,old=quote_data(ps)
    changes=[]
    actual={}
    for p,r in zip(ps,design["rounds"]):
        if r["entry"]!=p["start"]:
            raise ValueError("calendar mismatch")
        for x in r["pool"]:
            actual[str(x["cik"])]=target(fs[x["cik"]],x["acc"])
        for h,t in p["outcomes"].items():
            for x in p["pool"]:
                key=str(x["cik"])
                orig=t["rows"][key]
                if orig["state"]!="unknown":
                    continue
                fix=revised(x,p["start"],t["stop"],terms,wide,old)
                if fix:
                    patch(orig,fix)
                    changes.append(dict(year=p["year"],s=x["s"],h=h,key=key,value=fix))
    return dict(terms=terms,changes=changes,actual=actual)
