"""Extra UI checks on the disposable, verified *empty* candidate from android_smoke.

Only use on a dedicated WeibuQualityMind emulator immediately after the official smoke.
No user file, credentials, reset, uninstall or data clear required.
Creates one synthetic text file and one synthetic JSON export in the test AVD's Downloads.
"""
import argparse
from pathlib import Path
import hashlib
import json
import re
import sys
import tempfile
import time
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tests"))
from android_smoke import Emulator
from tools.evidence import require

PACKAGE = "com.weibu.local.candidate"
FIXTURE = "微步合成活动。明天 19 点至 20 点，南岸样本图书馆。带回 2 张明信片。"
EMPTY = ("items","actions","calendar_events","personal_knowledge","raw_inputs","chat_requests","mind_receipts")


def wait_documents_ui(d, labels, *, tap=True, optional=False):
    # Read a fresh tree each time. A transient lack of a tree is not grounds to repeat a tap.
    name = "/sdcard/weibu-mind-screen.xml"
    for _ in range(2 if optional else 5):
        status = d.shell("uiautomator","dump",name)
        if not status.endswith("dumped to: "+name):
            time.sleep(.3)
            continue
        tree = ElementTree.fromstring(d.adb("exec-out","cat",name,binary=True))
        for n in tree.iter("node"):
            if n.get("package") not in {"com.android.documentsui","com.google.android.documentsui"}:
                continue
            label = n.get("text") or n.get("content-desc") or ""
            if not any(label.casefold().startswith(x.casefold()) for x in labels):
                continue
            x,y,a,b = map(int,re.findall(r"-?\d+",n.get("bounds")))
            if x>=a or y>=b or n.get("enabled")!="true":
                continue
            method = "tap" if tap else "visible"
            if tap and labels==["MindTrip"] and d.device["api"]=="30":
                # On the API 30 AOSP grid a coordinate tap on a file title
                # can be ignored, and a UI-tree dump resets keyboard focus.
                # Only open the first, only, verified synthetic file in this
                # dedicated Downloads folder. Send both keys as one gesture.
                items = [i for i in tree.iter("node")
                         if i.get("resource-id","").endswith(":id/item_root")]
                require(len(items)==1 and n in items[0].iter("node") and label=="MindTrip.txt",
                        "Expected exactly the synthetic file in Downloads")
                d.shell("input","keyevent","KEYCODE_DPAD_DOWN","KEYCODE_ENTER")
                method = "select by keyboard"
            elif tap:
                d.shell("input","tap",(x+a)//2,(y+b)//2)
            d.actions.append(method+" in system picker "+labels[0])
            print(d.actions[-1],flush=True)
            return True
    if optional:
        return False
    raise ValueError("Missing DocumentsUI control "+labels[0])


def verify_business(d, expected_floor):
    with d.database(False) as db:
        counts = {name:db.execute("SELECT count(*) FROM "+name).fetchone()[0] for name in EMPTY}
        require(not any(counts.values()),"Expected the fresh synthetic installation")
        floors = [r[0] for r in db.execute("SELECT floor_count FROM mind_days ORDER BY day")]
        require(floors==expected_floor,"Unexpected user settings")
        require(db.execute("PRAGMA integrity_check").fetchone()==("ok",),"Integrity")
        require(not db.execute("PRAGMA foreign_key_check").fetchall(),"References")
        return dict(rows=counts,floor=floors,integrity="ok")


def target(d):
    d.launch()
    d.expect("时间与目标",tap=True,contains=True,reveal=True)
    d.expect("多一组",kind="Button",tap=True)
    d.expect("1 组",contains=True)
    d.shot("target")
    d.expect("保存",tap=True,kind="Button")
    d.expect("目标 1 组",contains=True,reveal=True)
    d.shot("target-saved")
    d.launch()
    d.expect("目标 1 组",contains=True,reveal=True)


def study(d):
    d.expect("生长",tap=True,contains=True)
    d.expect("设置",tap=True,kind="Button")
    d.expect("对话偏好",tap=True,contains=True)
    d.expect("试选喜欢的回应",tap=True,contains=True,reveal=True)
    d.expect("查看汇总",contains=True)
    d.shot("preference")
    d.expect("跳过",tap=True,kind="Button",reveal=True)
    d.expect("查看汇总",tap=True)
    d.expect("跳过 1 题",contains=True)
    d.shot("summary")
    d.expect("导出 JSON",tap=True,reveal=True)
    wait_documents_ui(d,["weibu-preferences-"],tap=False)
    d.shot("save-json")
    wait_documents_ui(d,["Save","保存"])
    d.expect("导出 JSON",contains=True)
    for _ in range(12):
        saved = d.shell("ls","/sdcard/Download").splitlines()
        names = [s for s in saved if re.fullmatch(r"weibu-preferences-\d{8}\.json",s)]
        if len(names)==1:
            raw = d.adb("exec-out","cat","/sdcard/Download/"+names[0],binary=True)
            if raw and raw.strip().endswith(b"}"):
                feedback = json.loads(raw)
                require(feedback["format"]=="weibu.preference.v1","Feedback format")
                require(feedback["summary"]["skipped"]==1 and feedback["summary"]["answered"]==0,
                        "Export changed the respondent's decision")
                require(feedback["questions"][0]["status"]=="skipped","Order lost")
                return {"sha256":hashlib.sha256(raw).hexdigest(),"edition":feedback["edition"],
                        "summary":feedback["summary"]}
        time.sleep(.5)
    raise ValueError("Could not verify the new synthetic export in Downloads")


def attachment(d):
    path = "/sdcard/Download/MindTrip.txt"
    require("MindTrip.txt" not in d.shell("ls","/sdcard/Download").splitlines(),"Use a fresh AVD")
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder)/"MindTrip.txt"
        file.write_text(FIXTURE,encoding="utf8")
        d.adb("push",file,path)
        d.shell("am","broadcast","-a","android.intent.action.MEDIA_SCANNER_SCAN_FILE","-d","file://"+path)
    d.launch()
    d.expect("与微步聊聊",kind="Button",tap=True)
    d.expect("摘录文件或只讨论",tap=True)
    d.expect("先核对摘录",tap=True)
    time.sleep(2)
    d.shot("picker")
    d.shell("input","keyevent","BACK")
    d.expect("",kind="EditText")
    d.shot("picker-cancel")
    d.expect("先核对摘录",tap=True)
    if not wait_documents_ui(d,["MindTrip"],optional=True):
        wait_documents_ui(d,["Show roots","显示根目录","Open navigation drawer","Show navigation drawer"])
        wait_documents_ui(d,["Downloads","下载"])
        wait_documents_ui(d,["MindTrip"])
    d.expect("样本图书馆",kind="EditText",contains=True)
    d.shot("review-text")
    d.expect("加入草稿",tap=True,kind="Button")
    d.expect("文字摘录",contains=True)
    d.shot("unsent")


