"""Separate hypothesis lab. No imports from here in either fund."""
from bisect import bisect_right
from collections import defaultdict
from datetime import date
from statistics import fmean,median
from evolution.sources import DATA,checksum,connect
from factors.study import seal
from research_export import table
from .disclosure_data import TABLES,HOME,manifest
from .study import RUN

MANAGERS={1029160:"Soros Fund Management",1045810:"NVIDIA",1067983:"Berkshire Hathaway",
          1350694:"Bridgewater Associates",1536411:"Duquesne Family Office",1549575:"Dalal Street",
          1562087:"Thiel Macro",1652044:"Alphabet",1697748:"ARK Investment Management",
          1709323:"Himalaya Capital",1759760:"H&H International"}
WATCH=dict(zip("037833100 67066G104 594918104 30303M102 02079K305 02079K107 084670702 46625H100 023135106 88160R101 11135F101 007903107 060505104 674599105 92826C839 57636Q104 22160K105 025816109".split(),
               "AAPL NVDA MSFT META GOOGL GOOG BRK-B JPM AMZN TSLA AVGO AMD BAC OXY V MA COST AXP".split()))


def filings(db):
    for t in TABLES:
        db.read_parquet(str(HOME/t/"*.parquet")).create_view(t)
    ciks=",".join(map(str,MANAGERS))
    db.execute(f"""create temp table selected as select CIK::int cik, ACCESSION_NUMBER acc,
      strptime(PERIODOFREPORT,'%d-%b-%Y')::date period,strptime(FILING_DATE,'%d-%b-%Y')::date filed,
      TABLEENTRYTOTAL::bigint entries,TABLEVALUETOTAL::bigint amount,ISCONFIDENTIALOMITTED omitted
      from submission join summarypage using(ACCESSION_NUMBER) join coverpage using(ACCESSION_NUMBER)
      where CIK::int in ({ciks}) and submissiontype='13F-HR' and period between '2024-03-31' and '2026-06-30'
      and REPORTTYPE in ('13F HOLDINGS REPORT','13F COMBINATION REPORT')""")
    items=defaultdict(list)
    for acc,cusip,name,count,value,eligible in db.sql("""
        select acc,CUSIP,min(NAMEOFISSUER),count(*),sum(VALUE::bigint)::bigint,
        SSHPRNAMTTYPE='SH' and coalesce(trim(PUTCALL),'')='' from infotable i join selected
        on i.ACCESSION_NUMBER=acc group by 1,2,6 order by acc,CUSIP""").fetchall():
        items[acc].append((cusip,name,count,value,eligible))
    seen=set()
    for cik,acc,period,day,n,total,omit in db.sql("select * from selected order by cik,period").fetchall():
        if (cik,period) in seen or day<period:
            raise ValueError("ambiguous filing")
        seen.add((cik,period))
        rows=items[acc]
        diff=sum(r[3] for r in rows)-total
        if n!=sum(r[2] for r in rows):
            raise ValueError("entry mismatch "+acc)
        if diff:
            print("skip",acc,"value discrepancy",diff)
            continue
        longs=sorted([(v,c,name) for c,name,_,v,ok in rows if ok and v>0],reverse=True)
        values={c:v for v,c,_ in longs}
        denominator=sum(values.values())
        weights={c:v/denominator for c,v in values.items()}
        url=f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-','')}/{acc}-index.htm"
        yield dict(manager=MANAGERS[cik],cik=cik,period=str(period),filed=str(day),lag=(day-period).days,
                   omitted=omit,lines=n,positions=len(longs),url=url,top=longs[0][2] if longs else None,
                   top5=sum(list(weights.values())[:5])),weights


def previous_ok(old,row):
    if not old or row["omitted"]!="N" or old["omitted"]!="N" or old["filed"]>=row["filed"]:
        return False
    a,b=(date.fromisoformat(r["period"]) for r in (old,row))
    return 12*(b.year-a.year)+b.month-a.month==3


def test_returns(prices,dates,day,selected):
    i=bisect_right(dates,day)
    if i+62>=len(dates) or i==0 or len(selected)<2:
        return {}
    a,b=dates[i],dates[i+62]
    # One 10 bp charge at entry and exit in both arms.
    result={}
    for c in selected:
        s=prices[WATCH[c]]
        if a not in s or b not in s:
            return {}
        result[c]=s[b][1]/s[a][0]*(1-.001)/(1+.001)-1
    return result


def analyse(rows,prices,dates):
    prior={}
    out=[]
    for row,w in rows:
        old,v=prior.get(row["manager"],(None,{}))
        prior[row["manager"]]=(row,w)
        valid=previous_ok(old,row) and w and v
        selected=[c for c in w if c in WATCH]
        returns=test_returns(prices,dates,row["filed"],selected) if row["omitted"]=="N" else {}
        rest=tilt=None
        if returns:
            rest=returns[selected[0]]-fmean(returns[k] for k in selected[1:])
            if valid:
                up=[r for c,r in returns.items() if c in v and w[c]>v[c]]
                down=[r for c,r in returns.items() if c in v and w[c]<v[c]]
                if up and down:
                    tilt=fmean(up)-fmean(down)
        out.append(dict(**row,watch=len(selected),leader_gap=rest,weight_gap=tilt,
                retained=len(w.keys()&v.keys()) if valid else None,
                appeared=len(w.keys()-v.keys()) if valid else None,
                disappeared=len(v.keys()-w.keys()) if valid else None,
                shift=1-sum(min(w[c],v.get(c,0)) for c in w) if valid else None))
    return out


def run(verify=False):
    path=DATA/"prices.parquet"
    sources=dict(archive=manifest(),prices=checksum(path),watch=WATCH)
    with connect() as db:
        prices=defaultdict(dict)
        for s,d,o,c in db.read_parquet(str(path)).filter(
            "ticker in "+str(tuple(WATCH.values()))+" and date between '2024-01-01' and '2026-12-15'"
            ).project("ticker,date,open*adj_close/close,adj_close").fetchall():
            if str(d.date()) in prices[s] or min(o,c)<=0:
                raise ValueError("invalid quote")
            prices[s][str(d.date())]=(o,c)
        dates=sorted(prices["AAPL"])
        if any(sorted(prices[s])!=dates for s in WATCH.values()):
            raise ValueError("not aligned")
        out=analyse(filings(db),prices,dates)
    summaries=[]
    for name in MANAGERS.values():
        rows=[r for r in out if r["manager"]==name]
        shifts=[r["shift"] for r in rows if r["shift"] is not None]
        summaries.append(dict(manager=name,reports=len(rows),median_lag=median(r["lag"] for r in rows),
            median_positions=median(r["positions"] for r in rows),median_top5=median(r["top5"] for r in rows),
            pairs=len(shifts),median_shift=median(shifts) if shifts else None))
    tests={}
    for k in ("leader_gap","weight_gap"):
        vals=[r[k] for r in out if r[k] is not None]
        tests[k]=dict(n=len(vals),mean=fmean(vals),median=median(vals),wins=sum(x>0 for x in vals))
    key=seal(RUN/"mentors.json",dict(inputs=sources,rows=out,summary=summaries,tests=tests),verify)
    table(RUN/"mentors.csv",summaries)
    table(RUN/"filings.csv",out)
    print(key,len(out),tests)
