"""Sequential annual decisions. No evaluations from the final year enter this module."""
from pathlib import Path
from factors.data import digest
from factors.study import seal
from foundation.ingest import read,market
from portfolio import engine
from . import policy as pol, search, data
from .data import RUN

YEARS=tuple(range(2016,2026))
PROTOCOL=RUN/"protocol.json"
FROZEN=RUN/"frozen.json"
CASH=dict(allocation="equal",selection="calm",breadth="all",days="63",timing="always",sizing="0")
GATE=dict(min_win_years=7,positive_halves=True,positive_monthly_lower=True,
          positive_net_cagr_gap=True,positive_double_cost_gap=True,positive_delay_gap=True,
          realized_limits=pol.LIMITS,comparisons=["front","matched","random"],
          block_months=6,draws=4999,seed=15001)


def design(sha):
    files=[Path(m.__file__) for m in (engine,pol,search,data)]+[Path(__file__)]
    return dict(code={f.name:market.sha(f.read_bytes()) for f in files},inputs=sha,
                gate=GATE,fee=10,stress=20,train=4,years=YEARS,model=search.MODEL,
                budget=search.SIZE,universe=data.ETF,baskets=pol.BASKETS,grid=pol.choices(),
                method="Highest train CAGR under all limits. Cash fallback. Compare nearest feasible frontier point too.",
                decomposition="4-way Shapley of log wealth vs 80% equal class. Annual policies fixed.",
                auxiliary="2025 policy in 2026. Spot 2019+ delayed one day. V13 stock rank top decile vs universe.")


def score(pl,plan,span):
    return pol.score(engine.ledger(pl.p,span,plan))


def select(pl,span,rules):
    bank={str(i):r for i,r in enumerate(rules,1)}
    bank["cash"]=CASH
    stats={k:score(pl,pl.manager(r,span),span) for k,r in bank.items()}
    win=pol.best(stats)
    return dict(key=win,rule=bank[win],train=stats,metrics=stats[win],
                feasible=sum(pol.feasible(m) for k,m in stats.items() if k!="cash"))


def lock_year(pl,year,batch):
    span=pl.span(year-4,year-1)
    passive={k:score(pl,pl.passive(k,span),span) for k in pol.choices()}
    front=pol.frontier(passive)
    ref=pol.best({k:passive[k] for k in front})
    ai=select(pl,span,batch)
    control=select(pl,span,search.random_batch(year))
    return dict(year=year,train_end=pl.dates[span[1]-1],ai=ai,random=control,front=ref,
                matched=pol.nearest(passive,ai["metrics"]),curve=front,passive=passive)


def feedback(pl,locked):
    year=locked["year"]
    span=pl.span(year,year)
    rule=locked["ai"]["rule"]
    ai=score(pl,pl.manager(rule,span),span)
    ref=score(pl,pl.passive(locked["front"],span),span)
    def pct(m):
        return {k:round(m[k]*100,3) for k in ("cagr",*pol.LIMITS)}
    return dict(round=year-YEARS[0]+1,rule=rule,ai=pct(ai),benchmark=pct(ref),
                failure=[k for k,v in pol.LIMITS.items() if ai[k]>v]+
                        (["underperformance"] if ai["cagr"]<=ref["cagr"] else []))


def evolve(p,sha,verify=False):
    protocol=design(sha)
    chain=seal(PROTOCOL,protocol,verify)
    pl=pol.Planner(p)
    rounds=[]
    memory=[]
    for year in YEARS:
        path=RUN/f"proposal-{year}.json"
        info=dict(round=len(memory)+1,memory=list(memory))
        strict=verify or path.exists()
        print(year,"replay" if strict else "proposing",flush=True)
        answer=read(path)["payload"]["answer"] if strict else search.request(info)
        batch=search.validate(answer)
        code=seal(path,dict(previous=chain,context=info,answer=answer),strict)
        locked=lock_year(pl,year,batch)
        chain=seal(RUN/f"decision-{year}.json",dict(proposal=code,decision=locked),verify)
        rounds.append(locked)
        memory.append(feedback(pl,locked))
        print(year,"locked",chain,flush=True)
    final=dict(design=protocol,chain=chain,rounds=rounds,memory=memory)
    seal(FROZEN,final,verify)
    return final


def frozen(sha):
    value=read(FROZEN)["payload"]
    seal(FROZEN,value,True)
    if digest(value["design"])!=digest(design(sha)):
        raise ValueError("protocol mismatch")
    return value
