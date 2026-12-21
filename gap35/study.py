"""One issuer, one quarter and one condition per isolated GPT call."""
from concurrent.futures import ThreadPoolExecutor,as_completed
import json
from decision27 import digest,MODEL,obj,request,load
from cloud34.study import freeze
from .panel import HOME,EST,TAPE,PLAN,VOTES,POLICY,prepare,checksum

INTRO="""Blind historical data center earnings experiment. Use only these inputs. Do not infer
company names, dates or actual outcomes from memory. No tools. Forecast the quarter about
to be announced. Output growthBp = integer basis points of revenue growth vs same quarter
last year (e.g. 12.34 percent is 1234), beat = integer probability 0..100 of revenue
strictly exceeding the contemporaneous analyst revenue consensus (infer if hidden);
up = integer probability 0..100 of the stock beating the market over the announcement
window, from the previous session close through 20 sessions after the announcement.
Beware of news already in prices. No explanations. """
FUND="""Company data: vector of lagged percentages [last reported quarterly sales YoY,
preceding quarter sales YoY, operating margin, same quarter year-ago margin, inventory YoY,
receivables YoY, price gain 1Q and 1Y, trailing annual sales growth, fixed-share sales
multiple change]. age = days since this financial context was assembled. stock20 and spy20
are updated 20-session total returns through the session before entry, %. Context has
quarterly cloud capex growth by anonymous buyer, partial spending mix, prior relationships
and product events with age in days, product/organic order growth % and backlog in billions
when disclosed. Contract liabilities are not orders. Missing is unknown. """
ANCHOR="""Published inputs in PERCENT, not bp: consensusGrowth = analyst expected revenue
growth, guideGrowth = management midpoint growth, rangeWidth = half range as percent of
midpoint (0 for point guidance). surpriseHistory contains available past revenue surprises
[actual vs analysts %, actual vs management %], oldest first. daysOld is consensus age.
Only adjust the forecast when evidence warrants it. """
SCHEMA=obj({k:{"type":"integer"} for k in ("growthBp","beat","up")})


def jobs(x):
    for arm in POLICY["arms"]:
        prompt=INTRO
        data={}
        if arm!="anchors":
            prompt+=FUND
            data.update(fundamentals=x["fin"],role=x["role"])
        if arm!="blind":
            prompt+=ANCHOR
            for k in ("consensusGrowth","guideGrowth","rangeWidth","surpriseHistory","daysOld"):
                if k in x:
                    data[k]=x[k]
        text=prompt+json.dumps(data,sort_keys=True,allow_nan=False,separators=(",",":"))
        key=x["key"]+"-"+arm
        yield dict(arm=arm,key=key,text=text,binding=digest([MODEL,key,text,SCHEMA,POLICY]))


def validate(j,v):
    r=v["reply"]
    if v["binding"]!=j["binding"] or set(r)!={"growthBp","beat","up"}:
        raise ValueError("wrong task")
    for k,a in r.items():
        low,high=(-10000,60000) if k=="growthBp" else (0,100)
        if type(a)!=int or not low<=a<=high:
            raise ValueError(k)
    return r


def design():
    cases,_,excluded=prepare()
    return dict(model=MODEL,policy=POLICY,cases=cases,excluded=excluded,
                estimates=checksum(EST),prices=load(TAPE)["sha"],
                bindings={j["key"]:j["binding"] for x in cases for j in jobs(x)})


def experiment():
    if MODEL!="gpt-6.3-astra":
        raise ValueError(MODEL)
    z=design()
    pin=freeze(PLAN,z)
    def one(j):
        path=HOME/"answers"/(j["key"]+".json")
        if not path.exists():
            v=dict(binding=j["binding"],**request(j["text"],SCHEMA))
            validate(j,v)
            freeze(path,v)
        v=load(path)["payload"]
        validate(j,v)
        return v
    out={}
    with ThreadPoolExecutor(5) as executor:
        tasks={executor.submit(one,j):j["key"] for x in z["cases"] for j in jobs(x)}
        for f in as_completed(tasks):
            k=tasks[f]
            try:
                out[k]=f.result()
                if len(out)%10==0:
                    print(len(out),flush=True)
            except Exception as e:
                print(k,type(e).__name__,str(e)[-130:],flush=True)
    if set(out)!=set(z["bindings"]):
        raise ValueError("missing responses; retry identical schedule")
    print(freeze(VOTES,dict(plan=pin,model=MODEL,answers=out)))


if __name__=="__main__":
    experiment()
