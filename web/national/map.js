const $=id=>document.getElementById(id);
function report(message){
  $('status').className='map-error';
  $('status').textContent=message;
}
const offline=new URLSearchParams(location.search).has('offline');
const manifest=await fetch('manifest.json',{cache:'no-store'}).then(r=>r.json()).catch(e=>{
  report('Map unavailable. Please reload.');throw e;
});
if(manifest.aggregation!=='area-v1'){
  report('Map data needs updating. Please reload.');
  throw Error('Expected area-v1 score packs');
}
const worker=new Worker('worker.js?v=1');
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
  const px=Math.floor(x)*step,py=Math.floor(y)*step;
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
    const data={id,name,z,x:px%2048,y:py%2048,step,point};
    if(name && z>9 && !point){
      // Keep enclosed gaps continuous across the edges of score packs.
      data.worldY=py;
      data.near=Array.from({length:9},(_,k)=>manifest.packs[
        [9,Math.floor(px/2048)+k%3-1,Math.floor(py/2048)+Math.floor(k/3)-1].join('/')]);
    }
    worker.postMessage(data);
  });
}
maplibregl.addProtocol('walk',async ({url},{signal})=>{
  const [z,x,y]=url.split('/').slice(-3).map(Number);
  const {buffer}=await request(z,x*256,y*256,false,signal);
  return {data:new Uint8Array(buffer)};
});
async function block(lon,lat){
  const x=((lon+180)%360+360)%360/360*2**20;
  const y=(1-Math.asinh(Math.tan(lat*Math.PI/180))/Math.PI)*2**19;
  const {value,score}=await request(12,x,y,true);
  // A shared border pack can contain both old capped and new exact samples.
  return {capped:value===255 && score===undefined,
          score:score ?? (value ? Math.expm1((value-1)*Math.log(31)/254) : null)};
}
async function score(lon,lat){
  return (await block(lon,lat)).score;
}
const sources=offline?{}:{base:{type:'raster',tiles:['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],tileSize:256,maxzoom:19}};
const layers=[{id:'background',type:'background',paint:{'background-color':'#e9efed'}}];
if(!offline) layers.push({id:'base',type:'raster',source:'base',paint:{'raster-saturation':-.8,'raster-opacity':.82}});
layers.push({id:'walk-wash',type:'background',paint:{
  'background-color':'#223e5c',
  'background-opacity':['interpolate',['linear'],['zoom'],7,.62,11,.46,13,.34]}});
// Frame the Aleutians across 180 degrees and Hawaii's main islands.
const views={AK:[-188,51,-129,71.5],HI:[-160.35,18.9,-154.7,22.35]};
const home=manifest.home||manifest.bbox;
const padding={top:75,left:20,bottom:90,right:48};
const map=new maplibregl.Map({container:'map',style:{version:8,sources,layers},
  bounds:home,fitBoundsOptions:{padding},maxZoom:18,minZoom:1,
  renderWorldCopies:true,maxTileCacheSize:64});
map.addControl(new maplibregl.NavigationControl({showCompass:false}));
map.on('error',e=>{console.error(e.error);report('Some tiles could not load. Please reload.');});

// A 256 px tile at z is native at camera zoom z-1. Draw the two adjacent
// resolutions throughout a fractional zoom, even when the camera is still.
const scoreLayers=['walk-wash'];
function addSurface(){
  for(let z=2;z<=12;z++){
    const id='walk-'+z;
    scoreLayers.push(id);
    map.addSource(id,{type:'raster',tiles:['walk://scores/{z}/{x}/{y}'],
      minzoom:z,maxzoom:z,bounds:manifest.bbox,tileSize:128});
    // Compensate the lower layer for the incoming layer's alpha. Otherwise
    // overlapping translucent rasters dim at the midpoint of every zoom.
    const stops=[z-2,0,z-1,.84];
    if(z<12)stops.push(z-.5,.65,z-.25,.45,z-.1,.23,z,0);
    map.addLayer({id,type:'raster',source:id,minzoom:z-2,maxzoom:z===12?24:z,
      paint:{'raster-opacity':['interpolate',['linear'],['zoom'],...stops],
        'raster-fade-duration':0,'raster-resampling':'nearest'}});
  }
}

async function areaAccess({lng,lat},zoom){
  const x=((lng+180)%360+360)%360/360;
  const y=(1-Math.asinh(Math.tan(lat*Math.PI/180))/Math.PI)/2;
  const z=Math.floor(zoom)+1, fraction=zoom+1-z;
  const read=async level=>{
    const size=256*2**level;
    return (await request(level,x*size,y*size,true)).value;
  };
  const [a,b]=await Promise.all([read(z),fraction?read(z+1):0]);
  if(!a && !b)return null;
  const v=a && b?a+(b-a)*fraction:a||b;
  return Math.round(100*(v-1)/254);
}

map.on('load',()=>{
  addSurface();
  map.addSource('border',{type:'geojson',data:'coverage.json',
    attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors · <a href="https://opendatacommons.org/licenses/odbl/">ODbL</a>'});
  map.addLayer({id:'border',type:'line',source:'border',paint:{
    'line-color':'#31584b','line-width':1,'line-dasharray':[3,3],
    'line-opacity':['interpolate',['linear'],['zoom'],4,.4,8,1]}});

  const select=$('state');
  if(manifest.highScores)$('limits').textContent='At street level, red deepens through 40, turns magenta at 50 and fades to pale pink at 100. Tap a block to see its score, even above 100.';
  if(manifest.refreshed && manifest.refreshed.length<Object.keys(manifest.states).length)
    $('limits').textContent+=' During the update, older blocks still show 30+ at their upper limit.';
  if(Object.keys(manifest.states).length<48)select.options[0].textContent='All states';
  for(const [code,[name]] of Object.entries(manifest.states).sort((a,b)=>a[1][0].localeCompare(b[1][0])))
    select.add(new Option(name,code));
  const fit=()=>map.fitBounds(views[select.value]||manifest.states[select.value]?.[1]||home,{padding,duration:400});
  select.onchange=fit;
  $('home').onclick=()=>{select.value='';fit();};
  let popup;
  $('overlay').onchange=e=>{
    popup?.remove();
    const visibility=e.target.checked?'visible':'none';
    for(const id of scoreLayers)map.setLayoutProperty(id,'visibility',visibility);
  };
  function updateKey(){
    const zoom=map.getZoom();
    const tail=zoom<=8?'#f7271d 81%,#f0062c 90%,#ff00ad':
      manifest.highScores?'#f7271d 78%,#f0062c 84%,#ff00ad 92%,#ffbddc':'#f7271d';
    $('key').style.setProperty('--tail',tail);
    const label=zoom<5?'Metro access':zoom<8?'Neighborhood access':zoom<11?'Local access':'Walking score';
    if($('measure').textContent!==label)$('measure').textContent=label;
  }
  updateKey();
  map.on('zoom',updateKey);
  map.on('zoomstart',()=>popup?.remove());
  map.on('click',async ({lngLat})=>{
    popup?.remove();
    if(!$('overlay').checked)return;
    const zoom=map.getZoom();
    const label=document.createElement('div');
    label.textContent='Checking access…';
    popup=new maplibregl.Popup().setLngLat(lngLat).setDOMContent(label).addTo(map);
    try {
      if(zoom<11){
        const value=await areaAccess(lngLat,zoom);
        label.textContent=value===null?'No walking data here':$('measure').textContent+' ≈ '+value+'/100';
        const button=document.createElement('button');
        button.textContent=zoom<8?'Zoom closer':'Explore blocks';
        button.onclick=()=>map.easeTo({center:lngLat,zoom:zoom<8?zoom+3:13,duration:550});
        label.append(button);
      }else{
        const {score:v,capped}=await block(lngLat.lng,lngLat.lat);
        label.textContent=v===null?'No walking score here':('Walking score ≈ '+(capped?'30+':v.toFixed(2)));
      }
    } catch { label.textContent='Score unavailable. Tap to retry.'; }
  });
  if(offline) window.qa={map,score,manifest,areaAccess};
});
