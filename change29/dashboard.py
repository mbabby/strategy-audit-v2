"""Self-contained browser inspection of the 12-month cohorts."""
import json
from .source import PLAN,REVIEWS,TAPE,RESULT,DOC,load,digest
from .decide import unpack,decide
from .rules import need

def encode(data):
    return json.dumps(data,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")


def build():
    plan,reviews,tape,report=[load(p)["payload"] for p in (PLAN,REVIEWS,TAPE,RESULT)]
    votes=unpack(plan,reviews)
    records=list(decide(plan,votes))
    need(report["tape"]==digest(tape) and tape["binding"]["reviews"]==digest(reviews)
         and tape["binding"]["holdings"]==digest([r["held"] for r in records]),"report links")
    lines=[]
    for i,(r,m) in enumerate(zip(report["annual"],plan["months"])):
        d=records[i]
        need(r["held"]==d["held"],"display holdings")
        companies=[]
        for j in sum(m["pairs"],[]):
            x=m["pool"][j]
            a=x["acc"]
            v=votes[a]["E"][1] if j in d["scores"]["E"] else {}
            y=tape["actual"].get(a)
            leg=tape["periods"]["12"][i]["legs"][j]
            companies.append([x["symbol"],j in r["held"]["B"],j in r["held"]["F"],
                x["implied"],v.get("growth"),v.get("p"),v.get("grounded"),y["change"] if y else None,
                None if leg["missing"] or leg["unresolved"] else leg["net"],v.get("finding"),v.get("test"),
                x["cik"],a,plan["cases"][a]["previous"] if v else None])
        lines.append(dict(entry=r["entry"],exit=r["exit"],stocks=companies,
                          net=[r["stats"][k]["net"] for k in "ABCDEFGH"]+[r["spy"]]))
    path=DOC.parent/"runs"/"v29.html"
    path.parent.mkdir(exist_ok=True)
    path.write_text((DOC.parent/"change29/view.html").read_text().replace("__DATA__",encode(lines)))
    print(path)
    return path
