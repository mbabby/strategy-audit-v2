"""Ten annual decisions, six primary arms, separate leave-one-signal-out diagnostics."""
from pathlib import Path
from math import isclose,prod
from statistics import fmean
from collections import Counter
from factors.data import digest
from factors.study import seal
from foundation.catalog import lock
from foundation.ingest import market,read,save
from frontier import data,policy,evaluate
from mandate import decision,study as mandate
from recovery import risk,study as legacy
from portfolio import engine
from portfolio.report import periods
from research_export import table
from . import sources,accounts,holdings,panel,learn
from .sources import RUN

YEARS=range(2016,2026)
ARMS="ABCDEF"
REMOVE=("C","D","innovation","macro","policy")
DOC=Path(__file__).resolve().parents[1]/"docs"
GATE=dict(wins=7,drawdown=.02,tail=.002,comparisons=["A","B"],cost=10,high=20,delay=1)


def signature():
    mods=(sources,accounts,holdings,panel,learn,risk,legacy,engine,evaluate,decision)
    files=[Path(m.__file__) for m in mods]+[Path(__file__)]
    return {**mandate.signature(),**{str(p.parent.name+"/"+p.name):market.sha(p.read_bytes()) for p in files}}


def labels(p,rows,year):
    history=[]
    for current,nxt in zip(rows,rows[1:]):
        i,j=current["index"],nxt["index"]
        if p["dates"][j-1][:4]>=str(year):
            break
        gross=[c[j-1]/c[i]*od-1 for c,od in zip(p["close"][:10],p["daily"][i][2][:10])]
        history.append(dict(**current,end=p["dates"][j-1],returns=gross))
    return history[-learn.WINDOW:]


def schedules(pl,rows,series,chain,verify):
    state={}
    plans={k:{} for k in [*ARMS,*("without_"+k for k in REMOVE),"equal"]}
    by_start={r["index"]:r for r in rows}
    parents={k:[] for k in ARMS[2:]}
    records=[]
    logs=[]
    full=[]
    for y in YEARS:
        past=labels(pl.p,rows,y)
        yr=[]
        selected={}
        for k in parents:
            winners,board=learn.search(k,y,past,parents[k])
            parents[k]=winners
            selected[k]=winners
            previous=board[0]
            yr.append(dict(year=y,arm=k,start=past[0]["meta"]["date"],end=past[-1]["end"],n=len(past),
                     best=previous["hypothesis"],origin=previous["origin"],
                     score=previous["score"],candidates=learn.BUDGET,carry=sum(v["origin"]=="survivor" for v in board),
                     mutations=sum(v["origin"].startswith("mutation:") for v in board),rules=[learn.describe(r) for r in winners],
                     rejected=sum(r["score"]<=0 for r in board),positive=len(winners)))
            full.extend(dict(year=y,arm=k,rank=j+1,**r) for j,r in enumerate(board))
        key,base=decision.reference(pl,y)
        first,last=pl.span(y,y)
        for i in range(first,last):
            refresh=i in by_start
            if refresh:
                row=by_start[i]
                anchor=risk.anchor(pl,i,key,base)
                w={k:learn.combine(selected[k],row) for k in selected}
                w.update({"without_"+s:learn.combine(selected["F"],row,s) for s in REMOVE})
                w["equal"]=[1/9]*9
                logs.append(dict(**row["meta"],template=key,**{k:w[k] for k in selected}))
            x=risk.signal(pl.p,i,base)
            state,targets=risk.advance(anchor,state,x,refresh,legacy.stress(series,pl.dates,i))
            if "front" in targets:
                plans["A"][i]=targets["front"]
            if "v17" in targets:
                b=targets["v17"]
                plans["B"][i]=b
                for k,v in w.items():
                    plans[k][i]=learn.overlay(b,v)
        locked={k:{str(i):v for i,v in plan.items() if first<=i<last} for k,plan in plans.items()}
        chain=seal(RUN/f"{y}.json",dict(previous=chain,year=y,training=yr,scores=full[-4*learn.BUDGET:],
                 inputs=logs[-12:],targets=locked),verify)
        records.extend(yr)
        print(y,chain[:12],flush=True)
    table(RUN/"candidates.csv",full)
    table(RUN/"decisions.csv",logs)
    return plans,records,chain


def score(s,k):
    base=s["stats"][k]
    f=s["stats"]["F"]
    wins=sum(r>s["annual"][k][y]+1e-10 for y,r in s["annual"]["F"].items())
    gaps=[r-s["monthly"][k][m] for m,r in sorted(s["monthly"]["F"].items())]
    ci=evaluate.interval(gaps)
    checks=dict(growth=f["cagr"]>base["cagr"],years=wins>=GATE["wins"],confidence=ci["low"]>0,
                stress=f["stress"]>base["stress"],delay=f["delay"]>base["delay"],
                drawdown=f["drawdown"]<=base["drawdown"]+GATE["drawdown"],
                tail=f["tail"]<=base["tail"]+GATE["tail"])
    return dict(wins=wins,interval=ci,checks=checks,passed=all(checks.values()))


