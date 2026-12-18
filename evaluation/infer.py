"""Structured observations via an authenticated CLI. No labels, fallback or portfolio tools."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from itertools import product
import json
from pathlib import Path
import subprocess
import tempfile

from .design import (RUN, LOCK, MODELS, METHODS, SCHEMA, FIELDS, LIMIT, YEARS, N,
                     digest, read, save, require, prompt)


def validate(reply, evidence):
    require(set(reply) == {"rows"} and len(reply["rows"]) == len(evidence) == N, "coverage")
    for i, (row, card) in enumerate(zip(reply["rows"], evidence), 1):
        require(set(row) == set(FIELDS) and row["id"] == i, "order/fields")
        require(all(type(row[k]) is int for k in FIELDS if k != "driver"), "integer")
        require(isinstance(row["driver"], str) and 0 < len(row["driver"].strip()) <= 240, "driver")
        for k in ("pos", "neg"):
            require(1 <= row[k] <= len(card[k]), "unknown citation")
        for k, limit in zip(("ds","dm","df"), LIMIT):
            require(abs(row[k]) <= limit, "out of range")


def jobs():
    lock = read(LOCK)
    require(lock["schema"] == digest(SCHEMA), "schema")
    for y, model, method in product(map(str, YEARS), MODELS, METHODS):
        yield (y, model, method), lock["rounds"][y]


def request(model, text):
    with tempfile.TemporaryDirectory() as folder:
        schema = Path(folder) / "schema.json"
        save(schema, SCHEMA)
        cmd = ["codex","exec","--ephemeral","--ignore-user-config","--skip-git-repo-check",
               "-s","read-only","-c",'web_search="disabled"',"-c",'model_reasoning_effort="medium"',
               "--disable","shell_tool","--disable","apps","--disable","plugins",
               "--disable","multi_agent_v2","--disable","memories",
               "--json","-m",model,"--output-schema",str(schema),"-"]
        result = subprocess.run(cmd, cwd=folder, input=text, capture_output=True, text=True, timeout=360)
        if result.returncode:
            raise RuntimeError("inference failed " + result.stderr[-260:])
        events = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
        require(events[-1]["type"] == "turn.completed", "incomplete turn")
        messages = []
        for e in events:
            require(e["type"] not in ("turn.failed","error","model.rerouted"), "failed/rerouted")
            if "item" in e:
                item = e["item"]
                require(item["type"] in ("agent_message","reasoning"), "tool activity")
                if e["type"] == "item.completed" and item["type"] == "agent_message":
                    messages.append(item["text"])
        return json.loads(messages[-1]), events[-1]["usage"]


def infer():
    blind = read(RUN / "blind.json")
    def execute(job):
        (y, model, method), design = job
        path = RUN / ("-".join((y, model, method)) + ".json")
        text = prompt(method, blind[y])
        key = design["prompts"][method]
        require(digest(text) == key, "prompt mismatch")
        if path.exists():
            old = read(path)
            require(old["prompt"] == key and old["model"] == model, "stale output")
            validate(old["reply"], design["rows"])
            return
        reply, usage = request(model, text)
        validate(reply, design["rows"])
        record = dict(year=y, model=model, method=method, prompt=key, reply=reply,
                      usage=usage, utc=datetime.now(timezone.utc).isoformat())
        save(path, record)
        print(y, model, method, digest(record)[:10], flush=True)

    with ThreadPoolExecutor(max_workers=4) as workers:
        results = [workers.submit(execute, job) for job in jobs()]
        errors = []
        for future in results:
            if future.exception():
                errors.append(str(future.exception()))
                print(errors[-1], flush=True)
        require(not errors, f"{len(errors)} batches missing; resume with infer")


if __name__ == "__main__":
    infer()
