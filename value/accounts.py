"""Annual XBRL snapshots. Never substitute today's share count for a historical denominator."""
import gzip,json,math
from collections import defaultdict,Counter
from pathlib import Path
from evolution.sources import connect,DATA,archive
from factors.study import seal
from foundation.ingest import market,packed

HOME=market.BASE/"data/value"
RUN=market.BASE/"runs/value"
DOC=Path(__file__).resolve().parents[1]/"docs"
FLOWS={"NetCashProvidedByUsedInOperatingActivities":"ocf",
       "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations":"continuing",
       "PaymentsToAcquireProductiveAssets":"productive",
       "PaymentsToAcquirePropertyPlantAndEquipment":"capex",
       "NetIncomeLoss":"earnings","OperatingIncomeLoss":"operating"}
STOCKS={"Assets":"assets","StockholdersEquity":"equity",
        "CashAndCashEquivalentsAtCarryingValue":"cash","LiabilitiesCurrent":"current","LongTermDebtNoncurrent":"debt","LongTermDebtCurrent":"due"}
SHARES={"CommonStockSharesOutstanding":"shares","WeightedAverageNumberOfDilutedSharesOutstanding":"diluted"}
TAGS={**FLOWS,**STOCKS,**SHARES}


def extract(db):
    for t in ("sub","num"):
        db.read_parquet([str(DATA/t/f"{y}q{q}.parquet") for y in range(2013,2025)
                         for q in range(1,5)],union_by_name=True).create_view(t)
    db.execute("""create temp table annual as
         select adsh,cik::bigint company,name,sic,period,strptime(period,'%Y%m%d')::date as ending,
         strptime(filed,'%Y%m%d')::date as published
         from sub where form='10-K' and try_strptime(filed,'%Y%m%d')::date -
         try_strptime(period,'%Y%m%d')::date between 1 and 120 and filed<'20240201' """)
    rows=db.execute(f"""select adsh,company,name,sic,ending,published,
        list(struct_pack(tag:=tag,dt:=ddate,v:=try_cast(value as double)))
        from annual join num using(adsh)
        where tag in {tuple(TAGS)} and version like 'us-gaap%'
          and coalesce(coreg,'')='' and coalesce(segments,'')=''
          and qtrs=case when tag in {tuple(STOCKS)+('CommonStockSharesOutstanding',)} then '0' else '4' end
          and uom=case when tag in {tuple(SHARES)} then 'shares' else 'USD' end
          and (ddate=period or (tag in {tuple(FLOWS)} and
             (ending-try_strptime(ddate,'%Y%m%d')::date between 350 and 380 or
              ending-try_strptime(ddate,'%Y%m%d')::date between 715 and 745)))
        group by 1,2,3,4,5,6 order by 6,1""")
    result=[]
    while True:
        batch=rows.fetchmany(2000)
        if not batch:
            break
        for acc,cik,name,sic,end,day,items in batch:
            if not sic or len(sic)!=4 or not sic.isdigit() or not cik:
                continue
            grouped=defaultdict(set)
            for item in items:
                if item["v"] is None or not math.isfinite(item["v"]):
                    continue
                lag=round((end.year-int(item["dt"][:4]))*12+end.month-int(item["dt"][4:6]))
                grouped[round(lag/12),TAGS[item["tag"]]].add(item["v"])
            annual=[{k:next(iter(v)) for (j,k),v in grouped.items() if i==j and len(v)==1}
                    for i in range(3)]
            result.append(dict(acc=acc,cik=cik,name=name,sic=sic,end=str(end),filed=str(day),years=annual))
    return result


def build(verify=False):
    hashes=archive(False)
    with connect() as db:
        rows=extract(db)
    raw=packed(rows)
    path=HOME/"annual.gz"
    key=seal(HOME/"source.json",dict(n=len(rows),archive=market.sha(packed(hashes)),sha=market.sha(raw)),verify)
    if not path.exists() and not verify:
        market.atomic_save(path,gzip.compress(raw,mtime=0))
    if gzip.decompress(path.read_bytes())!=raw:
        raise ValueError("changed accounting data")
    print(len(rows),key,Counter(k for r in rows for k in r["years"][0]),flush=True)


def load():
    from recovery.paper import load as checked
    meta=checked(HOME/"source.json")
    raw=gzip.decompress((HOME/"annual.gz").read_bytes())
    if market.sha(raw)!=meta["payload"]["sha"]:
        raise ValueError("annual snapshot mismatch")
    return json.loads(raw),meta
