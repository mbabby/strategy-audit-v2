"""Read-only views and exports. No model access and no new evaluation decisions."""
from statistics import median
from datetime import datetime, timezone, date
from research_export import table
from transport import digest
from . import study,feeds


def summary(rows):
    tested=[x for x in rows if x["test"]["metrics"]]
    ms=[x["test"]["metrics"] for x in tested]
    def mid(fn):
        return median(fn(m) for m in ms) if ms else None
    return dict(slots=len(rows),tested=len(ms),external=sum(x["external"] for x in rows),
                changed=sum(bool(x["delta"]) for x in rows),positive=sum(m["net"]>0 for m in ms),
                beat=sum(m["net"]>m["benchmark"] for m in ms),timing=sum(m["edge"]>0 for m in ms),
                stable=sum(min(m["edge"],m["lag_edge"],m["stress_edge"])>0 for m in ms),
                passed=sum(x["passed"] for x in rows),devpass=sum(not x["dev"]["fail"] for x in rows),
                net=mid(lambda m:m["net"]),benchmark=mid(lambda m:m["benchmark"]),
                exposure=mid(lambda m:m["exposure"]),allocated=mid(lambda m:m["allocated"]),
                edge=mid(lambda m:m["edge"]),stress_edge=mid(lambda m:m["stress_edge"]),
                lag_edge=mid(lambda m:m["lag_edge"]),
                **{v:mid(lambda m:m["venues"][v]) for v in feeds.TEST},
                **{k:mid(lambda m:m["states"][k]) for k in ("up","down","2025","2026")})


def groups(rows):
    output=[]
    for batch in ["all",*study.PLAN["batches"]]:
        for step,rounds in (("all",(1,2,3)),("1",(1,)),("2",(2,)),("3",(3,)),("2+3",(2,3))):
            for a in "ABC":
                selection=[x for x in rows if x["arm"]==a and x["step"] in rounds
                           and (batch=="all" or x["batch"]==batch)]
                output.append(dict(batch=batch,rounds=step,arm=a,**summary(selection)))
    return output


def result():
    r=study.read(study.ROOT/"result.json")
    if digest(r)!=study.read(study.ROOT/"checksum.json")["sha"]:
        raise ValueError("结果哈希异常")
    return r


def export():
    r=result()
    overview=groups(r["rows"])
    table(study.ROOT/"groups.csv",overview)
    attempts=[]
    fills=[]
    assets=[]
    for x in r["rows"]:
        item={k:x[k] for k in ("id","batch","step","arm","external","valid","passed","delta")}
        if x["valid"]:
            item.update(x["idea"])
        for stage in ("dev","test"):
            item[stage+"_fail"]=x[stage]["fail"]
            for k,v in (x[stage]["metrics"] or {}).items():
                item[stage+"_"+k]=v
            for s,d in x[stage]["assets"].items():
                values=dict(id=x["id"],stage=stage,symbol=s)
                assets.append(dict(values,**{k:v for k,v in d.items() if k!="trades"}))
                fills.extend(dict(values,**t) for t in d["trades"])
        attempts.append(item)
    table(study.ROOT/"trials.csv",attempts)
    table(study.ROOT/"assets.csv",assets)
    table(study.ROOT/"ledger.csv",fills)
    for g in overview:
        if g["rounds"]=="2+3":
            print(g["batch"],g["arm"],g["tested"],g["edge"],g["timing"],g["passed"])


def view():
    dates=sorted(p.parent.name for p in feeds.BASE.glob("*/manifest.json"))
    meta=feeds.manifest(dates[-1]) if dates else None
    data=dict(ready=False,sources=[],end=study.PLAN["end"])
    if meta:
        data.update(latest=meta["end"],age=(datetime.now(timezone.utc).date()-date.fromisoformat(meta["end"])).days)
        for venue,symbols in feeds.ALL.items():
            assets=[meta["assets"][s] for s in symbols]
            data["sources"].append(dict(venue=venue,source=feeds.VENDORS[venue],symbols=symbols,
                                        bars=sum(a["count"] for a in assets)))
    if not (study.ROOT/"checksum.json").exists():
        return data
    r=result()
    records=[]
    for x in r["rows"]:
        row={k:x[k] for k in ("id","arm","batch","step","external","delta","valid","passed")}
        row.update(idea=x["idea"] if x["valid"] else {},dev=x["dev"]["fail"],fail=x["test"]["fail"],
                   metrics=x["test"]["metrics"])
        records.append(row)
    return dict(data,ready=True,groups=groups(r["rows"]),memory=r["memory"],seal=r["seal"],
                records=records,unique=r["unique"])
