"""Replace one state at a time without removing existing national coverage."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from functools import partial

import numpy as np

from scripts import national as n


ROOT = Path('build/refresh')
LIVE = 'https://maps.chrislentner.com'


def read(path):
    return json.loads(path.read_text())


def remote():
    return json.loads(subprocess.check_output([
        'curl.exe', '-fsSL', '--max-time', '45', '--retry', '3',
        f'{LIVE}/manifest.json?v={time.time_ns()}']))


def detail_key(stem):
    x, y = divmod(int(stem), 512)
    return f'9/{x}/{y}'


def replace_grids(index, old, changed, refreshed):
    # Rebuild shared packs from each state's own contribution. Taking a max
    # with the previous national pack would retain excluded destinations.
    affected = {p.stem for c in changed for root in (old, n.DATA)
                for p in (root/c).glob('*.gz')}
    sources = {stem: [] for stem in affected}
    for c in n.STATES:
        root = n.DATA if c in refreshed else old
        for path in (root/c).glob('*.gz'):
            if path.stem in sources:
                sources[path.stem].append(path)
    for stem, paths in sorted(sources.items()):
        key = detail_key(stem)
        index.pop(key, None)
        if not paths:
            continue
        grid, peaks = n.read_detail(paths[0])
        for path in paths[1:]:
            other, high = n.read_detail(path)
            grid = np.maximum(grid, other)
            peaks = n.merge_peaks(peaks, high)
        n.publish_pack(index, key, grid, peaks)


def stage(old, prior, updated, cache):
    cold = not cache
    doc = read(old/'build/us/manifest.json') if cold else prior.copy()
    folder = n.SITE/'datasets'
    folder.mkdir(parents=True, exist_ok=True)
    if cold:
        shutil.copytree(old/'build/us/vendor', n.SITE/'vendor', dirs_exist_ok=True)
        shutil.copy(old/'build/us/coverage.json', n.SITE)
        for key, name in doc['packs'].items():
            if key.startswith('9/'):
                blob = (old/'build/us/datasets'/name).read_bytes()
                if hashlib.sha256(blob).hexdigest()[:24]+'.bin' != name:
                    raise ValueError(f'Bad baseline pack {name}')
                (folder/name).write_bytes(blob)
    doc['packs'] = doc['packs'].copy()
    replace_grids(doc['packs'], old/'data', updated if cold else updated[-1:], updated)
    doc['refreshed'] = updated
    doc['highScores'] = True
    doc['poi_config_sha256'] = n.POI_HASH if len(updated) == len(n.STATES) else None
    doc['refresh_policy'] = n.POI_HASH
    return n.finish_site(doc, cache=cache)


def wait_for_release(prior, doc):
    # Different edge servers can briefly return the previous release.
    # Only tolerate that exact predecessor, never an unrelated change.
    consecutive = 0
    for _ in range(36):
        current = remote()
        if current == doc:
            consecutive += 1
            if consecutive == 2:
                return
        elif current == prior:
            consecutive = 0
        else:
            raise RuntimeError('Production changed during verification')
        time.sleep(3)
    raise RuntimeError('Production manifest did not converge')


def publish(code, prior, doc):
    current = remote()
    if current == prior:
        subprocess.run([os.environ['FI_WRANGLER'], 'pages', 'deploy', str(n.SITE),
                        '--project-name', 'friendliness-index', '--branch', 'main',
                        '--commit-message', 'Refresh-walking-access-'+code],
                       check=True, timeout=600)
    elif current != doc:
        raise RuntimeError('Production changed independently. Check before resuming.')
    for attempt in range(3):
        wait_for_release(prior, doc)
        try:
            n.verify(LIVE, code)
            if remote() == prior:
                continue
            break
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            if attempt == 2:
                raise
            time.sleep(15)
    else:
        raise RuntimeError('Previous deployment still visible after QA')
    wait_for_release(prior, doc)
    record = dict(code=code, verified=time.time(), packs=len(doc['packs']), manifest=doc)
    n.write_marker(ROOT/f'{code}.json', json.dumps(record, separators=(',', ':')))
    print(time.ctime(), 'Verified production', code, len(doc['refreshed']), '/', len(n.STATES))


def final_checks(doc):
    if doc['poi_config_sha256'] != n.POI_HASH or remote() != doc:
        raise RuntimeError('Live deployment differs from the completed refresh')
    with Path('build/fixtures.json').open('wb') as file:
        subprocess.run([sys.executable, 'scripts/national-fixtures.py', str(n.SITE)],
                       stdout=file, check=True)
    subprocess.run(['node','scripts/national-final.cjs'], check=True, timeout=600)


def run(old, deploy, workers):
    n.SITE = ROOT/'site'
    prior = read(old/'build/us/manifest.json')
    if set(prior['states']) != set(n.STATES):
        raise ValueError('Expected a complete national baseline')
    queue = list(dict.fromkeys(['MA','NY','KS','TX',*n.order()]))
    server = n.ThreadingHTTPServer(('127.0.0.1',0), partial(n.QuietHandler,directory=str(n.SITE)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    local = f'http://127.0.0.1:{server.server_port}'
    cache = {}
    for i, code in enumerate(queue):
        receipt = ROOT/f'{code}.json'
        if receipt.exists():
            prior = read(receipt)['manifest']
            if prior['refreshed'] != queue[:i+1] or prior['refresh_policy'] != n.POI_HASH:
                raise ValueError('Inconsistent release history')
            continue
        print(time.ctime(), 'Starting', code, i+1, '/', len(queue))
        if shutil.disk_usage('.').free < 25*1024**3:
            raise RuntimeError('Low local space')
        source = n.source(code)
        reuse = old/'data' if (old/'data'/source.name).exists() and source.samefile(old/'data'/source.name) else None
        n.extract(code, source, road_cache=reuse)
        n.score_state(code, workers)
        print(time.ctime(), 'Staging', code)
        doc = stage(old, prior, queue[:i+1], cache)
        n.verify(local, code)
        if not deploy:
            print('Dry run, stopped after local QA')
            return
        publish(code, prior, doc)
        prior = doc
    if deploy:
        final_checks(prior)
    print(time.ctime(), 'National refresh complete')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous', type=Path)
    parser.add_argument('--workers', type=int, default=2)
    parser.add_argument('--deploy', action='store_true')
    args = parser.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    # OS releases the lock even after a crash or power failure.
    import msvcrt
    with (ROOT/'run.lock').open('a+b') as lock:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        run(args.previous, args.deploy, args.workers)
