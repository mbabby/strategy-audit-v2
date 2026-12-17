"""Portfolio decisions use only forecasts, cash history, and matured comparisons."""
from statistics import fmean
from value import portfolio as pf

MAIN=("spy","legacy","trailing","forecast","moat","guard","gate","adaptive")
ARMS=MAIN+("matched","cash","reported","pilot")
K=20
RISK=.35


def blocked(x):
    return x["warnings"]>=2 or x["risk"]>=RISK


def rank(stocks,field="pred",minimum=0,guard=False,reported=False):
    eligible=[s for s,x in stocks.items() if x["moat"]>=minimum
              and (not guard or not blocked(x)) and (not reported or x["units"]=="shares")]
    return sorted(eligible,key=lambda s:(-stocks[s][field]/stocks[s]["cap"],s))[:K]


def active(memory,cutoff):
    history=[x for x in memory if x["exit"]<cutoff][-60:]
    n=len(history)
    gap=fmean(x["gap"] for x in history) if n else None
    return dict(cutoff=cutoff,n=n,last=history[-1]["exit"] if history else None,
                gap=gap,enable=n<12 or gap>0)


def hurdle(m):
    return max(.10,m["cash_yield"]+.06,m["hurdle"])


def plan(m,enable):
    pool=m["stocks"]
    def invest(tickers):
        if len(tickers)!=len(set(tickers)) or len(tickers)>K:
            raise ValueError("duplicate or leveraged")
        return [(s,1/K) for s in tickers]
    def index(tickets):
        n=len(tickets)
        return tickets+([("SPY",(K-n)/K)] if n<K else [])
    guard=rank(pool,minimum=2,guard=True)
    if len(guard)<K:
        raise ValueError("thin quality universe")
    def qualify(names,level=None):
        level=hurdle(m) if level is None else level
        return invest([s for s in names if pool[s]["pred"]/pool[s]["cap"]>=level])
    passed=qualify(guard)
    chosen=passed if enable else []
    weight=len(chosen)/K
    matched=[(s,weight/K) for s in guard] if chosen else []
    if weight<1:
        matched.append(("SPY",1-weight))
    return dict(spy=[("SPY",1.)],legacy=invest(m["legacy"]),
        trailing=invest(rank(pool,"flow")),forecast=invest(rank(pool)),
        moat=invest(rank(pool,minimum=2)),guard=invest(guard),gate=index(passed),
        pilot=index(qualify(guard,m["hurdle"])),adaptive=index(chosen),matched=matched,cash=chosen,
        reported=index(qualify(rank(pool,minimum=2,guard=True,reported=True)) if enable else []))


class Settlement(pf.Scorer):
    def __init__(self,p,events):
        super().__init__(p)
        self.cancel={x["ticker"]:x["cancel"] for x in events if x["cancel"]}
        normal=self.gross
        def settle_stock(symbol,buy,sell):
            end=self.cancel.get(symbol)
            if end and buy<end<=sell and buy in p["quotes"][symbol]:
                return 0.,"cancelled"
            return normal(symbol,buy,sell)
        self.gross=settle_stock

    def returns(self,i,h,orders):
        if any(w<=0 for s,w in orders) or len({s for s,w in orders})!=len(orders):
            raise ValueError("order weights")
        r=self.settle(i,h,[(i,s,w) for s,w in orders])
        r["active"]=sum(w for s,w in orders if s!="SPY" and r["entry"] in self.p["quotes"][s])
        r["cancelled"]=sum(self.gross(s,r["entry"],r["exit"])[1]=="cancelled" for s,w in orders)
        return r
