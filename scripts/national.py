"""Sparse pedestrian graph import and compact national score packs."""
import os, json, math, hashlib, subprocess, sys, gzip
import shutil
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
import numpy as np
import osmium, shapefile, shapely
from shapely.geometry import shape, mapping
from pyproj import Geod
from pilot.source import walking, permitted
from pilot.sites import destination_kind, resolve_sites, site_geometry
from scripts.overview import build_overviews

OLD = Path(os.environ.get('FI_PREVIOUS','.'))
DATA = Path('data')
SITE = Path('build/us')
WORLD = 2**20  # z12 pixels
CONFIG = json.loads(Path('poi_config.json').read_text())
POI_HASH = hashlib.sha256(Path('poi_config.json').read_bytes()).hexdigest()
STATES = {}
for item in shapefile.Reader('data/states.zip').iterShapeRecords():
    code = item.record.STUSPS
    if int(item.record.STATEFP) < 60:
        STATES[code] = (item.record.NAME, shape(item.shape.__geo_interface__))

def order():
    center = STATES['MA'][1].centroid
    def distance(code):
        p = STATES[code][1].centroid
        return Geod(ellps='WGS84').inv(center.x,center.y,p.x,p.y)[2]
    return sorted(STATES,key=distance)

def project(lon,lat):
    return (lon+180)*WORLD/360, (1-np.arcsinh(np.tan(np.radians(lat)))/np.pi)*WORLD/2

def extract(code, source, *, road_cache=None, halo=55):
    root = DATA/code
    root.mkdir(exist_ok=True)
    marker = root/'done'
    stamp = json.dumps([str(source), POI_HASH] + ([halo] if halo != 55 else []))
    if marker.exists():
        if marker.read_text() != stamp:
            raise ValueError("Source or POI policy changed. Use a fresh state build directory.")
        return
    if road_cache and (road_cache/code).resolve() == root.resolve():
        raise ValueError('Road input and output directories must be separate')
    sites = {}
    for f in root.glob('*.edges'): f.unlink()
    edges, places = [], []
    def flush():
        if not edges: return
        a = np.asarray(edges,dtype='d')
        edges.clear()
        for i in [1,4]:
            a[:,i],a[:,i+1] = project(a[:,i],a[:,i+1])
        # Duplicate segments into every intersected z9 window plus walking halo.
        lo = np.floor((np.minimum(a[:,1:3],a[:,4:6])-halo)/2048).astype(int)
        hi = np.floor((np.maximum(a[:,1:3],a[:,4:6])+halo)/2048).astype(int)
        for i in range(1+max(hi[:,0]-lo[:,0])):
            for j in range(1+max(hi[:,1]-lo[:,1])):
                x,y = (lo+[i,j]).T
                valid = (x<=hi[:,0]) & (y<=hi[:,1])
                keys = x*512+y
                for k in np.unique(keys[valid]):
                    with (root/f'{k}.edges').open('ab') as f:
                        a[valid & (keys==k)].tofile(f)
    keys = list(CONFIG['allow'])
    if road_cache is None:
        keys.append('highway')
    else:
        # Only the network is reusable when the destination policy changes.
        cache = road_cache/code
        previous = (cache/'done').read_text()
        if previous.startswith('['):
            previous = json.loads(previous)[0]
        old_source = road_cache/Path(previous).name
        if not old_source.samefile(source) or not any(cache.glob('*.edges')):
            raise ValueError(f'Missing or inconsistent road cache for {code}')
        for path in cache.glob('*.edges'):
            shutil.copyfile(path, root/path.name)
    stream = osmium.FileProcessor(str(source),osmium.osm.NODE | osmium.osm.WAY)
    stream.with_locations('sparse_file_array').with_filter(osmium.filter.KeyFilter(*keys))
    for obj in stream:
        tags = dict(obj.tags)
        poi = destination_kind(tags, CONFIG) if permitted(tags) else None
        if obj.is_node():
            if poi and poi != "other":
                sites[f"n{obj.id}"] = (poi, tags.get("name", ""), site_geometry([(obj.location.lon, obj.location.lat)]))
            elif poi:
                places.append((obj.location.lon,obj.location.lat))
            continue
        road = road_cache is None and walking(tags) and tags.get('highway') not in ('motorway','motorway_link')
        if not road and not poi: continue
        pts = [(p.ref,p.lon,p.lat) for p in obj.nodes if p.location.valid()]
        if len(pts)!=len(obj.nodes) or not pts: continue
        if poi and poi != "other":
            sites[f"w{obj.id}"] = (poi, tags.get("name", ""), site_geometry([p[1:] for p in pts]))
        elif poi:
            if pts[0]==pts[-1] and len(pts)>1: pts2=pts[:-1]
            else: pts2=pts
            places.append((sum(p[1] for p in pts2)/len(pts2),sum(p[2] for p in pts2)/len(pts2)))
        if road:
            edges.extend(a+b for a,b in zip(pts,pts[1:]) if a[0]!=b[0])
            if len(edges)>150000: flush()
    flush()
    places.extend(xy for _, xy in resolve_sites(sites, CONFIG))
    np.save(root/'pois',np.column_stack(project(*np.asarray(places).reshape(-1, 2).T)))
    print(code,len(places),'destinations',flush=True)
    write_marker(marker, stamp)

