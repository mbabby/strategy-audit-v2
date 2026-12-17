"""Time-local research graph: change, business peers, rival hypotheses and falsifiers."""
from bisect import bisect_left
from collections import defaultdict
from math import tanh,sqrt
from statistics import fmean,pstdev
from earning import model
from . import language as lang

TOPICS=tuple(lang.TOPICS)
LABELS=dict(demand="需求扩张",pricing="提价或经常性收入",adapt="新品与技术投入",efficiency="成本效率",
            erosion="需求转弱",rival="竞争与价格压力",replace="技术替代或过时",strain="成本压力与减值")
FIELDS=TOPICS+("change","peer","tech","challenge","missing_prior","missing_peer")
STAGES=("text","change","peer","technology","challenge","quarter","learned")


def balance(d):
    t=d["topics"]
    return tanh((sum(t[k] for k in lang.GOOD)-sum(t[k] for k in lang.BAD))/6)


def ratio(n,d):
    return n/d if n is not None and d is not None and d>0 else None


def change(a,b):
    return a-b if a is not None and b is not None else None


def fundamentals(f):
    a,b=f["years"][:2]
    sales=[model.first(x,"contracts","sales","revenue") for x in (a,b)]
    margin=[ratio(x.get("operating"),s) for x,s in zip((a,b),sales)]
    return dict(margin=margin[0],delta=change(*margin),
        growth=change(ratio(*sales),1),rd=ratio(a.get("rd"),sales[0]))


def similarity(a,b):
    return sum(v*b.get(k,0.) for k,v in a.items())


def peer_group(s,pool,docs,accounts):
    x=pool[s]
    a=docs[x["acc"]]
    choices=[]
    for t,y in pool.items():
        if x["cik"]==y["cik"] or x["sic"][:2]!=y["sic"][:2]:
            continue
        b=docs[y["acc"]]
        sim=similarity(a["terms"],b["terms"])
        same=x["sic"][:3]==y["sic"][:3]
        if same or sim>=.19:
            choices.append((-(sim+.25*same),t,sim))
    group=[]
    for _,t,sim in sorted(choices)[:3]:
        y=pool[t]
        b=docs[y["acc"]]
        group.append(dict(ticker=t,cik=y["cik"],acc=y["acc"],filed=b["filed"],similarity=round(sim,5),
                          tone=balance(b),**accounts[y["acc"]]))
    return group


def edge(f,peers,tone):
    pieces=[]
    for key,scale in (("growth",.15),("delta",.05),("margin",.15),("tone",1.)):
        values=[r[key] for r in peers if r[key] is not None]
        here=tone if key=="tone" else f[key]
        if values and here is not None:
            pieces.append(tanh((here-fmean(values))/scale))
    return fmean(pieces) if pieces else 0.


def prior(reports,current):
    options=[x for x in reports if x["filed"]<current["filed"] and
             330<=model.gap(x["end"],current["end"])<=400]
    return max(options,key=lambda v:v["filed"],default=None)


def latest_q(reports,current,day):
    return max((x for x in reports if current["filed"]<x["filed"]<day and
        current["end"]<x["end"] and model.gap(x["end"],day)<=220),
        key=lambda x:x["filed"],default=None)


def evidence(current,previous,peers,financial,quarter):
    t=current["topics"]
    tone=balance(current)
    drift=(tone-balance(previous))/2 if previous else 0.
    relative=edge(financial,peers,tone)
    rd=[x["rd"] for x in peers if x["rd"] is not None]
    spend=tanh((financial["rd"]-fmean(rd))/.05) if rd and financial["rd"] is not None else 0.
    threat=tanh((t["replace"]-t["adapt"]*.5)/3)-.2*spend
    # Pair a positive line of argument with the strongest conflicting evidence.
    long=max(lang.GOOD,key=t.get)
    counter=max(lang.BAD,key=lambda k:t[k]*(1.25 if k==lang.OPPOSITE[long] else 1))
    conflict=(t[long]-t[counter])/5
    if financial["delta"] is not None:
        conflict=.6*conflict+.4*tanh(financial["delta"]/.05)
    scores=dict(text=tone)
    scores["change"]=tone+.5*drift
    scores["peer"]=scores["change"]+.55*relative
    scores["technology"]=scores["peer"]-.35*threat
    scores["challenge"]=scores["technology"]+.6*conflict
    scores["quarter"]=scores["challenge"]+(.5*(balance(quarter)-tone) if quarter else 0)
    vector=[t[k]/5 for k in TOPICS]+[drift,relative,threat,conflict,int(not previous),int(not peers)]
    return dict(scores=scores,vector=vector,long=long if t[long] else None,
        counter=counter if t[counter] else None,prior=previous["acc"] if previous else None,
        quarterly=quarter["acc"] if quarter else None,peer_edge=relative,drift=drift,threat=threat,
        conflict=conflict)


