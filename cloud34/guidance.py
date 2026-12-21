"""Separately grade publicly announced management targets after blind answers are locked."""
import json
from .forward import DOC,BOOK,load,FIRST
from .study import jobs,validate,freeze
from .data import pct


def expectations():
    g=json.loads((DOC/"v34-guidance.json").read_text())
    b=load(BOOK)["payload"]
    j=next(j for j in jobs(b["plan"]) if j["arm"]=="deep")
    v=validate(j,b["votes"]["answers"][j["key"]])
    out={}
    if g["cutoff"]!=FIRST:
        raise ValueError("guidance date")
    for row,answer in zip(b["plan"]["rows"],v):
        s=row["symbol"]
        y=g["rows"][s]
        mid=(y["low"]+y["high"])/2
        target=pct(mid*1e6,row["priorSales"])
        out[s]=dict(midpointMM=mid,guidance=target,url=y["url"],
                    gap=round(answer["growth"]-target,4))
    return out


def grade(result,folder):
    ref=expectations()
    freeze(folder/"targets.json",ref)
    result["guidance"]={}
    for s,label in result["labels"].items():
        err=round(abs(ref[s]["guidance"]-label["growth"]),4)
        score=dict(error=err,gain=round(err-result["errors"][s]["deep"]["growth"],4))
        freeze(folder/(s+".json"),score)
        result["guidance"][s]=score