def write_marker(path, text):
    tmp = path.with_suffix('.tmp')
    with tmp.open('w') as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)

def source(code):
    name = STATES[code][0].lower().replace(' ','-')
    path = DATA/f'{name}-261224.osm.pbf'
    if not path.exists():
        url = f'https://download.geofabrik.de/north-america/us/{name}/{path.name}'
        subprocess.run(['curl.exe','-fsSL','--retry','4','-o',str(path)+'.part',url],check=True)
        digest = subprocess.check_output(['curl.exe','-fsSL','--retry','4',url+'.md5']).decode().split()[0]
        with open(str(path)+'.part','rb') as f:
            if hashlib.file_digest(f,'md5').hexdigest()!=digest: raise ValueError('PBF checksum')
        Path(str(path)+'.part').replace(path)
    return path


import ctypes
from scipy.spatial import cKDTree

def search(n, pairs, lengths, poi, offsets, query, tails):
    lib = ctypes.CDLL(str(Path('build/routes.dll').resolve()))
    out = np.zeros(len(query))
    arrays = [np.ascontiguousarray(a,dtype=t) for a,t in zip(
        (pairs,lengths,poi,offsets,query,tails,out),('i','d','i','d','i','d','d'))]
    a,b,c,d,e,f,g = (ctypes.c_void_p(v.ctypes.data) for v in arrays)
    if lib.walk(n,len(pairs),a,b,len(poi),c,d,len(query),e,f,g):
        raise MemoryError()
    return out

def graph(edges,scale):
    ids = edges[:,::3].ravel()
    pts = edges.reshape(-1,3)[:,1:]
    _,idx,inv = np.unique(ids,return_index=True,return_inverse=True)
    xy = pts[idx]
    delta = pts[1::2]-pts[::2]
    length = np.hypot(*delta.T)*scale
    count = np.maximum(1,np.ceil(length/20).astype(int))
    base = np.repeat(np.arange(len(count)),count)
    step = np.arange(len(base))-np.repeat(np.cumsum(count)-count,count)
    internal = step>0
    extra = pts[::2][base[internal]]+delta[base[internal]]*(step[internal]/count[base[internal]])[:,None]
    start = np.empty(len(base),dtype='i')
    start[~internal] = inv[::2]
    start[internal] = np.arange(len(extra))+len(xy)
    end = np.roll(start,-1)
    end[np.cumsum(count)-1] = inv[1::2]
    return np.vstack((xy,extra)),np.column_stack((start,end)),(length/count)[base]

def geographic(x,y):
    return x/WORLD*360-180,np.degrees(np.arctan(np.sinh(np.pi*(1-2*y/WORLD))))

