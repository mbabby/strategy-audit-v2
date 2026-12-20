"""Prospective-style historical choices isolated from retrospective diagnostics."""
from concurrent.futures import ThreadPoolExecutor
import json
from decision27 import DOC,MODEL,request,obj,lock,load,digest
from winner30.archive import read
from .rules import blind,matched,choose,INPUTS
from .market import PACK,LOCAL

ANSWERS=DOC/"v31-answers.json"
PROMPT="""Historical investment research, no tools, no external facts. Independently pick A or B
in each row for higher expected shareholder total return held 3-5 years. Favor durable
compounding. Test whether past R&D really produced gross profit and sales, whether
returns on additional capital can persist, whether marginal growth destroys value or
is likely cyclical. Consider price paid when available. Each vector uses decimal ratios
in the given field order, clipped to [-10,10]. null means unknown. gross_assets and
op_assets are profitability over assets. yield_fcf is free cash flow/market cap.
momentum is trailing year total return. innovation and conversion are two-year changes
in gross profit and sales per prior two years of R&D. roiic and roic use 75% operating
income and operating capital proxy. productive is two-year after-tax operating profit
change / starting capital for growing capital. positive is fraction of positive FCF years;
floor is worst operating profit/assets in 3 years. growth is 2-year sales CAGR.
reinvest is 2-year capital growth. rd is R&D/sales. Return choices only.\n"""
FEE=.001
FRICTION=(1-FEE)/(1+FEE)


def slate(pool):
    order=sorted(pool,key=lambda x:(-x["full"],x["cik"]))
    return [[a["cik"],b["cik"]] for a,b in zip(order[:20],order[20:40])]


def jobs(panels):
    used={"loss":set(),"distress":set()}
    for p in panels:
        t=p["outcomes"]["3"]["rows"]
        winners=[]
        losers=[]
        for x in p["pool"]:
            r=t[str(x["cik"])]
            if r["state"] in ("unknown","cash"):
                continue
            v=r["gross"]*FRICTION
            if v>=3:
                winners.append(x)
            if v<=.5:
                losers.append(x)
        for key,pairs in [("invest",slate(p["pool"])),
                          ("loss",matched(winners,losers,used["loss"])),
                          ("distress",matched(winners,p["distress"],used["distress"],True))]:
            if not pairs:
                continue
            name=key+str(p["year"])
            lookup={x["cik"]:x for x in p["distress"]+p["pool"]}
            fields=[k for k in INPUTS if key!="distress" or k not in ("momentum","yield_fcf")]
            shuffled=[pair[::-1] if int(digest([31,name,pair]),16)%2 else pair for pair in pairs]
            def vector(i):
                z=blind(lookup[i])
                return [z[k] for k in fields]
            data={f"p{j:02d}":[vector(i) for i in pair] for j,pair in enumerate(shuffled)}
            text=PROMPT+json.dumps([fields,data],separators=(",",":"),allow_nan=False)
            schema=obj({k:dict(type="string",enum=["A","B"]) for k in data})
            yield name,pairs,shuffled,text,schema


def validate(job,reply):
    key,_,pairs,text,schema=job
    if reply["binding"]!=digest([key,pairs,MODEL,text,schema]):
        raise ValueError(key)
    values=reply["reply"]
    if set(values)!=set(schema["properties"]):
        raise ValueError("response fields")
    return choose(pairs,"".join(values[k] for k in schema["properties"]))


def infer(job):
    key,_,pairs,text,schema=job
    p=LOCAL/(key+".json")
    binding=digest([key,pairs,MODEL,text,schema])
    lock(LOCAL/(key+"-plan.json"),dict(binding=binding))
    if not p.exists():
        result=dict(binding=binding,**request(text,schema))
        validate(job,result)
        lock(p,result)
    result=load(p)["payload"]
    validate(job,result)
    print(key,len(pairs),flush=True)
    return key,result


if __name__=="__main__":
    tasks=list(jobs(read(PACK)["panels"]))
    with ThreadPoolExecutor(4) as pool:
        replies=dict(pool.map(infer,tasks))
    lock(ANSWERS,dict(model=MODEL,replies=replies))
