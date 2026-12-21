"""Freeze the slate, prompts, and controls before isolated inference."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from decision27 import digest, obj, MODEL, load, request
from .data import POLICY, HOME, DOC, plan, calendar

DESIGN=DOC/"v34-design.json"
VOTES=DOC/"v34-votes.json"
CORE="""Offline blind data center supply chain experiment. Only use these inputs, no tools,
identification or outside knowledge. Each case starts with percentages in this order:
latest standalone quarter sales YoY, previous quarter sales YoY, operating margin,
same quarter year-ago margin, inventory YoY, receivables YoY, stock price change over
one quarter and one year, trailing 4-quarter sales YoY, price/sales multiple change YoY
(assumes fixed shares, not consensus). Null is missing. Forecast the immediately following
fiscal quarter (partly elapsed). For each case give integer growth (sales YoY %, -100..500),
margin (operating margin level %, -150..100), risk (0..100 probability of sales falling YoY
or margin contracting >=2 percentage points YoY), edge (-100..100 relative attractiveness
for total stock return over the NEXT three months vs this equal-weight set, higher better,
distinguish priced-in growth and upside, differentiate ranks), and one dominant driver label.
No explanations. """
EXTRA="""Second object offers a proposed industry exposure. A-D are cloud operators.
capexYoY is standalone quarter cash capital spending growth %, mix describes selected portions
only. links are historical commercial disclosures with age in days, NOT guaranteed orders.
orders may contain current product or organic growth YoY %, backlog in $bn and age in days.
currentDeferredYoY is current contract liability growth %, not bookings. substitution lists
recent products or architectures and ages in days. Consider delivery lags, displacement,
competitive share and margin effects; treat incomplete context cautiously. """
RED="""Independent counter-research. Challenge demand capture, inventory, internal accelerators,
switching costs, capacity and valuation. Also challenge unjustified pessimism. Give calibrated
forecasts, not a mechanically bearish adjustment. """
BOUNDS=dict(growth=(-100,500),margin=(-150,100),risk=(0,100),edge=(-100,100))
DRIVERS=["trend","orders","substitution","spending","valuation","inventory","margin","unclear"]
FIELDS=obj({**{k:dict(type="integer") for k in BOUNDS},"driver":dict(type="string",enum=DRIVERS)})


def freeze(path,payload):
    # Exclusive installation prevents races and torn writes.
    import os, tempfile, json
    path.parent.mkdir(exist_ok=True,parents=True)
    if not path.exists():
        with tempfile.NamedTemporaryFile(dir=path.parent,mode="w",encoding="utf-8") as f:
            json.dump(dict(payload=payload,sha=digest(payload)),f,ensure_ascii=False,allow_nan=False,separators=(",",":"))
            f.flush()
            os.fsync(f.fileno())
            try:
                os.link(f.name,path)
            except FileExistsError:
                pass
    if digest(load(path)["payload"])!=digest(payload):
        raise ValueError("already frozen "+path.name)
    return digest(payload)


def jobs(p):
    import json
    rows=p["rows"]
    for arm in POLICY["arms"]:
        data={}
        for i,x in enumerate(rows):
            y=rows[(i+int(arm=="sham"))%len(rows)]
            data[f"x{i}"]=[x["fin"]]+([] if arm=="plain" else [y["extra"]])
        text=CORE+("" if arm=="plain" else EXTRA)+(RED if arm=="bear" else "")
        text+=json.dumps(data,sort_keys=True,allow_nan=False,separators=(",",":"))
        schema=obj({k:FIELDS for k in data})
        binding=digest([p["day"],arm,[x["symbol"] for x in rows],MODEL,text,schema,POLICY])
        yield dict(key=p["day"]+"-"+arm,arm=arm,text=text,data=data,schema=schema,binding=binding)


def validate(j,v):
    if v["binding"]!=j["binding"] or set(v["reply"])!=set(j["data"]):
        raise ValueError("wrong experiment")
    for row in v["reply"].values():
        if set(row)!=set(BOUNDS)|{"driver"} or row["driver"] not in DRIVERS:
            raise ValueError("driver")
        for k,(a,b) in BOUNDS.items():
            if type(row[k])!=int or not a<=row[k]<=b:
                raise ValueError(k)
    return [v["reply"][k] for k in j["data"]]


def design(fs,tape):
    dates=[d for d in calendar(tape) if POLICY["first"]<=d[:7]<=POLICY["last"]]
    if len(dates)!=14:
        raise ValueError("missing quarters")
    rounds=[plan(fs,tape,d) for d in dates]
    return dict(policy=POLICY,rounds=rounds,bindings={j["key"]:j["binding"] for p in rounds for j in jobs(p)})


def infer(rounds,folder,builder=jobs):
    if MODEL!=POLICY["model"]:
        raise ValueError("model")
    batch=[j for p in rounds for j in builder(p)]
    for p in rounds:
        freeze(folder/(p["day"]+".plan"),dict(plan=p,bindings=[j["binding"] for j in builder(p)]))
    def one(j):
        path=folder/(j["key"]+".json")
        if not path.exists():
            v=dict(binding=j["binding"],**request(j["text"],j["schema"]))
            validate(j,v)
            freeze(path,v)
        v=load(path)["payload"]
        validate(j,v)
        return v
    out={}
    with ThreadPoolExecutor(4) as pool:
        work={pool.submit(one,j):j["key"] for j in batch}
        for f in as_completed(work):
            key=work[f]
            try:
                out[key]=f.result()
                print(key,len(out),flush=True)
            except Exception as error:
                print(key,type(error).__name__,str(error)[-160:],flush=True)
    if len(out)!=len(batch):
        raise ValueError("incomplete ballots, resume same run")
    return dict(model=MODEL,answers=out)


if __name__=="__main__":
    snap=load(HOME/"source.json")["payload"]
    z=design(snap["fs"],snap["tape"])
    freeze(DESIGN,z)
    freeze(VOTES,infer(z["rounds"],HOME/"batches"))
