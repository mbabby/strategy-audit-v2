"""No scheduling or inference on audit, dashboard or settlement."""
import json
from datetime import date,datetime,timezone
from copy import deepcopy
from math import isfinite
from .data import DOC,load,digest,plan,connect,DATA,calendar,age,BUYERS
from .study import DESIGN,VOTES,freeze,validate,jobs
from .archive import read,ARCHIVE,REPORT,MANIFEST,rebuild
from .forward import extend,register,BOOK,FIRST
from .score import evaluate
from .ledger import update
from .controls import analysis,controls,OUT
from .guidance import grade
from decision27 import checksum

RUN=DOC.parent/"runs/cloud34"
PIN="35204602ed4296425adaeae7c4f33d52b131dd447f5a0a81fe175d53fbcb895b"
FORWARD="bf0fcc6704c724ce568fe9a1974c0463e2218e4feb0955aa3052e0745e168a68"


def public():
    s=read(ARCHIVE)
    return dict(fs=extend(s["fs"]),tape=s["tape"],events=[])


def extend_feed(snapshot,feed):
    snap=deepcopy(snapshot)
    if not isinstance(feed,dict) or set(feed)-{"fs","tape","events"}:
        raise ValueError("bad feed")
    for group in ("fs","tape"):
        for symbol,rows in feed.get(group,{}).items():
            seq=snap[group][symbol]
            for x in rows:
                if group=="fs":
                    if (not 75<=age(x["end"],seq[-1]["end"])<=105 or x["filed"]<=seq[-1]["filed"]
                            or not 1<=age(x["filed"],x["end"])<=180 or not x["acc"]):
                        raise ValueError("stale quarter")
                    if symbol in BUYERS:
                        if x.get("cap") is None or x["cap"]<0:
                            raise ValueError("capex")
                    elif x.get("op") is None or x.get("sales",0)<=0:
                        raise ValueError("missing income statement")
                    for k in ("sales","op","ar","inv","deferred","cap"):
                        if x.get(k) is not None and not isfinite(x[k]):
                            raise ValueError(k)
                else:
                    d,p,c=x
                    date.fromisoformat(d)
                    if d<=seq[-1][0] or p<=0 or c<0 or not isfinite(p+c):
                        raise ValueError("price history conflict")
                seq.append(x)
    for event in feed.get("events",[]):
        date.fromisoformat(event["available"])
        if event["type"] not in ("link","technology","mix","orders") or not event["url"].startswith("https://"):
            raise ValueError("evidence")
        snap["events"].append(event)
    return snap


def refresh(folder,feed):
    snap=public()
    path=folder/"feeds"
    if path.exists():
        for f in sorted(path.glob("*.json")):
            old=load(f)["payload"]
            snap=extend_feed(snap,old)
            if feed==old:
                feed=None
    if feed:
        snap=extend_feed(snap,feed)
        freeze(path/(f"{len(list(path.glob('*.json'))):06d}.json"),feed)
    return snap


def history():
    votes=load(VOTES)["payload"]
    for p in load(DESIGN)["payload"]["rounds"]:
        yield dict(plan=p,votes=dict(model=votes["model"],answers={
            j["key"]:votes["answers"][j["key"]] for j in jobs(p)}))
    yield load(BOOK)["payload"]


def roll(folder,asof,feed=None,forecast=False):
    date.fromisoformat(asof)
    snap=refresh(folder,feed)
    books=list(history())
    if forecast and asof>FIRST:
        register(snap,asof,folder/"books"/(asof+".json"))
    books.extend(load(f)["payload"] for f in sorted((folder/"books").glob("*.json")))
    extra=load(OUT)["payload"]["answers"]
    results=[]
    for book in books:
        p=book["plan"]
        if p["day"]>asof:
            continue
        diagnostic={}
        if p["day"]<=FIRST:
            diagnostic={j["arm"]:validate(j,extra[j["key"]]) for j in controls(p)}
        results.append(update(book,snap,asof,folder/"realized",diagnostic))
        if p["day"]==FIRST:
            grade(results[-1],folder/"guidance"/FIRST)
    return results


def audit():
    for name,pin in {
        "latest":"c487a4db9110c5db05c8a428b2e0ab21a7b28c8ddcc8a429cd43c8ebf8e91ee0",
        "evidence":"140cf85ecf39231ed0146d1d068d2550795f7b740ce38a8a654f71be3bd6fddd",
        "guidance":"ed18747f223f29f0dc13e3543d39feaf9e5e73206067c447727313bee19f0fb4",
    }.items():
        if checksum(DOC/f"v34-{name}.json")!=pin:
            raise ValueError(name)
    z=evaluate()
    if digest(z)!=PIN or load(REPORT)["payload"]!=z:
        raise ValueError("different results")
    a=analysis(z)
    if (digest(a)!="8355343b47675558bb71f9e7c72b706ba0d2dfad0262d5af1613c65c509af06d"
            or load(DOC/"v34-diagnostics.json")["payload"]!=a):
        raise ValueError("control drift")
    book=load(BOOK)
    p=book["payload"]
    if book["sha"]!=FORWARD or p["plan"]!=plan(**public(),day=FIRST):
        raise ValueError("forward drift")
    for j in jobs(p["plan"]):
        validate(j,p["votes"]["answers"][j["key"]])
    return z


def check_quotes(z):
    dates=calendar(read(ARCHIVE)["tape"])[4:]
    with connect() as db:
        rows=db.sql(f"""select ticker,date::date,adj_close::double from '{DATA}/prices.parquet'
            where ticker in {tuple(z['quarters'][0]['prices'])}
            and date::date in {tuple(dates)}""").fetchall()
    bars={(s,str(d)):v for s,d,v in rows}
    errors=[abs(bars[s,q["stop"]]/bars[s,q["day"]]-r) for q in z["quarters"]
            for s,r in q["prices"].items() if (s,q["day"]) in bars and (s,q["stop"]) in bars]
    if len(errors)<112 or max(errors)>.001:
        raise ValueError("quote discrepancy")
    print("quote comparison",len(errors),max(errors))


def run(args):
    today=datetime.now(timezone.utc).date().isoformat()
    if (args.task!="roll" and args.as_of) or (args.input and args.task not in ("roll","forecast")):
        raise ValueError("input only for roll or forecast, as-of only for roll")
    z=audit()
    if args.task=="verify":
        if load(MANIFEST)["sha"]!="6e62bebd40211ca4a6260ddf89f6c137f3e4a0649e60f6e5e0a01f7e985f642a":
            raise ValueError("manifest")
        rebuild()
        check_quotes(z)
    if args.task in ("roll","forecast"):
        feed=json.loads(args.input.read_text()) if args.input else None
        asof=args.as_of or today
        if asof>today:
            raise ValueError("future cutoff")
        rows=roll(RUN,asof,feed,args.task=="forecast")
        for row in rows:
            print(row["day"],len(row["labels"]),"labels",row["stop"] or "pending",
                  "complete" if row["complete"] else "open")
        if args.task=="forecast" and not any(x["day"]==today for x in rows):
            raise ValueError("not a registration date")
    if args.task=="dashboard":
        from .dashboard import render
        print(render(z))
    print("V34 OK",PIN)
