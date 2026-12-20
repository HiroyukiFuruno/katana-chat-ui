"""Bounded native child commands and condition-driven readiness."""
import subprocess
import time


def run(argv, timeout=30, **kwargs):
    return subprocess.run(argv, check=True, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=timeout, **kwargs).stdout.strip()


def wait_for(query, process, label, seconds=30):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError('native process exited before ' + label)
        result = query()
        if result:
            return result
        time.sleep(0.1)
    raise RuntimeError('timed out waiting for ' + label)
