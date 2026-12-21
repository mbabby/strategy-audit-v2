"""One real pre-market registration. Latest source dates are conservative availability gates."""
import json
from datetime import datetime, timezone
from .data import DOC, HOME, plan, load, age, FIRMS, BUYERS
from .study import infer, freeze

FIRST="2026-12-21"
BOOK=DOC/"v34-forward.json"


def latest():
    z=json.loads((DOC/"v34-latest.json").read_text())
    out={}
    for s in (*FIRMS,*BUYERS):
        row=dict(filed=z["available"],acc=z["urls"][s])
        if s in z["rows"]:
            row.update(dict(zip(z["columns"],z["rows"][s])))
            for field,terms in z["annualSubtract"].get(s,{}).items():
                row[field]-=sum(terms)
            for k in z["columns"][1:]:
                if row[k] is not None:
                    row[k]=round(row[k]*1000000)
        else:
            v=z["capex"][s]
            row.update(end="2026-09-30",cap=(v[0]-sum(v[1:]))*1000000)
        out[s]=row
    return out


def extend(fs):
    return {s:fs[s]+[x] for s,x in latest().items()}


def register(snapshot,day,book):
    if book.exists():
        return load(book)["payload"]
    def guard():
        # Conservative, before the US regular open even in daylight saving.
        now=datetime.now(timezone.utc)
        if now.date().isoformat()!=day or now.hour>=13:
            raise ValueError("registration only before 13 UTC on scheduled date")
        return now.isoformat()
    stamp=guard()
    p=plan(snapshot["fs"],snapshot["tape"],day,snapshot.get("events"))
    if snapshot.get("events"):
        p["events"]=snapshot["events"]
    if any(x["end"]>=day or not 0<age(day,x["end"])<=89 for x in p["rows"]):
        raise ValueError("quarter")
    votes=infer([p],HOME/"forward")
    value=dict(plan=p,votes=votes,start=stamp,sealed=guard())
    freeze(book,value)
    return value


if __name__=="__main__":
    snap=load(HOME/"source.json")["payload"]
    snap["fs"]=extend(snap["fs"])
    register(snap,FIRST,BOOK)
