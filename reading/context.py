"""Optional local evidence expansion. Never fed back into the frozen scores."""
import re,json,tarfile
from collections import defaultdict
from statistics import fmean
from evolution.sources import connect,checksum
from . import index,language,sources,mirror

MENTION=re.compile(r"compet(?:itor|itive|ition|e[sd]?\b)|market share|principal brands|rivals?",re.I)
SHIFT=re.compile(r"\b(?:replac(?:e|ing)|substitut\w*|transition(?:ing)? (?:to|from)|displac\w*|obsolete|obsolescence|cannibali\w*|migration to)\b",re.I)
TECH=re.compile(r"\b(?:industry|industries|customers?|technolog\w*|digital|products?|devices?|platforms?|software|hardware|systems?|services?|compet\w+)\b",re.I)
COMMON=set("general united national international advanced global american applied first community group new west southern northern central service western state energy capital health dollar bank air the range total financial supply power transport group systems technology international commercial customer real product industrial public applied service utility business best".split())


def primary(doc):
    source=doc["source"]
    if source.endswith(".parquet"):
        fields=",".join("item_"+s for s in index.ITEMS)
        with connect() as db:
            db.read_parquet(str(mirror.shard(source))).create_view("filings")
            rows=db.execute(f"select {fields} from filings where cik::bigint=? and date::date=?::date",
                         [doc["cik"],doc["filed"]]).fetchall()
        for row in rows:
            if language.code("\n".join(x or "" for x in row))==doc["hash"]:
                return list(zip([v.lower() for v in index.ITEMS],row))
    else:
        archive=sources.fetch(source,sources.read(sources.HERE/"annual.json")[source],False)
        with tarfile.open(archive,"r:gz") as tar:
            for f in tar:
                if f.isfile() and f.name.endswith(".md") and f.size<16000000:
                    parts=language.unpack(tar.extractfile(f).read().decode("utf-8",errors="replace"))
                    if language.code("\n".join(x or "" for k,x in parts))==doc["hash"]:
                        return parts
    raise ValueError("unmatched filing body")


def detail(doc,records,annual):
    # A legal name in a competition paragraph is a lead for checking, not proof of direct rivalry.
    names=defaultdict(list)
    for symbol,r in records.items():
        if r["cik"]==doc["cik"]:
            continue
        words=re.findall("[a-z0-9]+",annual[r["acc"]].lower())
        if words and len(words[0])>=4 and words[0] not in COMMON:
            names[words[0]].append(symbol)
    mentioned={}
    alternatives=[]
    for section,raw in primary(doc):
        if section not in ("1","1a","7","body") or not raw:
            continue
        for text in language.SPLIT.split(raw):
            text=language.SPACE.sub(" ",text).strip()
            if len(text)<50 or len(text)>900:
                continue
            if MENTION.search(text):
                for token in sorted({s.lower() for s in re.findall(r"\b[A-Z][A-Za-z0-9]+\b",text)}&names.keys()):
                    if len(names[token])==1:
                        s=names[token][0]
                        x=records[s]
                        mentioned[s]=dict(ticker=s,cik=x["cik"],acc=x["acc"],section=section,
                                          quote=text,**x["finance"])
            if SHIFT.search(text) and TECH.search(text):
                alternatives.append(dict(section=section,quote=text))
    return dict(mentions=list(mentioned.values())[:8],substitution=alternatives[:4])
