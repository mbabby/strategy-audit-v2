"""Passages are untrusted data. Reconstruct only the bodies used by the V21 index."""
from collections import defaultdict
from pathlib import Path
import re
from foundation.ingest import market,save,read
from factors.data import digest
from reading import index,language,mirror
from evolution.sources import connect

HOME=market.BASE/"data/cognition"
RUN=market.BASE/"runs/cognition"
DOC=Path(__file__).resolve().parents[1]/"docs"
CAP=re.compile(r"\b(?:capital (?:expenditures?|spending|investments?|outlays?)|capex)\b",re.I)
PLAN=re.compile(r"\b(?:expects?|anticipates?|estimates?|plans?|project(?:s|ed)?|budget(?:s|ed)?|forecast(?:s|ed)?|guidance|will be)\b",re.I)
CUE=re.compile(r"\b(?:backlog|pricing|volume|demand|new products?|renewals?|market share|productivity|growth|unit sales|utilization|operating margins?|cash from operations)\b",re.I)
RISK=re.compile(r"\b(?:declin\w*|shortage\w*|depend\w*|slower|pricing pressure|disrupt\w*|concentration|obsolete|competition|adverse|impairment|loss of|weak\w*|increased costs?)\b",re.I)
SPLIT=re.compile(r"(?<=[.!?;])\s+(?=[A-Z0-9(])|\n{2,}")


def passages(parts):
    pools=[[],[],[]]
    seen=set()
    for section,body in parts:
        if section not in ("7","1","1a","body","8") or not body:
            continue
        for raw in SPLIT.split(body):
            line=language.SPACE.sub(" ",raw).strip(" |")
            if not 55<=len(line)<=820 or line.count("|")>3 or line in seen:
                continue
            seen.add(line)
            item=dict(section=section,text=line)
            if CAP.search(line) and PLAN.search(line) and "$" in line:
                pools[0].append(item)
            if section=="8":
                continue
            for i,pattern in enumerate((CUE,RISK),1):
                matches=pattern.findall(line)
                if matches:
                    score=(2*(section==("7" if i==1 else "1a"))+min(3,len(matches))
                           +int(bool(PLAN.search(line)))+int("%" in line)+int(100<len(line)<390))
                    pools[i].append((-score,len(seen),item))
    positive=[x[2] for x in sorted(pools[1])[:5]]
    adverse=[x[2] for x in sorted(pools[2]) if x[2] not in positive][:5]
    return dict(plans=pools[0],main=positive,bear=adverse)


def build():
    docs,sha=index.load()
    wanted={(x["source"],x["cik"],x["hash"]):a for a,x in docs.items() if x["form"]=="10-K"}
    keys={(c,"10-K") for k,c,h in wanted}
    out={}
    with connect() as db:
        for source in sorted(set(mirror.FILES)-set(k for k in mirror.FILES if k.startswith("train")))+["extra"+str(i) for i in range(4)]:
            for cik,form,day,raw,name in index.documents(source,db,keys):
                parts=list(zip([s.lower() for s in index.ITEMS],raw)) if day else language.unpack(raw)
                h=language.code("\n".join(x or "" for k,x in parts))
                acc=wanted.get((name,cik,h))
                if acc and acc not in out:
                    out[acc]=passages(parts)
            print(source,len(out),flush=True)
    if set(out)!=set(a for a,x in docs.items() if x["form"]=="10-K"):
        raise ValueError("incomplete annual bodies")
    save(HOME/"passages.json",dict(index=sha,rows=out,sha=digest(out)))
