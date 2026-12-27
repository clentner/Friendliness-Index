"""International additions to a complete US build, one verified release at a time."""
import argparse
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
import shapely
from shapely.geometry import mapping, shape

from scripts import national as n
from scripts.country_score import ROOT, GROUPS, UNITS, regions, source_path
from scripts.country_sources import DATA, DATE, download
from scripts.refresh import LIVE, detail_key, read, remote, wait_for_release

BASE = Path('build/refresh/site')
SITE = ROOT/'site'
ARCHIVE = ROOT/'archive'
PROJECT = 'friendliness-index'
# Check data at known centers, including each component of split extracts.
CENTERS = {
    'CY': [(33.362,35.169),(33.362,35.180),(33.045,34.676)],
    'AD': [(1.522,42.507)], 'MC': [(7.426,43.739)], 'LI': [(9.522,47.14)],
    'LU': [(6.13,49.611)], 'TR': [(28.977,41.01),(32.855,39.922)],
    'MX': [(-99.133,19.433),(-103.348,20.676)], 'PT': [(-9.14,38.713),(-16.91,32.65),(-25.67,37.74)],
    'IE': [(-6.26,53.346)], 'CH': [(8.54,47.373)], 'BE': [(4.352,50.847)],
    'AT': [(16.373,48.208)], 'NL': [(4.895,52.373)], 'ES': [(-3.704,40.417),(-15.43,28.12)],
    'IT': [(12.482,41.897)], 'SM': [(12.447,43.936)], 'VA': [(12.455,41.903)],
    'GB': [(-.128,51.508),(-5.93,54.598),(-3.19,55.95)], 'JP': [(139.7,35.69),(135.5,34.67)],
    'DE': [(13.4,52.52),(11.575,48.137)], 'FR': [(2.35,48.86),(5.375,43.295)],
    'CA': [(-79.383,43.652),(-123.12,49.282),(-73.566,45.503),(-68.52,63.747)],
    'PR': [(-66.116,18.4655),(-66.614,18.011),(-67.14,18.20),
           (-65.443,18.148),(-65.302,18.302)],
}


def save(path, obj):
    n.write_marker(path,json.dumps(obj,separators=(',',':')))


def merge(index, code):
    added = 0
    for path in sorted((DATA/code).glob('*.gz')):
        grid, high = n.read_detail(path)
        if not grid.any():
            continue
        key = detail_key(path.stem)
        if key in index:
            existing, other = n.read_detail(SITE/'datasets'/index[key])
            grid = np.maximum(existing,grid)
            high = n.merge_peaks(other, high)
        n.publish_pack(index,key,grid,high)
        added += 1
    if not added:
        raise ValueError(f'{code} has no walking data')
    print(code,added,'nonempty detail packs')


