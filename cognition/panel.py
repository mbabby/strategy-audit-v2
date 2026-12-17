"""Build blind packs from as-filed records. Future reports are used only in settlement."""
import re
from collections import Counter,defaultdict
from statistics import median
from datetime import date
from earning import accounts,model
from reading import index
from value.engine import cashflow
from factors.study import seal
from .archive import HOME,RUN,digest,read,save
from . import guidance

YEARS=range(2014,2024)
BUDGET=24
SEED="v22-fixed-01"


def level(x):
    sales=model.first(x,"contracts","sales","revenue")
    flow=cashflow(x)
    if sales and sales>0 and flow is not None and "operating" in x:
        return [sales,x["operating"]/sales,flow]


def change(now,then,assets):
    return [now[0]/then[0]-1,now[1]-then[1],(now[2]-then[2])/assets]


def features(f):
    a=f["years"][0].get("assets",0)
    now,prev,older=map(level,f["years"])
    if not (now and prev and a>=1e8) or 60<=int(f["sic"][:2])<=67:
        return
    trend=change(now,prev,a)
    if abs(now[1])>1 or abs(prev[1])>1 or abs(now[2]/a)>2 or not .01<now[0]/a<15:
        return
    history=[trend]
    if older:
        history.append(change(prev,older,a))
    return dict(level=now,assets=a,trend=trend,typical=[median(c) for c in zip(*history)])


def future(annual):
    seq=defaultdict(dict)
    for f in annual:
        seq[f["cik"]].setdefault(f["end"],f)
    labels={}
    for group in seq.values():
        reports=sorted(group.values(),key=lambda x:x["end"])
        for f,g in zip(reports,reports[1:]):
            if 330<=model.gap(f["end"],g["end"])<=400 and f["filed"]<g["filed"]:
                labels[f["acc"]]=g
    return labels


def resolve(x,g):
    if g and level(g["years"][0]):
        return dict(target=g["acc"],reported=g["filed"],actual=change(level(g["years"][0]),x["level"],x["assets"]))
    return dict(target=None,reported=None,actual=None)


def clean(text,name):
    for t in re.findall("[a-zA-Z]{4,}",name):
        if t.lower() not in ("incorporated","corp","company","limited","group","holdings","international"):
            text=re.sub(r"\b"+t+r"\b","Issuer",text,flags=re.I)
    return re.sub(r"\b(?:19|20)\d\d\b","YEAR",text.replace("<|","").replace("|>",""))[:385]


def pack(f,parts,x,contract,history):
    roles={}
    for role in ("main","bear"):
        options=parts[role][:4]
        roles[role]=[dict(text=clean(p["text"],f["name"]),section=p["section"],hash=digest(p)) for p in options]
    plan=None
    if contract["status"]=="guidance":
        plan=round((contract["low"]+contract["high"])/2/x["assets"],5)
    return dict(roles=roles,trend=[round(v,5) for v in x["trend"]],margin=round(x["level"][1],5),
                cash=round(x["level"][2]/x["assets"],5),plan=plan,prior=history["n"],near=history["near"])


def sample(pool):
    choices=[]
    for year in YEARS:
        seen=set()
        for x in sorted((x for x in pool if x["year"]==year),key=lambda x:digest([SEED,x["acc"]])):
            if x["cik"] not in seen:
                seen.add(x["cik"])
                choices.append(x["acc"])
            if len(seen)==BUDGET:
                break
        if len(seen)!=BUDGET:
            raise ValueError("too few filings")
    return choices


def prepare(verify=False):
    docs,idx=index.load()
    passages=read(HOME/"passages.json")
    if passages["index"]!=idx or passages["sha"]!=digest(passages["rows"]):
        raise ValueError("wrong filing collection")
    annual,src=accounts.load("annual")
    outcomes=future(annual)
    ledger=[]
    pool=[]
    packs={}
    for f in annual:
        acc=f["acc"]
        if acc not in passages["rows"]:
            continue
        d=docs[acc]
        if any(d[k]!=f[k] for k in ("filed","end","cik")):
            raise ValueError("mismatched accession")
        p=passages["rows"][acc]
        c=guidance.contracts(f,p)
        meta=dict(acc=acc,cik=f["cik"],filed=f["filed"],end=f["end"])
        if c["candidates"]:
            ledger.append({**meta,**c,**guidance.settle(c,outcomes.get(acc))})
        x=features(f)
        if x is None or not p["main"] or not p["bear"]:
            continue
        h=guidance.known(ledger,f["cik"],f["filed"])
        packs[acc]=pack(f,p,x,c,h)
        pool.append(dict(**meta,year=int(f["filed"][:4]),name=f["name"],history=h,**x))
    ids=sample(pool)
    inputs={a:packs[a] for a in ids}
    # Seal selection and model inputs before attaching any forecast targets.
    key=seal(RUN/"sample.json",dict(inputs=digest(inputs),ids=ids,idx=idx,
        source=src["sha"],population=digest(pool),passages=passages["sha"]),verify)
    if not verify:
        save(HOME/"blind.json",inputs)
    if digest(read(HOME/"blind.json"))!=digest(inputs):
        raise ValueError("blind packs")
    records=[dict(**x,**resolve(x,outcomes.get(x["acc"]))) for x in pool]
    seal(HOME/"panel.json",dict(sample=key,records=records,ledger=ledger),verify)
    print("V22 eligible",len(pool),"blind sample",len(ids),"guidance",dict(Counter(x["status"] for x in ledger)))
