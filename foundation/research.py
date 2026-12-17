"""Frozen rolling research. Annual blocks use no prices or outcomes from the next year."""
from bisect import bisect_right
from datetime import date,timedelta
import math
from statistics import fmean

from .ingest import HOME,RUN,HISTORY,packed,read,save,market
from .catalog import book,file_rows
from research_export import table

NAMES=("SPY","QQQ","IWM","EFA","GLD","TLT","XLE","XLF")
FIXED=("trend","vix","curve","both")
ARMS=(*FIXED,"short","long","hold")
PLAN=dict(symbols=list(NAMES),training=[2012,2015],test=[2016,2026],cutoff=HISTORY,fee=10,
          stress=20,lag=1,lookback=60,vix=25.,curve=0.,max_age_days=10,short=1,long=4)
FOLDER=RUN/"research"
MODELS={"trend":"60 日趋势","vix":"趋势 + VIX","curve":"趋势 + 利差","both":"趋势 + 两项",
        "short":"仅上年失败","long":"近四年失败","hold":"等权持有"}


def asof(values,days,limit):
    j=bisect_right(days,limit)-1
    if j<0 or (date.fromisoformat(limit)-date.fromisoformat(days[j])).days>PLAN["max_age_days"]:
        raise ValueError("宏观序列断档 "+limit)
    return values[days[j]]


def features(rows,vix,rates,begin):
    vdates=sorted(vix)
    rdates=sorted(rates)
    result={}
    for i,row in enumerate(rows):
        d=row[0]
        if d<begin:
            continue
        if i<PLAN["lookback"]+1:
            raise ValueError("预热不足")
        # Execution at t open, prices through t-1 close, macro observations through t-2.
        limit=rows[i-1-PLAN["lag"]][0]
        vol=asof(vix,vdates,limit)[0]
        y2,y10=asof(rates,rdates,limit)
        price=rows[i-1][2]>fmean(x[2] for x in rows[i-PLAN["lookback"]:i])
        low=vol<=PLAN["vix"]
        steep=y10-y2>PLAN["curve"]
        result[d]=dict(trend=price,vix=price and low,curve=price and steep,
                       both=price and low and steep,hold=True)
    return result


def account(rows,flags,bps):
    if len(rows)!=len(flags) or not flags:
        raise ValueError("信号长度")
    held=False
    nav=1.
    fees=bps/10000
    orders=0
    for i,(r,on) in enumerate(zip(rows,flags)):
        if on!=held:
            nav*=1-fees
            orders+=1
        if on:
            end=rows[i+1][1] if i+1<len(rows) else r[2]
            nav*=end/r[1]
        held=on
    exposure=fmean(flags)
    total=nav-1
    # Retrospective constant fraction of buy/hold, no compounding of idle cash.
    edge=total-exposure*(rows[-1][2]/rows[0][1]-1)
    return dict(net=total,orders=orders,exposure=exposure,edge=edge)


def choice(history,year,n):
    # Loss of the simple timing diagnostic below zero in each completed calendar year.
    years=range(year-n,year)
    scores={a:fmean(min(0.,history[k][a]["edge"]) for k in years) for a in FIXED}
    return max(FIXED,key=lambda a:scores[a])


def yearly(data,begin,finish):
    out={}
    for year in range(begin,finish+1):
        measures={}
        for a in FIXED:
            points=[]
            for rows,signals in data.values():
                chunk=[r for r in rows if r[0].startswith(str(year))]
                if len(chunk)<200:
                    raise ValueError("年度样本不足")
                points.append(account(chunk,[signals[r[0]][a] for r in chunk],PLAN["fee"]))
            measures[a]={key:fmean(p[key] for p in points) for key in points[0]}
        out[year]=measures
    return out


def load_inputs():
    root=HOME/HISTORY
    meta=book()
    def get_piece(name):
        file=root/"evidence"/(name+".json")
        if market.sha(file.read_bytes())!=meta["inputs"]["evidence/"+file.name]:
            raise ValueError("宏观记录有变动")
        return read(file)
    vix=get_piece("vix")
    rates={}
    for y in range(2011,2027):
        rates.update(get_piece(str(y)))
    data={}
    skipped={}
    expected=read(root/"US.sessions")
    if market.sha((root/"US.sessions").read_bytes())!=meta["inputs"]["US.sessions"]:
        raise ValueError("交易日历有变动")
    for s in NAMES:
        item=next(x for x in meta["items"] if x["venue"]=="US" and x["symbol"]==s)
        if item["status"]!="checked":
            skipped[s]="未通过双源抽查"
            continue
        rows,_=file_rows(root/"US"/(s+".gz"),meta["files"]["US."+s])
        if [r[0] for r in rows]!=expected:
            skipped[s]="未覆盖全部历史日历"
            continue
        data[s]=rows,features(rows,vix,rates,"2012-01-01")
    if len(data)<4:
        raise ValueError("长期可核验样本过少")
    return data,skipped


def backtest(data):
    history=yearly(data,2012,2026)
    picks={year:{a:(choice(history,year,PLAN[a]) if a in ("short","long") else a) for a in ARMS}
           for year in range(2016,2027)}
    annual=[]
    detail=[]
    for a in ARMS:
        for year,decisions in picks.items():
            name=decisions[a]
            points=[]
            for s,(rows,signals) in data.items():
                part=[r for r in rows if r[0].startswith(str(year))]
                flags=[signals[r[0]][name] for r in part]
                x=account(part,flags,0 if a=="hold" else PLAN["fee"])
                points.append(x)
            annual.append(dict(year=year,arm=a,selected=name,
                               **{k:fmean(p[k] for p in points) for k in points[0]}))
        for s,(rows,signals) in data.items():
            segment=[r for r in rows if r[0]>="2016-01-01"]
            flags=[signals[r[0]][picks[int(r[0][:4])][a]] for r in segment]
            actual=account(segment,flags,0 if a=="hold" else PLAN["fee"])
            stress=account(segment,flags,0 if a=="hold" else PLAN["stress"])
            detail.append(dict(symbol=s,arm=a,stress=stress["net"],**actual))
    summary={}
    for a in ARMS:
        xs=[p for p in detail if p["arm"]==a]
        ys=[p for p in annual if p["arm"]==a]
        summary[a]=dict(net=fmean(x["net"] for x in xs),stress=fmean(x["stress"] for x in xs),
                        exposure=fmean(x["exposure"] for x in xs),years=sum(x["edge"]>1e-12 for x in ys),
                        mean_edge=fmean(x["edge"] for x in ys))
    return dict(annual=annual,detail=detail,summary=summary)


def run(verify=False):
    header=dict(plan=PLAN,panel=read(HOME/HISTORY/"manifest.json")["sha"],
                code=market.sha(__import__("pathlib").Path(__file__).read_bytes()))
    register=FOLDER/"protocol.json"
    if verify or register.exists():
        if read(register)!=header:
            raise ValueError("实验协议变化")
    else:
        save(register,header)
    data,skipped=load_inputs()
    result=dict(backtest(data),symbols=list(data),skipped=skipped,protocol=market.sha(packed(header)))
    output=FOLDER/"result.json"
    if verify or output.exists():
        if read(output)!=result:
            raise ValueError("回放差异")
    else:
        save(output,result)
    table(FOLDER/"annual.csv",result["annual"])
    table(FOLDER/"by-symbol.csv",result["detail"])
    table(FOLDER/"summary.csv",[dict(arm=k,**v) for k,v in result["summary"].items()])
    print(result["symbols"],skipped,result["summary"],market.sha(packed(result)),flush=True)
    return result
