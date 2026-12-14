"""Test a specialist reflection prompt, independently of a verified estimate ledger.

Only the experiment's model view changes. Same read tools, timestamps, database
and audit cards in all arms. Repeated questions test variation, not fresh users.
"""
import argparse
import contextlib
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

from bench import HERE
import continuity
from campaign import manifest, sha
from luna import Codex

ARMS = ("ordinary","specialist","verified","combined")
ORDERS = ((0,1,3,2),(1,2,0,3),(2,3,1,0),(3,0,2,1))
SPECIALIST = """
本次按「估时复核」方法工作。先锁定同一行动，再分别找用户当时要求、首次实际保存和最后编辑三个来源。
查看 conversation 与 planning 的原始字段，必要时翻页找记录。不要把可用空档、引语或一整件事的预算当成单步估时。
只有编辑或勾选时，不判断实耗或归因。发现录入偏差优先报出来，说明是否已修正。
例子只说明判断。用户说洗车预计40分钟，录入40，后来改为60，不能说我估少了。若当初却存成60，
最后改成45，可以说“你说洗车要40分钟，我当时记成60，后来调到了45，和最初说的还差5分钟。”
"""


def schedule(repeats):
    cases = json.loads((HERE/"ledger.json").read_text(encoding="utf-8"))
    for trial in range(repeats):
        for i,case in enumerate(cases):
            order = ORDERS[i%4]
            for j in (reversed(order) if trial%2 else order):
                yield trial+1,case,ARMS[j]


def model_view(arm, messages, features):
    from mind_review import ESTIMATE_HINT
    from service import dump
    copy = deepcopy(messages)
    system = copy[0]["content"]
    data = json.loads(copy[1]["content"])
    audit = data["activity"].get("estimateAudit")
    assert bool(audit)==(ESTIMATE_HINT in system)
    features["eligible"] = bool(audit)
    if arm in ("ordinary","specialist") and audit:
        system = system.replace("\n"+ESTIMATE_HINT,"")
        del data["activity"]["estimateAudit"]
        copy[1]["content"] = dump(data)
    if arm in ("specialist","combined"):
        system += SPECIALIST
    copy[0]["content"] = system
    if arm=="verified":
        assert copy==messages
    binary = dump(copy[:2]).encode()
    features["hash"] = hashlib.sha256(binary).hexdigest()
    features["bytes"] = len(binary)
    return copy


@contextlib.contextmanager
def fixture_identifiers(key):
    # The seed uses randomblob for change_log IDs. Equal timestamps would
    # otherwise shuffle page boundaries between two copies of one story.
    # Scope to test connections only. Never install on the product's DB.
    import random
    import sqlite3
    rng = random.Random("ledger/"+key)
    connect = sqlite3.connect

    def connection(*a,**kw):
        db = connect(*a,**kw)
        db.create_function("randomblob",1,rng.randbytes)
        return db

    with patch.object(sqlite3,"connect",connection):
        yield


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--resume",action="store_true")
    parser.add_argument("--repeats",type=int,choices=(1,2,3,4),default=2)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry",action="store_true")
    mode.add_argument("--luna",action="store_true")
    args = parser.parse_args()
    root = args.source.resolve()
    sys.path[:0] = [str(root),str(root/"modules")]
    from seed_guard import require_seed_digest
    fixture = (root/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    config = manifest(root,["ledger"],args.luna)
    meta = dict(config,driver=sha(Path(__file__)),repeats=args.repeats)
    trials = list(schedule(args.repeats))
    start_at = 0
    if args.resume and args.out.exists():
        for line in args.out.read_text(encoding="utf-8").splitlines():
            prev = json.loads(line)
            n,case,arm = trials[start_at]
            if (prev["meta"]!=meta or prev["id"]!=case["id"] or prev["arm"]!=arm
                    or prev["trial"]!=n or prev["input"]!=case["turns"][0]["say"]):
                parser.error("changed trial, order, runner or runtime")
            start_at += 1
    args.out.parent.mkdir(parents=True,exist_ok=True)
    standard = continuity.transport
    with (contextlib.nullcontext() if args.dry else Codex()) as host, \
            args.out.open("a" if args.resume else "x",encoding="utf-8",newline="\n") as output:
        args.host = host
        for n,case,arm in trials[start_at:]:
            features = {}

            def transport(options,calls):
                model,dialogue = standard(options,calls)
                request = model._request

                def present(messages,tools,timeout,**kw):
                    return request(model_view(arm,messages,features),tools,timeout,**kw)
                model._request = present
                return model,dialogue

            with (fixture_identifiers(case["id"]),patch.object(continuity,"transport",transport),
                  contextlib.redirect_stdout(None)):
                row, = continuity.story(case,args,fixture)
            if not features:
                raise RuntimeError("no intervention")
            row.update(id=case["id"],arm=arm,meta=meta,trial=n,features=features)
            print(n,row["id"],arm,int(features["eligible"]),len(row["calls"]),row["status"],flush=True)
            output.write(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n")
            output.flush()
    if manifest(root,["ledger"],args.luna)!=config:
        raise ValueError("changed runtime")


if __name__=="__main__":
    main()
