"""Local forward-only observation of fixed rules. No account connection or order routing."""
from datetime import date,timedelta
from pathlib import Path
from .ingest import RUN,save,read,market,packed
from . import monitor,research
from .catalog import lock

FOLDER=RUN/"paper"
BOOK=FOLDER/"registration.json"
LEDGER=FOLDER/"observations.json"


def signature():
    return {p.name:market.sha(p.read_bytes()) for p in (Path(__file__),Path(research.__file__))}


def register():
    with lock():
        if BOOK.exists():
            raise ValueError("已登记，禁止重置观察起点")
        snap,data=monitor.current()
        if snap["end"]!=monitor.cutoff():
            raise ValueError("需先完成最新日更")
        now=monitor.utc()
        spec=dict(registered=now.isoformat(),first=str(now.date()+timedelta(days=1)),
                  symbols=["SPY","QQQ","IWM"],rules=[*research.FIXED,"hold"],
                  fee=10,snapshot=snap["sha"],code=signature())
        save(BOOK,dict(spec=spec,sha=market.sha(packed(spec))))
        print(spec["registered"],spec["first"],"paper only")
    return mark()


def load():
    x=read(BOOK)
    if x["sha"]!=market.sha(packed(x["spec"])) or x["spec"]["code"]!=signature():
        raise ValueError("登记或代码已变动")
    return x


def history(reg):
    if not LEDGER.exists():
        return []
    record=read(LEDGER)
    rows=record["days"]
    if record["hash"]!=market.sha(packed([reg["sha"],rows])):
        raise ValueError("历史观察账本异常")
    return rows


def extend(spec,data,days):
    first=spec["first"]
    expected=[d for d in data["US"] if d>=first]
    if days:
        overlap=[x["day"] for x in days if x["day"]>=data["US"][0]]
        if not overlap or overlap!=expected[:len(overlap)]:
            raise ValueError("日期出现缺口或超出滚动覆盖范围，暂停追加")
        expected=expected[len(overlap):]
    elif first<data["US"][0]:
        raise ValueError("缺少登记后的完整历史")
    if not expected:
        return days
    rates={d:val for k,series in data.items() if k.isdigit() for d,val in series.items()}
    price={}
    signals={}
    for s in spec["symbols"]:
        bars=data["US."+s]
        price[s]={r[0]:r for r in bars}
        signals[s]=research.features(bars,data["vix"],rates,expected[0])
    for d in expected:
        changes={}
        for s in spec["symbols"]:
            row=price[s][d]
            prev=days[-1]["assets"][s] if days else None
            # Use today's consistent adjusted close pair for overnight changes.
            prevclose=price[s][days[-1]["day"]][2] if prev else row[1]
            changes[s]=dict(signal=signals[s][d],overnight=row[1]/prevclose,daytime=row[2]/row[1])
        days.append(dict(day=d,assets=changes))
    return days


def summary(reg,days):
    spec=reg["spec"]
    out={}
    if days:
        for arm in spec["rules"]:
            nav=[]
            for s in spec["symbols"]:
                live=False
                value=1.
                for item in days:
                    point=item["assets"][s]
                    if live:
                        value*=point["overnight"]
                    on=point["signal"][arm]
                    if live!=on and arm!="hold":
                        value*=1-spec["fee"]/10000
                    if on:
                        value*=point["daytime"]
                    live=on
                nav.append(value)
            out[arm]=sum(nav)/len(nav)-1
    return dict(first=spec["first"],last=days[-1]["day"] if days else None,
                count=len(days),symbols=spec["symbols"],returns=out)


def mark():
    with lock():
        reg=load()
        info,data=monitor.current()
        days=extend(reg["spec"],data,history(reg))
        save(LEDGER,dict(days=days,hash=market.sha(packed([reg["sha"],days]))))
        result=summary(reg,days)
        print(result,flush=True)
        return result