def sample(index, code, lon, lat):
    # Find a measured street cell near the anchor, constrained to this
    # country even when it shares a tile with a much larger neighbor.
    x,y = (int(v) for v in n.project(lon,lat))
    geom = regions()[code][1]
    radius = 10 if code=='CY' else 42
    best = None
    for i in range((x-radius)//2048,(x+radius)//2048+1):
        for j in range((y-radius)//2048,(y+radius)//2048+1):
            key = f'9/{i}/{j}'
            if key not in index:
                continue
            grid, high = n.read_detail(SITE/'datasets'/index[key])
            a,b = max(0,x-i*2048-radius), max(0,y-j*2048-radius)
            sub = grid[b:y-j*2048+radius+1, a:x-i*2048+radius+1]
            r,c = np.where(sub>4)
            r,c = r+b,c+a
            lngs,lats = n.geographic(c+i*2048+.5,r+j*2048+.5)
            valid = shapely.contains_xy(geom,lngs,lats)
            if not valid.any():
                continue
            ix = np.argmax(grid[r,c]*valid)
            raw = int(grid[r[ix],c[ix]])
            value = float(np.expm1((raw-1)*np.log(31)/254))
            if raw==255:
                exact = high['score'][high['index']==r[ix]*2048+c[ix]]
                if len(exact):
                    value = float(exact[0])
            if best is None or value>best[2]:
                best = [float(lngs[ix]),float(lats[ix]),value]
    if not best:
        raise ValueError(f'No scored streets for {code} near {lon}, {lat}')
    return best


def stage(prior, code, cache):
    # Restore any superseded packs from an interrupted build. Only the
    # verified predecessor can supply inputs, never a partially staged site.
    for name in set(prior['packs'].values()):
        target = SITE/'datasets'/name
        if not target.exists():
            shutil.copyfile(ARCHIVE/name,target)
    doc = dict(prior, packs=prior['packs'].copy(), countries=prior.get('countries',{}).copy())
    for part in GROUPS[code]:
        merge(doc['packs'],part)
    checks = {}
    for member in UNITS.get(code,(code,)):
        name, geom = regions()[member]
        doc['countries'][member] = [name,list(geom.bounds),DATE]
        checks[member] = [sample(doc['packs'],member,*p) for p in CENTERS[member]]
    boundary = shapely.union_all([shape(read(BASE/'coverage.json')),
                                  *(regions()[c][1] for c in doc['countries'])])
    border = shapely.set_precision(boundary.simplify(.003),.0001)
    save(SITE/'coverage.json',mapping(border))
    doc['bbox'] = list(boundary.bounds)
    if 'CA' in doc['countries']:
        # At the northernmost Canadian latitudes the 1 km overview window
        # can extend about 29 z9 pixels past a pack edge.
        from scripts import overview
        overview.HALO = 32
    n.finish_site(doc,cache=cache,archive=ARCHIVE)
    if not prior['packs'].keys() <= doc['packs'].keys():
        raise RuntimeError('Lost existing coverage')
    return dict(manifest=doc,checks=checks)


def verify(origin, record):
    subprocess.run(['node','scripts/country-check.cjs',origin,json.dumps(record['checks'])],
                   check=True,timeout=165)


def production():
    result = subprocess.check_output([os.environ['FI_WRANGLER'],'pages','deployment','list',
              '--project-name',PROJECT,'--environment','production','--json'])
    return json.loads(result)[0]['Id']


def publish(code, prior, previous_id, record):
    doc = record['manifest']
    current = remote()
    if current == prior:
        if production()!=previous_id:
            raise RuntimeError('Production changed independently. Check before resuming.')
        subprocess.run([os.environ['FI_WRANGLER'],'pages','deploy',str(SITE),
                        '--project-name',PROJECT,'--branch','main',
                        '--commit-message','Walking-access-'+code],check=True,timeout=1200)
    elif current != doc:
        raise RuntimeError('Unexpected live data. Check before resuming.')
    wait_for_release(prior,doc)
    for attempt in range(3):
        try:
            verify(LIVE,record)
            break
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
            if attempt==2:
                raise
            time.sleep(20)
    record.update(deployment=production(), verified=time.time())
    wait_for_release(prior,doc)
    save(ROOT/(code+'.json'),record)
    print(time.ctime(),'Verified production',code,len(doc['countries']),'of',len(CENTERS))


def ensure_source(part):
    import msvcrt
    # A separate prefetch can run ahead while a country scores. A stopped
    # fetcher releases the lock automatically, even on power loss.
    DATA.mkdir(parents=True,exist_ok=True)
    with (DATA/'fetch.lock').open('a+b') as lock:
        while not source_path(part).exists():
            try:
                msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:
                time.sleep(10)
                continue
            download(part)
            return


def run(deploy, workers):
    n.SITE = SITE
    ARCHIVE.mkdir(exist_ok=True)
    prior = read(BASE/'manifest.json')
    if prior['poi_config_sha256']!=n.POI_HASH or len(prior['states'])!=51:
        raise ValueError('Expected the verified US build')
    marker = ROOT/'base.json'
    if not marker.exists():
        base_id = production() if deploy else None
        if deploy and (not base_id.startswith('4c586f64') or remote()!=prior):
            raise RuntimeError('Unexpected national baseline')
        if not (ROOT/'CY.pending').exists():
            shutil.copytree(BASE,SITE,dirs_exist_ok=True)
        if deploy:
            save(marker,dict(deployment=base_id))
    previous_id = read(marker)['deployment'] if deploy else None
    server = n.ThreadingHTTPServer(('127.0.0.1',0),partial(n.QuietHandler,directory=str(SITE)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    local = f'http://127.0.0.1:{server.server_port}'
    cache = {}
    for code, parts in GROUPS.items():
        receipt = ROOT/(code+'.json')
        if receipt.exists():
            result = read(receipt)
            prior, previous_id = result['manifest'], result['deployment']
            continue
        if (ROOT/'pause').exists():
            print(time.ctime(),'Paused before',code)
            return
        print(time.ctime(),'Starting',code)
        pending = ROOT/(code+'.pending')
        if pending.exists() and (SITE/'manifest.json').exists() and read(SITE/'manifest.json')==read(pending)['manifest']:
            record = read(pending)
            for member in UNITS.get(code,(code,)):
                record['checks'][member] = [sample(record['manifest']['packs'],member,*p)
                                            for p in CENTERS[member]]
        else:
            if shutil.disk_usage(ROOT).free < 25*1024**3:
                raise RuntimeError('Insufficient working space')
            for part in parts:
                ensure_source(part)
                with (ROOT/(part+'.log')).open('ab') as log:
                    subprocess.run([sys.executable,'-u','-m','scripts.country_score',part,str(workers)],
                                   stdout=log, stderr=subprocess.STDOUT,check=True)
            print(time.ctime(),'Staging',code)
            record = stage(prior,code,cache)
            save(pending,record)
        print(time.ctime(),'Local checks',code,record['checks'])
        verify(local,record)
        if not deploy:
            return
        if (ROOT/'pause').exists():
            print(time.ctime(),'Paused before publishing',code)
            return
        publish(code,prior,previous_id,record)
        prior,previous_id = record['manifest'],record['deployment']
    if deploy:
        if remote()!=prior or set(prior['countries'])!=CENTERS.keys():
            raise RuntimeError('Incomplete final manifest')
        subprocess.run(['node','scripts/national-final.cjs'],check=True,timeout=600)
        print(time.ctime(),'International rollout complete')


if __name__=='__main__':
    import msvcrt
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--deploy',action='store_true')
    parser.add_argument('--workers',type=int,default=2)
    args = parser.parse_args()
    ROOT.mkdir(exist_ok=True,parents=True)
    with (ROOT/'run.lock').open('a+b') as lock:
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        run(args.deploy,args.workers)
