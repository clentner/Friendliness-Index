"""Assemble an isolated QA site from verified, immutable Pages releases."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

# Aliases are permanent. The first two snapshots separate the switch in
# overview rendering from New York's subsequent change in street coverage.
RELEASES = {'original':'e42352b2', 'metro':'235a572f', 'ny':'8492ca97', 'iowa':'d88e5891'}


def get(release, path):
    url = f'https://{release}.friendliness-index.pages.dev/{path}'
    return subprocess.check_output(['curl.exe','-fsSL','--retry','3','--max-time','60',url])


def materialize(folder, manifests, sources):
    folder.mkdir(parents=True, exist_ok=True)
    owners = {}
    for release, doc in manifests.items():
        for name in doc['packs'].values():
            if not re.fullmatch(r'[0-9a-f]{24}\.bin', name):
                raise ValueError(name)
            owners.setdefault(name, release)

    def copy(name):
        target = folder/name
        for candidate in [target, *(root/'datasets'/name for root in sources)]:
            if candidate.is_file():
                blob = candidate.read_bytes()
                break
        else:
            blob = get(owners[name], 'datasets/'+name)
        if hashlib.sha256(blob).hexdigest()[:24]+'.bin' != name:
            raise ValueError(f'Pack hash mismatch {name}')
        if not target.exists():
            tmp = target.with_suffix('.part')
            tmp.write_bytes(blob)
            tmp.replace(target)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(copy, owners))
    if {p.name for p in folder.iterdir()} != owners.keys():
        raise ValueError(f'Unexpected files in {folder}. Use a fresh output directory.')
    print(len(owners), 'verified packs in', folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sources', nargs='*', type=Path, help='local site caches')
    parser.add_argument('--current', required=True, help='active production Pages deployment ID (8 digits)')
    parser.add_argument('--output', type=Path, default=Path('build/library'))
    args = parser.parse_args()
    site = args.output
    qa = site/'qa'
    qa.mkdir(parents=True, exist_ok=True)
    releases = {}
    for name, release in RELEASES.items():
        data = get(release, 'manifest.json')
        doc = releases[release] = json.loads(data)
        if len(doc['states']) != 51:
            raise ValueError('Expected all 50 states and DC')
        (qa/(name+'.json')).write_bytes(data)
        (qa/(name+'.js')).write_bytes(get(release, 'tiles.js'))

    # Copy the precise root deployment, never the interrupted staging directory.
    current = args.current
    if not re.fullmatch('[0-9a-f]{8}', current):
        parser.error('Expected an eight-character deployment ID')
    live = get(current, 'manifest.json')
    if live != subprocess.check_output(['curl.exe','-fsSL','--retry','3',
            'https://maps.chrislentner.com/manifest.json']):
        raise ValueError('Selected root release differs from production')
    for file in ['index.html','style.css','404.html','coverage.json','map.js','tiles.js','worker.js','blocks.js',
                 'vendor/maplibre-gl.js','vendor/maplibre-gl.css','vendor/MAPLIBRE-LICENSE.txt']:
        path = site/file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(get(current, file))
    (site/'manifest.json').write_bytes(live)
    shutil.copy('deploy/_headers', site)
    materialize(site/'datasets', {current:json.loads(live)}, args.sources)
    materialize(qa/'datasets', releases, [site, *args.sources])
    shutil.copytree('web/qa', qa, dirs_exist_ok=True)
    files = [p for p in site.rglob('*') if p.is_file()]
    if len(files) >= 18000 or max(p.stat().st_size for p in files) >= 22*1024**2:
        raise ValueError('Site exceeds deployment budget')
    print(len(files), 'files including QA')


if __name__ == '__main__':
    main()
