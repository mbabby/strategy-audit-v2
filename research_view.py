"""Merge recent cohorts for presentation, deduplicating signals across batches."""
import research


def combined(batches):
    unique={}
    rows={}
    cases={}
    trials={}
    for data in batches:
        if "error" in data:
            continue
        for row in data["rows"]:
            rows.setdefault((row["kind"],row["key"].lower()),row)
        unique.update(data["specs"])
        for case in data["cases"]:
            cases.setdefault((case["source"],case["file"]),case)
        for trial in data["experiments"]:
            trials.setdefault((trial["id"],trial["venue"],trial["symbol"]),dict(trial))
    for trial in trials.values():
        if "error" not in trial:
            trial["adjusted"]=min(1.,len(trials)*trial["p"])
    result=dict(batch="all",specs=unique,rows=list(rows.values()),cases=list(cases.values()),
                experiments=list(trials.values()))
    result["rows"].sort(key=lambda r:(r.get("strict",{}).get("status")!="accepted",
                                        r["status"]!="verified",-r.get("priority",0)))
    result["summary"]=research.summary(result)
    return result


def payload():
    data=research.dashboard()
    data["overall"]=combined(data["batches"])
    return data
