"""Institutional disclosures. Keep the filing date and all exclusions in the local database."""
from collections import Counter,defaultdict
from datetime import date
from statistics import median
from evolution.sources import connect
from recovery.mentors import MANAGERS
from . import accounts,sources


def read_reports(db):
    for t in sources.TABLES:
        files=[str(sources.HOME/t/(d+".parquet")) for d in sources.PERIODS]
        db.read_parquet(files,union_by_name=True).create_view(t)
    db.execute(f"""create temp table chosen as select CIK::bigint id,ACCESSION_NUMBER acc,
        try_strptime(PERIODOFREPORT,'%d-%b-%Y')::date period,try_strptime(FILING_DATE,'%d-%b-%Y')::date filed,
        try_cast(TABLEENTRYTOTAL as bigint) n,try_cast(TABLEVALUETOTAL as bigint) amount,
        ISCONFIDENTIALOMITTED omitted,FILINGMANAGER_NAME manager,REPORTTYPE kind
        from submission join summarypage using(ACCESSION_NUMBER) join coverpage using(ACCESSION_NUMBER)
        where try_cast(CIK as bigint) in {tuple(MANAGERS)} and SUBMISSIONTYPE='13F-HR'""")
    lines=defaultdict(list)
    for acc,cusip,name,value,shares,ok in db.sql("""select acc,CUSIP,NAMEOFISSUER,try_cast(VALUE as bigint),
        try_cast(SSHPRNAMT as bigint),SSHPRNAMTTYPE='SH' and coalesce(trim(PUTCALL),'')=''
        from infotable join chosen on ACCESSION_NUMBER=acc order by acc,CUSIP,NAMEOFISSUER""").fetchall():
        lines[acc].append((cusip,name,value,shares,ok))
    for cik,acc,period,filed,n,total,omit,name,kind in db.sql("select * from chosen order by filed,acc").fetchall():
        if not period or not filed or filed<period:
            raise ValueError("invalid filing dates "+acc)
        details=lines[acc]
        reason=None
        if kind not in ("13F HOLDINGS REPORT","13F COMBINATION REPORT"):
            reason="report_type"
        elif n!=len(details) or any(r[2] is None or r[2]<0 for r in details):
            reason="lines"
        elif sum(r[2] for r in details)!=total:
            reason="total"
        names={}
        values=Counter()
        qty=Counter()
        for c,issuer,v,q,ok in details:
            if reason or not ok or not v or not q or q<=0 or not c:
                continue
            names.setdefault(c,issuer)
            values[c]+=v
            qty[c]+=q
        denom=sum(values.values())
        longs=[dict(cusip=c,name=names[c],weight=values[c]/denom,shares=qty[c])
               for c in sorted(values,key=lambda c:(-values[c],c))]
        if not longs and not reason:
            reason="empty"
        yield dict(id=cik,manager=name,period=str(period),day=str(filed),acc=acc,omitted=omit or "unknown",
                   lag=(filed-period).days,reason=reason,longs=longs,top5=sum(r["weight"] for r in longs[:5]))


def adjacent(a,b):
    x,y=(date.fromisoformat(r["period"]) for r in (a,b))
    return (y.year-x.year)*12+y.month-x.month==3 and a["day"]<b["day"]


def links(reports,annual):
    history=defaultdict(dict)
    prev={}
    seen=set()
    i=0
    for r in reports:
        while i<len(annual) and annual[i]["day"]<r["day"]:
            a=annual[i]
            history[a["name"]][a["id"]]=a
            i+=1
        r.update(mass=0.,sectors={},shift=None,added=None,removed=None,
                 retained=None,eligible=False,increase={},core={})
        if r["reason"]:
            continue
        key=r["id"],r["period"]
        if key in seen:
            r["reason"]="duplicate"
            continue
        seen.add(key)
        for h in r["longs"]:
            name=accounts.normal(h["name"])
            candidates=history.get(name,{}) if name else {}
            if len(candidates)!=1:
                continue
            match=next(iter(candidates.values()))
            if (date.fromisoformat(r["day"])-date.fromisoformat(match["day"])).days>480:
                continue
            s=match["sector"]
            h.update(sector=s,issuer=match["id"],matched=match["acc"])
            r["sectors"][s]=r["sectors"].get(s,0.)+h["weight"]
        r["mass"]=sum(r["sectors"].values())
        r["eligible"]=r["omitted"]=="N" and r["lag"]<=90 and r["mass"]>=.15
        prior=prev.get(r["id"])
        if prior and adjacent(prior,r) and prior["omitted"]==r["omitted"]=="N":
            x={h["cusip"]:h["weight"] for h in prior["longs"]}
            y={h["cusip"]:h["weight"] for h in r["longs"]}
            r.update(shift=1-sum(min(x.get(k,0.),v) for k,v in y.items()),
                     added=len(y.keys()-x.keys()),removed=len(x.keys()-y.keys()),retained=len(x.keys()&y.keys()))
            if prior["eligible"] and r["eligible"]:
                for h in r["longs"]:
                    if "sector" not in h:
                        continue
                    s=h["sector"]
                    old=x.get(h["cusip"],0.)
                    for k,v in (("core",min(h["weight"],old)),("increase",max(0.,h["weight"]-old))):
                        r[k][s]=r[k].get(s,0.)+v
        if not prior or r["period"]>prior["period"]:
            prev[r["id"]]=r
    return reports


def summary(reports):
    stats=[]
    for cik,name in MANAGERS.items():
        group=[r for r in reports if r["id"]==cik and not r["reason"]]
        pairs=[r["shift"] for r in group if r["shift"] is not None]
        if not group:
            continue
        stats.append(dict(manager=name,cik=cik,first=min(r["period"] for r in group),
                     last=max(r["period"] for r in group),
                     valid=len(group),eligible=sum(r["eligible"] for r in group),
                     top5=median(r["top5"] for r in group),lag=median(r["lag"] for r in group),
                     pairs=len(pairs),shift=median(pairs) if pairs else None,
                     matched=median(r["mass"] for r in group)))
    return stats


def build(verify=False):
    raw=sources.archive()
    annual,key=accounts.load("annual")
    with connect() as db:
        reports=links(list(read_reports(db)),annual)
    print(Counter(r["reason"] or r["omitted"] for r in reports))
    print([(x["manager"],x["valid"],x["eligible"]) for x in summary(reports)])
    return accounts.cache("managers",reports,dict(annual=key,archive=raw),verify)
