"""Independent event replay from the SEC-derived panel, archived prices and ballots."""
import gzip
import json
from statistics import mean,median
from pathlib import Path
from math import isclose
from hashlib import sha256

DOC=Path(__file__).resolve().parents[1]/"docs"


def read(name):
    b=(DOC/name).read_bytes()
    x=json.loads(gzip.decompress(b) if name.endswith(".gz") else b)
    payload=x["payload"]
    if sha256(json.dumps(payload,ensure_ascii=False,separators=(",",":"),sort_keys=True).encode()).hexdigest()!=x["sha"]:
        raise ValueError(name)
    return payload


def check(a,b):
    if not isclose(a,b,abs_tol=1e-9):
        raise ValueError((a,b))


def replay():
    z=read("v35-report.json")
    tape=read("v35-prices.json")
    facts=read("v34-panel.json.gz")["fs"]
    votes=read("v35-votes.json")["answers"]
    estimates=json.loads((DOC/"v35-estimates.json").read_text())
    rows={e["key"]:e for e in z["events"]}
    history={}
    errors={k:[] for k in ("guide","market","calibrated","full","blind","anchors")}
    net={k:{} for k in ("full","blind","anchors","bias","spy","all","passive")}
    for e in sorted(estimates,key=lambda x:x["released"]):
        c=e["consensus"]
        if not c:
            continue
        symbol=e["symbol"]
        key=symbol+"-"+e["released"]
        rec=rows[key]
        j=e["round"]
        fs=facts[symbol]
        idx=next(i for i,r in enumerate(fs) if r["filed"]>=e["released"])
        actual=fs[idx]["sales"]/1e6
        baseline=fs[idx-4]["sales"]/1e6
        check(actual,rec["truth"]["actual"])
        p=tape[key]
        event=e["released"]
        entry=max(d for d,_,_ in p["SPY"] if d<event)
        if not c["date"]<entry<event<=fs[idx]["filed"]:
            raise ValueError(key)
        def factor(s,first=False):
            b=[(v,div) for d,v,div in p[s] if d>=entry]
            if first:
                b=b[:3]
            n=1/b[0][0]
            for price,cash in b[1:]:
                n+=n*cash/price
            return round(n*b[-1][0],10)
        stock,index=factor(symbol),factor("SPY")
        check(factor(symbol,True)-factor("SPY",True),rec["post"]["reaction"])
        prior=history.setdefault(symbol,[])
        bias=median(prior[-4:]) if prior else 0
        m=c["value"]
        prior.append(round(100*(actual/m-1),4))
        preds=dict(guide=mean(e["range"]),market=m,calibrated=round(m*(1+bias/100),6))
        picks=dict(all=True,passive=True,spy=False,bias=preds["calibrated"]>=m*1.01)
        for k in ("full","blind","anchors"):
            v=votes[key+"-"+k]["reply"]
            preds[k]=baseline*(10000+v["growthBp"])/10000
            picks[k]=preds[k]>=1.01*m and v["beat"]>=60 and v["up"]>=55
        for k,v in preds.items():
            errors[k].append(abs(v-actual)*100/actual)
            check(v,rec["predictions"][k])
        for k,buy in picks.items():
            r=(stock*999/1001 if buy else index)-1-(0 if k in ("passive","spy") else .0057)
            check(r,rec["returns"][k])
            net[k].setdefault(j,[]).append(r)
    for k,v in errors.items():
        check(mean(v),z["accuracy"][k]["mape"])
        print(k,"MAPE",round(mean(v),4))
    for k,v in net.items():
        value=mean(mean(a) for a in v.values())
        check(value,z["combined"]["returns"][k])
        print(k,"net",f"{value:.3%}")
    if len(rows)!=53 or len(votes)!=159 or len(net["full"])!=14:
        raise ValueError("incomplete")
    print("V35 independent replay OK")


if __name__=="__main__":
    replay()