def encode(score):
    return np.where(np.isfinite(score),1+np.rint(254*np.minimum(1,np.log1p(score)/np.log(31))),0).astype('u1')

# Preserve the comparison scale used by the overview algorithm. Store the
# actual scores for the last bin, including values rounded up to that bin.
DETAIL_SIZE = 2048**2
PEAK = np.dtype([('index','<u4'), ('score','<f4')])
MAGIC = b'FI01'

def detail_bytes(grid, peaks):
    raw = grid.tobytes()
    return raw + MAGIC + peaks.tobytes() if len(peaks) else raw

@lru_cache(maxsize=4)
def destinations(path):
    places = np.load(path)
    return places, cKDTree(places)

def compute(code,path):
    x,y = divmod(int(path.stem),512)
    origin = np.array([x,y])*2048
    scale = 40075016.69/WORLD*math.cos(math.radians(geographic(*(origin+1024))[1]))
    edges = np.memmap(path,mode='r',dtype='d').reshape(-1,6)
    places, tree = destinations(path.parent/'pois.npy')
    peaks = []
    out = np.zeros((2048,2048),'u1')
    # Keep enough context for 800 m walks at high Mercator latitudes.
    halo = max(55, math.ceil(880/scale))
    boundary = STATES[code][1]
    shapely.prepare(boundary)

    def window(x,y,side,edges):
        corner = origin+[x,y]
        if len(edges)>800000 and side>128:
            half = side//2
            for dx in (0,half):
                for dy in (0,half):
                    low = corner+[dx,dy]-halo
                    high = low+half+2*halo
                    mask = np.ones(len(edges),bool)
                    for k in (0,1):
                        a,b = edges[:,k+1],edges[:,k+4]
                        mask &= ((a>=low[k])|(b>=low[k])) & ((a<=high[k])|(b<=high[k]))
                    if mask.any(): window(x+dx,y+dy,half,edges[mask])
            return
        xy,pairs,length = graph(edges,scale)
        xy -= corner
        indices = tree.query_ball_point(corner+side/2, side/2+max(50,halo-5), p=np.inf, return_sorted=True)
        nearby = places[indices]
        pd,pn = cKDTree(xy).query(nearby-corner,distance_upper_bound=35/scale)
        good = np.isfinite(pd)
        dist = np.full((side,side),np.inf)
        nodes = np.empty(dist.shape,'i')
        xy = np.ascontiguousarray(xy,'d')
        ptr = ctypes.c_void_p
        lib = ctypes.CDLL(str(Path('build/routes.dll').resolve()))
        lib.nearest(len(xy),ptr(xy.ctypes.data),ctypes.c_double(scale),side,
                    ptr(nodes.ctypes.data),ptr(dist.ctypes.data))
        r,c = np.where(np.isfinite(dist))
        inside = shapely.contains_xy(boundary,*geographic(c+corner[0]+.5,r+corner[1]+.5))
        r,c = r[inside],c[inside]
        if len(r):
            scores = search(len(xy),pairs,length,pn[good],pd[good]*scale,
                            nodes[r,c],np.sqrt(dist[r,c])*scale)
            values = encode(scores)
            out[r+y,c+x] = values
            hot = values == 255
            if hot.any():
                part = np.empty(hot.sum(), PEAK)
                part['index'] = (r[hot]+y)*2048+c[hot]+x
                part['score'] = scores[hot]
                peaks.append(part)
    window(0,0,2048,edges)
    return out, np.concatenate(peaks) if peaks else np.empty(0, PEAK)

def save(path,arr,peaks=()):
    tmp = path.with_suffix('.tmp')
    tmp.write_bytes(gzip.compress(detail_bytes(arr,peaks),6,mtime=0))
    tmp.replace(path)

