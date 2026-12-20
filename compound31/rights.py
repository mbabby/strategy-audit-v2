"""Secondary adjudication after freezing the choices. Applies to every arm."""
from .market import DOC,LOCAL,connect,snapshots,settle,prices

RIGHTS=DOC/"v31-rights.json.gz"


def adjudicate(ps):
    with connect() as db:
        _,_,_,_,raw,_=snapshots(db)
        old={"ABMD":{d:(a,p) for d,(_,a,p,_) in raw["ABMD"].items()}}
        old["DLX"]={str(d):(a,p) for d,a,p in db.sql("""select date::date,adj_close,close
             from quotes where ticker='DLX' and volume>0 and high>low and adj_close>0
             and source not like 'carried%'""").fetchall()}
        dates={d for p in ps for t in p["outcomes"].values() for d in (p["start"],t["stop"])}
        wide,_=prices(db,dates)
    rows=[]
    for p in ps:
        start=p["start"]
        for h,t in p["outcomes"].items():
            stop=t["stop"]
            for x in p["pool"]:
                s=x["s"]
                key=str(x["cik"])
                initial=t["rows"][key]
                if initial["state"]!="unknown":
                    continue
                if s=="ABMD" and key=="815094" and start<"2022-12-22"<=stop:
                    m=settle(old[s],start,stop,["2022-12-22",380],[])
                    why="cash excluding CVR"
                elif s=="DLX" and key=="27996":
                    m=settle(old[s],start,stop,None,[])
                    if abs(m["gross"]-initial["gross"])>.01:
                        continue
                    why="cross-checked legacy"
                elif s=="QDEL" and key=="353569" and start<"2022-05-27"<=stop:
                    m=settle(wide[s],start,stop,None,[])
                    why="1:1 successor"
                elif s=="SGH" and key=="1616533" and start<"2024-10-15"<=stop:
                    if wide[s][start][1]!=wide["PENG"][start][1]:
                        raise ValueError("rename basis")
                    m=settle(wide["PENG"],start,stop,None,[])
                    why="same issuer PENG"
                else:
                    continue
                if m["state"] in ("priced","deal"):
                    rows.append(dict(year=p["year"],h=h,key=key,why=why,value=m))
    return rows


def apply(ps,rows):
    calendar={p["year"]:p for p in ps}
    for r in rows:
        tape=calendar[r["year"]]["outcomes"][r["h"]]["rows"]
        if tape[r["key"]]["state"]!="unknown":
            raise ValueError("cannot overwrite settled exit")
        tape[r["key"]]=r["value"]
