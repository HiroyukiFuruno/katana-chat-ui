"""Only a full validation run can issue the seven coverage prerequisites."""
import json
import os
from pathlib import Path

from chain_context import REQUIRED
from common import require
from safe_bundle import unique_json


def predecessors(payload: bytes) -> dict:
    needs = unique_json(payload)
    require(set(needs) == {*REQUIRED, "validation-scope"}, "unexpected CI dependencies")
    scope = needs.pop("validation-scope")
    require(scope["result"] == "success" and scope["outputs"]["scope"] == "full",
            "successful full validation required")
    require(all(job["result"] == "success" for job in needs.values()),
            "all seven producer/noncoverage jobs must succeed")
    return needs


if __name__ == "__main__":
    result = predecessors(os.environ["NEEDS_JSON"].encode())
    with (Path(os.environ["RUNNER_TEMP"]) / "coverage-needs.json").open("x") as output:
        json.dump(result, output)
