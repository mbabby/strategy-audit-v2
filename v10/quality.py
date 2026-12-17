"""Cross-check raw close overlap with preserved earlier snapshots. No network requests."""
import lab_data
import market
from research_export import table
from . import feeds,study


def inventory(end):
    result=[]
    meta=feeds.manifest(end)
    for venue,names in feeds.ALL.items():
        for s in names:
            b=feeds.load(s,end)
            m=meta["assets"][s]
            old=None
            try:
                if s in lab_data.BLIND:
                    old=lab_data.load(s)[0]
                elif s in (*market.US,*market.CN,*market.CRYPTO):
                    old=market.load(market.dataset(dict(symbol=s,market=lab_data.venue(s),interval="1d")))[0]
            except FileNotFoundError:
                pass
            previous={x.time:x.raw_close for x in old or []}
            gaps=[abs(x.raw_close/previous[x.time]-1) for x in b if x.time in previous]
            result.append(dict(venue=venue,symbol=s,source=m["source"],first=m["first"],last=m["last"],
                               days=len(b),overlap=len(gaps),different=sum(x>1e-4 for x in gaps),
                               max_close_delta=max(gaps,default=None),sha=m["sha256"]))
    return result


def export(end):
    items=inventory(end)
    table(study.ROOT/f"quality-{end}.csv",items)
    print(end,len(items),"instruments",sum(x["days"] for x in items),"bars")
    print(sum(bool(x["overlap"]) for x in items),"overlapping assets",
          sum(x["overlap"] for x in items),"overlapping raw closes",
          sum(x["different"] for x in items),"changed >1bp")
    for item in items:
        if item["different"]:
            print(item["symbol"],item["different"],item["max_close_delta"])
