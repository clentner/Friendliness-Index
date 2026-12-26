"""Sparse pedestrian graph import and compact national score packs."""
import os, json, math, hashlib, subprocess, sys, gzip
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

def extract(code, source):
    root = DATA/code
    root.mkdir(exist_ok=True)
    marker = root/'done'
    stamp = json.dumps([str(source), POI_HASH])
    if marker.exists():
        if marker.read_text() != stamp:
            raise ValueError("Source or POI policy changed. Use a fresh state build directory.")
        return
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
        lo = np.floor((np.minimum(a[:,1:3],a[:,4:6])-55)/2048).astype(int)
        hi = np.floor((np.maximum(a[:,1:3],a[:,4:6])+55)/2048).astype(int)
        for i in range(1+max(hi[:,0]-lo[:,0])):
            for j in range(1+max(hi[:,1]-lo[:,1])):
                x,y = (lo+[i,j]).T
                valid = (x<=hi[:,0]) & (y<=hi[:,1])
                keys = x*512+y
                for k in np.unique(keys[valid]):
                    with (root/f'{k}.edges').open('ab') as f:
                        a[valid & (keys==k)].tofile(f)
    stream = osmium.FileProcessor(str(source),osmium.osm.NODE | osmium.osm.WAY)
    stream.with_locations('sparse_mem_array').with_filter(osmium.filter.KeyFilter('highway',*CONFIG['allow']))
    for obj in stream:
        tags = dict(obj.tags)
        poi = destination_kind(tags, CONFIG) if permitted(tags) else None
        if obj.is_node():
            if poi and poi != "other":
                sites[f"n{obj.id}"] = (poi, tags.get("name", ""), site_geometry([(obj.location.lon, obj.location.lat)]))
            elif poi:
                places.append((obj.location.lon,obj.location.lat))
            continue
        road = walking(tags) and tags.get('highway') not in ('motorway','motorway_link')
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
    marker.write_text(stamp)

def source(code):
    name = STATES[code][0].lower().replace(' ','-')
    cached = OLD/'data/ma-20261001'/f'{name}-261001.osm.pbf'
    if cached.exists(): return cached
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
from pyproj import Transformer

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

def compute(code,path):
    x,y = divmod(int(path.stem),512)
    origin = np.array([x,y])*2048
    scale = 40075016.69/WORLD*math.cos(math.radians(geographic(*(origin+1024))[1]))
    edges = np.memmap(path,mode='r',dtype='d').reshape(-1,6)
    places = np.load(path.parent/'pois.npy')
    out = np.zeros((2048,2048),'u1')
    boundary = STATES[code][1]
    shapely.prepare(boundary)

    def window(x,y,side,edges):
        corner = origin+[x,y]
        if len(edges)>800000 and side>128:
            half = side//2
            for dx in (0,half):
                for dy in (0,half):
                    low = corner+[dx,dy]-55
                    high = low+half+110
                    mask = np.ones(len(edges),bool)
                    for k in (0,1):
                        a,b = edges[:,k+1],edges[:,k+4]
                        mask &= ((a>=low[k])|(b>=low[k])) & ((a<=high[k])|(b<=high[k]))
                    if mask.any(): window(x+dx,y+dy,half,edges[mask])
            return
        xy,pairs,length = graph(edges,scale)
        xy -= corner
        nearby = places[np.all((places>=corner-50)&(places<=corner+side+50),axis=1)]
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
            out[r+y,c+x] = encode(search(len(xy),pairs,length,pn[good],pd[good]*scale,
                                           nodes[r,c],np.sqrt(dist[r,c])*scale))
    window(0,0,2048,edges)
    return out

def legacy(code):
    run = OLD/f'build/{code.lower()}-run'
    info = json.loads((run/'run.json').read_text())
    provenance = info['provenance']
    if provenance['poi_config_sha256'] != POI_HASH:
        raise ValueError(f'Rebuild {code} regional scores with the current POI policy before packaging')
    marker = DATA/code/'regional-signature'
    signature = info['signature']
    if any((DATA/code).glob('*.gz')) and (not marker.exists() or marker.read_text() != signature):
        raise ValueError(f'Use a fresh {code} pack directory for the rebuilt regional grid')
    marker.write_text(signature)
    site = OLD/'build/ma-ny-continuous-ui300'
    region = next(r for r in json.loads((site/'manifest.json').read_text())['regions'] if r['id']==code.lower())
    grid = region['grid']
    raw = np.memmap(OLD/f'build/{code.lower()}-run/scores.f32','<f4','r',shape=tuple(grid['shape']))
    ox,oy = grid['origin_corner_m']
    transform = Transformer.from_crs(4326,32619,always_xy=True)
    w,s,e,n = region['bbox']
    left,top = np.floor(np.array(project(w,n))/2048).astype(int)
    right,bottom = np.floor(np.array(project(e,s))/2048).astype(int)
    for x in range(left,right+1):
        for y in range(top,bottom+1):
            path = DATA/code/f'{x*512+y}.gz'
            if path.exists(): continue
            out = np.zeros((2048,2048),'u1')
            for r in range(0,2048,256):
                yy,xx = np.mgrid[r:r+256,:2048]
                a,b = transform.transform(*geographic(xx+x*2048+.5,yy+y*2048+.5))
                col,row = np.floor((a-ox)/25).astype(int),np.floor((b-oy)/25).astype(int)
                mask = (row>=0)&(col>=0)&(row<raw.shape[0])&(col<raw.shape[1])
                out[r:r+256][mask] = encode(raw[row[mask],col[mask]])
            save(path,out)
            print(code,x,y,out.max())

