"""Dated 10-Ks and a deliberately coarse SIC to sector proxy."""
import gzip,json,re
from collections import defaultdict
from math import isfinite
from evolution.sources import DATA, connect, checksum
from foundation.ingest import market,packed
from factors.study import seal
from .sources import ROOT

FACTS={"Assets":"assets","NetIncomeLoss":"income","StockholdersEquity":"equity",
       "ResearchAndDevelopmentExpense":"research","NetCashProvidedByUsedInOperatingActivities":"flow",
       "PaymentsToAcquirePropertyPlantAndEquipment":"capex"}


def sector(s):
    # US SIC groups, fixed before running. Unmapped industries are excluded.
    if not s or not s.isdigit() or len(s)!=4:
        return
    g=int(s[:2])
    if s[:3] in ("283","384","385") or g in (80,87) and s[:3] in ("800","801","802","803","804","805","806","807","808","809","873"):
        return "XLV"
    if s[:3] in ("357","366","367","381","382") or g in (48,73):
        return "XLK"
    if g in (12,13,29):
        return "XLE"
    if g in (10,14,24,26,28,32,33):
        return "XLB"
    if g in (1,2,20,21,54):
        return "XLP"
    if g==49:
        return "XLU"
    if 60<=g<=67:
        return "XLF"
    if g in (22,23,25,27,31,39,70,72,75,78,79) or 52<=g<=59 or s[:3] in ("371","375"):
        return "XLY"
    if 15<=g<=17 or 34<=g<=47 or g in (50,51):
        return "XLI"


def normal(name):
    name=re.sub(r"/[A-Z]{2}/?$","",name.upper().strip())
    tokens=re.findall("[A-Z0-9]+",name)
    while tokens and tokens[-1] in ("CO","CORP","INC","CORPORATION","LTD","PLC","COMPANY","LIMITED","LP"):
        tokens.pop()
    key="".join(tokens)
    return key if len(key)>=5 and key not in ("NATIONAL","GENERAL","FIRST","UNITED","AMERICAN") else ""


def values(pairs):
    grouped=defaultdict(list)
    for name,value in pairs:
        grouped[name].append(value)
    facts={k:v[0] for k,v in grouped.items() if len(v)==1 and v[0] is not None and isfinite(v[0])}
    assets=facts.pop("assets",0)
    if assets<1e6:
        return {}
    return {k:x/assets for k,x in facts.items() if abs(x)<=5*assets and
            (k not in ("research","capex") or x>=0)}


def build(verify=False):
    paths=[DATA/t/f"{y}q{q}.parquet" for t in ("sub","num") for y in range(2013,2026) for q in range(1,5)]
    sums={str(p.relative_to(DATA)):checksum(p) for p in paths}
    with connect() as db:
        for t in ("sub","num"):
            db.read_parquet([str(p) for p in paths if p.parent.name==t],union_by_name=True).create_view(t)
        db.execute("""create temp table annual as
            select adsh,cik::bigint id,name,sic,period,strptime(filed,'%Y%m%d')::date public_day
            from sub where form='10-K' and try_strptime(filed,'%Y%m%d')::date-
            try_strptime(period,'%Y%m%d')::date between 1 and 120""")
        rows=db.sql(f"""select adsh,id,name,sic,period,public_day,list(tag),list(try_cast(value as double))
            from annual join num using(adsh) where ddate=period and tag in {tuple(FACTS)}
            and qtrs=case when tag in ('Assets','StockholdersEquity') then '0' else '4' end
            and uom='USD' and version like 'us-gaap%' and coalesce(coreg,'')='' and coalesce(segments,'')=''
            group by 1,2,3,4,5,6 order by 6,1""").fetchall()
    filings=[]
    for acc,cik,name,sic,period,day,tags,v in rows:
        factors=values(zip([FACTS[t] for t in tags],v))
        if factors and sector(sic):
            filings.append(dict(id=cik,name=normal(name),sector=sector(sic),period=period,day=str(day),
                                acc=acc,x=factors))
    if not filings or len({x["day"][:4] for x in filings})!=13:
        raise ValueError("incomplete annual statements")
    return cache("annual",filings,sums,verify)


def cache(name,records,inputs,verify=False):
    path=ROOT/(name+".gz")
    raw=packed(records)
    sha=market.sha(raw)
    key=seal(ROOT/(name+".json"),dict(inputs=inputs,sha=sha,n=len(records)),verify)
    if not path.exists() and not verify:
        market.atomic_save(path,gzip.compress(raw,mtime=0))
    if market.sha(gzip.decompress(path.read_bytes()))!=sha:
        raise ValueError("local database changed "+name)
    print(name,len(records),key,flush=True)
    return key


def load(name):
    from recovery.paper import load as checked
    meta=checked(ROOT/(name+".json"))
    data=gzip.decompress((ROOT/(name+".gz")).read_bytes())
    if market.sha(data)!=meta["payload"]["sha"]:
        raise ValueError(name)
    return json.loads(data),meta["sha"]
