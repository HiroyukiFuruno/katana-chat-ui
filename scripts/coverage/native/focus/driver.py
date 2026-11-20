"""UNEXECUTED private-display native focus diagnostic; no event injection."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import support_probe as shared
import sys
ROOT=Path(__file__).resolve().parents[4]
sys.path[:0]=[str(ROOT/"scripts/coverage"),str(ROOT/"scripts/coverage/matrix"),str(ROOT/"scripts/coverage/native")]
from native_roles import FOCUS_BINARY,FOCUS_CASES
from artifacts import require
import shutil

OUT = Path("/artifacts")
shared.OUT = OUT
TITLE = "^KCU isolated focus probe attempt2$"
BLUR = "^KCU isolated blur target attempt2$"
SOURCE = "floem-kuc-runtime-frame"

def run(*argv):
    return shared.run(*argv)

def logs(path):
    records=[]
    for line in path.read_text().splitlines(keepends=True):
        if not line.endswith("\n"): continue
        if line.startswith("FOCUS_PROBE "):
            item=json.loads(line[len("FOCUS_PROBE "):])
            if set(item) != {"kind","at","value"}: raise ValueError("observer fields")
            if type(item["at"]) not in (int,float) or not __import__("math").isfinite(item["at"]): raise ValueError("observer time")
            records.append(item)
    return records

def entries(path, kind):
    return [r for r in logs(path) if r["kind"] == kind]

def window(title):
    p = shared.command(["xdotool", "search", "--onlyvisible", "--name", title], check=False)
    return p.stdout.strip().splitlines()[-1] if p.returncode == 0 and p.stdout.strip() else None

def click(win, x, y):
    shared.command(["xdotool", "mousemove", "--window", win, str(int(x)), str(int(y)), "click", "1"], check=True)

def geometry(win):
    return dict(line.split("=", 1) for line in run("xdotool", "getwindowgeometry", "--shell", win).splitlines())

def fresh_marked(log, fence_seq, fence_time, marked):
    latest = next((r for r in reversed(shared.state_events(log)) if r["source"] == SOURCE),None)
    if latest and latest["seq"] > fence_seq and latest["observed_at"] >= fence_time and latest["marked"] is marked:
        return latest
    return None

def latest_clear_contract(log, seq, callback_at):
    frame = fresh_marked(log,seq,callback_at,False)
    if frame is None: raise AssertionError("latest frame is not fresh marked=false after SDK callback")
    if [r["value"] for r in entries(log,"draft")] != ["日本語"]: raise AssertionError("focus transition changed draft")
    if entries(log,"typed-action"): raise AssertionError("unexpected typed action/Submit")
    return frame

def text_input(text):
    shared.command(["xdotool", "type", "--clearmodifiers", "--delay", "60", text], check=True)

def stop_child(process):
    record = {"poll_before_terminate":process.poll(),"terminate_attempted":False,"kill_attempted":False,"reaped":False}
    if record["poll_before_terminate"] is None:
        record["terminate_attempted"] = True
        try: process.terminate()
        except (OSError,ProcessLookupError) as error: record["terminate_error"] = str(error)
    try:
        process.wait(timeout=10)
        record["reaped"] = True
    except subprocess.TimeoutExpired:
        record["poll_before_kill"] = process.poll()
        if record["poll_before_kill"] is None:
            record["kill_attempted"] = True
            try: process.kill()
            except (OSError,ProcessLookupError) as error: record["kill_error"] = str(error)
        try:
            process.wait(timeout=10)
            record["reaped"] = True
        except subprocess.TimeoutExpired: record["unreaped"] = True
    record["returncode"] = process.returncode
    record["natural_exit_proof"] = False
    return record

def case_environment(kind):
    require(kind in FOCUS_CASES and os.environ.get('LLVM_PROFILE_FILE')=='/artifacts/native-profiles/focus-%p-%m.profraw',
        'focus env-i profile root differs')
    return dict(os.environ,KCU_IME_STATE_TRACE='1',
        LLVM_PROFILE_FILE='/artifacts/native-profiles/focus-'+kind+'-%p-%m.profraw')

def fresh_profiles(kind,pid,started,finished):
    rows=[]
    for path in sorted((OUT/'native-profiles').glob('focus-'+kind+'-'+str(pid)+'-*.profraw')):
        info=path.stat()
        require(info.st_size>0 and started*1e9<=info.st_mtime_ns<=finished*1e9,'focus fresh raw missing')
        rows.append({'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
            'size':info.st_size,'mtime_ns':info.st_mtime_ns})
    require(rows,'focus process produced no raw');return rows

def case(kind):
    app_log = OUT / (kind + "-app.log")
    bus_log = OUT / (kind + "-ibus.log")
    result = {"case":kind, "status":"running", "native_scale":"unknown", "images":[],
              "ime_disabled":"unknown: no public host getter; bus signal evidence recorded separately"}
    process = monitor = None
    safe_input = False
    with app_log.open("x") as log, bus_log.open("x") as bus:
        try:
            monitor = subprocess.Popen(["dbus-monitor", "--address", run("ibus", "address"), "type='signal'"], stdout=bus, stderr=subprocess.STDOUT)
            environment=case_environment(kind);started=time.time()
            binary_sha=hashlib.sha256(Path(FOCUS_BINARY).read_bytes()).hexdigest()
            process = subprocess.Popen([FOCUS_BINARY],env=environment,stdout=log,stderr=subprocess.STDOUT)
            result.update(argv=[FOCUS_BINARY],pid=process.pid,started_at=started,
                binary_sha256=binary_sha,runtime_image_id=os.environ['KCU_NATIVE_IMAGE_ID'],
                LLVM_PROFILE_FILE=environment['LLVM_PROFILE_FILE'])
            win = shared.wait_for(lambda: window(TITLE), "main native window", process)
            blur = shared.wait_for(lambda: window(BLUR), "private blur target", process)
            measured = geometry(win)
            result["window_geometry"] = measured
            if (int(measured["WIDTH"]), int(measured["HEIGHT"])) != (1280,900):
                raise AssertionError("unexpected actual native pixel dimensions before input")
            expected = shared.wait_for(lambda: entries(app_log,"expected-composer"), "public measurement receipt", process)[-1]["value"]
            bounds = shared.wait_for(lambda: (entries(app_log,"view-bounds") if {r["value"]["name"] for r in entries(app_log,"view-bounds")} >= {"chat","sibling"} else None), "real Floem layout", process)
            result["real_view_bounds"] = bounds
            result["expected_composer"] = expected
            chat = next(r["value"] for r in reversed(bounds) if r["value"]["name"] == "chat")
            if (chat["x1"]-chat["x0"], chat["y1"]-chat["y0"]) != (1280,836):
                raise AssertionError("layout/physical pixel mapping unresolved; refuse input")
            x = expected["x"] + min(expected["width"]/2, 200)
            y = expected["chat_top"] + expected["y"] + expected["height"]/2
            assert 0 <= x < 1280 and 64 <= y < 900
            result["input_point"] = {"x":x,"y":y,"basis":"public standalone model measurement + observed chat dimensions; native callback validates focus"}
            safe_input = True
            shared.command(["xdotool", "windowactivate", "--sync", win], check=True)
            click(win,x,y)
            shared.wait_for(lambda: entries(app_log,"chat-focus-gained"), "real chat focus", process)
            if str(ROOT)=='/tools':
                from clipboard_contract import probe as empty_clipboard_probe
                result['clipboard_noowner']={}
                empty_clipboard_probe(win,process,app_log,x,y,shared,entries,fresh_marked,pointer_origin={'x':chat['layout_x0'],'y':chat['layout_y0']},receipt=result['clipboard_noowner'])
            text_input("nihongo")
            shared.wait_for(lambda: any(r["marked"] for r in shared.state_events(app_log)), "real host preedit", process)
            shared.key("space"); shared.key("Return")
            shared.wait_for(lambda: [r["value"] for r in entries(app_log,"draft")] == ["日本語"], "real initial Japanese commit exactly once", process)
            preedit_seq = max(r["seq"] for r in shared.state_events(app_log) if r["source"] == SOURCE)
            preedit_time = time.time()
            text_input("tesuto")
            before = shared.wait_for(lambda: fresh_marked(app_log,preedit_seq,preedit_time,True), "second real preedit", process)
            preedit_bus = shared.wait_for(lambda: [block for block in shared.ibus_signal_blocks(bus_log.read_text())
                if "interface=org.freedesktop.IBus.InputContext;" in block and "member=UpdatePreeditText" in block],
                "real IBus preedit signal", process)
            if monitor.poll() is not None: raise RuntimeError("DBus monitor exited unexpectedly")
            result["preedit_context"] = shared.ibus_context_path(preedit_bus[-1])
            result["images"].append(shared.capture(win,kind+"-preedit",process))
            baseline = len(entries(app_log,"chat-focus-lost" if kind=="sibling" else "window-lost-focus"))
            fence = time.time()
            result["fence"] = {"seq":before["seq"],"time":fence}
            if kind == "sibling":
                sibling = next(r["value"] for r in reversed(bounds) if r["value"]["name"] == "sibling")
                click(win,(sibling["layout_x0"]+sibling["layout_x1"])/2,(sibling["layout_y0"]+sibling["layout_y1"])/2)
                shared.wait_for(lambda: entries(app_log,"sibling-focus-gained"), "real sibling focus gained", process)
            else:
                shared.command(["xdotool", "windowactivate", "--sync", blur], check=True)
            event = "chat-focus-lost" if kind=="sibling" else "window-lost-focus"
            callback = shared.wait_for(lambda: next((r for r in entries(app_log,event)[baseline:]
                if r["at"] >= fence),None), "fresh real SDK "+event, process)
            result["focus_callback"] = callback
            cleared = shared.wait_for(lambda: fresh_marked(app_log,before["seq"],callback["at"],False), "fresh host marked cleared after actual focus transition", process)
            result["cleared"] = cleared
            result["images"].append(shared.capture(win,kind+"-unfocused",process))
            result["post_capture_latest_clear"] = latest_clear_contract(app_log,before["seq"],callback["at"])
            assert [r["value"] for r in entries(app_log,"draft")] == ["日本語"], "focus transition changed committed draft"
            assert not entries(app_log,"typed-action"), "unexpected typed action/Submit"
            result["bus_after_focus"] = [block for block in shared.ibus_signal_blocks(bus_log.read_text())
                if (shared.ibus_signal_time(block) or 0) >= fence]
            # FocusOut/HidePreeditTextだけをOS IME allowed=falseの証明にしない。
            shared.command(["xdotool", "windowactivate", "--sync", win], check=True)
            click(win,x,y)
            re_fence = time.time()
            text_input("nihongo")
            shared.wait_for(lambda: fresh_marked(app_log,cleared["seq"],re_fence,True), "fresh preedit after refocus", process)
            shared.key("space"); shared.key("Return")
            shared.wait_for(lambda: [r["value"] for r in entries(app_log,"draft")] == ["日本語","日本語日本語"], "refocus Japanese commit", process)
            assert not entries(app_log,"typed-action")
            result["images"].append(shared.capture(win,kind+"-refocused",process))
            if [r["value"] for r in entries(app_log,"draft")] != ["日本語","日本語日本語"]: raise AssertionError("postcapture refocus draft changed")
            if entries(app_log,"typed-action"): raise AssertionError("postcapture unexpected typed action")
            if monitor.poll() is not None: raise RuntimeError("DBus monitor exited unexpectedly")
            if monitor.poll() is not None: raise RuntimeError("DBus monitor exited unexpectedly")
            result.update(status="passed", marked_clear=True, draft_preserved=True, submit_count=0,
                reason="fresh SDK focus callback/marked/draft/refocus contracts observed; OS internal allowed bool remains unknown and is not an additional gate")
        except BaseException as error:
            result.update(status="failed",error=str(error))
        finally:
            if process is not None:
                before_cleanup = process.poll()
                cleanup = {"before_cleanup_returncode":before_cleanup,"signal_attempted":False,"natural_exit":False}
                if before_cleanup is not None:
                    result.update(status="failed",error="app exited unexpectedly before requested finish")
                else:
                    try:
                        main = window(TITLE)
                        if main and safe_input:
                            shared.command(["xdotool","windowactivate","--sync",main],check=True)
                            click(main,346,22)
                        if not safe_input:
                            raise RuntimeError("input preconditions failed; native quit click prohibited")
                        process.wait(timeout=30)
                        cleanup["natural_exit"] = process.returncode == 0 and bool(entries(app_log,"quit-requested")) and bool(entries(app_log,"app-run-returned"))
                        if not cleanup["natural_exit"]: result.update(status="failed",error="requested native quit not proven")
                    except BaseException as error:
                        result.update(status="failed",cleanup_error=str(error))
                        cleanup["forced_cleanup"] = stop_child(process)
                        if not cleanup["forced_cleanup"]["reaped"]: result["cleanup_unreaped"] = True
                    cleanup["returncode"] = process.returncode
                result["app_cleanup"] = cleanup
            if monitor is not None:
                result["monitor_cleanup"] = stop_child(monitor)
                if not result["monitor_cleanup"]["reaped"]: result.update(status="failed",cleanup_unreaped=True)
    result['finished_at']=time.time()
    cleanup=result.get('app_cleanup',{})
    good=result['status']=='passed' and cleanup.get('natural_exit') is True and cleanup.get('returncode')==0
    result.update(exit=cleanup.get('returncode'),normal_close=good)
    if good:
        try:
            result['profiles']=fresh_profiles(kind,result['pid'],result['started_at'],result['finished_at'])
            require(hashlib.sha256(Path(FOCUS_BINARY).read_bytes()).hexdigest()==result['binary_sha256'],'focus executed binary changed')
        except BaseException as error:result.update(status='failed',normal_close=False,error=str(error))
    result["log_sha256"] = {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [app_log,bus_log]}
    (OUT/(kind+"-result.json")).write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    return result

if __name__ == "__main__":
    assert os.environ.get("KCU_PRIVATE_FOCUS_PROBE") == "1", "private driver only"
    results = [case(kind) for kind in FOCUS_CASES]
    (OUT/"focus-results.json").write_text(json.dumps(results,ensure_ascii=False,indent=2)+"\n")
    passed=all(r['status']=='passed' and r['normal_close'] is True and r['exit']==0 for r in results)
    if passed:
        objects=OUT/'objects';objects.mkdir(exist_ok=True);saved=objects/'native_focus_contract'
        shutil.copy2(FOCUS_BINARY,saved);digest=hashlib.sha256(saved.read_bytes()).hexdigest()
        require(all(r['binary_sha256']==digest for r in results),'focus saved object differs')
        probe={'role':'native_focus_contract','kind':'focus','argv':[FOCUS_BINARY],'exit':0,'normal_close':True,
            'pid':results[0]['pid'],'started_at':min(r['started_at'] for r in results),
            'finished_at':max(r['finished_at'] for r in results),'binary_sha256':digest,'object_sha256':digest,
            'object':str(saved),'runtime_image_id':os.environ['KCU_NATIVE_IMAGE_ID'],
            'profiles':[p for r in results for p in r['profiles']],'cases':results}
        (OUT/'focus-probe-result.json').write_text(json.dumps(probe,ensure_ascii=False,indent=2)+'\n')
    raise SystemExit(0 if passed else 1)
