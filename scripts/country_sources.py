"""Checkpointed, checksum-verified Geofabrik extracts for the map expansion."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import time

DATE = '261224'
DATA = Path('data/international')
SOURCES = dict(CY='cyprus', AD='andorra', MC='monaco', LI='liechtenstein',
               LU='luxembourg', TR='turkey', MX='north-america/mexico',
               PT='portugal', IE='ireland-and-northern-ireland',
               CH='switzerland', BE='belgium', AT='austria', NL='netherlands',
               ES='spain', IC='africa/canary-islands', IT='italy',
               GB='united-kingdom', JP='asia/japan', DE='germany',
               FR='france', CA='north-america/canada',
               PR='north-america/us/puerto-rico')


def download(code):
    DATA.mkdir(exist_ok=True,parents=True)
    name = SOURCES[code]
    if '/' not in name:
        name = 'europe/'+name
    path = DATA/(name.split('/')[-1]+'-'+DATE+'.osm.pbf')
    if path.exists():
        return path
    if shutil.disk_usage(DATA).free < 35*1024**3:
        raise RuntimeError('Insufficient working space')
    url = f'https://download.geofabrik.de/{name}/{path.name}'
    partial = path.with_suffix('.part')
    flags = ['curl.exe','-fsSL','--retry','5','--connect-timeout','30',
             '--speed-time','90','--speed-limit','1024']
    expected = subprocess.check_output([*flags, url+'.md5']).decode().split()[0]
    print(time.ctime(), 'Download',code,url,flush=True)
    subprocess.run([*flags,'-C','-','-o',str(partial),url],check=True)
    with partial.open('rb') as f:
        if hashlib.file_digest(f,'md5').hexdigest()!=expected:
            raise ValueError('Bad download checksum: '+str(partial))
    partial.replace(path)
    print(time.ctime(),code,path.stat().st_size,'verified',flush=True)
    return path


if __name__ == '__main__':
    import msvcrt
    DATA.mkdir(exist_ok=True,parents=True)
    with (DATA/'fetch.lock').open('a+b') as lock:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        for code in SOURCES:
            download(code)
