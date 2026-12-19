"""Compile all decisions from the sealed forecasts. No prices after the signal."""
from collections import defaultdict
from random import Random
from decision27 import digest,MODEL
from rank28.policy import holdings
from .research import protocol
from .rules import need,slate,select,spread,implied,PROTOCOL
from datetime import date


def unpack(plan,reviews):
    pins=plan["pins"]
    signals={k:plan[k] for k in ("cases","months","extra","annual","issuers","new_docs")}
    need(plan==protocol(signals,pins) and MODEL=="gpt-6.3-astra","version")
    need(digest(plan)==reviews["plan"] and len(pins)==len(reviews["records"]),"receipt")
    by_acc=defaultdict(dict)
    for pin,r in zip(pins,reviews["records"]):
        arm=pin["arm"]
        need(pin["binding"]==r["binding"] and pin["ids"].keys()==r["votes"].keys(),"pin")
        for k,a in pin["ids"].items():
            v=r["votes"][k]
            c=plan["cases"][a]
            need(arm in ("D","E") and arm not in by_acc[a] and
                 c["prior_filed"]<c["filed"]<pin["cutoff"] and
                 350<=(date.fromisoformat(c["end"])-date.fromisoformat(c["prior_end"])).days<=380,
                 "accession clock")
            need(type(v["grounded"])==bool,"grounding")
            if arm=="E":
                need(0<=v["p"]<=100 and -20<=v["growth"]<=20,"probability or growth")
            by_acc[a][arm]=(pin["cutoff"],v)
    need(by_acc.keys()==plan["cases"].keys() and all("E" in r for r in by_acc.values()),"missing vote")
    return by_acc


def effects(day,x,delta,rec):
    if "E" not in rec or rec["E"][0]>day:
        return {}
    e=rec["E"][1]
    d=rec.get("D")
    c=.1 if delta>=1 else -.1 if delta<=-1 else 0
    single=-.1 if d and d[0]<=day and d[1]["grounded"] else 0
    # A probability above 35% penalizes the company. Do not impute absent quotes.
    score=max(-.1,min(.1,(35-e["p"])*.002)) if e["grounded"] else 0
    price=spread(e["growth"]/100,x["implied"]) if e["grounded"] else 0
    return dict(C=c,D=single,E=score,F=score+price,H=spread(x["growth"],x["implied"]))


def shuffled(pairs,values,rng):
    src=sorted(values)
    targets=src.copy()
    rng.shuffle(targets)
    return select(pairs,{j:values[k] for j,k in zip(src,targets)})


def decide(plan,answers):
    cases=plan["cases"]
    need(len(plan["months"])==144,"months")
    for i,m in enumerate(plan["months"]):
        pool=m["pool"]
        need(m["signal"]<m["entry"] and all(x["filed"]<m["signal"] for x in pool)
             and len({x["cik"] for x in pool})==len(pool),"pool")
        pairs=slate(pool)
        need(pairs==m["pairs"],"slate")
        scores={k:{} for k in "CDEFH"}
        projected={}
        for j in sum(pairs,[]):
            x=pool[j]
            a=x["acc"]
            need(all((v is None and w is None) or
                     (None not in (v,w) and abs(v-w)<1e-8)
                     for v,w in zip(implied(x["multiple"],1.),x["implied"])),"reverse DCF")
            if a not in cases:
                continue
            c=cases[a]
            need(not c["outside"] and c["filed"]==x["filed"] and c["cik"]==x["cik"],"issuer")
            values=effects(m["signal"],x,c["delta"],answers[a])
            for k,v in values.items():
                scores[k][j]=v
            if values and answers[a]["E"][1]["grounded"]:
                projected[j]=answers[a]["E"][1]["growth"]/100
        pick=dict(A=[],B=pairs[:4],G=shuffled(pairs,scores["E"],Random(PROTOCOL["seed"]+i)))
        for k,v in scores.items():
            pick[k]=select(pairs,v)
        need(all(len(pick[k])==len(pick["B"]) for k in "CDEFGH"),"trade count")
        yield dict(held={k:holdings(v) for k,v in sorted(pick.items())},scores=scores,growth=projected)
