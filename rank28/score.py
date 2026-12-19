"""Independent public replay. Inputs are read-only. No inference or network here."""
from collections import defaultdict
from random import Random
from statistics import fmean
from math import isfinite
from decision_score import trap,benchmark
from .policy import FACTORS,require,edges,candidates,holdings,priority,percentiles
from .inputs import load,PLAN,OLD,TAPE,REVIEWS
from .evidence import COST,MODEL,YEARS,TOPICS,RULES,plan,digest

SCENARIOS=("net","stress","delay","loss")


def block(d):
    require(len(d)>=48,"too few blocks")
    rng=Random(2801)
    sums=[sum((d+d)[j:j+24]) for j in range(len(d))]
    require(len(d)%24==0,"partial block")
    vals=sorted(sum(rng.choice(sums) for _ in range(len(d)//24))/len(d) for _ in range(5000))
    return [vals[124],vals[4874]]


def controls(pool,base,i):
    k=min(4,len(base))
    graph=edges(pool)
    def fill(pairs):
        # Use the original feasible slate if greedy selection strands a slot.
        return pairs[:k] if len(pairs)>=k else base[:k]
    out={mode:fill(candidates(pool,mode=mode)) for mode in ("free","industry")}
    for f in FACTORS:
        out["omit_"+f]=fill(candidates(pool,drop=f,graph=graph))
    rng=Random(28000+i)
    for j in range(100):
        rng.shuffle(graph)
        used=set()
        pairs=[]
        for a,b in graph:
            if a not in used and b not in used:
                used.update((a,b))
                pairs.append([a,b])
            if len(pairs)==k:
                break
        out["random"+str(j)]=fill(pairs)
    return out


def flags(m,pin,rec):
    require(pin["binding"]==rec["binding"] and rec["model"]==MODEL and
            rec["rows"].keys()==pin["slots"].keys(),"model receipt")
    slots=list(pin["slots"].values())
    require(len(set(slots))==len(slots) and set(slots)<=set(sum(m["pairs"],[])),"slots")
    out=set()
    for key,r in rec["rows"].items():
        if r["grounded"]:
            require(r["state"]=="realized" and r["id"] in TOPICS and
                    r["finding"].strip() and r["falsifier"].strip(),"evidence")
            out.add(pin["slots"][key])
    return out


def settle(t,idx,arm):
    legs=[t["legs"][j] for j in idx]
    fee=COST.get(arm,COST["R"])/RULES["capital"]
    traps=[trap(x,t["spy"]["net"]) for x in legs]
    return dict(**{k:fmean(x[k] for x in legs)-fee for k in SCENARIOS},
                unknown=traps.count(None),traps=traps.count(True))


def replay(data,reviews,tape):
    months,pins=data["months"],data["pins"]
    require(data==plan(months,pins) and len(months)==len(tape)==144,"plan")
    require(reviews["plan"]==digest(data) and reviews["records"].keys()==pins.keys()==
            {str(i) for i in YEARS},"review coverage")
    old=load(OLD)["payload"]
    ref=benchmark()
    result=[]
    for i,(m,t) in enumerate(zip(months,tape)):
        pool=m["pool"]
        names=[x["symbol"] for x in pool]
        require(len(set(names))==len(names)==len(t["legs"]) and m["signal"]<m["entry"]<m["exit"]
                and all(x["filed"]<m["signal"] for x in pool),"date or ticker")
        require(all(isfinite(x[k]) for x in t["legs"]+[t["spy"]] for k in SCENARIOS),"returns")
        if i>=12:
            require(m["entry"]==months[i-12]["exit"],"clock")
        base=candidates(pool)
        require(base==m["pairs"],"pairing")
        pairs=dict(A=[],R=base[:4])
        if i<120:
            b=old[i]
            require(b["i"]==i and b["entry"]==m["entry"],"date")
            pairs["B"]=[[names.index(a),names.index(b)] for a,b in b["pairs"]]
        risk=set()
        if i in YEARS:
            pin=pins[str(i)]
            risk=flags(m,pin,reviews["records"][str(i)])
            pairs["G"]=priority(pool,base,risk)[:4]
            pairs["keyword"]=priority(pool,base,set(pin["slots"].values()))[:4]
        stats={k:settle(t,holdings(v),k) for k,v in pairs.items()}
        if i<120:
            for k in SCENARIOS:
                for group,v in (("quality",stats["A"][k]+.0216),("spy",t["spy"][k])):
                    require(abs(float(ref[i,group][k])-v)<1e-10,"V19 parity")
            for arm in "AB":
                for k,v in old[i][arm].items():
                    fee=COST[arm]/RULES["capital"] if k in SCENARIOS else 0.
                    require(abs(v-fee-stats[arm][k])<1e-10,"V27 parity")
        extra={k:fmean(t["legs"][j]["net"] for j in holdings(v))-.0228
               for k,v in controls(pool,base,i).items()}
        result.append(dict(month=m,stats=stats,pairs=pairs,extra=extra,risk=risk,tape=t))
    return result


def gap(x,a,b="A",scenario="net"):
    return x["stats"][a][scenario]-x["stats"][b][scenario]


def compare(rows,a,b="A"):
    d=[gap(x,a,b) for x in rows]
    return dict(n=len(rows),wins=sum(v>1e-10 for v in d),worst=min(d),
                interval=block(d) if len(d)==120 else None,
                **{k:fmean(gap(x,a,b,k) for x in rows) for k in SCENARIOS})


def attribution(rows,arm):
    by_issuer=defaultdict(float)
    sector=defaultdict(float)
    shifts=defaultdict(float)
    changes=[]
    n=len(rows)
    scale=20*n
    missing=0
    for x in rows:
        pool=x["month"]["pool"]
        t=x["tape"]
        ranks={k:percentiles([r[k] for r in pool]) for k in FACTORS}
        for a,b in x["pairs"][arm]:
            left,right=pool[a],pool[b]
            gain=(t["legs"][b]["net"]-t["legs"][a]["net"])/scale
            changes.append((left["cik"],right["cik"],gain))
            by_issuer[right["cik"]]+=gain
            sector[right["sector"]]+=gain
            for k,r in ranks.items():
                shifts[k]+=(r[b]-r[a])/scale
            if None in (left["beta"],right["beta"]):
                missing+=1
                continue
            delta=(right["beta"]-left["beta"])/scale
            shifts["beta"]+=delta
            shifts["vol"]+=(right["vol"]-left["vol"])/scale
            shifts["market_proxy"]+=delta*(t["spy"]["net"]-t["spy"]["cash"])
    net=fmean(gap(x,arm) for x in rows)
    require(abs(sum(sector.values())-.0012-net)<1e-10,"contributions")
    top=sorted(by_issuer,key=by_issuer.get,reverse=True)[:5]
    def remove(k):
        excluded=set(top[:k])
        return net-sum(v for a,b,v in changes if b in excluded)
    years=[fmean(gap(x,arm) for x in rows[j:j+12]) for j in range(0,n,12)]
    return dict(swaps=len(changes),sector=sector,exposures=shifts,missing_beta=missing,
                leaders=[[c,by_issuer[c]] for c in top],without1=remove(1),without5=remove(5),
                without_best_start_year=(n*net-12*max(years))/(n-12),years=years)


def segment(rows):
    arms=sorted(set.intersection(*(set(x["stats"]) for x in rows)))
    summary={}
    for a in arms:
        summary[a]=dict(net=fmean(x["stats"][a]["net"] for x in rows),
                        **{k:sum(x["stats"][a][k] for x in rows) for k in ("unknown","traps")})
    return dict(arms=summary,RA=compare(rows,"R"),start=rows[0]["month"]["entry"],
                last=rows[-1]["month"]["entry"],exit=rows[-1]["month"]["exit"])


def summary(rows):
    old=rows[:120]
    annual=old[::12]
    strict=rows[131:]
    require(strict[0]["month"]["entry"]>=old[-1]["month"]["exit"],"overlap")
    extra={k:fmean(x["extra"][k]-x["stats"]["A"]["net"] for x in old) for k in old[0]["extra"]}
    random=sorted(extra.pop("random"+str(i)) for i in range(100))
    return dict(history=segment(old),extended=segment(rows[120:]),strict=segment(strict),
                strict_nonoverlap=[dict(entry=x["month"]["entry"],gap=gap(x,"R")) for x in strict[::12]],
                annual=segment(annual),BA=compare(old,"B"),RB=compare(old,"R","B"),
                attribution={k:attribution(old,k) for k in ("B","R")},controls=extra,
                random=[random[4],fmean(random),random[94]],GR=compare(annual,"G","R"),
                keyword=compare(annual,"keyword","R"),
                flags=sum(len(x["risk"]) for x in annual),
                changed=sum(len({tuple(p) for p in x["pairs"]["G"]}-{tuple(p) for p in x["pairs"]["R"]})
                            for x in annual))
