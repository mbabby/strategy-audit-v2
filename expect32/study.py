"""Optional isolated GPT calls. All public audit paths only replay locked votes."""
import json
from concurrent.futures import ThreadPoolExecutor
from decision27 import obj,request,MODEL,load,lock,digest,DOC,DATA
from winner30.archive import read,seal
from .inputs import PLAN,prepare
from .policy import card,LANES

ANSWERS=DOC/"v32-predictions.json"
HOME=DATA.parent/"expect32"
PROMPT="""Independent historical research. No tools or outside knowledge. Forecast each business separately.
FCF per diluted share is now 100. Give an integer forecast for the third subsequent fiscal year,
allow negative values (limit -500 to 1000). Give quality 0-100 as probability of positive free cash
flow in all three years and ending above 100. Reconcile normalization, reinvestment and dilution.
Ratios are decimals; null means missing. Each first vector contains operating profit/assets, gross
profit/assets, lowest operating ROA in three years, proportion positive FCF in three years,
2y sales CAGR, return on capital, incremental return on capital, capital growth, FCF/share one
and two years ago relative to now, and two-year share growth. Output only numeric estimates."""
SECTOR=""" Second vector: R&D/sales, two-year gross profit and revenue gains per dollar of lagged
R&D, incremental operating profit after tax/start capital, peer median sales CAGR, research intensity,
incremental return and operating ROA, then filing language balances for demand vs erosion, innovation
vs substitution and pricing vs competitive pressure, followed by their year-over-year changes.
Weigh scalability against industry base rates. Language is noisy, may describe only risks."""
PRICE=""" Third vector: FCF yield, required third-year FCF/share relative to now from a 10 percent
discount rate and 3 percent terminal growth, trailing 12-month return. Separately give investment
0-100 as probability of beating a broad US index over three years at today's price. Consider the
gap between sustainable cash flow and expectations. Avoid conflating excellent firms and good buys."""


def tasks(rounds):
    for p in rounds:
        for lane in LANES:
            for j in (0,16):
                rows=p["pool"][j:j+16]
                data={f"p{n:02d}":card(x,lane) for n,x in enumerate(rows)}
                text=PROMPT+(SECTOR if lane!="cash" else "")+(PRICE if lane=="price" else "")
                text+="\n"+json.dumps(data,allow_nan=False,separators=(",",":"))
                keys=["fcf","quality"]+(["investment"] if lane=="price" else [])
                schema=obj({k:obj({m:dict(type="integer") for m in keys}) for k in data})
                key=f'{p["year"]}-{lane}-{j}'
                ids=[x["cik"] for x in rows]
                yield dict(key=key,lane=lane,text=text,schema=schema,ids=ids,
                           binding=digest([key,MODEL,ids,text,schema]))


def check(job,reply):
    if job["binding"]!=reply["binding"]:
        raise ValueError("prediction binding")
    expected=job["schema"]["properties"]
    vals=reply["reply"]
    if set(vals)!=set(expected):
        raise ValueError("missing predictions")
    for k,v in vals.items():
        if set(v)!=set(expected[k]["properties"]):
            raise ValueError("missing fields")
        for label,n in v.items():
            lo,hi=(-500,1000) if label=="fcf" else (0,100)
            if type(n)!=int or not lo<=n<=hi:
                raise ValueError("prediction range")
    return [vals[k] for k in expected]


def infer(job):
    path=HOME/(job["key"]+".json")
    if not path.exists():
        reply=dict(binding=job["binding"],**request(job["text"],job["schema"]))
        check(job,reply)
        lock(path,reply)
    result=load(path)["payload"]
    check(job,result)
    print(job["key"],flush=True)
    return job["key"],result


if __name__=="__main__":
    if MODEL!="gpt-6.3-astra":
        raise ValueError("unexpected model")
    design=prepare()
    seal(PLAN,design)
    jobs=list(tasks(design["rounds"]))
    lock(HOME/"schedule.json",dict(design=digest(design),jobs=[j["binding"] for j in jobs]))
    with ThreadPoolExecutor(4) as pool:
        result=dict(pool.map(infer,jobs))
    lock(ANSWERS,dict(model=MODEL,answers=result))
