"""Independent standard-library reconstruction of GPT portfolios from anonymous votes."""
from pathlib import Path
from statistics import fmean
from math import isclose
import gzip,hashlib,json

ROOT=Path(__file__).resolve().parents[1]/"docs"
PIN="089c02a8d6ac19107872a5a27db5cc41d53dd5a1898bb09ae79d569683c5fad3"


def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()


def read(name,pin):
    data=(ROOT/("v31-"+name)).read_bytes()
    z=json.loads(gzip.decompress(data) if name.endswith("gz") else data)
    if digest(z["payload"])!=pin or z["sha"]!=pin:
        raise ValueError(name)
    return z["payload"]


def vote(key,pairs,replies,flip=False):
    ids=[]
    for n,pair in enumerate(pairs):
        swap=int(digest([31,key,pair]),16)%2
        name=("reverse-" if flip else "")+key
        answer=replies[name]["reply"][f"p{n:02d}"]
        ids.append(pair[swap^int(flip)^"AB".index(answer)])
    return ids


def main():
    z=read("report.json",PIN)
    panel,_,answers,changes,rev=[read(n,h) for n,h in zip(
        ["panel.json.gz","forward.json.gz","answers.json","rights.json.gz","reversed.json"],z["inputs"])]
    ps={p["year"]:p for p in panel["panels"]}
    for item in changes:
        ps[item["year"]]["outcomes"][item["h"]]["rows"][item["key"]]=item["value"]
    cost=.999/1.001
    for h,report in z["returns"].items():
        spy=[]
        for name,replies in (("gpt",answers["replies"]),("reverse",rev)):
            net=[]
            for row in report["rounds"]:
                p=ps[row["year"]]
                pool=sorted(p["pool"],key=lambda r:(-r["full"],r["cik"]))
                pairs=[[a["cik"],b["cik"]] for a,b in zip(pool[:20],pool[20:40])]
                ids=vote("invest"+str(p["year"]),pairs,replies,name=="reverse")
                tape=p["outcomes"][h]
                spy.append(tape["spy"]*cost-1)
                values=[]
                for i in ids:
                    r=tape["rows"][str(i)]
                    values.append({"unknown":0,"cash":1}.get(r["state"],r["gross"]*cost))
                v=fmean(values)-1-int(h)*.0228
                saved=row["groups"][name]
                if ids!=saved["ids"] or not isclose(v,saved["stress"],abs_tol=1e-10):
                    raise ValueError((row["year"],name))
                net.append(v)
            if not isclose(fmean(net),report["arms"][name]["stress"]) or not isclose(fmean(spy),report["spy"]):
                raise ValueError(h)
            print(h,name,f"{fmean(net):.2%}",f"SPY {fmean(spy):.2%}")
    for lane,d in z["pairs"].items():
        seen=set()
        for year in ps:
            items=[r for r in d["rows"] if r["year"]==year]
            pairs=[[r["winner"],r["other"]] for r in items]
            selected=vote(lane+str(year),pairs,answers["replies"])
            for (a,b),i,r in zip(pairs,selected,items):
                if a in seen or b in seen or i!=r["chosen"] or int(i==a)!=r["gpt"]:
                    raise ValueError(lane)
                seen.update([a,b])
        if len(seen)!=2*d["n"] or sum(r["gpt"] for r in d["rows"])!=d["correct"]:
            raise ValueError("pairs")
    print("V31 independent replay OK")


if __name__=="__main__":
    main()
