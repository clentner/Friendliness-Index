const $=id=>document.getElementById(id);
function report(message){
  $('status').className='map-error';
  $('status').textContent=message;
}
const offline=new URLSearchParams(location.search).has('offline');
const manifest=await fetch('manifest.json',{cache:'no-store'}).then(r=>r.json()).catch(e=>{
  report('Map unavailable. Please reload.');throw e;
});
// Older builds can still display the original score raster.
const cores=manifest.cores && await fetch('datasets/'+manifest.cores)
  .then(async r=>{
    if(!r.ok)throw Error('Missing city cores');
    const rows=await r.json();
    if(!Array.isArray(rows))throw Error('Invalid city cores');
    return rows.length?rows:null;
  }).catch(()=>{report('City comparisons unavailable. Please reload.');});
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
  const x=(lon+180)/360*2**20;
  const y=(1-Math.asinh(Math.tan(lat*Math.PI/180))/Math.PI)*2**19;
  const {value}=await request(12,x,y,true);
  return value ? Math.expm1((value-1)*Math.log(31)/254) : null;
}
const sources=offline?{}:{base:{type:'raster',tiles:['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],tileSize:256,maxzoom:19}};
const layers=[{id:'background',type:'background',paint:{'background-color':'#e9efed'}}];
if(!offline) layers.push({id:'base',type:'raster',source:'base',paint:{'raster-saturation':-.8,'raster-opacity':.82}});
const padding={top:75,left:20,bottom:90,right:48};
const map=new maplibregl.Map({container:'map',style:{version:8,sources,layers},
  bounds:manifest.bbox,fitBoundsOptions:{padding},maxZoom:18,minZoom:1,
  renderWorldCopies:false,maxTileCacheSize:64});
map.addControl(new maplibregl.NavigationControl({showCompass:false}));
map.on('error',e=>{console.error(e.error);report('Some tiles could not load. Please reload.');});

function addCores(){
  // Keep the coverage footprint subdued until street colors take over.
  map.addLayer({id:'coverage',type:'fill',source:'border',maxzoom:8,paint:{
    'fill-antialias':false,'fill-color':'#223e5c',
    'fill-opacity':['interpolate',['linear'],['zoom'],6,.26,8,0]
  }},'walk');
  const features=cores.map(([lon,lat,share,firstZoom])=>({
    type:'Feature',geometry:{type:'Point',coordinates:[lon,lat]},
    properties:{share,firstZoom,lon,lat}
  }));
  map.addSource('cores',{type:'geojson',data:{type:'FeatureCollection',features}});
  const share=['get','share'];
  const opacity=['interpolate',['linear'],['zoom'],7,1,8,0];
  map.addLayer({id:'cores',type:'circle',source:'cores',maxzoom:8,
    filter:['>=',['max',2,['zoom']],['get','firstZoom']],
    layout:{'circle-sort-key':share},
    paint:{
      'circle-color':['interpolate',['linear'],share,
        0,'#223e5c',13.33,'#347085',26.67,'#5ca69f',40,'#c3d7a1',
        53.33,'#fada7e',66.67,'#f69c55',80,'#d1503d'],
      'circle-radius':['interpolate',['linear'],['zoom'],
        1,['interpolate',['linear'],share,0,1,80,1.9],
        2,['interpolate',['linear'],share,0,1.8,80,3.7],
        4,['interpolate',['linear'],share,0,3,40,6,80,8]],
      'circle-stroke-width':1,'circle-stroke-color':'#fffdf8',
      'circle-opacity':opacity,'circle-stroke-opacity':opacity
    }});
  map.on('mouseenter','cores',()=>{map.getCanvas().style.cursor='pointer';});
  map.on('mouseleave','cores',()=>{map.getCanvas().style.cursor='';});
}

function nearestCore(point){
  // Give small dots a larger tap target, resolving overlaps by center distance.
  const {x,y}=point;
  const hits=map.queryRenderedFeatures([[x-12,y-12],[x+12,y+12]],{layers:['cores']});
  let nearest, distance=13;
  for(const {properties} of hits){
    const d=map.project([properties.lon,properties.lat]).dist(point);
    if(d<distance){nearest=properties;distance=d;}
  }
  return nearest;
}

function showCore({lon,lat,share}){
  const center=[lon,lat];
  const card=document.createElement('div');
  card.className='core-popup';
  const title=document.createElement('strong');
  title.textContent=share+'% coverage';
  const button=document.createElement('button');
  button.textContent='Explore blocks';
  card.append(title,document.createElement('br'),'Share of this 2 km × 2 km square with a walking score of 5 or more.',button);
  const popup=new maplibregl.Popup({offset:10}).setLngLat(center).setDOMContent(card).addTo(map);
  button.onclick=()=>{
    popup.remove();
    map.easeTo({center,zoom:13,duration:700});
  };
  return popup;
}

map.on('load',()=>{
  map.addSource('walk',{type:'raster',tiles:['walk://scores/{z}/{x}/{y}'],
    minzoom:1,maxzoom:12,bounds:manifest.bbox,tileSize:256});
  map.addLayer({id:'walk',type:'raster',source:'walk',minzoom:cores?6:0,paint:{
    'raster-opacity':cores?['interpolate',['linear'],['zoom'],6,0,8,.84]:.84,
    'raster-fade-duration':100,'raster-resampling':'nearest'}});
  // Simplifying the coastline again at low zoom can introduce diagonal fill seams.
  map.addSource('border',{type:'geojson',data:'coverage.json',tolerance:0,
    attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors · <a href="https://opendatacommons.org/licenses/odbl/">ODbL</a>'});
  map.addLayer({id:'border',type:'line',source:'border',paint:{
    'line-color':'#31584b','line-width':1,'line-dasharray':[3,3],
    'line-opacity':['interpolate',['linear'],['zoom'],4,.4,8,1]}});
  if(cores) addCores();
  const select=$('state');
  for(const [code,[name]] of Object.entries(manifest.states).sort((a,b)=>a[1][0].localeCompare(b[1][0])))
    select.add(new Option(name,code));
  const fit=()=>map.fitBounds(manifest.states[select.value]?.[1]||manifest.bbox,{padding,duration:400});
  select.onchange=fit;
  $('home').onclick=()=>{select.value='';fit();};
  let popup, overview;
  $('overlay').onchange=e=>{
    popup?.remove();
    const visibility=e.target.checked?'visible':'none';
    map.setLayoutProperty('walk','visibility',visibility);
    if(cores) for(const id of ['cores','coverage'])map.setLayoutProperty(id,'visibility',visibility);
  };
  function updateKey(){
    const next=!!cores && map.getZoom()<8;
    if(overview===next)return;
    overview=next;
    popup?.remove();
    $('measure').textContent=overview?'City cores':'Walking score';
    $('low').textContent=overview?'0%':'Low';
    $('high').textContent=overview?'80%+':'High';
    $('core-key').hidden=!overview;
    $('street-key').hidden=!!overview;
  }
  updateKey();
  map.on('zoom',updateKey);
  map.on('click',async ({lngLat,point})=>{
    popup?.remove();
    if(!$('overlay').checked)return;
    if(overview){
      const core=nearestCore(point);
      if(core) popup=showCore(core);
      return;
    }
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
