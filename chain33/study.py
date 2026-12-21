"""Four separate conversations per sector and date. No prior votes or documents."""
import json
from concurrent.futures import ThreadPoolExecutor,as_completed
from decision27 import MODEL,request,DOC,DATA,digest,load,lock,obj
from winner30.archive import read
from .signals import METHODS,ROLES
from .source import PLAN,POLICY

ANSWER=DOC/"v33-votes.json"
HOME=DATA.parent/"chain33"
PROMPT="""Offline historical forecasting. No external knowledge or tools. Use only supplied values.
Predict the next annual report relative to the latest, without assuming stock returns.
For each anonymous case estimate growth (sales YoY, integer percent), margin (change in operating
margin in tenths of a percentage point, e.g. +15 = +1.5pp), risk (integer probability 0-100 of
sales decline OR margin falling by >=2 percentage points). Limit growth to [-100,300] and margin
to [-500,500]. Inputs in decimals, null missing. First vector: latest and previous sales growth,
operating margin, change in that margin, FCF/assets, R&D/sales, own capex growth, FCF yield,
12-month momentum. Pick one main mechanism and one observable condition that would challenge it.
Assess each case independently. No reasoning traces. """
TRANSMISSION=""" Second vector: demand proxy basket median capex growth, fraction increasing capex,
median sales growth, previous annual median capex growth, median fiscal age in years,
then other industry peers' median sales growth and change in operating margin.
Hypothesized transmission only. Use lags and capacity, avoid assuming a customer contract.
Consider demand and competitive position as well as counterevidence. """
RED=""" Act as an independent adversarial analyst. Try to refute a transmission thesis:
look for displaced spend, overbuilding, in-house supply, pricing pressure or poor cash conversion.
Also challenge a bearish reading when resilience is supported. Submit your own calibrated estimates,
not deliberately pessimistic forecasts. Report the strongest alternative mechanism and what would
invalidate it. """
FIELDS=obj(dict(growth=dict(type="integer"),margin=dict(type="integer"),risk=dict(type="integer"),
                mechanism=dict(type="string",enum=["volume","mix","substitution","cycle","cash","unclear"]),
                test=dict(type="string",enum=["sales_decline","sales_accelerate","margin_down_2pp",
                                              "margin_up_2pp","cash_negative","capex_contracts"])))


def masked(x,lane):
    if lane not in METHODS:
        raise ValueError("lane")
    return [x["fin"]]+([] if lane=="plain" else [x["wrong" if lane=="placebo" else "chain"]])


def tasks(z):
    if z["policy"]!=POLICY:
        raise ValueError("rules")
    for r in z["rounds"]:
        for k,pool in r["sets"].items():
            for lane in METHODS:
                key=f'{r["year"]}-{k}-{lane}'
                data={f"x{j}":masked(x,lane) for j,x in enumerate(pool)}
                sector=ROLES[k]
                text=PROMPT+(sector.split(".")[0]+"." if lane=="plain" else sector+TRANSMISSION)
                if lane=="bear":
                    text+=RED
                text+="\n"+json.dumps(data,allow_nan=False,separators=(",",":"))
                schema=obj({j:FIELDS for j in data})
                ids=[x["cik"] for x in pool]
                yield dict(key=key,ids=ids,lane=lane,year=r["year"],text=text,schema=schema,
                           binding=digest([key,MODEL,ids,text,schema]))


def check(job,reply):
    if reply["binding"]!=job["binding"]:
        raise ValueError("binding")
    vals=reply["reply"]
    spec=job["schema"]["properties"]
    if set(vals)!=set(spec):
        raise ValueError("cases")
    for v in vals.values():
        if set(v)!=set(FIELDS["properties"]):
            raise ValueError("fields")
        for k in ("test","mechanism"):
            if v[k] not in FIELDS["properties"][k]["enum"]:
                raise ValueError(k)
        for k,lo,hi in (("growth",-100,300),("margin",-500,500),("risk",0,100)):
            if type(v[k])!=int or not lo<=v[k]<=hi:
                raise ValueError(k)
    return [vals[j] for j in spec]


def run_job(j):
    path=HOME/(j["key"]+".json")
    if not path.exists():
        result=dict(binding=j["binding"],**request(j["text"],j["schema"]))
        check(j,result)
        lock(path,result)
    result=load(path)["payload"]
    check(j,result)
    print(j["key"],flush=True)
    return j["key"],result


if __name__=="__main__":
    if MODEL!="gpt-6.3-astra":
        raise ValueError("model")
    z=read(PLAN)
    batch=list(tasks(z))
    lock(HOME/"schedule.json",dict(design=digest(z),bindings=[j["binding"] for j in batch]))
    with ThreadPoolExecutor(5) as pool:
        futures=[pool.submit(run_job,j) for j in batch]
        results=dict(f.result() for f in as_completed(futures))
    lock(ANSWER,dict(model=MODEL,answers=results))