def score_state(code, workers=1):
    root = DATA/code
    if not (root/'done').exists():
        raise ValueError(f'Extract {code} before scoring')
    stamp = root/'scores-version'
    version = 'detail-v2 ' + (root/'done').read_text()
    if (stamp.exists() and stamp.read_text()!=version) or (not stamp.exists() and any(root.glob('*.gz'))):
        raise ValueError(f'Use a fresh {code} directory for uncapped scores')
    if not stamp.exists():
        write_marker(stamp, version)
    def work(path):
        dest = path.with_suffix('.gz')
        if dest.exists():
            return
        grid, peaks = compute(code, path)
        save(dest,grid,peaks)
        print(code,path.stem,grid.max(),len(peaks),dest.stat().st_size,flush=True)
    paths = sorted(root.glob('*.edges'), key=lambda p: -p.stat().st_size)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(work, paths))

def build(code, workers=1, road_cache=None):
    extract(code,source(code),road_cache=road_cache)
    score_state(code,workers)


def unpack(path):
    return read_detail(path)[0]

def read_detail(path):
    raw = gzip.decompress(path.read_bytes())
    grid = np.frombuffer(raw, 'u1', count=DETAIL_SIZE).reshape(2048,2048)
    if len(raw) == DETAIL_SIZE:
        return grid, np.empty(0, PEAK)
    if raw[DETAIL_SIZE:DETAIL_SIZE+4] != MAGIC:
        raise ValueError(f'Invalid detail pack {path}')
    peaks = np.frombuffer(raw, PEAK, offset=DETAIL_SIZE+4)
    if (np.any(peaks['index'] >= DETAIL_SIZE) or not np.all(np.isfinite(peaks['score']))
            or not np.all(grid.ravel()[peaks['index']] == 255)):
        raise ValueError(f'Invalid high scores in {path}')
    return grid, peaks

def merge_peaks(a,b):
    """Keep the true maximum where state masks meet in the last color bin."""
    both = np.concatenate((a,b))
    if not len(both):
        return both
    ordered = np.sort(both, order=['index','score'])
    last = np.r_[ordered['index'][1:] != ordered['index'][:-1], True]
    return ordered[last]

def publish_pack(index,key,arr,peaks=()):
    if not arr.any(): return
    blob = gzip.compress(detail_bytes(arr,peaks),6,mtime=0)
    name = hashlib.sha256(blob).hexdigest()[:24]+'.bin'
    (SITE/'datasets'/name).write_bytes(blob)
    index[key] = name

def stage(code):
    manifest = SITE/'manifest.json'
    doc = json.loads(manifest.read_text()) if manifest.exists() else {'states':{},'packs':{}}
    return stage_states([code],doc)

def stage_states(codes,doc,*,baseline=None):
    """Merge detail grids first, then build the shared overviews once."""
    folder = SITE/'datasets'
    folder.mkdir(parents=True,exist_ok=True)
    vendor = SITE/'vendor'
    vendor.mkdir(exist_ok=True)
    for path in (OLD/'build/ma-ny-continuous-ui300/vendor').glob('*'):
        if path.name.lower().startswith('maplibre'): shutil.copy(path,vendor)
    if not (vendor/'maplibre-gl.js').exists():
        package = Path('node_modules/maplibre-gl')
        for name in ('maplibre-gl.js','maplibre-gl.css'):
            shutil.copy(package/'dist'/name,vendor)
        shutil.copy(package/'LICENSE.txt',vendor/'MAPLIBRE-LICENSE.txt')
    # Existing packs merge by maximum, so a new metric cannot lower stale scores.
    if doc['states'] and doc.get('poi_config_sha256') != POI_HASH:
        raise ValueError('Use a fresh site directory for changed POI rules')
    inputs = baseline or DATA
    doc['poi_config_sha256'] = None if baseline else POI_HASH
    doc['highScores'] = doc.get('highScores', not doc['states']) and all(
        (inputs/code/'scores-version').exists() for code in codes)
    index = doc['packs']
    for code in codes:
        added = False
        for path in sorted((inputs/code).glob('*.gz')):
            arr, peaks = read_detail(path)
            if not arr.any(): continue
            x,y = divmod(int(path.stem),512)
            key = f'9/{x}/{y}'
            if key in index:
                previous, old_peaks = read_detail(folder/index[key])
                arr = np.maximum(arr,previous)
                peaks = merge_peaks(peaks,old_peaks)
                publish_pack(index,key,arr,peaks)
            else:
                # State outputs are already compressed in the final pack format.
                blob = path.read_bytes()
                name = hashlib.sha256(blob).hexdigest()[:24]+'.bin'
                (folder/name).write_bytes(blob)
                index[key] = name
            added = True
        if not added: raise ValueError(f'No coverage for {code}')
        name,geometry = STATES[code]
        doc['states'][code] = [name,geometry.bounds]
    shapes = shapely.union_all([STATES[c][1] for c in doc['states']])
    border = shapely.set_precision(shapes.simplify(.003),.0001)
    (SITE/'coverage.json').write_text(json.dumps(mapping(border),separators=(',',':')))
    doc['bbox'] = shapes.bounds
    # Preserve the mainland home view. The full tile bounds include both
    # sides of the antimeridian, independently of the state picker views.
    mainland = [STATES[c][1] for c in doc['states'] if c not in ('AK','HI')]
    doc['home'] = shapely.total_bounds(mainland).tolist() if mainland else doc['bbox']
    return finish_site(doc)

