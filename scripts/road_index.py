"""Read only BRouter RD5 indexes. Cache the 1/32-degree payload lengths."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import threading
import time

import numpy as np
import requests

URL = 'https://brouter.de/brouter/segments4/'
LOCAL = threading.local()


def fetch(name, spans=()):
    if not hasattr(LOCAL, 'session'):
        LOCAL.session = requests.Session()
    headers = {'Accept-Encoding': 'identity'}
    if spans:
        headers['Range'] = 'bytes=' + ','.join(f'{a}-{b-1}' for a,b in spans)
    with LOCAL.session.get(URL+name, headers=headers, stream=True, timeout=30) as r:
        r.raise_for_status()
        if not spans:
            return r.content
        if r.status_code != 206:
            raise ValueError('Server did not honor byte ranges')
        if len(spans) == 1:
            return [r.content]
        # Slice by length, not by a delimiter that may occur in binary data.
        data = r.content
        parts, pos = [], 0
        for start, stop in spans:
            end = data.index(b'\r\n\r\n', pos)
            if f'bytes {start}-{stop-1}/'.encode() not in data[pos:end]:
                raise ValueError('Unexpected range')
            pos = end+4
            parts.append(data[pos:pos+stop-start])
            pos += stop-start
        return parts


def read_index(name, length):
    # PhysicalFile.java: 25 longitude-major big-endian offsets, high 16 bits
    # reserved. Each populated degree starts with 32² latitude-major offsets.
    small = length < 112000
    raw = fetch(name) if small else fetch(name, [(0, 200)])[0]
    ends = (np.frombuffer(raw, '>u8', 25) % 2**48).astype(int)
    if ends[-1]+113 != length or np.any(np.diff(ends, prepend=200)<0):
        raise ValueError(f'Index changed or unexpected format in {name}')
    spans = [(a, a+4096) for a,b in zip([200, *ends], ends) if b>a]
    parts = iter([raw[a:b] for a,b in spans] if small else fetch(name, spans))
    counts = np.zeros((5,5,32,32),'i')
    for i,(a,b) in enumerate(zip([200, *ends], ends)):
        if b==a:
            continue
        positions = np.frombuffer(next(parts), '>i4', 1024)
        sizes = np.diff(positions, prepend=4096)
        if positions[-1] != b-a or sizes.min()<0:
            raise ValueError(f'Unexpected sub-index in {name}')
        counts[i//5,i%5] = sizes.reshape(32,32)
    return counts.transpose(1,2,0,3).reshape(160,160)


def collect(folder):
    folder.mkdir(exist_ok=True,parents=True)
    listing = folder/'segments.html'
    if not listing.exists():
        listing.write_bytes(fetch(''))
    files = re.findall(r'href="([WE]\d+_[NS]\d+\.rd5)".*?\s(\d+)\s*$',
                       listing.read_text(), re.M)
    if not files:
        raise ValueError('No RD5 indexes')
    def work(item):
        name, size = item
        out = folder/(name+'.npz')
        if out.exists():
            return
        for i in range(3):
            try:
                a = read_index(name,int(size))
                tmp = out.with_suffix('.part')
                with tmp.open('wb') as f:
                    np.savez_compressed(f, counts=a)
                tmp.replace(out)
                return
            except (ValueError, requests.RequestException) as e:
                if i==2: print('Failed',name,e,flush=True)
                else: time.sleep(3*(i+1))
    with ThreadPoolExecutor(max_workers=3) as pool:
        for i,_ in enumerate(pool.map(work,files),1):
            if i%100==0 or i==len(files): print(i,'/',len(files),flush=True)
    paths = [folder/(n+'.npz') for n,_ in files]
    if not all(p.exists() for p in paths):
        raise RuntimeError('Incomplete routing index cache')
    return paths


if __name__=='__main__':
    collect(Path('build/sizing/router'))