def offline_task(d):
    """Exercise the same installed candidate after verifying the pristine database."""
    text = "MindParcel"
    d.launch()
    d.expect("记待办",tap=True,contains=True,reveal=True)
    d.expect("",tap=True,kind="EditText")
    d.shell("input","text",text)
    d.expect(text,kind="EditText",contains=True)
    if "mInputShown=true" in d.shell("dumpsys","input_method"):
        d.shell("input","keyevent","BACK")
    d.expect("15 分钟",tap=True)
    d.shot("offline-task")
    d.expect("加入今天",tap=True,kind="Button",reveal=True)
    d.expect("完成 "+text,tap=True)
    d.expect("撤销完成 "+text)
    d.shot("checked")
    d.launch()
    d.expect("撤销完成 "+text,tap=True)
    d.expect("完成 "+text)
    d.launch()
    d.expect("完成 "+text)
    d.expect("展开或收起详情 "+text,contains=True,tap=True)
    d.expect("调整日期，"+text,contains=True,tap=True,reveal=True)
    d.expect("确认改期",kind="Button")
    d.shot("move")
    d.expect("待安排",tap=True)
    d.expect("退回待安排",tap=True,kind="Button",reveal=True)
    d.expect("今天还没有待办")
    d.launch()
    d.expect("查看未定待办",tap=True,contains=True,reveal=True)
    d.expect(text,contains=True)
    d.shot("waiting")
    with d.database(False) as db:
        task, = db.execute("SELECT title,estimated_minutes,status FROM actions")
        require(task==(text,15,"pending"),"Unexpected task after restart")
        events=list(db.execute("SELECT kind,id,reverses_event_id FROM execution_events ORDER BY rowid"))
        require([v[0] for v in events]==["completed","undone"] and events[1][2]==events[0][1],
                "Completion must have exactly one matching reversal")
        require(not db.execute("SELECT 1 FROM plan_units WHERE status IN ('scheduled','completed')").fetchone(),
                "Unexpected live placement")
        require(db.execute("SELECT floor_count FROM mind_days").fetchall()==[(1,)],"Daily goal changed")
        for table in ("ai_jobs","raw_inputs","chat_requests","personal_knowledge"):
            require(not db.execute("SELECT 1 FROM "+table).fetchone(),table+" must be empty")
        require(db.execute("PRAGMA integrity_check").fetchone()==("ok",),"Integrity")
        require(not db.execute("PRAGMA foreign_key_check").fetchall(),"References")
        return {"minutes":task[1],"state":task[2],"events":[v[0] for v in events],
                "liveUnits":0,"floor":1,"modelJobs":0,"integrity":"ok"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--serial",required=True)
    p.add_argument("--adb-port",type=int,default=5037)
    p.add_argument("--smoke",type=Path,required=True,help="android.json of the same new test install")
    p.add_argument("--out",type=Path,required=True)
    args = p.parse_args()
    receipt = json.loads(args.smoke.read_text(encoding="utf8"))
    args.out.mkdir(parents=True,exist_ok=False)
    d = Emulator(args.serial,args.adb_port,args.out)
    avd = d.adb("emu","avd","name").splitlines()[0]
    require(re.fullmatch(r"WeibuQualityMind(?:30|35)[A-Za-z0-9]+",avd),"Expected a dedicated Mind test AVD")
    require(receipt["device"]==d.device and not receipt.get("failure"),"Run smoke first")
    root = d.shell("pm","path",PACKAGE).removeprefix("package:")
    require(re.fullmatch(r"/data/app/[A-Za-z0-9_+~/=.-]+/base.apk",root),"Unexpected APK location")
    require(d.shell("sha256sum",root).split()[0]==receipt["apks"]["candidate"],"APK mismatch")
    d.package = PACKAGE
    result = {"source":receipt["source"],"device":d.device,"actions":d.actions,"observations":d.observations,
              "sha256":receipt["apks"]["candidate"],"passed":False}
    try:
        result["before"] = verify_business(d,[])
        require(not any(s.startswith("weibu-preferences-") for s in d.shell("ls","/sdcard/Download").splitlines()),
                "Use a dedicated clean emulator")
        attachment(d)
        result["draft"] = verify_business(d,[])
        target(d)
        result["study"] = study(d)
        result["after"] = verify_business(d,[1])
        result["manual"] = offline_task(d)
        result["passed"] = True
        print("PASS picker cancel, text draft, saved goal, native preference export, clean start, task, undo, move")
    except Exception:
        d.shot("interrupted")
        raise
    finally:
        (args.out/"result.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")


if __name__=="__main__":
    main()
