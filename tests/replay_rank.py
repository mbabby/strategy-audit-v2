"""Standalone Python 3.9+ replay. Shuffle adverse flags only among excerpt-eligible slots."""
import hashlib
import json
from pathlib import Path
from random import Random
from statistics import fmean
from itertools import combinations
from math import isclose

DOC=Path(__file__).resolve().parents[1]/"docs"


def read(key,sha):
    data=json.loads((DOC/f"v28-{key}.json").read_bytes())
    raw=json.dumps(data["payload"],ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
    assert hashlib.sha256(raw).hexdigest()==data["sha"]==sha
    return data["payload"]


def rank(pool):
    ranks=[[] for x in pool]
    for k in ("cash","quality","value","growth","momentum","balance"):
        vs=sorted(x[k] for x in pool if x[k] is not None)
        for i,x in enumerate(pool):
            y=x[k]
            ranks[i].append(.5 if y is None else (vs.index(y)+(vs.count(y)-1)/2)/(len(vs)-1))
    return [round(fmean(v),10) for v in ranks]


def trial(m,legs):
    pool=m["pool"]
    r=rank(pool)
    edges=[]
    for i,a in enumerate(pool[:20]):
        for j,b in enumerate(pool[20:],20):
            if (a["sector"]==b["sector"] and a["cik"]!=b["cik"] and
                None not in [a["vol"],b["vol"],a["beta"],b["beta"]] and
                abs(a["vol"]-b["vol"])<=.10 and abs(a["beta"]-b["beta"])<=.25):
                edges.append((round(r[i]-r[j],10),a["sic"][:2]!=b["sic"][:2],i,j))
    pairs=[]
    for _,_,i,j in sorted(edges):
        if not any(i==x or j==y for x,y in pairs):
            pairs.append([i,j])
        if len(pairs)==6:
            break
    assert pairs==m["pairs"]
    def net(p):
        return sum((legs[j]["net"]-legs[i]["net"])/20 for i,j in p[:4])-.0012
    def effect(flags):
        def order(pair):
            i,j=pair
            return round(r[i]-r[j]+.1*((j in flags)-(i in flags)),10)
        return net(sorted(pairs,key=order))-net(pairs)-.0012
    return net(pairs),effect


def replay():
    if not __debug__:
        raise ValueError("run without -O")
    p=read("plan","dd982f3581c01e7468c0164dc6c4ff928b8d15de622c45b70a222dfb966dc8d0")
    reviews=read("reviews","e184796b56a1742eb4b69b70be294b2dd41ef94a4e908d4bf587783801d8c09e")
    t=read("outcomes","426b9bd2a1d37db5805cd1c13257aede0e8e4b8a4edcf3ec3868c6b8209e8fda")
    result=read("summary","d2ac5399fa98e148af72c6c44d573845f946386ef6e0b2135b2da5017f239252")["result"]
    steps=[]
    actual=[]
    permutations=[]
    for i,m in enumerate(p["months"]):
        delta,effect=trial(m,t["rows"][i]["legs"])
        steps.append(delta)
        if str(i) in p["pins"]:
            slots=p["pins"][str(i)]["slots"]
            votes=reviews["records"][str(i)]["rows"]
            flags={slots[k] for k,v in votes.items() if v["grounded"]}
            actual.append(effect(flags))
            permutations.append([effect(f) for f in combinations(slots.values(),len(flags))])
    assert len(steps)==144 and len(actual)==10
    for segment,sample in [("history",steps[:120]),("extended",steps[120:]),("strict",steps[131:])]:
        assert isclose(fmean(sample),result[segment]["RA"]["net"],abs_tol=1e-12)
    assert isclose(fmean(actual),result["GR"]["net"],abs_tol=1e-12)
    rng=Random(2817)
    placebo=sorted(fmean(rng.choice(v) for v in permutations) for _ in range(10000))
    print("R-A",fmean(steps[:120]),"G-R",fmean(actual),"G-R ex best two",fmean(sorted(actual)[:-2]))
    print("Shuffled mean, 2.5%, 97.5%, count >= observed (of 10000)",
          fmean(placebo),placebo[249],placebo[9749],sum(v>=fmean(actual)-1e-12 for v in placebo))
    print("V28 independent replay OK")


if __name__=="__main__":
    replay()
