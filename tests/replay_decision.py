"""Independent replay from V27 issuer-level settlements, no project imports."""
import csv
import hashlib
from itertools import combinations,product
import json
from pathlib import Path
from statistics import mean
from math import isclose

DOC=Path(__file__).resolve().parents[1]/"docs"


def read(key,pin):
    obj=json.loads((DOC/f"v27-{key}.json").read_bytes())
    data=obj["payload"]
    b=json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()
    assert hashlib.sha256(b).hexdigest()==obj["sha"]==pin
    return data


def risk(s):
    f=s["history"]
    return round(.4*(1-min(1.5,f[0]/f[1]))+.2*(1-min(1.5,f[0]/f[-1]))+
                 .25*(1-min(1,s["roc"]/.25))+.15*(1-min(1,s["equity"]/.6)),8)


def replay():
    if not __debug__:
        raise RuntimeError("run without -O")
    plan=read("plan","7fdee2aa66244508bd9cf72285c8e6dc1e9c5d34f557632813df925150794267")
    replies=read("reviews","1ff338f491a8aae5ec6ccb93bdd6cb4848021344af3f1c5c6d7a88a61aa411dd")["records"]
    tape=read("tape","3e021f26b67d6b81a044a421638bba672f351f88465349803a41a7dd4c16c3d1")["settlements"]
    with (DOC/"v19-cohorts.csv").open() as f:
        ref={int(x["i"]):x for x in csv.DictReader(f) if x["arm"]=="quality" and x["h"]=="12"}
    assert len(plan["months"])==len(tape)==10 and len(replies)==80
    net=[[],[],[]]
    traps=[0,0,0]
    space=[]
    for r,(m,quotes) in enumerate(zip(plan["months"],tape),1):
        pool=m["pool"]
        assert m["i"]==(r-1)*12 and m["signal"]<m["entry"]==ref[m["i"]]["entry"]
        assert all(s["filed"]<m["signal"] for s in pool)
        assert pool==sorted(pool,key=lambda s:(-s["margin"],s["symbol"]))
        original=[x["symbol"] for x in pool[:20]]
        quant=original.copy()
        gpt=original.copy()
        pairs=[]
        chosen=set()
        for i in sorted(range(20),key=lambda i:-risk(pool[i])):
            x=pool[i]
            if x["vol"] is None or len(x["ids"])<2:
                continue
            rivals=[(x["sic"][:2]!=s["sic"][:2],j) for j,s in enumerate(pool)
                    if j>=20 and j not in chosen and s["vol"] is not None and s["sector"]==x["sector"]
                    and abs(s["vol"]-x["vol"])<=.1 and len(s["ids"])>=2 and risk(x)-risk(s)>=.05]
            if rivals:
                j=min(rivals)[1]
                pairs.append([i,j])
                chosen.add(j)
            if len(pairs)==4:
                break
        assert pairs==m["pairs"]
        diffs=[]
        for u,(i,j) in enumerate(pairs,1):
            q=pool[j]["symbol"]
            answers=[replies[f"r{r:02}-{u}-{k}"]["reply"] for k in (0,1)]
            quant[i]=q
            if all(a["choice"]=="replace" and a["confidence"]>=60 for a in answers):
                gpt[i]=q
            diffs.append((quotes[q]["net"]-quotes[original[i]]["net"])/20)
        space.append([sum(c) for c in combinations(diffs,len(set(gpt)-set(original)))])
        for arm,stocks in enumerate([original,quant,gpt]):
            assert len(set(stocks))==20
            values=[]
            for s in stocks:
                v=quotes[s]
                assert not v["unresolved"] and not v["missing"] and v["entry"]==m["entry"]
                assert v["exit"]==ref[m["i"]]["exit"]
                values.append(v["net"])
                traps[arm]+=int(v["net"]<=min(-.2,quotes["SPY"]["net"]-.1))
            if arm==0:
                assert isclose(mean(values),float(ref[m["i"]]["net"]),abs_tol=1e-10)
            net[arm].append(mean(values)-[.0216,.0228,.024][arm])
    averages=list(map(mean,net))
    threshold=averages[2]-averages[0]+.0024
    random=[mean(t) for t in product(*space)]
    assert (len(random),sum(x>=threshold-1e-12 for x in random))==(384,84)
    assert traps==[22,23,22] and [round(x,6) for x in averages]==[.105246,.120308,.105141]
    print("V27 replay OK: 10 years, 80 reviews, 600 stock-years, 384 combinations",averages,traps)


if __name__=="__main__":
    replay()
