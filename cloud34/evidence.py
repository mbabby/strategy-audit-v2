"""Keep confirmed exposures distinct from shared industry context."""
from datetime import date
import json
from decision27 import DOC

EVENTS=json.loads((DOC/"v34-evidence.json").read_text())
ROLES=dict(ANET="network switch",AAOI="optics",NVDA="GPU and networking",
           AMD="CPU and GPU",AVGO="custom silicon, network and software",
           CSCO="network systems",MRVL="custom silicon and interconnect",VRT="power and thermal")
CODES=dict(MSFT="A",GOOG="B",AMZN="C",META="D")


def packet(s,day,growth,sources,events=None):
    eligible=[]
    for i,e in enumerate(EVENTS+(events or [])):
        age=(date.fromisoformat(day)-date.fromisoformat(e["available"])).days
        if age>0 and (s in e["issuer"].split() or e["type"]=="mix"):
            eligible.append((age,i,e))
    links={}
    mix={}
    tech=[]
    orders={}
    for age,i,e in sorted(eligible):
        t,v=e["type"],e["value"]
        if t=="link":
            new={CODES[k]:[x,age] for k,x in v.items() if CODES[k] not in links}
            if not new:
                continue
            links.update(new)
        elif t=="orders" and age<=105 and not orders:
            orders=dict(v,days=age)
        elif t=="technology" and age<=365:
            tech.append([v,age])
        elif t=="mix" and age<=105 and CODES[e["issuer"]] not in mix:
            mix[CODES[e["issuer"]]]=v
        else:
            continue
        sources.append(i)
    return dict(role=ROLES[s],links=links,orders=orders,substitution=tech,mix=mix,
                capexYoY={CODES[k]:v for k,v in growth.items()})
