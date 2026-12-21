"""The public replay never starts inference."""
from evolution.sources import DATA
from .panel import DOC,extract,connect,TAPE,load,REPORT,checksum,PLAN
from .database import export,EXTRA
from .score import evaluate
from .stress import check
from .sizing import SIZE,diagnostics

PIN="547b0b9ae7dfb4e4bfd59411cc11377576de60d67649352353a783cd5dfe7fb0"
LOCK="17cc7d95b6d8dbb2d8b162bd9f6f27bc58db5b781eddc53d9efb28dc5db91c05"


def compute():
    if load(PLAN)["sha"]!=LOCK:
        raise ValueError("different design")
    z=evaluate()
    z["stress"]=check(z)
    z["revisions"]=checksum(EXTRA)
    return z


def audit():
    data=load(REPORT)
    if data["sha"]!=PIN or data["payload"]!=compute():
        raise ValueError("report drift")
    extra=load(SIZE)
    if (extra["sha"]!="880ffaaafa4e9b0be2e062c2dbc0644d9e5a728faf30b750b2525f593ba3a92f"
            or extra["payload"]!=diagnostics(data["payload"])):
        raise ValueError("sizing drift")
    return data["payload"]


def verify(z):
    if extract()!=load(TAPE)["payload"]:
        raise ValueError("event or price drift")
    with connect() as db:
        values=db.sql(f"""select ticker,date::date,adj_close::double from '{DATA}/prices.parquet'
                         where ticker in ('AMD','NVDA','MRVL','ANET','SPY')
                         and date::date>='2023-01-01'""").fetchall()
    quotes={(s,str(d)):a for s,d,a in values}
    errs=[]
    for x,r in zip(load(PLAN)["payload"]["cases"],z["events"]):
        y=r["truth"]
        for a,b in [("reactionDay","window"),("exit","holding")]:
            for j,s in enumerate([r["symbol"],"SPY"]):
                errs.append(abs(quotes[s,y[a]]/quotes[s,x["entry"]]-y[b][j]))
    if max(errs)>.001:
        raise ValueError("quotes")
    print("matched",len(errs),"max difference",max(errs))


def run(args):
    z=audit()
    if args.task=="verify":
        verify(z)
    elif args.task=="lookup":
        if not args.symbol or not args.as_of:
            raise ValueError("lookup requires --symbol and --as-of")
        export(args.symbol,args.as_of)
    elif args.task=="database":
        export()
    elif args.task=="dashboard":
        from .dashboard import page
        path=DOC.parent/"runs/v35.html"
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(page(z),encoding="utf-8")
        print(path)
    print("V35 OK",PIN)
