"""Re-open synthetic receipts at the exact revision. This uses no model, key or user database.

The original text-only masked scores remain immutable. Check two artifacts
the text rater could not see, an accepted confirmation and the visible body
of a card-only answer. Do not rescue a contradicting sentence with a card.
"""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
from types import SimpleNamespace
from unittest.mock import patch

import campaign
import continuity
import followthrough as study
import followthrough_score
from replay import Replayer
import visits


def proof(key,t,saved,before,subject):
    """Pre and post approval are two separate observable states in continuity.py."""
    if (not t["settled"] or t["error"] or t["status"]!="retry" or t["decision"]!="applied" or
            len(t["pending"])!=1 or t["interim"]!=before or saved["status"]!="succeeded" or saved["approval"]):
        raise ValueError("not an accepted pending confirmation")
    expected = deepcopy(before)
    item = next(i for i in expected["items"] if i["id"]==subject)
    original = {k:item[k] for k in ("due_at","outcome","progress","status","title")}
    item["status"] = "completed"
    change = dict(before=original,payload={"itemId":subject},type="finishItem")
    record, = t["pending"]
    if (record["stale"] or record["input"]!=t["input"] or record["id"]!=saved["jobId"] or
            record["changes"]!=[change] or t["after"]!=expected):
        raise ValueError("approval mismatch "+key)
    return dict(key=key,before=t["status"],decision=t["decision"],after=saved["status"],
                onlyChange=change["type"],unchangedUntilApproval=True)


def render(db,browser,targets,folder):
    from server import make_server
    def deny(*a,**kw):
        invoked.append(True)
        raise ValueError("No provider in replay")
    invoked = []
    server = make_server(db,model=deny)
    threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.05},daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    page = browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
    page.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url) else r.abort())
    page.set_default_timeout(15000)
    errors = []
    page.on("pageerror",lambda err:errors.append(err.name))
    result = []
    try:
        page.goto(url+"?session="+server.token,wait_until="load")
        page.click("#fab")
        for job,key in targets.items():
            answer = page.locator('[data-queue-reply="'+job+'"]')
            answer.wait_for()
            text = answer.inner_text()
            image = folder/(key+".png")
            answer.screenshot(path=str(image),animations="disabled")
            result.append(dict(key=key,visible=text,image=image.name,sha256=hashlib.sha256(image.read_bytes()).hexdigest()))
        if invoked or errors:
            raise RuntimeError("Unexpected activity")
    finally:
        page.close()
        server.shutdown()
        server.server_close()
    return result


def reproduce(path,source,output):
    from playwright.sync_api import sync_playwright
    from chat_queue import history
    from seed_guard import require_seed_digest
    fixture = (source/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    cfg = dict(campaign.manifest(source,["followthrough"],True),study=study.sources(),repeats=2)
    if campaign.git(source,"status","--porcelain","--","frontend","modules","server.py"):
        raise ValueError("not a clean revision")
    followthrough_score.checked(path)
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if rows[0]["meta"]!=cfg:
        raise ValueError("wrong runtime")
    output.mkdir(exist_ok=False,parents=True)
    evidence = dict(input=campaign.sha(path),source=cfg["source"],reproduced=0,visible=[],approval=[])
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        try:
            for row,(n,case) in zip(rows,study.order(2),strict=True):
                # Only re-run entire stories containing one of the affected turns.
                if not any(z["pending"] or (z["receipt"] or {}).get("cardAnswer") for z in row["turns"]):
                    continue
                backup = Path(tmp)/(str(n)+"-"+case["id"]+".sqlite")
                targets = {}
                turn = 0

                def manual(*a,**kw):
                    return study.change(*a,**kw,same=case.get("sameTick",False))

                def transaction(db,b,args,q,refs,ident):
                    nonlocal turn
                    expected = row["turns"][turn]
                    key = str(n)+"-"+case["id"]+"-"+q["key"]
                    play = Replayer(expected,False)
                    with patch.object(continuity,"transport",play.transport):
                        actual = continuity.transaction(db,b,args,q,refs,ident)
                    if play.failure or actual!={k:v for k,v in expected.items() if k!="seconds"}:
                        raise ValueError("failed exact reproduction "+key) from play.failure
                    saved = next(r for r in history(db)["messages"] if r["requestId"]==ident)
                    if actual["pending"]:
                        evidence["approval"].append(proof(key,actual,saved,actual["before"],refs["i0"]["id"]))
                    if (actual["receipt"] or {}).get("cardAnswer"):
                        targets[saved["jobId"]] = key
                    turn += 1
                    evidence["reproduced"] += 1
                    if targets and turn==len(row["turns"]):
                        dst = sqlite3.connect(backup)
                        try:
                            b.c.backup(dst)
                        finally:
                            dst.close()
                    return actual

                with patch.object(visits,"manual",manual),patch.object(visits,"prepare",study.initialise), \
                        patch.object(visits,"transaction",transaction):
                    visits.run(case,SimpleNamespace(native_progress=True),fixture)
                if targets:
                    evidence["visible"].extend(render(backup,browser,targets,output))
        finally:
            browser.close()
    text = json.dumps(evidence,ensure_ascii=False,indent=2)
    (output/"verification.json").write_text(text+"\n",encoding="utf-8")
    print(text)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original",type=Path)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    root = args.source.resolve()
    sys.path[:0] = [str(root),str(root/"modules")]
    reproduce(args.original,root,args.out)
