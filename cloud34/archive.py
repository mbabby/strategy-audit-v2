"""Compact replays include only the required split-adjusted closes and dividend events."""
from winner30.archive import read,seal
from .data import DOC,HOME,LOCAL,SEC,checksum,files,calendar,connect,filings,market,load
from .forward import FIRST
from .study import freeze,design,DESIGN
import json

ARCHIVE=DOC/"v34-panel.json.gz"
MANIFEST=DOC/"v34-sources.json"
REPORT=DOC/"v34-report.json"


def manifest():
    inputs=[[f"{SEC}financial_statements/{k}/{n}",checksum(p)] for k,p,n in files()]
    for n,url,h in json.loads((DOC/"v31-sources.json").read_text()):
        if n in ("stock_prices.parquet","stock_dividend_events.parquet"):
            if checksum(LOCAL/n)!=h:
                raise ValueError(n)
            inputs.append([url,h])
    return inputs


def extract():
    with connect() as db:
        return dict(fs=filings(db),tape=market(db))


def compact(snap):
    t=snap["tape"]
    dates=set(calendar(t))
    for d in [*calendar(t)[4:],FIRST]:
        dates.add(max(day for day,_,_ in t["SPY"] if day<d))
    return dict(fs=snap["fs"],tape={s:[x for x in seq if x[0] in dates or x[2]]
                                     for s,seq in t.items()})


def rebuild():
    if manifest()!=load(MANIFEST)["payload"]:
        raise ValueError("raw sources changed")
    s=extract()
    if compact(s)!=read(ARCHIVE) or design(**s)!=load(DESIGN)["payload"]:
        raise ValueError("snapshot drift")
    return s


if __name__=="__main__":
    freeze(MANIFEST,manifest())
    seal(ARCHIVE,compact(load(HOME/"source.json")["payload"]))
    rebuild()
