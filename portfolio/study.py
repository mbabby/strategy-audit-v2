"""Research protocol. No test-period results are available to proposal generation."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from factors.study import seal
from factors.data import digest
from foundation.ingest import market, read
from . import data, engine as eng, search
from .data import RUN
from .search import ARMS, YEARS

PROTOCOL=RUN/"protocol.json"
FROZEN=RUN/"frozen.json"
# (source, allow tactical cash, allow previous champions)
VARIANTS={"C":("C",False,False),"D":("D",False,False),"E":("E",True,True),
          "no_memory":("C",True,True),"no_elite":("E",True,False),
          "no_sizing":("E",False,True)}


def protocol(p):
    files=[Path(m.__file__) for m in (data,eng,search)]
    files.append(Path(__file__))
    return dict(code={f.name:market.sha(f.read_bytes()) for f in files},source=p["sha"],
        inputs=p["ids"],years=YEARS,variants=VARIANTS,model=search.MODEL,fee=10,stress=20,
        train=4,universe=data.SETS,cutoff=data.END,budget=search.SIZE,
        primary="CAGR, maximum drawdown, daily 95% expected shortfall",
        test="Keep 2025 choices for 2026 and mirror all vintages on second family. Score 300 separately in 2026, no reselection.",
        policy="Equal mix, target refresh on cadence union. Drift between trades. Start 1, no forced terminal sale.",
        risk_match="SPY with manager target exposure at each manager rebalance",
        checks=["double_cost","one_day_delay","zero_cash_yield","annual_and_monthly_regimes","paired_month_blocks"],
        comparisons=["A","B",*VARIANTS,"risk_match","cash","equal"])


def front(scores):
    """Nondominated in high net growth and low loss magnitudes."""
    def objectives(m):
        return (-m["cagr"],m["drawdown"],m["tail"])
    xyz={k:objectives(v) for k,v in scores.items()}
    return sorted(k for k,v in xyz.items() if not any(
        u!=v and all(a<=b for a,b in zip(u,v)) for u in xyz.values()))


def representatives(scores):
    keys=front(scores)
    objectives={k:(-scores[k]["cagr"],scores[k]["drawdown"],scores[k]["tail"]) for k in keys}
    low=[min(x) for x in zip(*objectives.values())]
    high=[max(x) for x in zip(*objectives.values())]
    def loss(k):
        return max((v-l)/max(h-l,1e-12) for v,l,h in zip(objectives[k],low,high))
    picks=[min(keys,key=lambda k:objectives[k][0]),min(keys,key=lambda k:sum(objectives[k][1:])),
           min(keys,key=loss)]
    return list(dict.fromkeys(picks))


def effective(rule,sizing):
    r=dict(rule) if sizing else dict(rule,fraction="100",exposure="full")
    if r["count"]=="1":
        r["weight"]="equal"
    return r


def propose(path,info,chain,strict):
    reply=read(path)["payload"]["answer"] if strict or path.exists() else search.request(info)
    seal(path,dict(chain=chain,info=info,answer=reply),strict)
    return search.validate(reply)


def evaluate(pl,year,raw,elites):
    train=pl.span(year-4,year-1)
    test=pl.span(year,year)
    benchmark=eng.ledger(pl.p,test,pl.plan("hold",test))
    base=eng.annual(benchmark)
    cache={}
    def score(rule,span):
        key=(digest(rule),span)
        if key not in cache:
            plan=pl.plan([rule],span)
            cache[key]=eng.risk(eng.ledger(pl.p,span,plan))
        return cache[key]
    decisions={}
    for name,(source,sizing,retain) in VARIANTS.items():
        fresh={f"{source}{year}-{i:02}":effective(r,sizing) for i,r in enumerate(raw[source],1)}
        bank={**(elites[name] if retain else {}),**fresh}
        pool={}
        for key,r in bank.items():
            if r not in pool.values():
                pool[key]=r
        train_stats={k:score(r,train) for k,r in pool.items()}
        picks=representatives(train_stats)
        selected={k:pool[k] for k in picks}
        elites[name]=selected
        decisions[name]=dict(selected=selected,front=front(train_stats),training=train_stats)
        if name in ARMS:
            decisions[name].update(fresh=fresh,duplicates=len(bank)-len(pool))
    # Only after all choices have been made, evaluate the next year's returns.
    memory={}
    for a in ARMS:
        item=decisions[a]
        forward={k:score(v,test) for k,v in item["fresh"].items()}
        item["forward"]=forward
        chosen=eng.risk(eng.ledger(pl.p,test,pl.plan(list(item["selected"].values()),test)))
        def brief(m):
            return {k:round(v*100,3) for k,v in m.items() if k in ("cagr","drawdown","tail")}
        ordered=sorted(forward,key=lambda k:forward[k]["cagr"])
        examples=[]
        for key in dict.fromkeys([ordered[0],ordered[-1],min(forward,key=lambda k:forward[k]["tail"])]):
            m=forward[key]
            failures=[]
            if m["cagr"]<base:
                failures.append("落后被动")
            if m["drawdown"]>max(0.,eng.risk(benchmark)["drawdown"]):
                failures.append("回撤更深")
            if m["tail"]>eng.risk(benchmark)["tail"]:
                failures.append("尾损更大")
            examples.append(dict(rule=item["fresh"][key],pct=brief(m),failures=failures))
        memory[a]=dict(year=year,portfolio_pct=brief(chosen),passive_pct=brief(eng.risk(benchmark)),
                       examples=examples)
    return decisions,memory


def evolve(verify=False):
    if FROZEN.exists() and not verify:
        raise ValueError("已冻结，请使用 fund verify 或 fund report")
    p=data.load("main")
    pl=eng.Planner(p)
    design=protocol(p)
    chain=seal(PROTOCOL,design,verify)
    memory={a:[] for a in ARMS}
    elites={a:{} for a in VARIANTS}
    decisions=[]
    for year in YEARS:
        path=RUN/f"{year}.json"
        strict=verify or path.exists()
        print("vintage",year,"locked" if strict else "proposing",flush=True)
        with ThreadPoolExecutor(3) as pool:
            jobs={a:pool.submit(propose,RUN/f"{a}{year}.json",search.context(a,year,memory[a]),
                                chain,strict) for a in ARMS}
            raw={a:t.result() for a,t in jobs.items()}
        choice,feed=evaluate(pl,year,raw,elites)
        chain=seal(path,dict(previous=chain,raw=raw,choice=choice,feedback=feed),strict)
        for a in ARMS:
            memory[a].append(feed[a])
        decisions.append(choice)
        print(year,chain,flush=True)
    value=seal(FROZEN,dict(rounds=decisions,chain=chain,design=design),verify)
    print("frozen",value,flush=True)
    return decisions
