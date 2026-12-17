"""Offline, separate forward passes. Reject citations to nonexistent passages."""
import json,os,re
import analyst

def run():
    os.environ["HF_HUB_OFFLINE"]="1"
    analyst.weights()
    from mlx_lm import load,generate
    path=analyst.HOME
    jobs=json.loads((path/"memo-input.json").read_bytes())
    model,tok=load(str(analyst.MODEL),tokenizer_config={"trust_remote_code":False})
    target=path/"memos"
    target.mkdir(exist_ok=True)
    for k,x in jobs.items():
        if not re.fullmatch(r"\d{10}-\d{2}-\d{6}_(?:main|bear)",k):
            raise ValueError("invalid key")
        prompt=tok.apply_chat_template([{"role":"user","content":x["prompt"]}],tokenize=False,add_generation_prompt=True)
        text=generate(model,tok,prompt=prompt,max_tokens=192,verbose=False)
        ids=set(re.findall(r"\b[NP]\d+\b",text))
        result=dict(review=text,sources=x["sources"],input=analyst.fingerprint(x),
                    references=sorted(ids),valid_ids=bool(ids) and ids.issubset(x["sources"]))
        (target/(k+".json")).write_text(json.dumps(result,ensure_ascii=False))
        print(k,result["valid_ids"],flush=True)

if __name__=="__main__":
    run()
