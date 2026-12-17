"""Public ledger and private filing-level review."""
import csv,json
from datetime import date
from statistics import fmean
from math import isclose
from recovery.paper import load as checked
from foundation.ingest import read,save
from factors.data import digest
from evolution.sources import checksum
from earning import panel,accounts
from . import study,research,index
from .sources import DOC,HOME,RUN

FILES=("cohorts","rounds","coverage","forecasts","filings","yearly","tests","stats","attribution")


def require(ok,label):
    if not ok:
        raise ValueError("V21 "+label)


def snapshot(public=False):
    local=not public and (RUN/"result.json").exists()
    obj=checked(RUN/"result.json" if local else DOC/"v21-snapshot.json")
    return dict(**obj["payload"],local=local,sha=obj["sha"])


def inspect(ticker,asof):
    date.fromisoformat(asof)
    data,p,key=panel.load()
    if not data["months"][0]["signal"]<=asof<=data["months"][-1]["signal"]:
        raise ValueError("outside archive")
    i=max(i for i,m in enumerate(data["months"]) if m["signal"]<=asof)
    m=data["months"][i]
    docs,idx=index.load()
    rule=checked(RUN/"protocol.json")["payload"]
    require(key==rule["base"] and rule["docs"]==idx,"wrong archive")
    batch=checked(RUN/f"round-{i//12+1:02}.json")["payload"]
    from .context import detail
    annual=accounts.load("annual")[0]
    records=research.Research(docs,annual).month(m,p["months"][i])
    if ticker not in records:
        return dict(ticker=ticker,signal=m["signal"],status="unavailable")
    x=research.apply(records[ticker],batch["fit"])
    target=batch["targets"][i%12]
    if ticker in m["legacy"]:
        require(target["positions"][ticker]==x,"decision changed")
    extra=detail(docs[x["acc"]],records,{f["acc"]:f["name"] for f in annual})
    return dict(**research.thesis(x,docs),**extra,weight=dict(target["orders"]["learned"]).get(ticker,0),
        model_date=batch["fit"]["cutoff"],training=batch["fit"]["n"])


def records(key):
    with (DOC/f"v21-{key}.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            yield {k:(s if k in ("ticker","signal","acc","arm","entry","exit","filed","end","source","hash","form")
                else None if not s else s if k in ("target_day","target") else s=="True" if k=="positive"
                else json.loads(s)) for k,s in row.items()}


def audit():
    d=snapshot(True)
    meta=read(DOC/"v21-inputs.json")
    require(meta["result"]==d["sha"],"result")
    for k in FILES:
        require(checksum(DOC/f"v21-{k}.csv")==meta["csv"][k],k)
    for k in ("protocol","index"):
        require(digest(meta[k]["payload"])==meta[k]["sha"],k)
    require(d["protocol"]==meta["protocol"]["sha"] and meta["protocol"]["payload"]["docs"]==meta["index"]["sha"],"inputs")
    rows=list(records("cohorts"))
    obs=list(records("forecasts"))
    filings=list(records("filings"))
    with (DOC/"v19-cohorts.csv").open(encoding="utf-8-sig") as f:
        old={(int(x["i"]),int(x["h"])):float(x["net"]) for x in csv.DictReader(f) if x["arm"]=="quality"}
    require(len(old)==480 and all(isclose(r["net"],old[r["i"],r["h"]],abs_tol=1e-12)
            for r in rows if r["arm"]=="legacy"),"V19 benchmark")
    require(len(rows)==4800 and digest(rows)==d["ledger"],"ledger")
    require(digest(obs)==d["observations"] and len(obs)==len({r["acc"] for r in obs}),"predictions")
    require(digest(filings)==d["manifest"],"manifest")
    require(study.summary(obs)==d["forecasts"],"accuracy")
    require(all(x["target_day"] is None or x["target_day"]>x["signal"] for x in obs),"target dates")
    require(len(d["rounds"])==40 and len(d["coverage"])==120,"shape")
    for h in study.H:
        require(study.evaluate(rows,h)==d["metrics"][str(h)],"metrics")
        for y in (x for x in d["rounds"] if x["h"]==h):
            days=[x["target_day"] for x in obs if x["round"]<y["round"] and x["target_day"] and x["target_day"]<y["cutoff"]]
            require(y["n"]==len(days) and y["end"]==max(days,default=None),"maturity")
            for k in study.ARMS:
                r=[x["net"] for x in rows if x["round"]==y["round"] and x["h"]==h and x["arm"]==k]
                require(len(r)==12 and isclose(fmean(r),y[k],abs_tol=1e-12),"round")
    require(all(x["filed"]<x["signal"] and all(v["filed"]<x["signal"] for v in x["peers"]+list(x["documents"].values())) for x in d["cases"]),"as of")
    print("V21 audit OK",len(rows),"portfolios",len(obs),"predictions",d["sha"])


def export():
    d=snapshot()
    require(d["local"],"local archive missing")
    from .robustness import attribution
    attribution()
    sums={}
    for k in FILES:
        out=DOC/f"v21-{k}.csv"
        out.write_text((RUN/(k+".csv")).read_text(encoding="utf-8-sig"),encoding="utf-8")
        sums[k]=checksum(out)
    save(DOC/"v21-inputs.json",dict(result=d["sha"],csv=sums,protocol=checked(RUN/"protocol.json"),
         index=checked(HOME/"manifest.json")))
    (DOC/"v21-snapshot.json").write_bytes((RUN/"result.json").read_bytes())
    audit()
