"""Pure state parsers retained from tracked probe; explicitly bounded private operations."""
import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import time
OUT = Path("/artifacts")
_query_deadline = None

def command(argv, *, check=True, timeout=30, **kwargs):
    remaining = 30 if _query_deadline is None else _query_deadline - time.monotonic()
    limit = min(timeout, remaining)
    if limit <= 0: raise TimeoutError("private operation deadline expired")
    if argv[0] not in {"xdotool", "import", "ibus"}: raise ValueError("unexpected operation")
    started = time.time()
    record = {"argv":list(map(str,argv)),"started_at":started,"timeout":limit}
    try:
        result = subprocess.run(argv, capture_output=True, text=True, timeout=limit, check=False, **kwargs)
        record.update(exit=result.returncode,stdout=result.stdout,stderr=result.stderr)
        if check and result.returncode: raise subprocess.CalledProcessError(result.returncode,argv,result.stdout,result.stderr)
        return result
    except subprocess.TimeoutExpired:
        record.update(timed_out=True)
        raise
    finally:
        record["finished_at"] = time.time()
        with (OUT/"operations.jsonl").open("a") as stream: stream.write(json.dumps(record)+"\n")

def run(*args):
    return command(list(args)).stdout.strip()

def wait_for(query, label, process=None):
    global _query_deadline
    previous = _query_deadline
    deadline = time.monotonic() + 30
    if previous is not None: deadline = min(deadline, previous)
    _query_deadline = deadline
    try:
        while time.monotonic() < deadline:
            if process is not None and process.poll() is not None: raise RuntimeError("app exited while waiting for "+label)
            result = query()
            if time.monotonic() >= deadline: raise TimeoutError("query exceeded deadline: "+label)
            if result: return result
            time.sleep(min(0.1,max(0,deadline-time.monotonic())))
        raise TimeoutError("timed out waiting for "+label)
    finally:
        _query_deadline = previous

def key(name):
    command(["xdotool","key","--clearmodifiers",name])

def capture(window,name,process):
    if process.poll() is not None: raise RuntimeError("app exited before capture")
    path = OUT/(name+".png")
    command(["import","-window",window,str(path)])
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n": raise ValueError("invalid private PNG")
    if process.poll() is not None: raise RuntimeError("app exited during capture")
    scene=OUT/(name+"-scene.png")
    command(["import","-window","root",str(scene)])
    return {"path":str(path),"sha256":hashlib.sha256(data).hexdigest(),
        "dimensions":[int.from_bytes(data[16:20],"big"),int.from_bytes(data[20:24],"big")],
        "captured_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "private_display_scene":str(scene),"scene_sha256":hashlib.sha256(scene.read_bytes()).hexdigest()}

def complete_json_lines(text):
    # writerが未flushの末尾だけを保留し、完結した壊れたrecordはエラーにする。
    return [json.loads(line) for line in text.splitlines(keepends=True)
            if line.endswith('\n') and line.strip()]

def complete_state_lines(text):
    records = []
    last_sequence = {}
    for line in text.splitlines(keepends=True):
        if not line.endswith('\n') or not line.strip():
            continue
        record = line.rstrip('\r\n')
        if not record.startswith('KCU_IME_STATE '):
            if record.startswith('KCU_IME_STATE'):
                raise ValueError('invalid KCU_IME_STATE diagnostic line')
            continue
        payload = json.loads(record[len('KCU_IME_STATE '):])
        if not isinstance(payload, dict) or payload.get('kind') != 'ime-state':
            raise ValueError('invalid KCU_IME_STATE record')
        if not isinstance(payload.get('source'), str) or not payload['source']:
            raise ValueError('invalid KCU_IME_STATE source')
        if type(payload.get('seq')) is not int or payload['seq'] < 0:
            raise ValueError('invalid KCU_IME_STATE sequence')
        if (type(payload.get('observed_at')) not in (int, float)
                or isinstance(payload['observed_at'], bool)
                or not math.isfinite(payload['observed_at'])
                or payload['observed_at'] < 0):
            raise ValueError('invalid KCU_IME_STATE timestamp')
        if type(payload.get('marked')) is not bool:
            raise ValueError('invalid KCU_IME_STATE marked state')
        previous = last_sequence.get(payload['source'])
        if previous is not None and payload['seq'] <= previous:
            raise ValueError('non-monotonic KCU_IME_STATE sequence')
        last_sequence[payload['source']] = payload['seq']
        records.append(payload)
    return records

def snapshot(path):
    return path.read_text()


def state_events(path):
    if not path.exists():
        return []
    return complete_state_lines(path.read_text())

def ibus_signal_blocks(text):
    return [block for block in re.split(r'(?=^signal time=)', text, flags=re.MULTILINE)
            if block.startswith('signal time=')]

def ibus_signal_time(block):
    match = re.search(r'^signal time=([0-9]+(?:\.[0-9]+)?)', block, flags=re.MULTILINE)
    return float(match.group(1)) if match else None

def ibus_context_path(block):
    match = re.search(r'\bpath=([^;\s]+)', block)
    return match.group(1) if match else None
