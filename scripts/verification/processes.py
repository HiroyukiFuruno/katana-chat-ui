"""Forward interruption to the owned process group and retain live descendants."""
from contextlib import contextmanager
import os
import signal
import subprocess
import time


@contextmanager
def interruptible():
    previous = {}

    def interrupted(number, _frame):
        raise SystemExit(128 + number)

    try:
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            previous[number] = signal.signal(number, interrupted)
        yield
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)


def group_alive(identifier):
    try:
        os.killpg(identifier, 0)
        return True
    except ProcessLookupError:
        return False


def wait_for_group(identifier):
    started = time.monotonic()
    deadline = started + 30
    while group_alive(identifier):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return True, time.monotonic() - started
        time.sleep(min(0.05, remaining))
    return False, time.monotonic() - started


def run_phase(command, root, environment, log):
    if os.name != 'posix':
        raise RuntimeError('owned verification process groups require POSIX')
    previous = {}
    signals = []
    pending = []
    child = None
    with log.open('xb') as stream:
        def forward(number, _frame):
            signals.append(number)
            if child is None:
                pending.append(number)
                return
            try:
                os.killpg(child.pid, number)
            except ProcessLookupError:
                pass

        try:
            for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                previous[number] = signal.signal(number, forward)
            child = subprocess.Popen(command, cwd=root, env=environment, stdout=stream,
                                     stderr=subprocess.STDOUT, start_new_session=True)
            for number in pending:
                try:
                    os.killpg(child.pid, number)
                except ProcessLookupError:
                    pass
            code = child.wait()
        finally:
            for number, handler in previous.items():
                signal.signal(number, handler)
        stream.flush()
        os.fsync(stream.fileno())
    live, waited = wait_for_group(child.pid)
    return {'argv': command, 'exit': code, 'process_group': child.pid,
            'signals': signals, 'descendants_active': live, 'descendant_wait_seconds': waited}
