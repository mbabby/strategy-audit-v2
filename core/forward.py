"""Register signal parameters before observing future bars. Research only, never sends orders."""
import argparse
import csv
from datetime import datetime, timedelta, timezone, date
import io
import json
import math
from pathlib import Path
import zipfile

import engine
import market
import research
import research_export
import research_sources
import transport

ROOT=research.audit.RUNS/"forward"
BOOK=ROOT/"registry.json"


def register():
    if BOOK.exists():
        raise ValueError("已有冻结登记，禁止覆盖")
    data=research_export.verified()
    if not data["specs"]:
        raise ValueError("没有已核验信号")
    now=datetime.now(timezone.utc)
    first=max(date.fromisoformat(transport.PROTOCOL["end"]),now.date())+timedelta(days=1)
    info=dict(registered=now.isoformat(),first=str(first),specs=data["specs"],cost=10,
              data={s:market.load(s+"_daily")[1] for s in market.CRYPTO},
              code={k:market.sha((market.BASE/k).read_bytes()) for k in
                    ("engine.py","market.py","forward.py","transport.py")})
    ROOT.mkdir(exist_ok=True,parents=True)
    with BOOK.open("x") as f:
        json.dump(dict(info=info,sha256=transport.digest(info)),f,indent=2)
    return info


def load():
    row=research.read(BOOK)
    book=row["info"]
    if transport.digest(book)!=row["sha256"] or any(
        market.sha((market.BASE/k).read_bytes())!=h for k,h in book["code"].items()):
        raise ValueError("登记或代码发生变化")
    return book


def day_bar(symbol,day):
    if symbol not in market.CRYPTO or day>=datetime.now(timezone.utc).date():
        raise ValueError("仅使用已完成的现货日线")
    url=f"{market.ROOT}spot/daily/klines/{symbol}/1d/{symbol}-1d-{day}.zip"
    cache=ROOT/(symbol+"-"+str(day)+".json")
    if not cache.exists():
        raw=research_sources.download(url)
        checksum=research_sources.download(url+".CHECKSUM").decode().split()[0]
        if market.sha(raw)!=checksum:
            raise ValueError("档案指纹不符")
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            entry,=z.infolist()
            if entry.file_size>4096:
                raise ValueError("日档异常")
            line,=csv.reader(z.read(entry).decode().splitlines())
        stamp=int(line[0])
        if stamp!=int(datetime.fromisoformat(str(day)).replace(tzinfo=timezone.utc).timestamp())*(10**6 if stamp>=10**15 else 1000):
            raise ValueError("时间戳错位")
        research.save(cache,dict(line=line,sha=transport.digest(line),checksum=checksum))
    data=research.read(cache)
    line=data["line"]
    if transport.digest(line)!=data["sha"]:
        raise ValueError("缓存记录被修改")
    op,high,low,cl,vol=map(float,line[1:6])
    if not (all(math.isfinite(v) and v>0 for v in (op,high,low,cl,vol)) and low<=min(op,cl)<=max(op,cl)<=high):
        raise ValueError("无效行情")
    return market.DailyBar(str(day)+" 00:00:00",op,cl,None,high,low,vol,op,cl)


def refresh():
    book=load()
    first=date.fromisoformat(book["first"])
    today=datetime.now(timezone.utc).date()
    if today<=first:
        return dict(stage="等待首个完整 UTC 交易日",first=str(first),results=[])
    output=[]
    for symbol,digest in book["data"].items():
        bars,check=market.load(symbol+"_daily")
        if check!=digest:
            raise ValueError("预热行情变化")
        day=date.fromisoformat(bars[-1].time[:10])+timedelta(days=1)
        while day<today:
            bars.append(day_bar(symbol,day))
            day+=timedelta(days=1)
        start=next(i for i,b in enumerate(bars) if b.time[:10]==str(first))
        for key,spec in book["specs"].items():
            r=transport.rule(spec,"spot",symbol)
            sig=engine.prepare(bars,r,engine.aggregate(bars,1))
            stats,trades,_=engine.simulate(bars,r,start=start,end=len(bars),bps=book["cost"],
                             funding_on=False,mark_end=True,first_signal=True,**sig)
            transport.check_ledger(bars,sig,start,len(bars),book["cost"],False,stats,trades)
            output.append(dict(symbol=symbol,id=key,metrics=stats,trades=trades))
    result=dict(first=str(first),through=str(today-timedelta(days=1)),results=output)
    research.save(ROOT/("as-of-"+result["through"]+".json"),result)
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["register","refresh"])
    args=p.parse_args()
    if args.action=="register":
        info=register()
        print(info["first"],len(info["specs"]),"signals")
    else:
        print(json.dumps(refresh(),ensure_ascii=False))
