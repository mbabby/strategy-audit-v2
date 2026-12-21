"""Outcome-only layer. 2026 filings never enter the question builder."""
import json
from earning.accounts import FLOWS
from value.engine import cashflow
from .source import DOC,read,PLAN,TAPE,connect,checksum,archive,LOCAL,prices,settle
from .study import HOME
from .signals import growth,CAP,outcome

SOURCES=DOC/"v33-sources.json"
LABELS=DOC/"v33-observed.json.gz"


def later(db):
    files=json.loads(SOURCES.read_text())
    for n,_,h in files:
        if checksum(HOME/n)!=h:
            raise ValueError(n)
    for kind in ("num","sub"):
        db.read_parquet([str(HOME/n) for n,_,_ in files if n.startswith(kind)]).create_view(kind)
    rows=db.sql(f"""with f as (
      select adsh,cik::bigint as id,strptime(period,'%Y%m%d')::date e,strptime(filed,'%Y%m%d')::date d
      from sub where form='10-K' and filed between '20260101' and '20260930')
      select adsh,id,e,d,tag,e-try_strptime(ddate,'%Y%m%d')::date lag_days,
      min(value::double) from f join num using(adsh)
      where d-e between 1 and 180 and tag in {tuple(FLOWS)}
      and version like 'us-gaap%' and uom='USD' and qtrs='4' and coalesce(coreg,'')=''
      and coalesce(segments,'')='' and isfinite(try_cast(value as double))
      group by all having (lag_days=0 or lag_days between 350 and 380)
      and count(distinct value::double)=1 order by 4,1""").fetchall()
    out={}
    for acc,i,end,d,k,lag,v in rows:
        f=out.setdefault(acc,dict(cik=i,end=str(end),filed=str(d),acc=acc,years=[{},{}]))
        f["years"][int(lag>0)][FLOWS[k]]=v
    return list(out.values())


def revise(pay,value,kind):
    if pay["state"]!="unknown" or value<=0:
        raise ValueError("revision")
    pay.update(state=kind,gross=round(value,8))


def verify_pay(db,z,tape):
    # Merger elections are all cash. Neither company paid an entry-to-exit dividend here.
    terms={(2024,1138639):("INFN","2025-02-28",6.65),(2025,1043604):("JNPR","2025-07-02",40.)}
    aliases={(2021,704532):"ONTO",(2025,1372612):"BOX"}
    dates={d for p,t in zip(z["rounds"],tape) for d in (p["start"],t["stop"])}
    dates.update(["2025-02-27","2025-07-01"])
    bars,_=prices(db,dates)
    for p,t in zip(z["rounds"],tape):
        for key,y in t["actual"].items():
            if y["pay"]["state"]!="unknown":
                continue
            identity=(p["year"],int(key))
            start=p["start"]
            if identity in terms:
                s,day,amount=terms[identity]
                q=settle(bars[s],start,t["stop"],[day,amount],[])
                if q["state"]!="deal":
                    raise ValueError("cash")
                revise(y["pay"],q["gross"],"deal")
            elif identity in aliases:
                s=aliases[identity]
                q=settle(bars[s],start,t["stop"],None,[])
                if q["state"]!="priced" or abs(q["gross"]-y["pay"]["gross"])>.001:
                    raise ValueError("ticker")
                revise(y["pay"],q["gross"],"identity")
            else:
                raise ValueError(identity)


def build():
    z,tape=read(PLAN),read(TAPE)
    _,fs,_=archive()
    with connect() as db:
        new=later(db)
        verify_pay(db,z,tape)
    for f in new:
        fs[f["cik"]].append(f)
    by={x["acc"]:x for seq in fs.values() for x in seq}
    for p,t in zip(z["rounds"],tape):
        for rows in p["sets"].values():
            for x in rows:
                rec=t["actual"][str(x["cik"])]
                label=outcome(by[x["acc"]],fs[x["cik"]],p["signal"])
                if rec["future"] and rec["future"]!=label:
                    raise ValueError("target drift")
                if label:
                    now,before=by[label["acc"]]["years"][:2]
                    cap=growth(now,before,CAP)
                    cf=cashflow(now)
                    label.update(cash_negative=None if cf is None else cf<0,
                                 capex_contracts=None if cap is None else cap<0)
                rec["future"]=label
    return tape
