"""Read-only comparison of two independently registered accounts."""
from math import isclose,prod
from pathlib import Path
from factors.data import digest
from foundation.ingest import read
from mandate import feed
from . import paper,study

OLD=Path(__file__).resolve().parents[2]/"strategy-audit-v16/core/runs/mandate/paper"
ORIGINAL="736c29d06d95c81977bd149a8c5b38e54520070485abe053b0400adab8c64731"
NEW="613cb5e104b8c0e95669bcf2d0f2dc5073bcd44746edc9945f6a1c0b61c00137"


def opponent(home):
    reg=paper.load(home/"registration.json")
    if reg["sha"]!=ORIGINAL:
        raise ValueError("unrecognized V16")
    head=reg["sha"]
    rows=[]
    prev=reg["payload"]
    for path in sorted((home/"days").glob("*.json")):
        obj=paper.load(path)
        r=obj["payload"]
        if r["previous"]!=head or r["end"]!=feed.adjacent(prev["end"]) or path.stem!=r["end"]:
            raise ValueError("broken V16 chain")
        prev=r
        rows.append(r)
        head=obj["sha"]
    cp=paper.load(home/"checkpoint.json")["payload"]
    if cp!=dict(head=head,count=len(rows)):
        raise ValueError("V16 checkpoint incomplete")
    return reg["payload"],rows


def compare(old,new):
    out=[]
    divergence=0
    for a,b in zip(old,new):
        if a["end"]!=b["end"]:
            raise ValueError("unsynchronized dates")
        x=a["states"]["ai"]["nav"]
        y=b["states"]["v17"]["nav"]
        divergence+=not isclose(b["states"]["v16"]["nav"],x,abs_tol=1e-8)
        out.append(dict(day=a["end"],v16=x,v17=y,gap=y-x))
    return dict(count=len(out),days=out,last=out[-1] if out else None,
                shadow_mismatch=divergence,unpaired=abs(len(old)-len(new)),
                missed=[sum(r["pending"]["action"]=="missed" for r in rows) for rows in (old,new)])


def race():
    if not (OLD/"registration.json").exists() or not paper.REGISTER.exists():
        return dict(status="unavailable",count=0)
    reg,new,_=paper.history()
    initial,old=opponent(OLD)
    if reg["sha"]!=NEW or any(initial[k]!=reg["payload"][k] for k in ("first","source","fee","base")):
        raise ValueError("incompatible registration")
    return dict(status="paired" if old and new else "waiting",first=initial["first"],**compare(old,new))


def audit():
    sample=study.snapshot(True)
    for name,s in sample["samples"].items():
        for k,v in s["stats"].items():
            for field in ("monthly","annual"):
                total=prod(1+r for r in s[field][k].values())-1
                if not isclose(total,v["total"],abs_tol=1e-10):
                    raise ValueError("return mismatch")
        for k,c in s["checks"].items():
            wins=sum(r>s["annual"][k][d]+1e-10 for d,r in s["annual"]["v17"].items())
            if wins!=c["wins"] or c["passed"]!=all(c["tests"].values()):
                raise ValueError("gate mismatch")
        print(name,len(s["annual"]["v17"]),len(s["monthly"]["v17"]),s["passed"])
    print("audited",sample["signature"])
