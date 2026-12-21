"""Quarterly SEC flows and dated daily quotes. Inputs never use the next filing."""
from datetime import date
from collections import defaultdict
from decision27 import DATA, DOC, connect, checksum, digest, load
from compound31.market import LOCAL
from evolution.sources import SEC
from .evidence import packet

FIRMS=dict(AAOI=1158114,AMD=2488,ANET=1596532,AVGO=1730168,CSCO=858877,
           MRVL=1835632,NVDA=1045810,VRT=1674101)
BUYERS=dict(MSFT=789019,GOOG=1652044,META=1326801,AMZN=1018724)
HOME=DATA.parent/"cloud34"
POLICY=dict(model="gpt-6.3-astra",pick=3,side=.001,budget=.0057,
            first="2023-03",last="2026-06",score="edge desc then symbol",
            primary="deep vs plain and sham growth MAE; net vs equal and plain",
            arms=["plain","deep","sham","bear"])
TAGS={"RevenueFromContractWithCustomerExcludingAssessedTax":"sales","Revenues":"sales",
      "OperatingIncomeLoss":"op","InventoryNet":"inv","AccountsReceivableNetCurrent":"ar",
      "ContractWithCustomerLiabilityCurrent":"deferred","PaymentsToAcquireProductiveAssets":"cap",
      "PaymentsToAcquirePropertyPlantAndEquipment":"cap"}


def age(a,b):
    return (date.fromisoformat(a)-date.fromisoformat(b)).days


def known(series,day):
    return [f for f in series if f["end"]<f["filed"]<day]


def flow(col,prev,q):
    if "1" in col:
        return col["1"]
    if q>1 and str(q) in col and str(q-1) in prev:
        return col[str(q)]-prev[str(q-1)]


def files():
    for kind in ("sub","num"):
        for path in sorted((DATA/kind).glob("202[0-5]q*.parquet")):
            yield kind,path,path.name
        for path in sorted((DATA.parent/"chain33").glob(kind+"2026q*.parquet")):
            yield kind,path,path.name[3:]


def supplement(item):
    # https://www.sec.gov/Archives/edgar/data/1730168/000173016826000016/avgo-20260201.htm
    if item["acc"]=="0001730168-26-000016":
        for key,m in dict(sales=19311,op=8563,inv=2962,ar=8460).items():
            if item["filed"]!="2026-03-11" or item.get(key) not in (None,m*1000000):
                raise ValueError(key)
            item[key]=m*1000000


def filings(db):
    symbols={v:k for k,v in {**FIRMS,**BUYERS}.items()}
    for t in ("sub","num"):
        db.read_parquet([str(p) for k,p,_ in files() if k==t],union_by_name=True).create_view(t)
    rows=db.sql(f"""select cik::bigint i,period,filed,fp,adsh,tag,qtrs,min(value::double)
        from sub join num using(adsh)
        where i in {tuple(symbols)} and form in ('10-K','10-Q') and period=ddate
        and coalesce(coreg,'')='' and coalesce(segments,'')='' and version like 'us-gaap%'
        and uom='USD' and tag in {tuple(TAGS)} and isfinite(try_cast(value as double))
        group by all having count(distinct value::double)=1 order by i,period,filed,adsh,tag""").fetchall()
    raw={}
    def iso(s):
        return f"{s[:4]}-{s[4:6]}-{s[6:]}"
    for i,e,f,fp,a,k,q,v in rows:
        key=(symbols[i],iso(e),iso(f),4 if fp=="FY" else int(fp[-1]),a)
        col=raw.setdefault(key,{}).setdefault(TAGS[k],{})
        if q in col and col[q]!=v:
            raise ValueError((key,k))
        col[q]=v
    out=defaultdict(list)
    previous={}
    for (s,e,f,q,a),cols in raw.items():
        old=previous.get(s,{})
        if out[s]:
            b=out[s][-1]
            if b["end"]>=e or b["filed"]>=f:
                raise ValueError((s,f))
            if b["q"]!=q-1 or not 75<=age(e,b["end"])<=105:
                old={}
        item=dict(end=e,filed=f,q=q,acc=a)
        for k in ("op","sales","cap"):
            item[k]=flow(cols.get(k,{}),old.get(k,{}),q)
        for k in ("inv","ar","deferred"):
            item[k]=cols.get(k,{}).get("0")
        supplement(item)
        out[s].append(item)
        previous[s]=cols
    return dict(out)


