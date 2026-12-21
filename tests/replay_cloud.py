"""Independent stdlib reconstruction. No imports from the strategy or inference clients."""
from pathlib import Path
from statistics import mean
from hashlib import sha256
from math import isclose,prod
import gzip
import json

ROOT=Path(__file__).resolve().parents[1]/"docs"


def unpack(name,pin=None):
    b=(ROOT/("v34-"+name)).read_bytes()
    box=json.loads(gzip.decompress(b) if name.endswith(".gz") else b)
    raw=json.dumps(box["payload"],sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()
    if sha256(raw).hexdigest()!=box["sha"] or (pin and box["sha"]!=pin):
        raise ValueError(name)
    return box["payload"]


def replay():
    z=unpack("report.json","35204602ed4296425adaeae7c4f33d52b131dd447f5a0a81fe175d53fbcb895b")
    src,plans,answers=[unpack(s,h) for s,h in zip(["panel.json.gz","design.json","votes.json"],z["hashes"])]
    info=unpack("diagnostics.json")
    extra=unpack("controls.json",info["hash"])
    arms=["plain","deep","bear","sham","role","shuffle","hidden"]
    errors={a:[] for a in arms}
    profits={a:[] for a in arms+["spy","equal"]}
    for n,(p,r) in enumerate(zip(plans["rounds"],z["quarters"])):
        start,stop=p["day"],r["stop"]
        names=[x["symbol"] for x in p["rows"]]
        actual=[]
        for x in p["rows"]:
            seq=src["fs"][x["symbol"]]
            j=next(i for i,y in enumerate(seq) if y["acc"]==x["acc"])
            if not seq[j]["filed"]<start<seq[j+1]["end"]<seq[j+1]["filed"]:
                raise ValueError("timing")
            actual.append(round((seq[j+1]["sales"]/seq[j-3]["sales"]-1)*100,4))
        def multiple(s):
            bars=[(px,div) for d,px,div in src["tape"][s] if start<=d<=stop]
            units=1/bars[0][0]
            for px,div in bars[1:]:
                units+=units*div/px
            return round(units*bars[-1][0],10)
        for a in profits:
            if a in ("spy","equal"):
                top=["SPY"] if a=="spy" else names
            else:
                key=start+"-"+a
                control=key in extra["answers"]
                votes=(extra if control else answers)["answers"][key]["reply"]
                v=[votes[f"x{i}"] for i in range(len(names))]
                errors[a].extend(abs(y["growth"]-t) for y,t in zip(v,actual))
                top=[s for _,s in sorted((-row["edge"],s) for s,row in zip(names,v))[:3]]
                expected=info["controls"][a]["picks"][n] if control else r["portfolios"][a]["names"]
                if top!=expected:
                    raise ValueError((start,a,"pick"))
            ret=mean(multiple(s) for s in top)*999/1001-1-(0 if a=="spy" else .0057)
            ref=(r["portfolios"][a]["net"] if a in r["portfolios"]
                 else info["controls"][a]["returns"][n])
            if not isclose(ret,ref,abs_tol=1e-9):
                raise ValueError((start,a,"payoff"))
            profits[a].append(ret)
    for a,values in errors.items():
        ref=z["quality"].get(a) or info["controls"][a]["metrics"]
        if len(values)!=112 or not isclose(mean(values),ref["growth"]):
            raise ValueError(a)
    for a,series in profits.items():
        print(a,"MAE",round(mean(errors[a]),3) if a in errors else "-",
              "geometric",f"{prod(1+x for x in series)**(4/len(series))-1:.2%}")
    print("V34 independent replay OK")


if __name__=="__main__":
    replay()
