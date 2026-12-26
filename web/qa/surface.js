// Use the archived tile workers for both the colors and the score readout.
const viewers = new Map();
const manifests = new Map();
let sequence = 0;
function manifestFor(name) {
  const url = name === 'live' ? '/manifest.json' : name + '.json';
  if (!manifests.has(url)) manifests.set(url, fetch(url, {cache:'no-store'}).then(r => {
    if (!r.ok) throw Error('Score index unavailable');
    return r.json();
  }).catch(error => {
    manifests.delete(url);
    throw error;
  }));
  return manifests.get(url);
}

maplibregl.addProtocol('lab', async ({url}, {signal}) => {
  const [, , key, z, x, y] = url.split('/');
  const viewer = viewers.get(key);
  if (!viewer) throw new DOMException('Closed view', 'AbortError');
  const {buffer} = await viewer.request(+z, x*256, y*256, false, signal);
  return {data:new Uint8Array(buffer)};
});

export class Surface {
  constructor(container, mode, position, onError) {
    this.mode = mode;
    this.key = String(++sequence);
    viewers.set(this.key, this);
    this.legacy = mode === 'original';
    this.document = manifestFor(['original','metro','ny','live'].includes(mode) ? mode : 'iowa');
    this.pending = new Map();
    this.blocks = ['tiny','blocks','broad'].includes(mode);
    const workerURL = new URL('worker.js'+new URL(import.meta.url).search,import.meta.url);
    workerURL.searchParams.set('mode',mode);
    this.worker = new Worker(mode === 'live' ? '/tiles.js?v=11' : workerURL);
    this.worker.onmessage = ({data}) => {
      const item = this.pending.get(data.id);
      if (!item) return;
      item.cleanup();
      if (data.error) item.reject(Error(data.error));
      else item.resolve(data);
    };
    this.worker.onerror = () => {
      this.rejectAll(Error('Score worker failed'));
      onError('Score layer failed');
    };
    const streets = mode === 'streets';
    const base = {type:'raster',tiles:['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],tileSize:256,maxzoom:19};
    const layers = [
      {id:'background',type:'background',paint:{'background-color':'#e9efed'}},
      {id:'base',type:'raster',source:'base',paint:{
        'raster-saturation':streets ? -.45 : -.8, 'raster-opacity':streets ? 1 : .82,
        'raster-contrast':streets ? .12 : 0}}
    ];
    if (mode === 'wash' || mode === 'live' || this.blocks) layers.push({id:'wash',type:'background',
      paint:{'background-color':'#223e5c','background-opacity':['interpolate',['linear'],['zoom'],7,.62,11,.46,13,.34]}});
    this.map = new maplibregl.Map({
      container, ...position, minZoom:1, maxZoom:18, maxTileCacheSize:40,
      style:{version:8,sources:{base},layers}, dragRotate:false, touchPitch:false,
      pitchWithRotate:false, maxPitch:0, attributionControl:false, keyboard:false
    });
    this.map.touchZoomRotate.disableRotation();
    this.map.on('error', e => {
      if (e.error?.name === 'AbortError') return;
      console.warn(e.error);
      onError(e.sourceId === 'base' ? 'Street tiles unavailable' : 'Map tiles unavailable');
    });
    this.ready = Promise.all([this.document, this.map.once('style.load')]).then(([doc]) => {
      if (!viewers.has(this.key)) return;
      this.doc = doc;
      if (mode !== 'base') this.addSurface();
      this.map.addSource('border',{type:'geojson',data:'/coverage.json'});
      this.map.addLayer({id:'border',type:'line',source:'border',paint:{
        'line-color':'#31584b','line-width':1,'line-dasharray':[3,3],
        'line-opacity':this.legacy?1:['interpolate',['linear'],['zoom'],4,.4,8,1]}});
    });
  }

  addSurface() {
    const tiles = ['lab://'+this.key+'/{z}/{x}/{y}'];
    const bounds = this.doc.bbox;
    if (this.legacy) {
      this.map.addSource('walk',{type:'raster',tiles,minzoom:1,maxzoom:12,bounds,tileSize:256});
      this.map.addLayer({id:'walk',type:'raster',source:'walk',paint:{
        'raster-opacity':.84,'raster-fade-duration':100,'raster-resampling':'nearest'}});
      return;
    }
    for (let z=2; z<=12; z++) {
      const id = 'walk-'+z;
      this.map.addSource(id,{type:'raster',tiles,minzoom:z,maxzoom:z,bounds,tileSize:128});
      const stops = [z-2,0,z-1,.84];
      if (z<12) stops.push(z-.5,.65,z-.25,.45,z-.1,.23,z,0);
      this.map.addLayer({id,type:'raster',source:id,minzoom:z-2,maxzoom:z===12?24:z,
        paint:{'raster-opacity':['interpolate',['linear'],['zoom'],...stops],
          'raster-fade-duration':0,'raster-resampling':'nearest'}});
    }
    if (this.mode === 'streets') this.map.addLayer({id:'labels',type:'raster',source:'base',
      paint:{'raster-saturation':-.65,'raster-contrast':.2,'raster-opacity':.21}});
  }

  request(z, x, y, point, signal) {
    const level = 3*Math.floor((z-1)/3), step = 2**(level+3-z);
    const px = Math.floor(x)*step, py = Math.floor(y)*step;
    const name = this.doc.packs[[level,Math.floor(px/2048),Math.floor(py/2048)].join('/')];
    const id = ++sequence;
    return new Promise((resolve,reject) => {
      signal?.throwIfAborted();
      const cancel = () => {
        cleanup();
        this.worker.postMessage({id,cancel:true});
        reject(signal.reason);
      };
      const cleanup = () => {
        this.pending.delete(id);
        signal?.removeEventListener('abort', cancel);
      };
      this.pending.set(id,{resolve,reject,cleanup});
      signal?.addEventListener('abort',cancel,{once:true});
      const data={id,z,name,x:px%2048,y:py%2048,point,step};
      if (this.blocks && z>9 && !point) {
        data.worldY=py;
        data.near=Array.from({length:9},(_,k)=>this.doc.packs[
          [9,Math.floor(px/2048)+k%3-1,Math.floor(py/2048)+Math.floor(k/3)-1].join('/')]);
      }
      this.worker.postMessage(data);
    });
  }

  async read(point) {
    await this.ready;
    if (!viewers.has(this.key)) return '';
    const {x,y} = maplibregl.MercatorCoordinate.fromLngLat(point.wrap());
    const {value,score} = await this.request(12,x*2**20,y*2**20,true);
    if (!value) return 'No sample';
    if (value === 255 && score === undefined) return '30+';
    return (score ?? Math.expm1((value-1)*Math.log(31)/254)).toFixed(2);
  }

  rejectAll(error) {
    for (const item of this.pending.values()) {
      item.cleanup();
      item.reject(error);
    }
  }

  close() {
    viewers.delete(this.key);
    this.map.remove();
    this.rejectAll(new DOMException('Closed view','AbortError'));
    this.worker.terminate();
  }
}
