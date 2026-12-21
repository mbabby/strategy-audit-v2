"""As-filed supply-chain transmission hypotheses. No security outcomes in features."""
from statistics import median
from compound31.rules import days
from value.engine import cashflow

ROSTER={
    "compute": "HPE SMCI NTAP PSTG STX WDC ANET CSCO EXTR JNPR CIEN FN AAOI INFN DELL EQIX",
    "semi": "ACLS LRCX VECO AMAT FORM ICHR KLIC UCTT MKSI COHU TER ONTO PLAB AMKR",
    "software": "FTNT PANW ZS ADBE ADSK CRM DOCU DT GEN GWRE HUBS INTU MANH MSFT NOW ORCL PAYC PCTY PLTR PRGS PTC QLYS RPD TENB VRNS BOX CVLT CA-201811 RHT PRO AZPN TDC JAMF SWI NTNX FFIV",
    "power": "MYRG PRIM PWR PLPC AGX IESC HUBB ATKR AZZ ITRI FIX MTZ ETN GEV NVT POWL EME ENPH FSLR RUN SEDG ORA"
}
NAMES=tuple(ROSTER)
SALES=("contracts","sales","revenue")
CAP=("capex","productive")
# Each cohort represents a demand proxy, not an asserted customer list.
DRIVERS={
    "compute":[789019,1652044,1018724,1326801],
    "semi":[50863,723125,97476],
    "software":[4962,1403161,886982,860730,1048286],
    "power":[1326160,92122,4904,1109357,72903,715957,1047862]}
ROLES={
    "compute":"Data center networks, storage or optics. Cloud capex can lift orders; timing and internal designs matter.",
    "semi":"Semiconductor equipment, materials and test. Fab budgets affect utilization and tool demand with lags.",
    "software":"Enterprise applications or cybersecurity. Broad corporate capex weakly proxies IT budgets. Subscription spend may be expensed.",
    "power":"Power infrastructure, construction and energy equipment. Utility capex may flow to backlog; permits and contract costs matter."}
METHODS=("plain","chain","placebo","bear")


def growth(a,b,tags):
    for k in tags:
        if k in a and a[k]>=0 and b.get(k,0)>0:
            return a[k]/b[k]-1


def snapshot(fs,signal):
    rows=[f for f in fs if f["end"]<f["filed"]<signal and days(signal,f["end"])<=500]
    if not rows:
        return
    f=max(rows,key=lambda f:f["end"])
    a,b=f["years"][:2]
    return dict(cik=f["cik"],acc=f["acc"],filed=f["filed"],end=f["end"],
                cap=growth(a,b,CAP),sales=growth(a,b,SALES))


def margins(a,b):
    for k in SALES:
        if min(a.get(k,0),b.get(k,0))>0 and all("operating" in y for y in [a,b]):
            return a["operating"]/a[k],b["operating"]/b[k]


def outcome(f,fs,day):
    rows=[b for b in fs if b["cik"]==f["cik"] and day<b["end"]<b["filed"]
          and 345<=days(b["end"],f["end"])<=385]
    if len(rows)!=1 or not f["filed"]<day:
        return
    b=rows[0]
    now,prior=b["years"][:2]
    m=margins(now,prior)
    if m:
        return dict(acc=b["acc"],end=b["end"],filed=b["filed"],
                    growth=round(growth(now,prior,SALES),7),margin=round(m[0]-m[1],7))


def med(seq):
    z=[v for v in seq if v is not None]
    return median(z) if z else None


def metrics(xs):
    vals=[r["cap"] for r in xs if r["cap"] is not None]
    if len(vals)<2:
        return [None]*4
    return [median(vals),sum(v>0 for v in vals)/len(vals),med(r["sales"] for r in xs),len(vals)]


def clean(v):
    return [None if n is None else round(max(-5,min(n,5)),5) for n in v]


def firm(x,f,signal):
    if x["acc"]!=f["acc"] or x["cik"]!=f["cik"] or not f["filed"]<signal or days(signal,f["end"])>275:
        return
    a,b,c=f["years"]
    m=margins(a,b)
    if not m or not 0<a.get("assets",0):
        return
    fcf=cashflow(a)
    return clean([growth(a,b,SALES),growth(b,c,SALES),m[0],m[0]-m[1],
                  fcf/a["assets"] if fcf is not None else None,x["rd"],growth(a,b,CAP),
                  x["yield_fcf"],x["momentum"]])


def drivers(fs,signal):
    data={}
    for name,ids in DRIVERS.items():
        rows=[]
        for i in ids:
            r=snapshot(fs[i],signal)
            if not r:
                continue
            prev=snapshot([f for f in fs[i] if 345<=days(r["end"],f["end"])<=385],r["filed"])
            r["lag"]=prev
            rows.append(r)
        data[name]=rows
    return data


def context(rows,peers,x,signal):
    rows=[v for v in rows if v["cik"]!=x["cik"]]
    before=[r["lag"] for r in rows if r["lag"]]
    cap=metrics(rows)
    last=metrics(before)
    return clean(cap[:3]+[last[0],med(days(signal,r["end"])/365 for r in rows),
                 med(y["fin"][0] for y in peers),med(y["fin"][3] for y in peers)])
