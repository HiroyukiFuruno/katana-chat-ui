"""Unit-only JSONL peer; no provider, authentication, models, or network."""
import json
import os
from pathlib import Path
import sys

trace = Path(sys.argv[1])
mode = sys.argv[2]


def record(value):
    with trace.open("a") as stream:
        stream.write(json.dumps(value) + "\n")


def option(value="unit-model"):
    return {"id": "model", "name": "Model", "category": "model", "type": "select",
            "currentValue": value,
            "options": [{"value": "unit-model", "name": "Unit"},
                        {"value": "unit-next", "name": "Next"}]}


record({"fixture": "started", "cwd": os.getcwd(), "pid": os.getpid(),
        "marker": os.environ.get("KCU_UNIT_FIXTURE_MARKER")})
prompt_id = None
for line in sys.stdin:
    request = json.loads(line)
    record(request)
    if "method" not in request:
        assert request["id"] == "unit-permission"
        assert request["result"]["outcome"]["outcome"] == "cancelled"
        print(json.dumps({"jsonrpc": "2.0", "id": prompt_id,
                          "result": {"stopReason": "end_turn"}}), flush=True)
        continue
    method = request["method"]
    if "id" not in request:
        assert method == "session/cancel"
        record({"fixture": "finished"})
        print(json.dumps({"jsonrpc": "2.0", "method": "session/update", "params": {
            "sessionId": "stdio-unit", "update": {"sessionUpdate": "agent_message_chunk",
            "content": {"type": "text", "text": "unit cancellation observed"}}}}), flush=True)
        break
    response = {"jsonrpc": "2.0", "id": request["id"]}
    if method == "initialize":
        assert request["params"]["protocolVersion"] == 1
        if mode == "auth-error":
            response["error"] = {"code": -32000, "message": "Unit auth refused"}
        else:
            response["result"] = {"protocolVersion": 2 if mode == "wrong-version" else 1,
                                  "agentCapabilities": {"promptCapabilities":
                                                        {"image": True, "embeddedContext": True}}}
    elif method == "session/new":
        assert Path(request["params"]["cwd"]).is_absolute()
        if mode == "session-error":
            response["error"] = {"code": -32602, "message": "Unit session refused"}
        else:
            response["result"] = {"sessionId": "stdio-unit", "configOptions": [option()]}
    elif method == "session/prompt":
        assert request["params"]["prompt"] == [{"type": "text", "text": "unit prompt"}]
        prompt_id = request["id"]
        print(json.dumps({"jsonrpc": "2.0", "id": "unit-permission",
                          "method": "session/request_permission", "params": {
                              "sessionId": "stdio-unit", "toolCall": {
                                  "toolCallId": "unit-call", "title": "Unit approval"},
                              "options": [{"optionId": "allow", "name": "Allow",
                                           "kind": "allow_once"}]}}), flush=True)
        continue
    elif method == "session/set_config_option":
        response["result"] = {"configOptions": [option(request["params"]["value"])]}
    else:
        raise AssertionError("unexpected unit fixture method: " + method)
    print(json.dumps(response), flush=True)
record({"fixture": "stdin-closed"})