def save(path,arr):
    tmp = path.with_suffix('.tmp')
    tmp.write_bytes(gzip.compress(arr.tobytes(),6,mtime=0))
    tmp.replace(path)

def build(code):
    root = DATA/code
    root.mkdir(exist_ok=True)
    if code in ('MA','NY'):
        legacy(code)
        return
    extract(code,source(code))
    for path in sorted(root.glob('*.edges')):
        dest = path.with_suffix('.gz')
        if not dest.exists():
            arr = compute(code,path)
            save(dest,arr)
            print(code,path.stem,arr.max(),dest.stat().st_size)


import shutil


def unpack(path):
    return np.frombuffer(gzip.decompress(path.read_bytes()),'u1').reshape(2048,2048)

def publish_pack(index,key,arr):
    if not arr.any(): return
    blob = gzip.compress(arr.tobytes(),6,mtime=0)
    name = hashlib.sha256(blob).hexdigest()[:24]+'.bin'
    (SITE/'datasets'/name).write_bytes(blob)
    index[key] = name

def stage(code):
    folder = SITE/'datasets'
    folder.mkdir(parents=True,exist_ok=True)
    vendor = SITE/'vendor'
    vendor.mkdir(exist_ok=True)
    for path in (OLD/'build/ma-ny-continuous-ui300/vendor').glob('*'):
        if path.name.lower().startswith('maplibre'): shutil.copy(path,vendor)
    manifest = SITE/'manifest.json'
    doc = json.loads(manifest.read_text()) if manifest.exists() else {'states':{},'packs':{}}
    # Existing packs merge by maximum, so a new metric cannot lower stale scores.
    if doc['states'] and doc.get('poi_config_sha256') != POI_HASH:
        raise ValueError('Use a fresh site directory for changed POI rules')
    doc['poi_config_sha256'] = POI_HASH
    index = doc['packs']
    added = False
    for path in (DATA/code).glob('*.gz'):
        arr = unpack(path)
        if not arr.any(): continue
        x,y = divmod(int(path.stem),512)
        key = f'9/{x}/{y}'
        if key in index: arr = np.maximum(arr,unpack(folder/index[key]))
        publish_pack(index,key,arr)
        added = True
    if not added: raise ValueError('No coverage')
    name,geometry = STATES[code]
    doc['states'][code] = [name,geometry.bounds]
    shapes = shapely.union_all([STATES[c][1] for c in doc['states']])
    border = shapely.set_precision(shapes.simplify(.003),.0001)
    (SITE/'coverage.json').write_text(json.dumps(mapping(border),separators=(',',':')))
    doc['bbox'] = shapes.bounds
    # Preserve the mainland home view. The full tile bounds include both
    # sides of the antimeridian, independently of the state picker views.
    doc['home'] = shapely.total_bounds([STATES[c][1] for c in doc['states']
                                        if c not in ('AK','HI')]).tolist()
    return finish_site(doc)

def finish_site(doc):
    """Also usable on an existing national build without re-scoring states."""
    folder = SITE/'datasets'
    manifest = SITE/'manifest.json'
    index = {key: name for key, name in doc['packs'].items() if key.startswith('9/')}
    build_overviews(index, lambda name: unpack(folder/name),
                    lambda key, grid: publish_pack(index, key, grid))
    doc['packs'] = index
    doc['aggregation'] = 'area-v1'
    doc.pop('cores', None)
    for path in Path('web/national').glob('*'): shutil.copy(path,SITE)
    shutil.copy('web/style.css',SITE)
    shutil.copy('deploy/_headers',SITE)
    tmp = manifest.with_suffix('.tmp')
    tmp.write_text(json.dumps(doc,separators=(',',':')))
    tmp.replace(manifest)
    active = set(doc['packs'].values())
    for path in folder.glob('*.bin'):
        if path.name not in active: path.unlink()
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

if __name__=='__main__':
    if len(sys.argv)==1:
        rollout()
    elif sys.argv[1:] == ['--refresh-viewer']:
        finish_site(json.loads((SITE/'manifest.json').read_text()))
    else:
        raise SystemExit('Usage: python -m scripts.national [--refresh-viewer]')
