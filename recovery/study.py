"""Ten consecutive years, common anchors and costs. Trough labels are evaluation-only."""
from datetime import date
from pathlib import Path
from statistics import fmean,median
from math import isfinite, isclose
from factors.data import digest
from factors.study import seal
from frontier import data,policy,evaluate
from portfolio import engine
from portfolio.report import periods
from foundation.ingest import market,read,save
from foundation import evidence
from foundation.catalog import lock
from mandate import decision,study as previous
from research_export import table
from . import risk

RUN=market.BASE/"runs/recovery"
INPUT=market.BASE/"data/recovery"
PUBLIC=Path(__file__).resolve().parents[1]/"docs/v17-snapshot.json"
GATE=dict(event=.10,horizon=63,repair=.90,dd_slack=.02,tail_slack=.002,
          min_years=7,threshold=risk.THRESHOLD,comparisons=["v16","front"])


def macro(build=False):
    values={}
    for k in ["vix",*map(str,range(2011,2027))]:
        path=INPUT/(k+".json")
        if build and not path.exists():
            save(path,evidence.macro(k,"2026-12-16"))
        if k=="vix":
            vix=read(path)
        else:
            values.update(read(path))
    return vix,values


def last(series,dates,i):
    for j in range(i,i-6,-1):
        if dates[j] in series:
            v=series[dates[j]]
            if not all(isfinite(x) for x in v):
                raise ValueError("nonfinite factor")
            return v
    raise ValueError("stale factor "+dates[i])


def stress(series,dates,i):
    # At least one complete trading session between observation and decision.
    vix,curve=series
    v=last(vix,dates,i-2)[0]
    two,ten=last(curve,dates,i-2)
    prior=last(curve,dates,i-65)[0]
    return v>=30 or (two>ten and two-prior>=.35)


def plans(pl,series,years,chain,verify):
    schedules={k:{} for k in risk.ARMS}
    scales=[]
    state={}
    for y in years:
        key,base=decision.reference(pl,y)
        span=pl.span(y,y)
        start=len(scales)
        for i in range(*span):
            d=pl.dates[i]
            refresh=i==span[0] or d[:7]!=pl.dates[i-1][:7]
            if refresh:
                a=risk.anchor(pl,i,key,base)
            x=risk.signal(pl.p,i,base)
            blocked=stress(series,pl.dates,i)
            state,targets=risk.advance(a,state,x,refresh,blocked)
            for k,w in targets.items():
                schedules[k][i]=w
            scales.append(dict(day=d,cutoff=pl.dates[i-1],template=key,blocked=blocked,
                          active=a["active"],**x,**state))
        # Only a hindsight diagnostic. Keep it separate from every executable schedule.
        avg=fmean(v["v17"] for v in scales[start:])
        for i in pl.dates_for(span):
            schedules["matched"][i]=policy.scale(schedules["v16"][i],avg/scales[start+i-span[0]]["v16"])
        locked={k:{str(i):v for i,v in m.items() if span[0]<=i<span[1]} for k,m in schedules.items()}
        chain=seal(RUN/f"{y}.json",dict(previous=chain,rows=scales[start:],targets=locked),verify)
        print(y,"locked",chain,flush=True)
    return schedules,scales,chain


def episodes(prices,threshold=.10):
    """One event per underwater interval. No fresh signal until the prior peak is regained."""
    peak=low=0
    events=[]
    for i,c in enumerate(prices):
        if c>=prices[peak]:
            if 1-prices[low]/prices[peak]>=threshold:
                events.append((peak,low,i))
            peak=low=i
        elif c<prices[low]:
            low=i
    if 1-prices[low]/prices[peak]>=threshold:
        events.append((peak,low,None))
    return events


def event_scores(prices,paths,scales):
    out=[]
    for peak,low,back in episodes(prices,GATE["event"]):
        item=dict(peak=scales[peak]["day"],trough=scales[low]["day"],
                  recovered=None if back is None else scales[back]["day"],
                  fall=prices[low]/prices[peak]-1,arms={})
        end=low+GATE["horizon"]
        if end<len(prices):
            item["bounce"]=prices[end]/prices[low]-1
        for k,rows in paths.items():
            if k=="matched":
                continue
            def change(a,b):
                return rows[b]["nav"]/rows[a]["nav"]-1
            ready=next((i-low for i in range(low+1,min(end+1,len(prices))) if scales[i][k]>=GATE["repair"]),None)
            item["arms"][k]=dict(fall=change(peak,low),bounce=change(low,end) if end<len(prices) else None,
                                ready=ready)
        out.append(item)
    return out


