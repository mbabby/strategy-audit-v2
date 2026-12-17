"""Post-hoc signal alignment check. Do not tune the frozen forecast from this output."""
from statistics import fmean,median
from .forecast import SCALE


def alignment(rows,folds):
    # Freeze the original annual slopes. Rotate only the association of text with each firm.
    losses={"adaptive":[],"debate":[]}
    for k,series in losses.items():
        for offset in range(24):
            annual=[]
            for meta in folds:
                cases=[x for x in rows if x["year"]==meta["year"]]
                slopes=meta["learning"]["slopes"] if k=="adaptive" else [[.1,.1]]*3
                errors=[]
                for i,r in enumerate(cases):
                    if r["actual"] is None:
                        continue
                    signals=cases[(i+offset)%len(cases)]["signals"]
                    for j,scale in enumerate(SCALE):
                        a,b=slopes[j]
                        estimate=r["points"]["guidance"][j]+scale*(a*signals["main"][j]+b*signals["bear"][j])
                        errors.append(abs(estimate-r["actual"][j])/scale)
                annual.append(fmean(errors))
            series.append(fmean(annual))
    return {k:dict(original=a[0],rotated_median=median(a[1:]),
                better_than=sum(a[0]<v for v in a[1:]),rotated=a[1:]) for k,a in losses.items()}
