"""既存のLinux画像検査と同じコンテナで依存再利用と排他を実測する。"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import time
from uuid import uuid4

from scripts.coverage.native.volumes import OWNER, docker, inspected, remove
from scripts.verification.matrix_cache import archive, fetch_argv, options, VOLUME
from scripts.verification.records import save_json, source_identity
from scripts.verification.resources import exclusive

BUILD = '''set -eu
test ! -e "$CARGO_TARGET_DIR"
cargo test -q --lib --locked --offline -p kcu-linter --no-run --message-format=json >/tmp/build.jsonl
binary=$(python3 -c 'import json; rows=map(json.loads,open("/tmp/build.jsonl")); binary,=[r["executable"] for r in rows if r.get("executable")]; print(binary)')
"$binary"
sha256sum "$binary"
'''
WRAPPER = ['bash', 'scripts/verification/cached-matrix.sh']


def metrics(text):
    def number(key):
        return int(re.findall(r'^'+key+r'[ \t]+(\d+)$', text, re.M)[0])
    (size, unit), = re.findall(r'^Max cache size[ \t]+(\d+) (MiB|GiB)$', text, re.M)
    return dict(hits=number('Cache hits'), misses=number('Cache misses'),
                limit_mib=int(size)*(1024 if unit == 'GiB' else 1),
                kib=int(re.findall(r'^(\d+)\s+/var/cache/katana-rust/objects$', text, re.M)[0]))


def verify(results):
    cold = results['cold']
    if not cold['misses'] or cold['hits']:
        raise ValueError('cold measurement did not start empty')
    for key in ('warm', 'retry'):
        if results[key]['hits'] != cold['misses'] or results[key]['misses']:
            raise ValueError(key+' did not reuse all eligible dependencies')
    if results['changed']['misses'] != cold['misses'] or results['changed']['hits']:
        raise ValueError('different compiler flags did not invalidate the cache')
    for key in ('warm', 'disabled', 'retry'):
        if results[key]['binary'] != cold['binary']:
            raise ValueError(key+' produced a different binary')


def measure(output, image):
    tool = archive()
    if not tool:
        raise RuntimeError('explicit trusted cache configuration required')
    output.mkdir()
    owner = uuid4().hex
    name = 'kcu-test-' + owner
    registry = name + '-registry'
    source = source_identity(Path.cwd())
    save_json(output/'source.json', source)
    args = ['docker', 'run', '--rm', '--init', '--platform', 'linux/arm64', '--cpus', '3', '--memory', '4g',
            '-v', str(Path.cwd())+':/workspace:ro', '-v', registry+':/usr/local/cargo/registry',
            '-w', '/workspace', '-e', 'CARGO_PROFILE_DEV_DEBUG=0', '-e', 'CARGO_INCREMENTAL=0',
            '-e', 'CARGO_TARGET_DIR=/tmp/fresh', '-e', 'CARGO_BUILD_JOBS=3',
            *(arg.replace(VOLUME, name) for arg in options(tool))]
    results = {}
    def run(label, command, expected=0, extra=(), selected=image):
        started = time.monotonic()
        with (output/label).open('x') as stream:
            result = subprocess.run([*args, *extra, selected, *command], stdout=stream, stderr=subprocess.STDOUT)
        results[label] = dict(seconds=time.monotonic()-started, code=result.returncode, image=selected)
        save_json(output/'measure.json', results)
        if result.returncode != expected:
            raise RuntimeError('unexpected result in '+label)
        text = (output/label).read_text()
        if BUILD in command:
            binary, = re.findall(r'^([a-f0-9]{64})  /tmp/fresh/', text, re.M)
            results[label]['binary'] = binary
            if label != 'disabled':
                results[label].update(metrics(text))
            elif 'Cache hits' in text:
                raise ValueError('disabled build used sccache')
            save_json(output/'measure.json', results)
        return text

    created = []
    tag = 'kcu-cache-probe:'+owner
    built = False
    try:
        for volume in (registry, name):
            docker(['volume', 'create', '--label', OWNER+'='+owner, volume])
            inspected(volume, owner)
            created.append(volume)
        with (output/'fetch.log').open('x') as stream:
            subprocess.run(fetch_argv(Path.cwd(), image, dict(cargo_volume=registry)),
                           check=True, stdout=stream, stderr=subprocess.STDOUT)
        run('cold', WRAPPER+['bash', '-c', BUILD])
        # 既存イメージを変更せず、別IDのイメージで同じツールチェーンを使う。
        subprocess.run(['docker','build','--network=none','-t',tag,'-'],
                       input=f'FROM kcu-screenshot-linux-arm64:local\nLABEL kcu.probe={owner}\n', text=True, check=True)
        built = True
        other = docker(['image','inspect',tag,'--format','{{.Id}}'])
        if image == other:
            raise RuntimeError('second image must differ')
        run('warm', WRAPPER+['bash', '-c', BUILD], selected=other)
        run('changed', WRAPPER+['bash', '-c', BUILD], extra=['-e','RUSTFLAGS=-Copt-level=1'])
        run('disabled', ['bash','-c',BUILD])
        with subprocess.Popen([*args, '-i', image, *WRAPPER, 'bash', '-c',
                               'echo ready; read -r x || true; kill -TERM $$'], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as holder:
            try:
                for line in holder.stdout:
                    if line.strip() == 'ready':
                        break
                else:
                    raise RuntimeError('cache holder failed')
                busy = run('busy', WRAPPER+['echo','fallback'])
                if 'cache busy' not in busy or 'fallback' not in busy:
                    raise RuntimeError('contending process failed to bypass cache')
            finally:
                holder.stdin.close()
                holder.stdout.read()
                if holder.wait() != 143:
                    raise RuntimeError('signal exit lost')
        run('retry', WRAPPER+['bash','-c',BUILD])
        verify(results)
        if source != source_identity(Path.cwd()):
            raise ValueError('source changed while measuring cache')
    finally:
        try:
            if built:
                docker(['image','rm',tag])
        finally:
            for volume in reversed(created):
                remove(volume,owner)


def run_probe(output):
    # checkoutをマウントすると、別の全量検証が所有するtargetも使用中になる。
    root = Path.cwd()
    with exclusive(root/'tmp/maintenance/verification-run.lock', root):
        image = docker(['image','inspect','kcu-screenshot-linux-arm64:local','--format','{{.Id}}'])
        measure(output, image)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    run_probe(args.output)
