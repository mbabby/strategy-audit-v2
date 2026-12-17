"""Forward-only simulation. A missed decision means hold, never a retroactive order."""
import gzip
import json
from pathlib import Path
from datetime import datetime, timedelta
from math import isfinite
from factors.data import digest
from foundation.catalog import lock
from foundation.ingest import save, read, packed, market
from portfolio import engine
from frontier import policy, data
from mandate import decision, feed, study as previous
from . import study, risk

HOME=study.RUN/"paper"
REGISTER=HOME/"registration.json"
STATUS=HOME/"status.json"
BOOKS=("v17","v16","front")


def code():
    files=[Path(m.__file__) for m in (feed,previous,study,risk,feed.ingest,feed.evidence)]+[Path(__file__)]
    return {**previous.signature(),**{str(p.parent.name+"/"+p.name):market.sha(p.read_bytes()) for p in files}}


def start_state():
    return {k:dict(assets=[0.]*len(data.ETF),cash=1.,nav=1.,fees=0.) for k in BOOKS}


def commit(path,payload):
    if path.exists():
        raise ValueError("append only")
    save(path,dict(payload=payload,sha=digest(payload)))


def load(path):
    obj=read(path)
    if digest(obj["payload"])!=obj["sha"]:
        raise ValueError("digest mismatch "+path.name)
    return obj


def store_source(x):
    sha=digest(x)
    path=HOME/"inputs"/(sha+".gz")
    if not path.exists():
        market.atomic_save(path,gzip.compress(packed(x),compresslevel=2,mtime=0))
    return sha


def source(sha):
    x=json.loads(gzip.decompress((HOME/"inputs"/(sha+".gz")).read_bytes()))
    if digest(x)!=sha:
        raise ValueError("input mismatch")
    return x


def order(p,day,stamp,first=False,prior=None):
    end=p["dates"][-1]
    if day!=feed.adjacent(end):
        raise ValueError("future day mismatch")
    if stamp>=feed.opening(day)-timedelta(minutes=5):
        if first:
            raise ValueError("registration too late, retry after the close")
        return missed(end,prior)
    prev=prior or {}
    refresh=first or prev.get("month")!=day[:7]
    i=len(p["dates"])
    if refresh:
        pl=policy.Planner(p)
        key,base=decision.reference(pl,int(day[:4]))
        a=risk.anchor(pl,i,key,base,day[:7])
    else:
        a=prev["anchor"]
    x=risk.signal(p,i,a["base"])
    state,targets=risk.advance(a,prev.get("state",{}),x,refresh)
    book={k:v for k,v in targets.items() if k in BOOKS}
    return dict(day=day,action="rebalance" if book else "hold",month=day[:7],
                anchor=a,state=state,info=dict(template=a["template"],active=a["active"],
                scale=state["v17"],legacy=state["v16"],**x),targets=book)


def settle(previous,order0,bar,first):
    d,overnight,intraday,rf=bar
    if order0["day"]!=d or not set(order0["targets"])<=set(BOOKS) or (first and set(order0["targets"])!=set(BOOKS)):
        raise ValueError("unregistered execution")
    states={}
    for k in BOOKS:
        old=previous[k]
        cash=old["cash"]*(1+(0 if first else rf))
        assets=[v*r for v,r in zip(old["assets"],overnight)]
        traded=0.
        if k in order0["targets"]:
            assets,cash,traded=engine.rebalance(assets,cash,order0["targets"][k],decision.FEE)
        closing=[v*r for v,r in zip(assets,intraday)]
        nav=sum(closing)+cash
        if len(closing)!=len(data.ETF) or not isfinite(nav) or nav<=0:
            raise ValueError("invalid portfolio")
        states[k]=dict(assets=closing,cash=cash,nav=nav,fees=old["fees"]+traded*decision.FEE)
    return states


def registration(x,stamp):
    end=feed.completed(stamp)
    cross=feed.validate(x,end,True)
    day=feed.adjacent(end)
    pending=order(feed.panel(x),day,stamp,True)
    return dict(registered=stamp.isoformat(),first=day,end=end,pending=pending,
                states=start_state(),source=digest(x),check=cross,code=code(),fee=decision.FEE,
                history=study.snapshot()["signature"],base="USD",simulation=True)


