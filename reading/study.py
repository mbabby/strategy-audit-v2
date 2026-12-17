"""Fold-by-fold tests against an unchanged V19 stock list and matched exposure."""
from pathlib import Path
from collections import Counter,defaultdict
from statistics import fmean
from math import tanh
from foundation.catalog import lock
from foundation.ingest import market
from factors.data import digest
from factors.study import seal
from recovery.paper import load as checked
from earning import model,accounts,panel,policy,study as v20,exits
from evolution.sources import checksum
from value import study as v19,portfolio
from research_export import table
from . import index,language,research
from .sources import HOME,RUN,DOC

H=(1,3,12,36)
ARMS=("spy","legacy",*research.STAGES,"rotated")
TESTS=[("learned","spy"),("learned","legacy"),("learned","rotated")]+list(zip(research.STAGES,("legacy",*research.STAGES[:-1])))
LIMIT=.025


def weights(names,records,stage):
    if len(set(names))!=20:
        raise ValueError("invalid V19 portfolio")
    keys=[s for s in names if s in records]
    scores=[tanh(records[s]["scores"]["learned" if stage=="rotated" else stage]) for s in keys]
    if stage=="rotated":
        scores=scores[1:]+scores[:1]
    mean=fmean(scores) if keys else 0.
    scale=max([1.]+[abs(x-mean) for x in scores])
    delta={s:LIMIT*(x-mean)/scale for s,x in zip(keys,scores)}
    orders=[(s,.05+delta.get(s,0.)) for s in names]
    if abs(sum(w for _,w in orders)-1)>1e-10:
        raise ValueError("budget")
    return orders


def plan(names,records):
    return dict(spy=[("SPY",1.)],legacy=[(s,.05) for s in names],
      **{stage:weights(names,records,stage) for stage in (*research.STAGES,"rotated")})


def evaluate(cohorts,h):
    groups={k:[x for x in cohorts if x["h"]==h and x["arm"]==k] for k in ARMS}
    if any([x["i"] for x in rows]!=list(range(120)) for rows in groups.values()):
        raise ValueError("missing launches")
    stats={k:v19.summary(rows) for k,rows in groups.items()}
    tests={k+"_"+b:v19.paired(groups[k],groups[b],h) for k,b in TESTS}
    a=stats["learned"]
    passed=not (a["missing"] or a["unresolved"]) and all(
       tests["learned_"+k]["wins"]>=7 and tests["learned_"+k]["low"]>0 and
       all(a[field]>stats[k][field] for field in ("net","loss","delay","stress"))
       for k in ("spy","legacy","rotated"))
    return dict(stats=stats,tests=tests,passed=passed)


def summary(observations):
    if not observations:
        return dict(n=0)
    realized=[x for x in observations if x["outcome"] is not None]
    valid=[x for x in realized if x["estimate"] is not None]
    mean=lambda seq:fmean(seq) if seq else None
    return dict(n=len(observations),resolved=len(realized),fit=len(valid),
        positive=sum(x["positive"] for x in realized),improved=sum(x["outcome"]>0 for x in realized),
        hit=mean([x["positive"]==(x["outcome"]>0) for x in realized]),
        positive_rate=mean([x["outcome"]>0 for x in realized if x["positive"]]),
        negative_rate=mean([x["outcome"]>0 for x in realized if not x["positive"]]),
        mae=mean([abs(x["estimate"]-x["outcome"]) for x in valid]),
        naive=mean([abs(x["outcome"]) for x in valid]))


def public_case(case):
    # Publish derived evidence locations, not third-party filing passages.
    result=dict(case)
    for k in ("source","against","rival"):
        if result[k]:
            result[k]={name:v for name,v in result[k].items() if name!="quote"}
    return result


def observe(x,label,detail,y):
    actual=None
    if label and detail and label["filed"]>x["signal"]:
        actual=label["actual"]-detail["flow"]/detail["assets"]
    return dict(round=y,signal=x["signal"],acc=x["acc"],ticker=x["ticker"],cik=x["cik"],
                positive=x["scores"]["learned"]>0,estimate=x["expected_change"],
                outcome=actual,target_day=label["filed"] if actual is not None else None,
                target=label["target"] if actual is not None else None)


