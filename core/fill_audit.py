"""Check an author's disclosed, daily, long-only SMA ledger without executing their code."""
import csv
import io
import json
import math
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import market


def author_rows(text):
    reader=csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    out=[]
    for r in reader:
        a,b=r["买入日期"],r["卖出日期"]
        op,cl=float(r["买入价格"]),float(r["卖出价格"])
        if not (str(date.fromisoformat(a))==a<=b==str(date.fromisoformat(b))
                and (not out or out[-1][2]<a) and all(math.isfinite(v) and v>0 for v in (op,cl))):
            raise ValueError("作者交易表日期或价格无效")
        out.append((a,op,b,cl))
    if not out:
        raise ValueError("作者交易表为空")
    return out


def compare(prices,reference,fast,slow,fee,slippage):
    """Reconstruct reported k-day signals at the same close, for diagnostics only."""
    if not (1<=fast<slow<=250 and 0<=fee<.1 and 0<=slippage<.1):
        raise ValueError("参数越界")
    closes=[D(str(p)) for p in prices.values()]
    if not all(p.is_finite() and p>0 for p in closes) or list(prices)!=sorted(prices):
        raise ValueError("收盘价或时间顺序异常")
    entry=None
    # Series.iloc returns a NumPy scalar. Mirror its scale/round/rescale convention.
    cents=lambda x: round(x*100)/100
    fills=[]
    gross=1.
    for i,day in enumerate(prices):
        if i<slow-1:
            continue
        long=sum(closes[i-fast+1:i+1])*slow>sum(closes[i-slow+1:i+1])*fast
        if entry is None and long:
            entry=(day,float(closes[i]))
        if entry is not None and (not long or i==len(closes)-1):
            close=float(closes[i])
            gross*=close/entry[1]
            fills.append((entry[0],cents(entry[1]*(1+slippage)),day,cents(close*(1-slippage))))
            entry=None
    pairs={(a,c):(b,d) for a,b,c,d in reference}
    dates=sum((a,c) in pairs for a,b,c,d in fills)
    matched=sum((a,c) in pairs and (b,d)==pairs[a,c] for a,b,c,d in fills)
    commission=gross*(1-fee)**(2*len(fills))
    adjusted=commission*((1-slippage)/(1+slippage))**len(fills)
    return dict(reference=len(reference),recomputed=len(fills),same_dates=dates,same_prices=matched,
                exact=matched==len(reference)==len(fills),fees_only=commission-1,with_slippage=adjusted-1,
                drag_pp=100*(commission-adjusted),price_hash=market.sha(json.dumps(prices).encode()),
                recomputed_fills=[list(t) for t in fills])


def index_prices():
    import build_equities as feeds
    prices={}
    for year in (2023,2025):
        url=("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param="
             f"sh000300,day,{year}-01-01,{year+1}-12-31,640,")
        data=feeds.get(url,f"sh000300-{year}-raw.json")["data"]["sh000300"]["day"]
        for row in data:
            if row[0] in prices:
                raise ValueError("重复交易日")
            if "2023-01-01"<=row[0]<="2026-08-31":
                prices[row[0]]=float(row[2])
    return prices


def case(doc,base,online=False):
    """Pinned public case. A new revision needs a fresh audit of its assumptions."""
    if (doc["key"],doc["revision"])!=("xingyang2001/dual-ma-strategy","7a570d1e71c0dd8272b0378676738a17e62e84ee"):
        return []
    texts={b["locator"]:b["text"] for b in doc["blocks"]}
    code=texts["dual_ma_strategy.py"]
    for k in ("SHORT_WINDOW = 5","LONG_WINDOW = 20","SLIPPAGE = 0.001","COMMISSION = 0.0003",
              "nav *= (1 - commission)","nav *= (1 + daily_ret)"):
        if k not in code:
            raise ValueError("与固定代码证据不符")
    mt={b.time[:10]:b.raw_close for b in market.load("cn_600519")[0]
        if "2023-01-01"<=b.time[:10]<="2026-08-31"}
    target=Path(base)/"sh000300.json"
    if online and not target.exists():
        market.atomic_save(target,json.dumps(index_prices()).encode())
    index=json.loads(target.read_text())
    if list(index)!=list(mt):
        raise ValueError("指数与个股日历不符")
    out=[]
    for name,prices,filename,claim in [("沪深300指数",index,"hs300_trades.csv",-8.81),
                                       ("贵州茅台",mt,"mt_trades.csv",-39.97)]:
        rows=author_rows(texts[filename])
        data=compare(prices,rows,5,20,.0003,.001)
        out.append(dict(data,name=name,file=filename,reported=claim,source=doc["url"],
                        consistent=data["exact"] and round(data["fees_only"]*100,2)==claim))
    return out
