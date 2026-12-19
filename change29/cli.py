"""Offline scoring, raw reproduction and inspection. Model collection is a separate command."""
import json
from decision27 import load,lock,checksum,digest,DOC
from .source import PLAN,REVIEWS,TAPE,RESULT,LOCAL,prepare,upstream
from .research import collect
from .decide import unpack,decide
from .rules import need
from . import longterm,skill,settle,score

PIN="2a5aaf2869f21daf9674211daba1c868b76b99a81eb5360e6809a879bce38f10"
CODE=("decide","settle","score","skill","longterm","cli")


def accept(plan):
    need(digest(plan)==PIN,"plan has changed")


def rebuild():
    annual,old,extra=upstream(True)
    signals,packets,p=prepare(annual,old,extra)
    need(dict(signals=signals,packets=packets)==load(LOCAL/"private.json")["payload"],"private files")
    return annual,signals,packets,p


def run(task):
    plan=load(PLAN)["payload"]
    accept(plan)
    reviews=load(REVIEWS)["payload"]
    answers=unpack(plan,reviews)
    decisions=list(decide(plan,answers))
    binding=dict(plan=PIN,reviews=digest(reviews),holdings=digest([d["held"] for d in decisions]),
                 code={k:checksum(DOC.parent/"change29"/(k+".py")) for k in CODE})
    if task=="export":
        lock(LOCAL/"decided.json",binding)
    if task in ("export","verify"):
        if task=="verify":
            annual,signals,packets,p=rebuild()
            collect(signals,packets)
        else:
            annual,_,_=upstream()
            p=None
        raw=dict(binding=binding,**settle.tape(plan,answers,annual,p),
                 background=skill.background(annual,plan),five=longterm.build(annual,plan))
        if task=="export":
            lock(TAPE,raw)
        need(load(TAPE)["payload"]==raw,"outcome replay")
    raw=load(TAPE)["payload"]
    need(binding==raw["binding"],"holdings or implementation")
    result=score.compute(plan,reviews,answers,decisions,raw)
    result.update(tape=digest(raw),five=longterm.compare(plan,answers,raw["five"]))
    if task=="export":
        lock(RESULT,result)
    need(load(RESULT)["payload"]==result,"report")
    print(json.dumps(dict(history=result["periods"]["12"]["all"],later=result["windows"]["strict"],
                          skill=result["skill"],five=result["five"],placebo=result["placebo"],
                          usage=result["usage"],promote=result["promote"]),ensure_ascii=False,indent=2))
    print("V29 replay OK",len(decisions),"months",len(answers),"cases",digest(result))
