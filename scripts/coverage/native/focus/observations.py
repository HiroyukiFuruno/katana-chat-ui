"""Private-display input observations and fresh frame contracts."""
import json
import support_probe as shared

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