def metrics(pl,plans):
    span=pl.span(YEARS[0],YEARS[-1])
    paths={k:engine.ledger(pl.p,span,w,detail=True) for k,w in plans.items()}
    stats={}
    for k,rows in paths.items():
        m=engine.metrics(rows,paths["A"])
        m.update(stress=engine.annual(engine.ledger(pl.p,span,plans[k],bps=GATE["high"])),
                 delay=engine.annual(engine.ledger(pl.p,span,plans[k],lag=1)))
        stats[k]=m
    monthly={k:periods(rows,7) for k,rows in paths.items()}
    annual={k:periods(rows,4) for k,rows in paths.items()}
    baseline=legacy.snapshot(True)["samples"]["main"]
    for arm,ref in (("A","front"),("B","v17")):
        if any(not isclose(baseline["monthly"][ref][m],r,abs_tol=1e-10) for m,r in monthly[arm].items()):
            raise ValueError("V17 reference mismatch")
    table(RUN/"main-daily.csv",[dict(arm=k,**r) for k in ARMS for r in paths[k]])
    s=dict(stats={k:stats[k] for k in ARMS},first=paths["A"][0]["day"],last=paths["A"][-1]["day"],
           annual={k:annual[k] for k in ARMS},monthly={k:monthly[k] for k in ARMS},ledger=digest(paths),
           diagnostics={k:stats[k] for k in plans if k not in ARMS})
    for k,r in s["diagnostics"].items():
        gaps=[monthly[k][d]-monthly["B"][d] for d in sorted(monthly[k])]
        r["wins_vs_B"]=sum(v>annual["B"][y]+1e-10 for y,v in annual[k].items())
        r["interval_vs_B"]=evaluate.interval(gaps)
    s["contrasts"]={k:score(s,k) for k in ARMS[:-1]}
    s["passed"]=all(s["contrasts"][k]["passed"] for k in GATE["comparisons"])
    return s


def inputs(verify=False):
    p,_,sha=data.load()
    annual,ak=accounts.load("annual")
    reports,hk=accounts.load("managers")
    policy_data=panel.policy_data()
    series=legacy.macro()
    rows=panel.build(p,annual,reports,policy_data,series)
    for r in rows:
        r["x"]=learn.extend(r["x"])
    design=dict(annual=ak,managers=hk,prices=sha,macro=digest(series),policy=digest(policy_data),
        panel=digest(rows),code=signature(),gate=GATE,years=list(YEARS),arms=ARMS,seed=learn.SEED,
        window=learn.WINDOW,budget=learn.BUDGET,sleeve=learn.SLEEVE)
    key=seal(RUN/"protocol.json",design,verify)
    return p,rows,series,annual,reports,policy_data[0],key


def run(verify=False):
    with lock():
        p,rows,series,annual,reports,orders,key=inputs(verify)
        pl=policy.Planner(p)
        plans,training,head=schedules(pl,rows,series,key,verify)
        main=metrics(pl,plans)
        current=rows[-120:]
        used=set(a for row in current for a in row["meta"]["disclosures"])
        summary=holdings.summary(reports)
        for s in summary:
            s["used"]=sum(r["id"]==s["cik"] and r["acc"] in used for r in reports)
        coverage=dict(positions=sum(len(r["longs"]) for r in reports if not r["reason"]),
                changes=sum(r["shift"] is not None for r in reports),
                annual_known=sum(r["day"]<current[-1]["meta"]["cutoff"] for r in annual),
                first=min(r["period"] for r in reports if not r["reason"]),
                last=max(r["period"] for r in reports if not r["reason"]),reports=len(reports),valid=sum(not r["reason"] for r in reports),
                filtered=dict(Counter(r["reason"] for r in reports if r["reason"])),
                eligible=sum(r["eligible"] for r in reports),used=len(used),annual=len(annual),
                research=sum("research" in r["x"] for r in annual),orders=len(orders),
                tagged=sum(bool(o["sectors"]) for o in orders),
                dates=[dict(month=r["meta"]["date"],managers=len(r["meta"]["disclosures"]),
                       events=len(r["meta"]["events"])) for r in current])
        for row in training:
            y=str(row["year"])
            row["annual_gap"]=main["annual"][row["arm"]][y]-main["annual"]["B"][y]
        for m in summary:
            m["history"]=[dict(period=r["period"],day=r["day"],top5=r["top5"],n=len(r["longs"]),
                               shift=r["shift"],used=r["acc"] in used,acc=r["acc"])
                          for r in sorted(reports,key=lambda e:e["period"]) if r["id"]==m["cik"] and not r["reason"]]
        result=dict(protocol=key,chain=head,samples={"main":main},training=training,managers=summary,coverage=coverage)
        print("verified" if verify else "reported",seal(RUN/"result.json",result,verify),main["passed"])
        table(RUN/"filings.csv",[dict(cik=r["id"],period=r["period"],filed=r["day"],accession=r["acc"],
              status=r["reason"] or "checked",flag=r["omitted"],matched=r["mass"],eligible=r["eligible"],
              used=r["acc"] in used,added=r["added"],removed=r["removed"],retained=r["retained"],
              shift=r["shift"]) for r in reports])
        table(RUN/"training.csv",training)
        table(RUN/"managers.csv",[{k:v for k,v in x.items() if k!="history"} for x in summary])
        for field in ("annual","monthly"):
            table(RUN/(field+".csv"),[dict(date=d,**{k:v[d] for k,v in main[field].items()})
                  for d in main[field]["A"]])
        for field in ("stats","diagnostics"):
            table(RUN/(field+".csv"),[dict(arm=k,**v) for k,v in main[field].items()])


def snapshot(public=False):
    item=read(DOC/"v18-snapshot.json" if public or not (RUN/"result.json").exists() else RUN/"result.json")
    if digest(item["payload"])!=item["sha"]:
        raise ValueError("snapshot integrity")
    return dict(signature=item["sha"],**item["payload"])
