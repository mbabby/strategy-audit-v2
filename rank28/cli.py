"""Public replay or private archive verification. No model calls."""
import json
from .inputs import DOC,PLAN,TAPE,REPORT,REVIEWS,load,lock,build,outcomes,checksum
from .policy import require,holdings
from .evidence import collect,digest,YEARS
from .score import summary,replay,trap


def research(rows,data,reviews):
    records=[]
    for i in YEARS:
        m=rows[i]["month"]
        t=rows[i]["tape"]
        for key,j in data["pins"][str(i)]["slots"].items():
            vote=reviews["records"][str(i)]["rows"][key]
            x=m["pool"][j]
            ret=t["legs"][j]
            url="https://www.sec.gov/Archives/edgar/data/{}/{}/{}-index.htm".format(
                x["cik"],x["acc"].replace("-",""),x["acc"])
            records.append(dict(entry=m["entry"],deadline=m["exit"],symbol=x["symbol"],source=url,
                item="7",ref=key,grounded=vote["grounded"],net=ret["net"],trap=trap(ret,t["spy"]["net"]),
                held={k:j in holdings(rows[i]["pairs"][k]) for k in ("R","G")},
                finding=vote["finding"],falsifier=vote["falsifier"]))
    return records


def run(task):
    data=load(PLAN)["payload"]
    reviews=load(REVIEWS)["payload"]
    if task in ("verify","export"):
        months,quotes,p=build()
        collect(months,quotes)
        raw=dict(plan=digest(data),reviews=digest(reviews),rows=outcomes(p,months))
        if task=="export":
            lock(TAPE,raw)
        require(load(TAPE)["payload"]==raw,"private settlement")
    tape=load(TAPE)["payload"]
    require(tape["plan"]==digest(data) and tape["reviews"]==digest(reviews),"tape")
    rows=replay(data,reviews,tape["rows"])
    ledger=research(rows,data,reviews)
    result=dict(tape=digest(tape),code=checksum(DOC.parent/"rank28/score.py"),
                result=summary(rows),evidence=ledger)
    if task=="export":
        lock(REPORT,result)
    require(load(REPORT)["payload"]==result,"result")
    print(json.dumps(result["result"],indent=2,ensure_ascii=False))
    print("V28 OK",len(rows),"months",len(ledger),"reviews",digest(result))
