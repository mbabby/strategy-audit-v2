"""Freeze the evaluation rule and each fold's point forecasts before scoring it."""
from collections import Counter
from statistics import fmean
from math import isfinite
from earning import accounts
from factors.study import seal
from recovery.paper import load as checked
from evolution.sources import checksum
from . import analyst,archive,panel,forecast,evaluate,guidance
from .archive import HOME,RUN,DOC,digest,read


def require(test,reason):
    if not test:
        raise ValueError("V22 "+reason)


def protocol(verify=False):
    sample=checked(RUN/"sample.json")
    data=checked(HOME/"panel.json")
    require(data["payload"]["sample"]==sample["sha"],"sample")
    modules=(analyst,archive,panel,forecast,evaluate,guidance)
    from pathlib import Path
    code={p.name:checksum(p) for p in [Path(m.__file__) for m in modules]+[Path(__file__)]}
    spec=dict(code=code,model=analyst.SPEC,years=list(panel.YEARS),per_year=panel.BUDGET,
        scale=list(forecast.SCALE),arms=list(forecast.ARMS),controls=list(forecast.CONTROLS),
        sample=sample["sha"],panel=data["sha"],legacy=checksum(DOC/"v19-cohorts.csv"),
        draws=evaluate.DRAWS,seed=evaluate.SEED,primary="adaptive",min_resolved=.95,
        threshold="7 annual wins, upper CI < 0 and lower MAE for every task vs each control")
    sha=seal(RUN/"protocol.json",spec,verify)
    print("V22 protocol",sha,flush=True)
    return sha


def inputs():
    data=checked(HOME/"panel.json")["payload"]
    sample=checked(RUN/"sample.json")["payload"]
    packs=read(HOME/"blind.json")
    require(digest(packs)==sample["inputs"],"blind pack changed")
    annual={x["acc"]:x for x in accounts.load("annual")[0] if x["acc"] in packs}
    chosen=set(sample["ids"])
    require(set(packs)==chosen==set(annual),"sample keys")
    cases=[]
    for x in data["records"]:
        a=x["acc"]
        if a not in chosen:
            continue
        facts=annual[a]["years"][0]
        pack=packs[a]
        opinions={}
        for k in analyst.ROLES:
            p=read(HOME/"opinions"/f"{a}-{k}.json")
            require(p["key"]==analyst.key(pack,k),"prompt changed")
            require(p["evidence"] in {q["hash"] for q in pack["roles"][k]},"bad citation")
            require(len(p["votes"])==3 and all(len(v)==3 and abs(sum(v)-1)<1e-5 and
                all(isfinite(z) and 0<=z<=1 for z in v) for v in p["votes"]),"invalid logits")
            opinions[k]={z:value for z,value in p.items() if z!="note"}
            opinions[k]["note_hash"]=digest(p["note"])
        spent=facts.get("capex")
        cases.append(dict(**x,plan=pack["plan"],spent=spent/x["assets"] if spent is not None else None,
                          opinions=opinions))
    return data,cases


def replay(pool,cases,write=False,verify=False):
    out=[]
    folds=[]
    for year in panel.YEARS:
        day=f"{year}-01-01"
        fit=forecast.train(pool,day)
        learned=forecast.learn(out,day)
        forecasts=[]
        truth=[]
        for x in cases:
            if x["year"]!=year:
                continue
            current={k:v for k,v in x.items() if k not in ("actual","reported","target")}
            require(current["filed"][:4]==str(year) and
                    (not current["history"]["last"] or current["history"]["last"]<current["filed"]),"date")
            signals={k:[v[0]-v[2] for v in p["votes"]] for k,p in x["opinions"].items()}
            forecasts.append(dict(**current,**forecast.predict(current,fit,learned,signals)))
            truth.append({k:x[k] for k in ("actual","reported","target")})
        require(len(forecasts)==panel.BUDGET,"per year")
        meta=dict(year=year,fit=fit,learning={k:v for k,v in learned.items() if k!="errors"},
                  forecasts=digest(forecasts))
        if write:
            seal(RUN/f"{year}.json",dict(meta=meta,forecasts=forecasts),verify)
        folds.append(meta)
        for pred,label in zip(forecasts,truth):
            require(not label["reported"] or label["reported"]>pred["filed"],"early outcome")
            out.append(dict(**pred,**label))
    return folds,out


def outcomes(ledger):
    rows=[x for x in ledger if x["status"]=="resolved"]
    band=[x for x in rows if x["low"]!=x["high"]]
    return dict(counts=dict(Counter(x["status"] for x in ledger)),bands=len(band),
        in_range=sum(x["inside"] for x in band),near=sum(x["near"] for x in rows),
        issuers=len({x["cik"] for x in rows}),mape_midpoint=fmean(abs(x["error"]) for x in rows))


def run(verify=False):
    rule=protocol(True)
    data,cases=inputs()
    folds,records=replay(data["records"],cases,True,verify)
    payload=dict(protocol=rule,records=digest(records),folds=folds,ledger=digest(data["ledger"]),
                 guidance=outcomes(data["ledger"]),results=evaluate.summary(records))
    seal(RUN/"records.json",records,verify)
    key=seal(RUN/"result.json",payload,verify)
    print("V22",key,"resolved",payload["results"]["resolved"],"passed",payload["results"]["passed"])