def metrics(pl,years,series,chain,verify,name):
    schedules,scales,chain=plans(pl,series,years,chain,verify)
    span=pl.span(years[0],years[-1])
    paths={k:engine.ledger(pl.p,span,v,detail=True) for k,v in schedules.items()}
    stats={}
    for k,rows in paths.items():
        m=engine.metrics(rows,paths["front"])
        for field,opts in (("stress",dict(bps=20)),("delay",dict(lag=1))):
            m[field]=engine.annual(engine.ledger(pl.p,span,schedules[k],**opts))
        m["trades"]=sum(r["turnover"]>1e-9 for r in rows)
        stats[k]=m
    annual={a:periods(rows,4) for a,rows in paths.items()}
    monthly={a:periods(rows,7) for a,rows in paths.items()}
    events=event_scores(pl.p["close"][0][slice(*span)],paths,scales)
    checks={}
    if name=="main":
        ai=stats["v17"]
        for k in ("v16","front","brake","restore","monthly","macro","matched","passive"):
            base=stats[k]
            wins=sum(annual["v17"][d]>annual[k][d]+1e-10 for d in annual[k])
            ci=evaluate.interval([monthly["v17"][d]-monthly[k][d] for d in sorted(monthly[k])])
            tests=dict(growth=ai["cagr"]>base["cagr"],wins=wins>=7,confidence=ci["low"]>0,
                       fees=ai["stress"]>base["stress"],lag=ai["delay"]>base["delay"],
                       drawdown=ai["drawdown"]<=base["drawdown"]+.02,tail=ai["tail"]<=base["tail"]+.002)
            checks[k]=dict(monthly=ci,wins=wins,tests=tests,passed=all(tests.values()))
        for k,old in previous.snapshot(True)["samples"]["main"]["stats"].items():
            if k in ("ai","front") and not isclose(old["total"],stats["v16" if k=="ai" else k]["total"],abs_tol=1e-9):
                print("warning: data differ from published V16")
    exposure={}
    for row in scales:
        exposure.setdefault(row["day"][:7],[]).append(row)
    levels={d:{k:fmean(r[k] for r in v) for k in ("v17","v16","monthly","macro")} for d,v in exposure.items()}
    table(RUN/(name+"-daily.csv"),[dict(arm=k,**r) for k,l in paths.items() for r in l])
    table(RUN/(name+"-decisions.csv"),scales)
    return dict(chain=chain,ledger=digest(paths),first=scales[0]["day"],last=scales[-1]["day"],
                annual=annual,monthly=monthly,levels=levels,stats=stats,events=events,checks=checks,
                passed=all(checks[k]["passed"] for k in GATE["comparisons"]) if checks else None)


def run(verify=False):
    with lock():
        p,_,sha=data.load()
        series=macro(not verify)
        design=dict(gate=GATE,input=sha,indicators=digest(series),code=previous.signature(),
                    rule=market.sha(Path(risk.__file__).read_bytes()),study=market.sha(Path(__file__).read_bytes()),
                    years=list(previous.YEARS),arms=risk.ARMS,fee=10,stress=20)
        chain=seal(RUN/"protocol.json",design,verify)
        pl=policy.Planner(p)
        main=metrics(pl,previous.YEARS,series,chain,verify,"main")
        follow=metrics(pl,[2026],series,main["chain"],verify,"follow")
        result=dict(samples=dict(main=main,follow=follow),protocol=chain)
        key=seal(RUN/"result.json",result,verify)
        for field in ("annual","monthly"):
            table(RUN/(field+".csv"),[dict(sample=s,period=d,**{k:v[d] for k,v in r[field].items()})
                  for s,r in result["samples"].items() for d in r[field]["v17"]])
        table(RUN/"metrics.csv",[dict(sample=s,arm=k,**v) for s,r in result["samples"].items()
              for k,v in r["stats"].items()])
        table(RUN/"events.csv",[dict(sample=s,peak=e["peak"],trough=e["trough"],recovered=e["recovered"],
              market_fall=e["fall"],market_bounce=e.get("bounce"),arm=k,**a)
              for s,r in result["samples"].items() for e in r["events"] for k,a in e["arms"].items()])
        print("verified" if verify else "reported",key,main["passed"],flush=True)


def snapshot(public=False):
    path=RUN/"result.json"
    item=read(PUBLIC if public or not path.exists() else path)
    if item["sha"]!=digest(item["payload"]):
        raise ValueError("invalid research snapshot")
    return dict(signature=item["sha"],**item["payload"])
