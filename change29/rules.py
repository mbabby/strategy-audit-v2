"""V29 locked transforms. No outcome data or model calls."""
from datetime import date
from decision27 import screen,choose
from value.engine import reverse

BUDGET=dict(A=21600,B=22800,C=22800,D=24000,E=24000,F=24000,G=24000,H=22800)
HORIZONS=(6,12,24,36)
PROTOCOL=dict(budget=BUDGET,capital=1000000,periods=list(HORIZONS),primary="F-B at 12m",
    incremental="F-H and E-C",start=131,old=120,shuffle=1000,seed=2911,
    minimum_net=.01,minimum_disagreements=200,minimum_nonoverlap=5,
    target="next 10-K free cash flow declines 10% or more from positive base",
    diagnostics="D B, E B, F E, shuffled E and shuffled F with valuation fixed")


def need(ok,why):
    if not ok:
        raise ValueError("V29 "+why)


def preceding(x,rows):
    hits=[b for b in rows if b["cik"]==x["cik"] and b["filed"]<x["filed"] and
          350<=(date.fromisoformat(x["end"])-date.fromisoformat(b["end"])).days<=380]
    return hits[0] if len(hits)==1 else None


def implied(cap,fcf):
    if min(fcf,cap)<=0:
        return [None]*3
    return [reverse(cap,fcf,r) for r in (.08,.10,.12)]


def spread(growth,rates):
    if None in rates:
        return 0
    return .10 if growth>max(rates) else -.10 if growth<min(rates) else 0


def valid(cards,key,phrase):
    return key in cards and 4<=len(phrase.split())<=8 and phrase.strip() in cards[key]


def slate(pool):
    # Exact V27 prefix. Continue the same greedy ordering up to 8 disjoint swaps.
    pairs=[]
    used=set()
    for i in sorted(range(20),key=lambda j:(-screen(pool[j]),j)):
        a=pool[i]
        if a["vol"] is None or len(a["ids"])<2:
            continue
        options=[j for j,b in enumerate(pool) if j>=20 and j not in used and len(b["ids"])>=2
                 and b["sector"]==a["sector"] and b["vol"] is not None
                 and abs(a["vol"]-b["vol"])<=.10 and screen(a)-screen(b)>=.05]
        if options:
            j=min(options,key=lambda j:(pool[j]["sic"][:2]!=a["sic"][:2],j))
            used.add(j)
            pairs.append([i,j])
        if len(pairs)==8:
            break
    need(pairs[:4]==choose(pool),"V27 baseline")
    return pairs


def select(pairs,adjust):
    # Three-place shift for a 0.10 signal, retain initial order for ties.
    def key(n):
        a,b=pairs[n]
        return round(n*.03+adjust.get(a,0)-adjust.get(b,0),9)
    return [pairs[i] for i in sorted(sorted(range(len(pairs)),key=key)[:4])]