def finish_site(doc, *, cache=None, archive=None):
    """Also usable on an existing national build without re-scoring states."""
    folder = SITE/'datasets'
    manifest = SITE/'manifest.json'
    index = {key: name for key, name in doc['packs'].items() if key.startswith('9/')}
    if cache is not None:
        # Only keep overview packs that still have detail underneath them.
        for key in list(index):
            _, x, y = map(int, key.split('/'))
            for z in (6, 3):
                parent = f'{z}/{x >> (9-z)}/{y >> (9-z)}'
                if parent in doc['packs']:
                    index[parent] = doc['packs'][parent]
                else:
                    cache.pop(parent, None)
    build_overviews(index, lambda name: unpack(folder/name),
                    lambda key, grid: publish_pack(index, key, grid), cache)
    doc['packs'] = index
    doc['aggregation'] = 'area-v1'
    doc.pop('cores', None)
    for path in Path('web/national').glob('*'): shutil.copy(path,SITE)
    shutil.copy('web/style.css',SITE)
    shutil.copy('deploy/_headers',SITE)
    write_marker(manifest, json.dumps(doc,separators=(',',':')))
    active = set(doc['packs'].values())
    for path in folder.glob('*.bin'):
        if path.name not in active:
            if archive is None:
                path.unlink()
            else:
                path.replace(archive/path.name)
    for path in folder.glob('cores-*.json'):
        path.unlink()
    sizes = [f.stat().st_size for f in SITE.rglob('*') if f.is_file()]
    print(len(sizes),'files',sum(sizes),'bytes',max(sizes),'largest')
    if len(sizes)>=18000 or max(sizes)>=22*1024**2:
        raise RuntimeError('Approaching Pages Free limits. Deployment paused.')
    return doc




import time
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass

def sample(code):
    peak = 0
    for path in (DATA/code).glob('*.gz'):
        grid = unpack(path)
        if grid.max()>peak:
            peak = grid.max()
            x,y = divmod(int(path.stem),512)
            r,c = np.unravel_index(grid.argmax(),grid.shape)
            point = geographic(x*2048+c+.5,y*2048+r+.5)
    if peak<5: raise ValueError('No plausible scores')
    return [str(float(v)) for v in point]

def verify(origin,code):
    subprocess.run(['node','scripts/national-qa.cjs',origin,code,*sample(code)],check=True,timeout=120)