def market(db):
    names=(*FIRMS,"SPY")
    rows=db.sql(f"""with d as (select symbol,report_date,sum(amount::double) cash
        from '{LOCAL}/stock_dividend_events.parquet' where symbol in {names} group by 1,2)
        select symbol,report_date,close::double,coalesce(cash,0)
        from '{LOCAL}/stock_prices.parquet' left join d using(symbol, report_date)
        where symbol in {names} and report_date>='2022-01-01' and close>0 and volume>0
        order by 1,2""").fetchall()
    tape=defaultdict(list)
    for s,d,px,c in rows:
        if tape[s] and d<=tape[s][-1][0]:
            raise ValueError((s,d))
        tape[s].append([d,px,c])
    return dict(tape)


def pct(a,b):
    return round(100*(a/b-1),4) if a is not None and b and b>0 else None


def inputs(seq,day,year_px,quarter_px):
    rows=known(seq,day)[-8:]
    if len(rows)<8 or age(day,rows[-1]["end"])>89:
        return
    if any(not 75<=age(b["end"],a["end"])<=105 for a,b in zip(rows,rows[1:])):
        return
    if any(not r["sales"] or r["sales"]<0 for r in rows) or any(r["op"] is None for r in rows[-5:]):
        return
    x,y=rows[-1],rows[-5]
    margin=lambda r:round(100*r["op"]/r["sales"],4)
    ttm=sum(r["sales"] for r in rows[-4:])/sum(r["sales"] for r in rows[:4])
    return dict(end=x["end"],filed=x["filed"],acc=x["acc"],priorSales=rows[-4]["sales"],
                priorMargin=margin(rows[-4]),fin=[pct(x["sales"],y["sales"]),
                pct(rows[-2]["sales"],rows[-6]["sales"]),margin(x),margin(y),
                pct(x["inv"],y["inv"]),pct(x["ar"],y["ar"]),pct(quarter_px,1),pct(year_px,1),
                pct(ttm,1),pct(year_px,ttm)],deferred=pct(x["deferred"],y["deferred"]))


def calendar(tape):
    return sorted({d[:7]:d for d,_,_ in reversed(tape["SPY"])
                   if d[5:7] in ("03","06","09","12") and d[8:] >= "21"}.values())


def schedule(tape,day):
    dates=calendar(tape)
    if day in dates:
        return dates
    d=date.fromisoformat(day)
    last=tape["SPY"][-1][0]
    weekday=d.replace(day=21).weekday()
    scheduled=21 if weekday<5 else 21+7-weekday
    if (not dates or not 1<=age(day,last)<=4 or not 80<=age(day,dates[-1])<=100
            or d.month%3 or d.day!=scheduled or last[8:] >= "21"):
        raise ValueError("missing or stale session")
    return dates+[day]


def plan(fs,tape,day,events=None):
    dates=schedule(tape,day)
    n=dates.index(day)
    if n<4:
        raise ValueError("need prior year")
    buyers={}
    for s in BUYERS:
        seq=known(fs[s],day)
        x,y=seq[-1],seq[-5]
        g=pct(x["cap"],y["cap"])
        if age(day,x["end"])>89 or not 350<=age(x["end"],y["end"])<=380 or g is None:
            raise ValueError((day,s,"capex"))
        buyers[s]=dict(g=g,cap=x["cap"],acc=x["acc"],filed=x["filed"],prior=y["acc"])
    pool=[]
    for s in FIRMS:
        px={d:v for d,v,_ in tape[s] if d<day}
        signal=max(d for d,_,_ in tape["SPY"] if d<day)
        row=inputs(fs[s],day,px[signal]/px[dates[n-4]],px[signal]/px[dates[n-1]])
        if row:
            row["symbol"]=s
            row["sources"]=[]
            row["extra"]=packet(s,day,{k:v["g"] for k,v in buyers.items()},row["sources"],events)
            row["extra"]["currentDeferredYoY"]=row.pop("deferred")
            pool.append(row)
    if len(pool)!=len(FIRMS):
        raise ValueError((day,len(pool)))
    pool.sort(key=lambda r:digest([day,r["symbol"],34]))
    return dict(day=day,signal=signal,buyers=buyers,rows=pool)
