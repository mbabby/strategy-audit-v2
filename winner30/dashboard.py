"""Offline cohort inspector. Only numeric outcomes, source keys and derived scores leave the archive."""
import json
from .inputs import DOC
from .policy import score


def encode(data):
    return json.dumps(data,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")


def build(ms,tape,result):
    bundle={}
    for h,part in result["periods"].items():
        rows=[]
        for m,r,summary in zip(ms,tape,part["rows"]):
            p=r["periods"][h]
            pool=m["pool"]
            scores=score(pool)
            names=[]
            for j in m["chosen"]["full"]:
                x=pool[j]
                s=x["symbol"]
                y=p["legs"][s]
                names.append(dict(symbol=s,prior=x["prior"],net=y["net"],state=y["state"],rd=x["research"],
                            growth=x["growth"],industry=x["sales"],tech=x["technology"],acc=x["acc"],
                            cik=x["cik"],score=scores["full"][j],exits=p["exits"][s],reviews=[
                            v for v in m["reviews"][s] if v["q"]<int(h)]))
            rows.append(dict(entry=m["entry"],end=p["end"],stocks=names,
                             arms={k:x["net"] for k,x in summary["arms"].items()}))
        bundle[h]=dict(rows=rows,portfolio=part["portfolio"],early=part["early"],exits=part["exits"])
    path=DOC.parent/"runs"/"v30.html"
    path.parent.mkdir(exist_ok=True)
    path.write_text((DOC.parent/"winner30/view.html").read_text().replace("__DATA__",encode(bundle)))
    return path