def history(deep=False):
    reg=load(REGISTER)
    item=reg["payload"]
    if item["code"]!=code() or item["simulation"] is not True:
        raise ValueError("paper code changed")
    if deep:
        x=source(item["source"])
        if digest(registration(x,datetime.fromisoformat(item["registered"])))!=reg["sha"]:
            raise ValueError("registration replay failed")
    head=reg["sha"]
    rows=[]
    for path in sorted((HOME/"days").glob("*.json")):
        obj=load(path)
        row=obj["payload"]
        day=feed.adjacent(item["end"])
        if (row["previous"]!=head or row["end"]!=day or path.stem!=day or
                row["pending"]["day"]!=feed.adjacent(day) or item["pending"]["day"]!=day):
            raise ValueError("chronology mismatch")
        if deep:
            x=source(row["source"])
            complete=x["calendar"][-1]
            feed.validate(x,complete,len(x["calendar"])>=1300)
            p=feed.panel(x)
            stamp=datetime.fromisoformat(row["sealed"])
            bar=p["daily"][p["dates"].index(day)]
            expect=settle(item["states"],item["pending"],bar,not rows)
            if day>feed.completed(stamp) or digest(expect)!=digest(row["states"]):
                raise ValueError("settlement replay failed")
            decision0=order(p,feed.adjacent(day),stamp,prior=item["pending"]) if day==complete else missed(day,item["pending"])
            if digest(decision0)!=digest(row["pending"]):
                raise ValueError("decision replay failed")
        head=obj["sha"]
        rows.append(row)
        item=row
    if (HOME/"checkpoint.json").exists():
        cp=load(HOME/"checkpoint.json")["payload"]
        keys=[reg["sha"]]+[digest(row) for row in rows]
        if cp["count"]>=len(keys) or keys[cp["count"]]!=cp["head"]:
            raise ValueError("missing or revised ledger tail")
    return reg,rows,head


def missed(day,prior):
    return dict(day=feed.adjacent(day),action="missed",targets={},
                **{k:prior[k] for k in ("anchor","month","state")})


def summary(deep=False):
    if not REGISTER.exists():
        return dict(registered=False)
    reg,rows,head=history(deep)
    initial=reg["payload"]
    last=rows[-1] if rows else initial
    pending=last["pending"]
    return dict(registered=initial["registered"],first=initial["first"],digest=reg["sha"],head=head,
                count=len(rows),last=last["end"] if rows else None,signal=initial["end"],
                next=pending["day"],action=pending["action"],info=pending.get("info"),
                missing=sum(r["pending"]["action"]=="missed" for r in rows),
                nav={k:v["nav"] for k,v in last["states"].items()},
                status=read(STATUS) if STATUS.exists() else {})


def register():
    if REGISTER.exists():
        raise ValueError("already registered")
    end=feed.completed(feed.now())
    cached=market.BASE/"data/mandate"/f"check-{end}.json"
    x=read(cached) if cached.exists() else feed.download(end,True)
    store_source(x)
    item=registration(x,feed.now())
    stamp=feed.now()
    if stamp>=feed.opening(item["first"])-timedelta(minutes=5):
        raise ValueError("missed cutoff")
    item["registered"]=stamp.isoformat()
    commit(REGISTER,item)


def tick():
    reg,rows,head=history()
    item=rows[-1] if rows else reg["payload"]
    end=feed.completed(feed.now())
    if item["end"]>end:
        raise ValueError("clock moved backwards")
    if item["end"]==end:
        return
    full=True
    x=feed.download(end,full)
    feed.validate(x,end,full)
    p=feed.panel(x)
    if item["end"] not in p["dates"][2:]:
        raise ValueError("cannot bridge gap")
    sha=store_source(x)
    start=p["dates"].index(item["end"])+1
    for bar in p["daily"][start:]:
        day=bar[0]
        if day!=feed.adjacent(item["end"]):
            raise ValueError("missing session")
        states=settle(item["states"],item["pending"],bar,day==reg["payload"]["first"])
        stamp=feed.now()
        pending=order(p,feed.adjacent(day),stamp,prior=item["pending"]) if day==end else missed(day,item["pending"])
        stamp=feed.now()
        if stamp>=feed.opening(pending["day"])-timedelta(minutes=5):
            pending=missed(day,item["pending"])
        item=dict(previous=head,end=day,source=sha,sealed=stamp.isoformat(),states=states,pending=pending)
        commit(HOME/"days"/(day+".json"),item)
        head=digest(item)


def run(action):
    with lock():
        if action in ("register","tick"):
            try:
                (register if action=="register" else tick)()
            except Exception as exc:
                save(STATUS,dict(state="paused",time=feed.now().isoformat(),reason=type(exc).__name__))
                raise
            _,rows,head=history()
            cp=dict(count=len(rows),head=head)
            save(HOME/"checkpoint.json",dict(payload=cp,sha=digest(cp)))
            save(STATUS,dict(state="ok",time=feed.now().isoformat()))
        print(json.dumps(summary(action=="audit"),ensure_ascii=False))
