"""Keep the upload step open until GitHub confirms the archive and its timestamp."""
from datetime import datetime
import json
import os
import subprocess
import time


def confirmed_at(record, env):
    if (record['id'] != int(env['ARTIFACT_ID']) or record['expired'] is not False
            or record['name'] != env['ARTIFACT_NAME']
            or record['workflow_run']['id'] != int(env['GITHUB_RUN_ID'])
            or record['digest'] != 'sha256:' + env['ARTIFACT_SHA']):
        raise ValueError('uploaded coverage artifact identity differs')
    created, updated = (datetime.fromisoformat(record[key].replace('Z', '+00:00'))
                        for key in ('created_at', 'updated_at'))
    if created.tzinfo is None or updated.tzinfo is None or updated < created:
        raise ValueError('invalid coverage artifact timestamps')
    return updated.timestamp()


def _uploaded_record(endpoint):
    # アップロードに成功した直後でも、同じIDの照会が一時的に404になることがある。
    deadline = time.monotonic() + 30
    delay = 0.5
    for attempt in range(6):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('artifact lookup deadline reached')
        try:
            return json.loads(subprocess.check_output(
                ['gh', 'api', endpoint], timeout=remaining, stderr=subprocess.PIPE))
        except subprocess.CalledProcessError as error:
            missing = error.returncode == 1 and (error.stderr or b'').strip() == b'gh: Not Found (HTTP 404)'
            if not missing or attempt == 5 or time.monotonic() + delay >= deadline:
                reason = 'HTTP 404' if missing else f'gh exit {error.returncode}'
                print(f'Artifact lookup failed after {attempt + 1} request(s) ({reason})', flush=True)
                raise
            print(f'Uploaded artifact not visible yet, retrying in {delay}s', flush=True)
            time.sleep(delay)
            delay *= 2


def confirm(env):
    identifier = int(env['ARTIFACT_ID'])
    endpoint = f"repos/{env['GITHUB_REPOSITORY']}/actions/artifacts/{identifier}"
    record = _uploaded_record(endpoint)
    stored = confirmed_at(record, env)
    # API の秒精度で保存時刻に達するまで、ランナーの時計が遅い場合だけ待つ。
    deadline = time.monotonic() + 30
    while (remaining := stored - time.time()) > 0:
        if remaining > deadline - time.monotonic():
            raise ValueError('artifact timestamp exceeds runner clock deadline')
        time.sleep(remaining)
    print(f"Verified artifact {identifier} updated at {record['updated_at']}")


if __name__ == '__main__':
    confirm(os.environ)
