"""Post-hoc checks, outside portfolio selection. Use one observation per filing."""
from statistics import fmean
from research_export import table
from recovery.paper import load as checked
from . import policy,model,accounts,panel


def run(errors):
    data,p,key=panel.load()
    rule=checked(accounts.RUN/"protocol.json")["payload"]
    if rule["predictions"]!=key:
        raise ValueError("prediction mismatch")
    p["rights"]=rule["rights"]
    score=policy.Settlement(p,rule["events"])
    end={r["acc"]:r["end"] for r in accounts.load("annual")[0]}
    by_id={r["acc"]:r for r in errors}
    seen=set()
    samples=[]
    for i,m in enumerate(data["months"]):
        for ticker,v in m["stocks"].items():
            acc=v["acc"]
            if acc in seen:
                continue
            seen.add(acc)
            obs=by_id.get(acc)
            horizon=model.gap(m["signal"],end[obs["target"]]) if obs else None
            samples.append(dict(cik=v["cik"],blocked=policy.blocked(v),obs=obs,
                cheap=v["flow"]/v["cap"]>=.08,
                early=i>=12 and horizon is not None and horizon>=180,
                ended=horizon is not None and horizon<=0,
                r=score.returns(i,12,[(ticker,1.)])))
    output=[]
    for name,subset in (("all",samples),("early",[s for s in samples if s["early"]]),
                        ("ended",[s for s in samples if s["ended"]]),("cheap",[s for s in samples if s["cheap"]])):
        for state in ("total","flag","clear"):
            chosen=[s for s in subset if state=="total" or s["blocked"]==(state=="flag")]
            forecasts=[s["obs"] for s in chosen if s["obs"]]
            returns=[s["r"] for s in chosen]
            output.append(dict(sample=name,state=state,n=len(chosen),firms=len({s["cik"] for s in chosen}),
                labels=len(forecasts),bad=sum(s["miss"] for s in forecasts),
                mae=fmean(abs(s["actual"]-s["pred"]) for s in forecasts) if forecasts else None,
                baseline=fmean(abs(s["actual"]-s["last"]) for s in forecasts) if forecasts else None,
                severe=sum(x["net"]<=-.30 for x in returns),severe_stress=sum(x["loss"]<=-.30 for x in returns),
                unresolved=sum(x["unresolved"] for x in returns),unfilled=sum(x["missing"] for x in returns)))
    table(accounts.RUN/"diagnostics.csv",output)
