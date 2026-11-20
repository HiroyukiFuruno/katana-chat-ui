"""Keep the original external identities, including linked review artifacts."""
from copy import deepcopy
from pathlib import Path
from common import checked_json, require
from artifacts import check_artifact, read_json
from required_policy import external_sha, review_receipt
from io_paths import io_for, io_method


class PinnedReview:
    def __init__(self, path, digest, pins, *, io=None):
        self.io = io_for(io)
        self.receipt = {"path": str(Path(path).absolute()), "sha256": external_sha(digest)}
        self.pins = deepcopy(pins)
        self.review = review_receipt(self.receipt["path"], self.receipt["sha256"], self.pins, io=self.io)
        self.records = {}
        self._walk(self.receipt)
        self.verify()

    def _walk(self, value):
        if isinstance(value, dict):
            if set(value) == {"path", "sha256"}:
                record = deepcopy(value)
                path = check_artifact(record, io=self.io)
                previous = self.records.get(record["path"])
                require(previous is None or previous == record, "conflicting pinned identities")
                if previous is not None:
                    return
                self.records[record["path"]] = record
                # 大きいofficial JSONは整数/mapping validatorが扱い、ここではbytesのSHAを固定する。
                if path.suffix == ".json" and path.stat().st_size <= 16 * 1024 * 1024:
                    payload = read_json(record["path"], io=self.io)
                    if isinstance(payload, dict) and {"normal_close", "binary_sha256", "profiles"} <= payload.keys():
                        # containerのprofile claimはnative validatorがhost recordへ照合する。元JSON全体のSHAは上で固定済み。
                        for key, child in payload.items():
                            if key != "profiles":
                                self._walk(child)
                    else:
                        self._walk(payload)
            else:
                for child in value.values():
                    self._walk(child)
        elif isinstance(value, list):
            for child in value:
                self._walk(child)

    @io_method
    def verify(self):
        current = review_receipt(self.receipt["path"], self.receipt["sha256"], self.pins, io=self.io)
        require(current == self.review, "external Root review changed during collection")
        for record in self.records.values():
            check_artifact(record, io=self.io)

    def protected(self):
        return [self.io.physical(record["path"]) for record in self.records.values()]


def collect_pinned(frozen, collector, *args):
    frozen.verify()
    result = collector(*args)
    frozen.verify()
    return result
