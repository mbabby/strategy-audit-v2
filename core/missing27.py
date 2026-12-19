"""V26 recovery ledger. Never included in a V27 decision prompt or a return calculation."""
from datetime import date
import json
from decision27 import DOC,need,checksum,load
from cycle26.data import change,label

EVENTS=DOC/"v27-events.json"
FIELDS=DOC/"v27-fields.json"


def files():
    archive=load(DOC/"v26-sample.json")
    need(archive["sha"]=="ac544e6111aaa08389e982541b6dcff92202c7cc2104007083e24f8584ca75e5","sample")
    need(checksum(EVENTS)=="5d0f55ed6b2a6d1a6e6cfd357d9d137ff46fc1e42df98b1e53555af9238384b2","events")
    need(checksum(FIELDS)=="8ccedf1764c499c91a468e8565dcb13b910685cea18fa2559260e1f2bbe7eb5c","fields")
    rows=[x for x in archive["payload"]["rows"] if x["role"]=="test" and not x["label"]]
    return rows,json.loads(EVENTS.read_bytes()),json.loads(FIELDS.read_bytes())


def reconcile(rows,events,patches):
    index={x["cik"]:x for x in rows}
    need(len(index)==len(events)==len(rows)==116 and set(index)=={x["cik"] for x in events},"scope")
    lookup={}
    for p in patches:
        key=p["cik"],p["year"]
        need(key not in lookup and key[0] in index and key[1] in (2,3),"duplicate or foreign")
        x=index[p["cik"]]
        t=x["follow"][key[1]-2]
        need(t["reason"] in ("no_report","fields") and t["n"]>=5 and p["sales"]>0,"invalid repair")
        need(x["filed"]<p["filed"]<str(int(x["filed"][:4])+4) and p["end"]<p["filed"],"timing")
        need(abs((date.fromisoformat(p["end"])-date.fromisoformat(x["end"])).days-365*key[1])<=38,"period")
        need(p["source"].endswith(f'/{p["cik"]}/{p["acc"].replace("-","")}/{p["acc"]}-index.htm'),"link")
        if t["reason"]=="fields":
            need(all(p[k]==t[k] for k in ("acc","filed","end")),"different filing")
            need(not t["tags"] or p["sales"] in t["tags"].values(),"revenue")
        else:
            need(p["basis"]=="amended","no filing")
        if p["basis"].startswith("proxy"):
            need(sum(p["calculation"])*1000==p["operating"],"bridge")
        lookup[key]=p
    result=[]
    for event in events:
        c=event["cik"]
        x=index[c]
        need(event["source"].startswith("https://") and x["name"]==event["name"],"evidence")
        ys=list(x["outcomes"])
        evidence=[]
        for j in (2,3):
            p=lookup.get((c,j))
            if p:
                evidence.append(p)
                if p["basis"]!="successor":
                    ys[j-2]=change(x["before"],[p["sales"],p["operating"]])+[x["follow"][j-2]["median"]]
        estimate=any(p["basis"].startswith("proxy") for p in evidence)
        kind="unknown" if not all(ys) else "proxy" if estimate else "direct"
        result.append(dict(**event,acc=x["acc"],original=[t["reason"] for t in x["follow"]],
                           evidence=evidence,kind=kind,label=label(ys) if kind=="direct" else None,
                           sensitivity=label(ys),outcomes=ys))
    return result