def rollout():
    receipt = Path('build/releases.jsonl')
    released = [json.loads(s)['code'] for s in receipt.read_text().splitlines()] if receipt.exists() else []
    if released and json.loads((SITE/'manifest.json').read_text()).get('poi_config_sha256') != POI_HASH:
        raise ValueError('Use a fresh release history and site for changed POI rules')
    queue = [c for c in order() if c not in ('MA','NY')]
    if released!=queue[:len(released)]: raise RuntimeError('Inconsistent deployment history')
    server = ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=str(SITE)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    local = f'http://127.0.0.1:{server.server_port}'
    if not released:
        for code in ['MA','NY']:
            build(code)
            stage(code)
    for code in queue[len(released):]:
        print(time.ctime(),'Starting',code)
        if shutil.disk_usage('.').free<25*1024**3: raise RuntimeError('Low local space')
        build(code)
        doc = stage(code)
        if set(doc['states'])!=set(['MA','NY',*released,code]):
            raise RuntimeError('Unexpected state set')
        if not released:
            for existing in ('MA','NY'): verify(local,existing)
        verify(local,code)
        if not os.environ.get('FI_WRANGLER'): return
        live = 'https://maps.chrislentner.com'
        def remote():
            return json.loads(subprocess.check_output(['curl.exe','-fsSL','--retry','3',live+'/manifest.json?v='+str(time.time_ns())]))
        prior = remote()
        if prior != json.loads((SITE/'manifest.json').read_text()) and not (prior.get('dataset')=='ead61093d03122c6' and not released) and set(prior.get('states',{}))!=set(['MA','NY',*released]):
            raise RuntimeError('Production changed, review before deploying')
        subprocess.run([os.environ['FI_WRANGLER'],'pages','deploy',str(SITE),
                        '--project-name','friendliness-index','--branch','main',
                        '--commit-message','Walking-access-'+code],check=True,timeout=600)
        for attempt in range(36):
            time.sleep(5)
            if remote()==json.loads((SITE/'manifest.json').read_text()): break
        else: raise RuntimeError('Production manifest did not converge')
        for attempt in range(3):
            try:
                verify(live,code)
                break
            except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
                if attempt==2: raise
                time.sleep(15)
        files = [p for p in SITE.rglob('*') if p.is_file()]
        record = dict(code=code,verified=time.time(),files=len(files),bytes=sum(p.stat().st_size for p in files),
                      largest=max(p.stat().st_size for p in files))
        with receipt.open('a') as file: print(json.dumps(record),file=file)
        print('Verified production',record)
        released.append(code)

def preview(argv):
    """Produce an isolated local state comparison without a deployment step."""
    import argparse
    global SITE
    parser = argparse.ArgumentParser(description=preview.__doc__)
    parser.add_argument('codes', nargs='+', choices=sorted(STATES))
    parser.add_argument('--workers', type=int, default=2)
    parser.add_argument('--reuse-roads', type=Path, help='Unchanged highway cache from the same PBFs')
    parser.add_argument('--compare-with', type=Path, help='Prior state grids to show alongside the new map')
    args = parser.parse_args(argv)
    codes = list(dict.fromkeys(args.codes))
    previous_site = SITE
    try:
        SITE = Path('build/states')
        for code in codes:
            cache = args.reuse_roads
            if cache and not (cache/code/'done').exists():
                cache = None
            build(code, args.workers, cache)
        # Starting with an empty index allows outdated scores to decrease.
        stage_states(codes, {'states':{}, 'packs':{}})
        if args.compare_with:
            SITE = Path('build/states-before')
            stage_states(codes, {'states':{}, 'packs':{}}, baseline=args.compare_with)
            shutil.copy(Path(__file__).with_name('state-compare.html'), SITE.parent)
    finally:
        SITE = previous_site

if __name__=='__main__':
    if len(sys.argv)==1:
        rollout()
    elif sys.argv[1:] == ['--refresh-viewer']:
        finish_site(json.loads((SITE/'manifest.json').read_text()))
    elif sys.argv[1] == '--preview':
        preview(sys.argv[2:])
    else:
        raise SystemExit('Usage: python -m scripts.national [--refresh-viewer | --preview STATE ...]')
