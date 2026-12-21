"""Post hoc controls requested by the unexpectedly strong masked growth performance."""
from datetime import datetime,timezone
import json
from .study import CORE,EXTRA,DESIGN,HOME,DOC,MODEL,jobs,freeze,infer,load,digest
from .forward import BOOK

OUT=DOC/"v34-controls.json"
SCHEDULE=DOC/"v34-ablations.json"
ARMS=("role","shuffle","hidden")


def controls(p):
    rows=p["rows"]
    template=next(j for j in jobs(p) if j["arm"]=="deep")
    for arm in ARMS:
        data={}
        for i,row in enumerate(rows):
            right=row["extra"]
            other=rows[(i+1)%len(rows)]["extra"]
            extra={"role":right["role"]}
            if arm=="shuffle":
                extra=dict(other,role=right["role"])
            if arm=="hidden":
                extra={k:v for k,v in right.items() if k!="role"}
            data[f"x{i}"]=[row["fin"],extra]
        text=CORE+EXTRA+json.dumps(data,sort_keys=True,allow_nan=False,separators=(",",":"))
        key=p["day"]+"-"+arm
        signature=digest([template["binding"],arm,text,MODEL])
        yield dict(template,data=data,arm=arm,text=text,key=key,binding=signature)


def schedule():
    series=load(DESIGN)["payload"]["rounds"]+[load(BOOK)["payload"]["plan"]]
    return series,dict(purpose="post hoc role confounding",primary="paired deep minus role/shuffle growth and returns",
                       bindings={j["key"]:j["binding"] for p in series for j in controls(p)})


if __name__=="__main__":
    series,s=schedule()
    freeze(SCHEDULE,s)
    result=infer(series,HOME/"controls",controls)
    result["sealed"]=load(OUT)["payload"]["sealed"] if OUT.exists() else datetime.now(timezone.utc).isoformat()
    freeze(OUT,result)


def analysis(report):
    from .score import metrics,paired,net
    from .study import validate
    series,s=schedule()
    v=load(OUT)["payload"]
    if (set(s["bindings"])!=set(v["answers"]) or load(SCHEDULE)["payload"]!=s
            or v["model"]!=MODEL):
        raise ValueError("control schedule")
    by={k:[] for k in ARMS}
    for p in series:
        for j in controls(p):
            by[j["arm"]].append(validate(j,v["answers"][j["key"]]))
    qs=report["quarters"]
    out={}
    for arm,values in by.items():
        samples=[]
        returns=[]
        selected=[]
        for q,answers in zip(qs,values):
            rows=[dict(x,control=a) for x,a in zip(q["rows"],answers)]
            samples.append(rows)
            picks=sorted(rows,key=lambda x:(-x["control"]["edge"],x["s"]))[:3]
            selected.append([x["s"] for x in picks])
            returns.append(net([q["prices"][x["s"]] for x in picks]))
        def mae(k):
            return [metrics(rows,k)["growth"] for rows in samples]
        out[arm]=dict(metrics=metrics([x for group in samples for x in group],"control"),
                      gain=paired(mae("control"),mae("deep")),picks=selected,returns=returns,
                      excess=paired([q["portfolios"]["deep"]["net"] for q in qs],returns))
    return dict(controls=out,hash=digest(v),schedule=digest(s))
