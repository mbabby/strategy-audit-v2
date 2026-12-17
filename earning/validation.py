"""Ex-post tests. Labels are never required for a portfolio decision."""
from collections import Counter,defaultdict
from datetime import date,timedelta
from statistics import fmean,median
from . import model,policy,accounts


def performance(records):
    if not records:
        return dict(n=0)
    return dict(n=len(records),issuers=len({x["cik"] for x in records}),
        mae=fmean(abs(x["pred"]-x["actual"]) for x in records),
        naive=fmean(abs(x["last"]-x["actual"]) for x in records),
        typical=fmean(abs(x["typical"]-x["actual"]) for x in records),
        bias=fmean(x["pred"]-x["actual"] for x in records),
        missed=sum(x["miss"] for x in records),
        risk=fmean(x["risk"] for x in records),frequency=fmean(x["miss"] for x in records),
        brier=fmean((x["risk"]-x["miss"])**2 for x in records))


def evaluate(months,labels):
    # One forecast per report, at first eligibility. Never forward-fill missing targets.
    seen=set()
    records=[]
    late=0
    for i,m in enumerate(months):
        for s,v in m["stocks"].items():
            k=v["acc"]
            if k in seen:
                continue
            seen.add(k)
            if k not in labels:
                continue
            target=labels[k]
            if target["filed"]<=m["signal"]:
                late+=1
                continue
            records.append(dict(round=i//12+1,cik=v["cik"],acc=k,signal=m["signal"],moat=v["moat"],
                 blocked=policy.blocked(v),pred=v["pred"]/v["assets"],last=v["flow"]/v["assets"],
                 typical=v["typical"]/v["assets"],risk=v["risk"],**target))
    groups=dict(all=records,trained=[r for r in records if r["round"]>1],
                flagged=[r for r in records if r["blocked"]],clear=[r for r in records if not r["blocked"]],
                strong=[r for r in records if r["moat"]>=2],weak=[r for r in records if r["moat"]<2])
    groups.update({str(y):[r for r in records if r["round"]==y] for y in range(1,11)})
    return dict(total=len(seen),already_known=late,missing=len(seen)-len(records)-late,
                metrics={k:performance(v) for k,v in groups.items()}),records


def challenges(annual,info,fits,events):
    results=[]
    for e in events:
        cutoff=str(date.fromisoformat(e["event"])-timedelta(days=180))
        last={}
        for f in annual:
            if f["filed"]>=cutoff:
                break
            if f["end"]>last.get(f["cik"],{}).get("end",""):
                last[f["cik"]]=f
        fit=next(x for x in reversed(fits) if x["cutoff"]<=cutoff)
        def record(f):
            if not f:
                return "no filing"
            x=info[f["acc"]]
            if isinstance(x,str):
                return x
            if model.gap(f["end"],cutoff)>500:
                return "stale"
            pred,risk=model.predict(fit,x)
            return dict(risk=risk,warnings=x["warnings"],flags=x["flags"],moat=x["moat"],
                        pred=pred,assets=x["assets"])
        f=last.get(e["cik"])
        x=record(f)
        r=dict(ticker=e["ticker"],event=e["event"],date=cutoff,kind=e["kind"],source=e["source"],
               filed=f["filed"] if f else None,acc=f["acc"] if f else None,model_date=fit["cutoff"])
        if isinstance(x,str):
            results.append(dict(**r,status=x))
            continue
        peers=[]
        for k,other in last.items():
            if k!=e["cik"] and other["sic"][:2]==f["sic"][:2]:
                z=record(other)
                if not isinstance(z,str):
                    peers.append((abs(z["assets"]-x["assets"]),k,policy.blocked(z)))
        near=sorted(peers)[:5]
        results.append(dict(**r,status="flag" if policy.blocked(x) else "clear",risk=x["risk"],
            warnings=x["warnings"],flags=x["flags"],moat=x["moat"],peers=len(near),
            peer_flags=sum(z for _,_,z in near)))
    return results


def report(data,events):
    annual,meta=accounts.load("annual")
    info={f["acc"]:model.features(f) for f in annual}
    labels=model.pairs(annual,info)
    results,records=evaluate(data["months"],labels)
    results.update(annual=len(annual),training_pairs=len(labels),
        fit_issuers=len({f["cik"] for f in annual if f["acc"] in labels}),
        cases=challenges(annual,info,data["fits"],events))
    return results,records
