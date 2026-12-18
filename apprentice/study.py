"""Research history is separate from the approved parent. No assessment feedback to the proposer."""
from collections import Counter
from .design import (ARMS, AXES, RUN, DOC, DEV, TEST, MODEL, pool, protocol, prepare, assemble,
                     require, digest, read, save)
from .engine import (Notebook, lock, load, memories, choose, exam, propose_text, allowed, PROPOSAL)
from .score import aggregate, grade

PLAN = DOC/"v24-plan.json"
RELEASE = DOC/"v24-archive.json"


def check_design(p):
    require(protocol(p["years"])==p,"protocol or code changed")
    for y,expected in assemble().items():
        actual = p["years"][y]
        require(all(actual[k]==expected[k] for k in ("training","latest","n")),"training mismatch")
        require([{k:x[k] for k in ("acc","cik","filed","base")} for x in actual["cases"]]
                ==expected["cases"],"cohort or base mismatch")


def advance(parent, options, losses):
    winner = choose(losses)
    return list(parent) if winner==0 else parent+[options[winner-1]]


def develop(book):
    plans = book.plans
    idx = {x["acc"]:x for x in pool() if x["year"] in DEV}
    seed = book.forecasts("seed",[dict(key=f"seed-{y}",year=y,rules=[]) for y in DEV[:2]])
    history = []
    for year in DEV[:2]:
        _,rows = grade(year,plans[str(year)],seed[f"seed-{year}"],"2017-01-01",idx)
        history.extend(rows)
    lanes = {a:dict(parent=[],tried=[],history=list(history)) for a in ARMS}
    trace = []
    for generation,year in enumerate(DEV[2:],1):
        cutoff = f"{year+1}-01-01"
        end = f"{year+2}-01-01"
        axis = AXES[generation-1]
        jobs = {}
        for a,state in lanes.items():
            cases = memories(state["history"],a,cutoff)
            text = propose_text(axis,state["parent"],state["tried"],cases)
            jobs[f"proposal-{year}-{a}"] = (text,PROPOSAL,digest(text))
        proposals = book.batch("propose-"+str(year),jobs)
        specs,options = [],{}
        for a,state in lanes.items():
            pair = proposals[f"proposal-{year}-{a}"]
            key = f"dev-{year}-{a}"
            specs.append(dict(key=key+"-0",year=year,rules=state["parent"]))
            options[a] = []
            for i,k in enumerate(("first","second"),1):
                sentence = pair[k]["instruction"]
                valid = allowed(sentence,state["tried"])
                state["tried"].append(sentence)
                options[a].append(sentence if valid else None)
                if valid:
                    specs.append(dict(key=key+f"-{i}",year=year,rules=state["parent"]+[sentence]))
        results = book.forecasts("trials-"+str(year),specs)
        for a,state in lanes.items():
            key = f"dev-{year}-{a}"
            evaluated = [grade(year,plans[str(year)],results[k],end,idx)
                         if k in results else (None,[]) for k in (key+"-0",key+"-1",key+"-2")]
            losses = [r[0] for r in evaluated]
            winner = choose(losses)
            new = advance(state["parent"],options[a],losses)
            trace.append(dict(generation=generation,year=year,arm=a,axis=axis,cutoff=cutoff,
                              evaluation_before=end,n=len(evaluated[0][1]),loss=losses,selected=winner,
                              parent=state["parent"],next=new,proposals=proposals[f"proposal-{year}-{a}"],
                              memory=len(memories(state["history"],a,cutoff))))
            state["parent"] = new
            state["history"].extend(evaluated[winner][1])
        book.commit("accepted-"+str(year),trace[-3:])
    return {a:state["parent"] for a,state in lanes.items()}, trace


def evaluate(p,book):
    check_design(p)
    book.commit("protocol",p)
    policies,trace = develop(book)
    specs = exam(policies)
    book.commit("selection",dict(policies=policies,specs=specs,trace=digest(trace)))
    replies = book.forecasts("exam",specs)
    reviews = Counter(book.review(specs,replies))
    # Final labels are joined only after sealing every test reply and masked review.
    check_design(p)
    result = aggregate(p["years"],replies)
    require(len(book.records)<=sum(p["budget"].values()),"excess budget")
    return dict(**result,trace=trace,policies=policies,review=dict(reviews),
                model=MODEL,plan=digest(p),responses=digest(book.records),calls=len(book.records),
                tokens={k:sum(x["usage"][k] for x in book.records.values()) for k in ("input_tokens","output_tokens")},
                ready_for_review=result["stat_pass"] and not reviews["contradicted"],
                trading=False,forward=False)


def freeze():
    plans,blind = prepare()
    p = protocol(plans)
    check_design(p)
    sha = lock(PLAN,p)
    save(RUN/"blind.json",blind)
    print("V24 protocol",sha,flush=True)


def run():
    p = load(PLAN)["payload"]
    book = Notebook(p["years"],read(RUN/"blind.json"))
    result = evaluate(p,book)
    payload = dict(locks=book.locks,records=book.records,result=result)
    print("V24 sealed",lock(RELEASE,payload),flush=True)


def audit():
    p = load(PLAN)["payload"]
    archive = load(RELEASE)["payload"]
    book = Notebook(p["years"],archive=archive)
    result = evaluate(p,book)
    require(digest(result)==digest(archive["result"]) and book.records==archive["records"]
            and book.locks==archive["locks"],"replay mismatch")
    return result


if __name__=="__main__":
    run()
