"""Observe actual presented pixels independently of application trace readiness."""
import json
import shutil
import time


class PresentedPixels:
    def __init__(self):
        self.previous = None

    def observe(self, width, height, colors, signature):
        if (width, height) != (1280, 900) or colors <= 1:
            self.previous = None
            return False
        ready = self.previous == signature
        self.previous = signature
        return ready


def wait_for_presented_pixels(window, process, *, OUT, frame_revision, run, sha):
    deadline = time.monotonic() + 30
    candidates = OUT / 'first-frame-candidates'
    candidates.mkdir()
    state = PresentedPixels()
    observations = []
    try:
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError('native process exited before presented pixels')
            path = candidates / (str(len(observations)).zfill(4) + '.png')
            observation = {'started_at': time.time(), 'trace_revision_before': frame_revision(),
                           'path': str(path)}
            run(['import', '-window', window, str(path)], timeout=max(0.001, deadline - time.monotonic()))
            width, height, colors, signature = run(
                ['identify', '-format', '%w %h %k %#', str(path)],
                timeout=max(0.001, deadline - time.monotonic())).split()
            width, height, colors = int(width), int(height), int(colors)
            ready = state.observe(width, height, colors, signature)
            observation.update(finished_at=time.time(), trace_revision_after=frame_revision(),
                width=width, height=height, colors=colors, signature=signature,
                sha256=sha(path), ready=ready)
            observations.append(observation)
            if ready:
                saved = OUT / 'floem-before.png'
                shutil.copy2(path, saved)
                if sha(saved) != observation['sha256']:
                    raise RuntimeError('first image differs from the captured original')
                return
            time.sleep(min(0.1, max(0, deadline - time.monotonic())))
        raise RuntimeError('timed out waiting for nonuniform stable presented pixels')
    finally:
        (OUT / 'first-frame-readiness.json').write_text(json.dumps(
            {'deadline_seconds': 30, 'observations': observations}, indent=2))
