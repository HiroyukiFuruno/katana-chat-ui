"""Audit official instrprof records; never generate or rewrite profile counts."""

from artifacts import require

MAX_COUNTER = (1 << 64) - 1


def record_entries(text):
    lines = [line for line in text.splitlines() if line]
    require(lines, "empty instrprof inventory")
    index = 0
    while index < len(lines):
        require(len(lines) - index >= 6, "truncated profile record")
        name = lines[index]
        require(not name.startswith("#"), "unknown instrprof text format")
        require(lines[index + 1] == "# Func Hash:", "missing profile hash")
        require(lines[index + 3] == "# Num Counters:", "missing counter count")
        require(lines[index + 5] == "# Counter Values:", "missing counters")
        function_hash, size = int(lines[index + 2]), int(lines[index + 4])
        require(function_hash >= 0 and size > 0, "invalid profile identity")
        values = tuple(int(value) for value in lines[index + 6:index + 6 + size])
        require(len(values) == size and all(0 <= v <= MAX_COUNTER for v in values),
                "invalid/truncated profile counters")
        key = (name, function_hash)
        yield key, values
        index += 6 + size


def parse_records(text):
    records = {}
    for key, values in record_entries(text):
        require(key not in records, "duplicate profile identity")
        records[key] = values
    return records


def verify_merge(inputs, merged):
    expected = {}
    for records in inputs:
        for key, values in records.items():
            prior = expected.setdefault(key, (0,) * len(values))
            require(len(prior) == len(values), "same identity has different counter layout")
            summed = tuple(a + b for a, b in zip(prior, values))
            require(all(value <= MAX_COUNTER for value in summed), "counter overflow")
            expected[key] = summed
    require(merged == expected, "official merge omitted/changed profile counters")


def verify_names(records, export):
    names = {function["name"] for function in export["data"][0]["functions"]}
    unknown = {name for name, _ in records} - names
    require(not unknown, f"unknown producer/function mapping: {sorted(unknown)[:3]}")
    hashes = {}
    for name, function_hash in records:
        require(name not in hashes or hashes[name] == function_hash,
                f"ambiguous unused profile hash: {name}")
        hashes[name] = function_hash


def reject_cross_producer_alias(producers):
    seen = {}
    for producer_id, records, export in producers:
        from coverage_data import function_shape
        shapes = {}
        for function in export["data"][0]["functions"]:
            shapes.setdefault(function["name"], set()).add(function_shape(function))
        for key, values in records.items():
            current = (len(values), frozenset(shapes.get(key[0], set())))
            if key in seen:
                previous_id, previous = seen[key]
                require(previous == current,
                        f"ambiguous cross-producer mapping: {previous_id}/{producer_id}/{key}")
            else:
                seen[key] = (producer_id, current)


def validate_empty_raw_summary(text):
    """Accept only the official, complete zero-function detailed summary."""
    lines = text.splitlines()
    expected = ["Instrumentation level: Front-end", "Total functions: 0",
                "Maximum function count: 0", "Maximum internal block count: 0",
                "Total number of blocks: 0", "Total count: 0", "Detailed summary:"]
    require(lines[:len(expected)] == expected, "invalid empty raw summary header")
    details = lines[len(expected):]
    percentiles = ["1", "10", "20", "30", "40", "50", "60", "70", "80", "90",
                   "95", "99", "99.9", "99.99", "99.999", "99.9999"]
    require(len(details) == len(percentiles), "incomplete empty raw detailed summary")
    for line, percentile in zip(details, percentiles):
        expected_line = ("0 blocks (0.00%) with count >= 0 account for "
                         + percentile + "% of the total counts.")
        require(line == expected_line, "nonzero/unknown empty raw detailed summary")
    return {}
