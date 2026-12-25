const $=id=>document.getElementById(id);
function report(message){
  $('status').className='map-error';
  $('status').textContent=message;
}
const offline=new URLSearchParams(location.search).has('offline');
const manifest=await fetch('manifest.json',{cache:'no-store'}).then(r=>r.json()).catch(e=>{
  report('Map unavailable. Please reload.');throw e;
});
const worker=new Worker('tiles.js?v=2');
const requests=new Map();
let sequence=0;
worker.onmessage=({data})=>{
  const request=requests.get(data.id);
  if(!request)return;
  requests.delete(data.id);
  request.cleanup();
  if(data.error)request.reject(Error(data.error));
  else request.resolve(data);
};
worker.onerror=()=>report('Unable to load scores. Please reload.');
function request(z,x,y,point,signal){
  const level=3*Math.floor((z-1)/3), step=2**(level+3-z);
  const px=Math.floor(x*step),py=Math.floor(y*step);
  const name=manifest.packs[[level,Math.floor(px/2048),Math.floor(py/2048)].join('/')];
  const id=++sequence;
  return new Promise((resolve,reject)=>{
    signal?.throwIfAborted();
    const cancel=()=>{
      requests.delete(id);
      worker.postMessage({id,cancel:true});
      reject(signal.reason);
    };
    signal?.addEventListener('abort',cancel,{once:true});
    requests.set(id,{resolve,reject,cleanup:()=>signal?.removeEventListener('abort',cancel)});
    worker.postMessage({id,name,x:px%2048,y:py%2048,step,point});
  });
}
maplibregl.addProtocol('walk',async ({url},{signal})=>{
  const [z,x,y]=url.split('/').slice(-3).map(Number);
  const {buffer}=await request(z,x*256,y*256,false,signal);
  return {data:new Uint8Array(buffer)};
});
async function score(lon,lat){
  const x=((lon+180)%360+360)%360/360*2**20;
  const y=(1-Math.asinh(Math.tan(lat*Math.PI/180))/Math.PI)*2**19;
  const {value}=await request(12,x,y,true);
  return value ? Math.expm1((value-1)*Math.log(31)/254) : null;
}
const sources=offline?{}:{base:{type:'raster',tiles:['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],tileSize:256,maxzoom:19}};
const layers=[{id:'background',type:'background',paint:{'background-color':'#e9efed'}}];
if(!offline) layers.push({id:'base',type:'raster',source:'base',paint:{'raster-saturation':-.8,'raster-opacity':.82}});
// Frame the Aleutians across 180 degrees and Hawaii's main islands.
const views={AK:[-188,51,-129,71.5],HI:[-160.35,18.9,-154.7,22.35]};
const home=manifest.home||manifest.bbox;
const padding={top:75,left:20,bottom:90,right:48};
const map=new maplibregl.Map({container:'map',style:{version:8,sources,layers},
  bounds:home,fitBoundsOptions:{padding},maxZoom:18,minZoom:1,
  renderWorldCopies:true,maxTileCacheSize:64});
map.addControl(new maplibregl.NavigationControl({showCompass:false}));
map.on('error',e=>{console.error(e.error);report('Some tiles could not load. Please reload.');});
map.on('load',()=>{
  map.addSource('walk',{type:'raster',tiles:['walk://scores/{z}/{x}/{y}'],
    minzoom:1,maxzoom:12,bounds:manifest.bbox,tileSize:256,
    attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors · <a href="https://opendatacommons.org/licenses/odbl/">ODbL</a>'});
  map.addLayer({id:'walk',type:'raster',source:'walk',paint:{'raster-opacity':.84,'raster-fade-duration':100,'raster-resampling':'nearest'}});
  map.addSource('border',{type:'geojson',data:'coverage.json'});
  map.addLayer({id:'border',type:'line',source:'border',paint:{'line-color':'#31584b','line-width':1,'line-dasharray':[3,3]}});
  const select=$('state');
  for(const [code,[name]] of Object.entries(manifest.states).sort((a,b)=>a[1][0].localeCompare(b[1][0])))
    select.add(new Option(name,code));
  const fit=()=>map.fitBounds(views[select.value]||manifest.states[select.value]?.[1]||home,{padding,duration:400});
  select.onchange=fit;
  $('home').onclick=()=>{select.value='';fit();};
  $('overlay').onchange=e=>map.setLayoutProperty('walk','visibility',e.target.checked?'visible':'none');
  let popup;
  map.on('click',async ({lngLat})=>{
    popup?.remove();
    const label=document.createElement('span');
    label.textContent='Checking access…';
    popup=new maplibregl.Popup().setLngLat(lngLat).setDOMContent(label).addTo(map);
    try {
      const v=await score(lngLat.lng,lngLat.lat);
      label.textContent=v===null?'No walking score here':('Walking score ≈ '+(v>=29.99?'30+':v.toFixed(2)));
    } catch { label.textContent='Score unavailable. Tap to retry.'; }
  });
  if(offline) window.qa={map,score,manifest};
});
