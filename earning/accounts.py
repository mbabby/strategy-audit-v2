"""V20. Extract as-filed annual snapshots for both the training and investment universes."""
import gzip
import json
import math
from collections import defaultdict
from datetime import date
from pathlib import Path
from evolution import sources
from value import accounts as old
from foundation.ingest import packed,market
from recovery.paper import load as checked
from factors.study import seal

HOME=market.BASE/"data/earning"
RUN=market.BASE/"runs/earning"
DOC=Path(__file__).resolve().parents[1]/"docs"
FLOWS={**old.FLOWS,"Revenues":"revenue","SalesRevenueNet":"sales",
       "RevenueFromContractWithCustomerExcludingAssessedTax":"contracts",
       "NetIncomeLossAvailableToCommonStockholdersBasic":"common",
       "PaymentsToAcquireOilAndGasPropertyAndEquipment":"oil",
       "PaymentsToAcquireOtherPropertyPlantAndEquipment":"other",
       "GrossProfit":"gross","ProfitLoss":"profit","ResearchAndDevelopmentExpense":"rd",
       "InterestExpense":"interest","WeightedAverageNumberOfSharesOutstandingBasic":"basic",
       "WeightedAverageNumberOfDilutedSharesOutstanding":"diluted"}
STOCK={**old.STOCKS,"CommonStockSharesOutstanding":"shares",
       "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest":"total_equity",
       "Liabilities":"liabilities","AssetsCurrent":"liquid"}
TAGS={**FLOWS,**STOCK,"EntityCommonStockSharesOutstanding":"cover"}


def extract(db):
    for t in ("sub","num"):
        db.read_parquet(str(sources.DATA/t/"*.parquet"),union_by_name=True).create_view(t)
    rows=db.execute(f"""with filings as (
        select adsh,try_cast(cik as bigint) id,name,sic,period,try_strptime(period,'%Y%m%d')::date ending,
        try_strptime(filed,'%Y%m%d')::date published from sub where form='10-K'
        and published-ending between 1 and 180 and filed<='20251231'
    ), facts as (
        select adsh,tag,try_strptime(ddate,'%Y%m%d')::date d,try_cast(value as double) v
        from num where tag in {tuple(TAGS)} and coalesce(segments,'')='' and coalesce(coreg,'')=''
        and (version like 'us-gaap%' or (version like 'dei%' and tag='EntityCommonStockSharesOutstanding'))
        and qtrs=case when tag in {tuple(FLOWS)} then '4' else '0' end
        and uom=case when tag in ('EntityCommonStockSharesOutstanding','CommonStockSharesOutstanding',
           'WeightedAverageNumberOfSharesOutstandingBasic','WeightedAverageNumberOfDilutedSharesOutstanding')
           then 'shares' else 'USD' end)
        select adsh,id,name,sic,ending,published,list(struct_pack(tag:=tag,d:=d,v:=v))
        from filings join facts using(adsh)
        where d=ending or (tag='EntityCommonStockSharesOutstanding' and d between ending and published)
           or (tag in {tuple(FLOWS)} and (ending-d between 350 and 380 or ending-d between 715 and 745))
        group by 1,2,3,4,5,6 order by 6,1""")
    result=[]
    while True:
        batch=rows.fetchmany(1000)
        if not batch:
            break
        for acc,cik,name,sic,end,day,items in batch:
            if not cik or not sic or len(sic)!=4 or not sic.isdigit():
                continue
            values=defaultdict(set)
            covers=defaultdict(set)
            for item in items:
                v=item["v"]
                if v is None or not math.isfinite(v):
                    continue
                k=TAGS[item["tag"]]
                if k=="cover":
                    covers[item["d"]].add(v)
                else:
                    values[round((end-item["d"]).days/365),k].add(v)
            years=[{k:next(iter(x)) for (lag,k),x in values.items() if lag==n and len(x)==1}
                   for n in range(3)]
            for year in years:
                if "oil" in year and "other" in year and not ("capex" in year or "productive" in year):
                    if min(year["oil"],year["other"])>=0:
                        year["productive"]=year["oil"]+year["other"]
            if covers and len(covers[max(covers)])==1:
                years[0]["cover"]=next(iter(covers[max(covers)]))
            result.append(dict(cik=cik,acc=acc,end=str(end),filed=str(day),name=name,sic=sic,years=years))
    return result


def freeze(name,data,meta,verify):
    raw=packed(data)
    path=HOME/(name+".gz")
    key=seal(HOME/(name+".json"),dict(**meta,sha=market.sha(raw)),verify)
    if not path.exists() and not verify:
        market.atomic_save(path,gzip.compress(raw,compresslevel=2,mtime=0))
    if gzip.decompress(path.read_bytes())!=raw:
        raise ValueError("snapshot mismatch")
    print(name,key,flush=True)


def load(name):
    x=checked(HOME/(name+".json"))
    raw=gzip.decompress((HOME/(name+".gz")).read_bytes())
    if market.sha(raw)!=x["payload"]["sha"]:
        raise ValueError("invalid "+name)
    return json.loads(raw),x


def build(verify=False):
    hashes=sources.archive(False)
    with sources.connect() as db:
        annual=extract(db)
    print("annual filings",len(annual),flush=True)
    freeze("annual",annual,dict(n=len(annual),archive=market.sha(packed(hashes))),verify)
