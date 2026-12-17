"""Entry points for V11, with a read-only local JSON view."""
from datetime import date
from . import catalog,monitor,paper,research,recall
from .ingest import HOME,HISTORY,RUN,read,market,packed

ACTIONS=("build","verify","sync","status","research","recall","register","mark")


def view():
    health=monitor.health()
    data=dict(health=health,panels=[],paper=None,research=None,recall=None)
    for path in sorted(HOME.glob("????-??-??/manifest.json"),reverse=True):
        b=catalog.book(path.parent.name)
        data["panels"].append(dict(end=b["end"],summary=b["summary"]))
        if "items" not in data:
            data["items"]=b["items"]
    if paper.BOOK.exists():
        registration=paper.load()
        data["paper"]=paper.summary(registration,paper.history(registration))
    p=research.FOLDER/"result.json"
    if p.exists():
        r=read(p)
        data["research"]=dict(summary=r["summary"],symbols=r["symbols"],annual=r["annual"])
    if (RUN/"recall.json").exists():
        data["recall"]=read(RUN/"recall.json")
    return data


def run(action,end):
    if date.fromisoformat(end).isoformat()!=end:
        raise ValueError("日期格式应为 YYYY-MM-DD")
    if action not in ("build","verify") and end!=HISTORY:
        raise ValueError("日期仅适用于 build 和 verify")
    if action=="build":
        catalog.build(end)
    elif action=="verify":
        catalog.verify(end)
        if end==HISTORY and (research.FOLDER/"protocol.json").exists():
            research.run(True)
        if monitor.LATEST.exists():
            monitor.current()
        if paper.BOOK.exists():
            reg=paper.load()
            paper.history(reg)
    elif action=="sync":
        print(monitor.sync())
        if paper.BOOK.exists():
            paper.mark()
    elif action=="status":
        d=view()
        print(d["health"],d["panels"],d["paper"],d["recall"])
        if d["health"].get("stale") or d["health"]["status"]!="ok":
            raise SystemExit(2)
    elif action=="research":
        research.run()
    elif action=="recall":
        result=recall.report()
        market.atomic_save(RUN/"recall.json",packed(result))
        print(result)
    elif action=="register":
        paper.register()
    elif action=="mark":
        paper.mark()