def run(verify=False):
    with lock():
        data,p,key=panel.load()
        docs,idx=index.load()
        annual,metadata=accounts.load("annual")
        if key!=checked(HOME/"manifest.json")["payload"]["base"] or metadata["sha"]!=checked(accounts.HOME/"predictions.json")["payload"]["annual"]:
            raise ValueError("V20 inputs changed")
        info={f["acc"]:model.features(f) for f in annual}
        labels=model.pairs(annual,info)
        reader=research.Research(docs,annual)
        p["rights"]=exits.rights()
        scorer=policy.Settlement(p,v20.EVENTS)
        files=[Path(m.__file__) for m in (research,language,index,policy,model,portfolio,exits,v19)]+[Path(__file__)]
        protocol=dict(base=key,docs=idx,horizons=H,arms=ARMS,limit=LIMIT,tests=TESTS,seed=v19.GATE["seed"],
            draws=v19.GATE["draws"],cost=portfolio.FEE,events=v20.EVENTS,rights=p["rights"],
            code={"/".join(f.parts[-2:]):checksum(f) for f in files})
        first=chain=seal(RUN/"protocol.json",protocol,verify)
        seen=set()
        memory=[]
        rows=[]
        observations=[]
        coverage=[]
        annuals=[]
        cases=[]
        used=set()
        for y in range(1,11):
            start=(y-1)*12
            cutoff=data["months"][start]["signal"]
            fit=research.fit(memory,cutoff)
            targets=[]
            pending=[]
            for i in range(start,start+12):
                m=data["months"][i]
                names=m["legacy"]
                if names!=portfolio.rank_month(p["months"][i])["good"][:20]:
                    raise ValueError("V19 ranking drift")
                records=reader.month(m,p["months"][i])
                for s,r in records.items():
                    research.apply(r,fit)
                    if r["acc"] not in seen:
                        seen.add(r["acc"])
                        pending.append(r)
                positions={s:records[s] for s in names if s in records}
                orders=plan(names,positions)
                targets.append(dict(i=i,orders=orders,positions=positions))
                for x in positions.values():
                    used.update(k for k in [x["acc"],x["prior"],x["quarterly"],*[p["acc"] for p in x["peers"]]] if k)
                coverage.append(dict(signal=m["signal"],pool=len(records),covered=len(positions),
                    prior=sum(bool(x["prior"]) for x in positions.values()),
                    quarter=sum(bool(x["quarterly"]) for x in positions.values()),
                    peer=sum(bool(x["peers"]) for x in positions.values()),
                    debate=sum(bool(x["long"] and x["counter"]) for x in positions.values()),
                    tilt=sum(abs(w-.05) for s,w in orders["learned"])/2))
                if i==start or i==start+11:
                    ranked=sorted(positions.values(),key=lambda r:r["scores"]["learned"])
                    for x in (ranked[:1]+ranked[-1:] if len(ranked)>1 else ranked):
                        cases.append(public_case(research.thesis(x,docs)))
            chain=seal(RUN/f"round-{y:02}.json",dict(previous=chain,fit=fit,targets=targets),verify)
            # Outcomes are attached only after this round's predictions and portfolios are sealed.
            for x in pending:
                obs=observe(x,labels.get(x["acc"]),info.get(x["acc"]),y)
                observations.append(obs)
                if obs["outcome"] is not None:
                    memory.append(dict(vector=x["vector"],target=obs["outcome"],filed=obs["target_day"]))
            for h in H:
                batch=[]
                for t in targets:
                    i=t["i"]
                    for k in ARMS:
                        r=scorer.returns(i,h,t["orders"][k])
                        batch.append(dict(round=y,h=h,i=i,arm=k,**r))
                annuals.append(dict(round=y,h=h,cutoff=cutoff,n=fit["n"],end=fit["end"],
                    first=batch[0]["entry"],last=batch[-1]["entry"],
                    **{k:fmean(v["net"] for v in batch if v["arm"]==k) for k in ARMS}))
                rows.extend(batch)
            print(y,fit["n"],chain[:12],flush=True)
        if any(docs[k]["filed"]>=data["months"][-1]["signal"] for k in used):
            raise ValueError("publication boundary")
        results={str(h):evaluate(rows,h) for h in H}
        scores=[dict(round=y,**summary([v for v in observations if v["round"]==y])) for y in range(1,11)]
        filings=[{k:docs[a][k] for k in ("acc","filed","end","cik","form","chars","source","hash")} for a in sorted(used)]
        result=dict(protocol=first,head=chain,ledger=digest(rows),observations=digest(observations),
            metrics=results,rounds=annuals,cases=cases,coverage=coverage,forecasts=summary(observations),
            yearly=scores,manifest=digest(filings),texts=dict(Counter(x["form"] for x in docs.values())),
            used=dict(Counter(x["form"] for x in filings)),firms=len({x["cik"] for x in filings}),
            start=rows[0]["entry"],end=rows[-1]["exit"])
        stamp=seal(RUN/"result.json",result,verify)
        for name,values in (("cohorts",rows),("rounds",annuals),("coverage",coverage),("forecasts",observations),
                            ("filings",filings),("yearly",scores)):
            table(RUN/(name+".csv"),values)
        for k in ("tests","stats"):
            table(RUN/(k+".csv"),[dict(h=h,name=n,**v) for h,group in results.items() for n,v in group[k].items()])
        print("verified" if verify else "sealed",stamp)