class Research:
    def __init__(self,docs,annual):
        self.docs=docs
        self.by=defaultdict(list)
        for x in docs.values():
            self.by[x["cik"],x["form"]].append(x)
        self.finance={x["acc"]:fundamentals(x) for x in annual if x["acc"] in docs}
        self.neighbors={}

    def month(self,m,old):
        day=m["signal"]
        universe=dict(m["stocks"])
        for ticker,v in old["stocks"].items():
            if ticker in m["legacy"] or ticker not in universe:
                universe[ticker]=dict(acc=v["accession"],cik=v["cik"],sic=v["sic"])
        pool={s:v for s,v in universe.items() if v["acc"] in self.finance and
              self.docs[v["acc"]]["cik"]==v["cik"] and self.docs[v["acc"]]["filed"]<day}
        key=tuple((k,x["acc"]) for k,x in sorted(pool.items()))
        if key!=getattr(self,"key",None):
            self.key=key
            self.neighbors={s:peer_group(s,pool,self.docs,self.finance) for s in pool}
        output={}
        for s,x in sorted(pool.items()):
            a=x["acc"]
            d=self.docs[a]
            previous=prior(self.by[x["cik"],"10-K"],d)
            quarter=latest_q(self.by[x["cik"],"10-Q"],d,day)
            peers=self.neighbors[s]
            output[s]=dict(ticker=s,cik=x["cik"],signal=day,acc=a,peers=peers,finance=self.finance[a],
                           **evidence(d,previous,peers,self.finance[a],quarter))
        return output


def fit(history,day):
    # Predict the change versus the naive latest cash flow, in units of current assets.
    rows=[r for r in history if r["filed"]<day]
    meta=dict(n=len(rows),cutoff=day,end=max((r["filed"] for r in rows),default=None))
    if len(rows)<120:
        return dict(**meta,mode="rules")
    cols=list(zip(*(r["vector"]+[model.clip(r["target"],-.25,.25)] for r in rows)))
    means=[fmean(c) for c in cols]
    sd=[max(.02,pstdev(c)) for c in cols[:-1]]+[1.]
    z=[[(v-mu)/scale for v in c] for c,mu,scale in zip(cols,means,sd)]
    matrix=[[fmean(a*b for a,b in zip(r,c))+(.25 if j==i else 0)
             for j,c in enumerate(z)]+[0.] for i,r in enumerate(z[:-1])]
    return dict(**meta,mode="ridge",means=means,sd=sd,beta=[x[0] for x in model.solve(matrix)])


def apply(r,fit):
    delta=None
    if fit["mode"]=="ridge":
        delta=fit["means"][-1]+sum((x-m)/s*b for x,m,s,b in zip(r["vector"],fit["means"],fit["sd"],fit["beta"]))
    r["expected_change"]=delta
    r["scores"]["learned"]=r["scores"]["quarter"]+(tanh(delta/.03) if delta is not None else 0.)
    return r


def thesis(r,docs):
    a=docs[r["acc"]]
    favorable=r["scores"]["learned"]>0
    pos,neg=r["long"],r["counter"]
    supporting,opposing=(pos,neg) if favorable else (neg,pos)
    def line(k):
        return dict(topic=LABELS[k],**a["evidence"][k]) if k else None
    other=min(r["peers"],key=lambda p:p["tone"]*(1 if not favorable else -1),default=None)
    alternative=None
    if other:
        rival=docs[other["acc"]]
        group=lang.GOOD if favorable else lang.BAD
        k=max(group,key=rival["topics"].get)
        if k in rival["evidence"]:
            alternative=dict(ticker=other["ticker"],acc=rival["acc"],cik=rival["cik"],
                             topic=LABELS[k],**rival["evidence"][k])
    topic=LABELS.get(supporting,"综合财务与行业信号")
    direction="改善" if favorable else "持平或下滑"
    mechanisms=dict(demand="销量增长有望摊薄固定成本",pricing="提价或续费有望改善现金回收",
        adapt="新品可能抵消老产品流失",efficiency="单位成本下降可能释放现金",
        erosion="需求疲弱可能拖累产能利用率",rival="竞争压力可能压低定价和利润率",
        replace="产品过时风险可能缩短投资回收期",strain="成本压力或减值可能预示资产效率下降")
    reason=mechanisms.get(supporting,"文本直接证据不足，需核查财务变化")
    claim=f'{r["ticker"]} · {reason}，预计下一财年自由现金流将{direction}。'
    links={}
    for tag in ("prior","quarterly"):
        if r[tag]:
            doc=docs[r[tag]]
            links[tag]=dict(acc=r[tag],filed=doc["filed"],tone=balance(doc),topics=doc["topics"])
    return dict(**r,claim=claim,positive=favorable,source=line(supporting),against=line(opposing),
        documents=links,topics=a["topics"],
        rival=alternative,filed=a["filed"],falsifier="下一财年自由现金流不高于本期" if favorable else "下一财年自由现金流高于本期")
