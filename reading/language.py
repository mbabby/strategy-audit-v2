"""Extractive research. Inputs are untrusted document text, never model instructions."""
import re
import hashlib
from collections import Counter
from math import sqrt

TOPICS={
    "demand":("strong demand","higher demand","increased demand","increase in demand","volume growth",
              "higher volume","increased volume","market share gains","gained market share","backlog increased"),
    "pricing":("higher selling price","higher average price","favorable pricing","price increases",
               "pricing power","recurring revenue","customer retention","subscription revenue","renewal rate"),
    "adapt":("product launch","new product introduction","introduced new","new products","new technology",
             "next generation","next-generation","research and development investment","commercialized"),
    "efficiency":("lower costs","cost savings","improved productivity","margin expansion","improved margins",
                  "margin increased","lower operating expenses","economies of scale"),
    "erosion":("lower demand","weaker demand","decreased demand","decline in demand","demand declined",
               "lower volume","lower sales","loss of market share","declining sales","reduced demand"),
    "rival":("pricing pressure","competitive pressure","price competition","price erosion","lower selling price",
             "increased competition","intense competition","more competitive","competitors may","loss of customers"),
    "replace":("obsolete","obsolescence","technological change","technology change","disruptive technolog",
               "technological advances","substitute products","alternative technologies","new technologies",
               "replacement technolog","disintermediation","technological developments","competing technologies"),
    "strain":("higher costs","margin declined","margin decreased","inventory write","impairment charge",
              "liquidity constraints","cost inflation","operating losses","decline in gross margin")}
GOOD=("demand","pricing","adapt","efficiency")
BAD=("erosion","rival","replace","strain")
OPPOSITE=dict(zip(GOOD,BAD))
TERMS={phrase:k for k,v in TOPICS.items() for phrase in v}
MATCH=re.compile(r"\b(?:"+"|".join(re.escape(p) for p in sorted(TERMS,key=len,reverse=True))+")")
HEDGE=re.compile(r"\b(may|might|could|risk|if|potential|uncertain|expect|would|should|possible)\b")
NEG=re.compile(r"\b(no|not|without|neither|never|lack)\b(?:\W+\w+){0,4}\W*$")
SPACE=re.compile(r"\s+")
SPLIT=re.compile(r"(?<=[.!?;])\s+|\n{2,}")
TOKEN=re.compile(r"[a-z]{4,}")
STOP=set("""that this with from have their they which other including these those were about
also more such through than between during under most into includes some other there when following
business company products services financial stock statements year ended december market sales income
customer customers million management part item report common related based general certain include
number available time consolidated revenue significant principal fiscal been approximately
operations assets different well cost costs results product service provides offer companies
united states years each markets other information risks factors annual section could would
quarter form discussion analysis applicable total accounting disclosures""".split())


def code(text):
    return hashlib.sha256(text.encode()).hexdigest()


def unpack(raw,quarter=False):
    """Split unstructured primary reports, keeping preface and every section."""
    clean=raw.replace("*","").replace("#","").replace("\xa0"," ")
    markers=list(re.finditer(r"(?im)^[ \t]*item[ \t]+(1a|1b|1|2|3|4|5|6|7a|7|8|9a|9b|9|1[0-5])\b[. :–—-]*",clean))
    out=[]
    start,section=0,"body"
    for match in markers:
        out.append((section,clean[start:match.start()]))
        start,section=match.start(),match[1].lower()
    out.append((section,clean[start:]))
    return out


def extract(parts,form):
    counts=Counter()
    best={}
    vocab=Counter()
    chars=0
    seen=set()
    for section,raw in parts:
        if not raw:
            continue
        text=SPACE.sub(" ",raw).strip()
        chars+=len(text)
        lower=text.lower()
        if section=="1" and form=="10-K":
            vocab.update(t for t in TOKEN.findall(lower) if t not in STOP)
        # Scan the entire filing. Locate evidence in context, not merely a heading.
        for match in MATCH.finditer(lower):
            pos=match.start()
            key=TERMS[match[0]]
            left=max(0,pos-220)
            right=min(len(text),pos+250)
            before=lower[left:pos]
            after=lower[pos:right]
            begin=max(before.rfind(". "),before.rfind("; "))
            left=left+begin+2 if begin>=0 else left
            stop=after.find(". ")
            right=pos+stop+1 if stop>=0 else right
            quote=text[left:right].strip()
            if len(quote)<38 or NEG.search(lower[max(left,pos-55):pos]):
                continue
            fingerprint=code(quote.lower())[:16]
            if (key,fingerprint) in seen:
                continue
            seen.add((key,fingerprint))
            hedged=bool(HEDGE.search(quote.lower()))
            narrative=section==("7" if form=="10-K" else "2")
            weight=(1.5 if narrative else 1.)*(.4 if hedged else 1.)
            counts[key]+=weight
            rank=(weight,section=="1a",min(180,len(quote)))
            if key not in best or rank>best[key][0]:
                best[key]=(rank,dict(section=section,quote=quote,conditional=hedged,hash=fingerprint))
    words=sorted(vocab,key=lambda k:(-vocab[k],k))[:100]
    scale=sqrt(sum(vocab[k] for k in words)) or 1
    return dict(chars=chars,topics={k:round(min(5.,counts[k]*100000/max(chars,50000)),6) for k in TOPICS},
                terms={k:round(sqrt(vocab[k])/scale,6) for k in words},
                evidence={k:v[1] for k,v in best.items()})
