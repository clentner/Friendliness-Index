// Pass the HTML release key through the entire module and worker graph.
const revision = new URL(import.meta.url).search;
const [{Surface}, {views, pairs, styles, history:releases}] = await Promise.all([
  import('./surface.js'+revision), import('./views.js'+revision)
]);

const $ = selector => document.querySelector(selector);
const all = selector => [...document.querySelectorAll(selector)];
const params = new URLSearchParams(location.search);
const valid = (object, key, fallback) => Object.hasOwn(object,key) ? key : fallback;
const sections = all('section'), view = $('#view'), slider = $('#zoom input');
const defaults = {styles:['iowa','wash'],pairs:['wash','wash'],history:['original','iowa']};
let tab = valid(defaults, params.get('tab'), 'styles');
let modes = [], centers = [], zoom, syncing = false, readId = 0;
const panels = [], markers = [];
let previousPlace = 'oneonta', previousPair = 'texas';
const anchor = i => views[tab === 'pairs' ? pairs[view.value][i+1] : view.value].slice(1,3);
const locationList = () => tab === 'pairs' ? pairs : views;
const options = () => tab === 'history' ? releases : styles;
const clamp = (v,min,max) => Math.min(max,Math.max(min,v));

function controls(key, initial=false) {
  const library = locationList();
  view.replaceChildren(...Object.entries(library).map(([id,[name]])=>new Option(name,id)));
  view.value = valid(library,key,tab==='pairs'?previousPair:previousPlace);
  all('[data-tab]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.tab===tab));
  modes = defaults[tab].map((name,i) => initial ?
    valid(options(),params.get(i?'b':'a'),name) : name);
  if (tab==='pairs') modes[1]=modes[0];
  sections.forEach((section,i)=>{
    const select = section.querySelector('select');
    select.replaceChildren(...Object.entries(options()).map(([id,[name]])=>new Option(name,id)));
    select.value=modes[i];
    select.hidden=tab==='pairs' && i===1;
    select.onchange=()=>{
      modes[i]=select.value;
      if (tab==='pairs') {
        modes[1-i]=select.value;
        sections[1-i].querySelector('select').value=select.value;
      }
      render();
    };
  });
}

function reset(initial=false) {
  const entry=locationList()[view.value];
  if (tab==='pairs') previousPair=view.value;
  else previousPlace=view.value;
  zoom=entry[3];
  if (initial && params.get('z') && Number.isFinite(+params.get('z'))) zoom=clamp(+params.get('z'),1,18);
  centers=[anchor(0),anchor(1)];
  if (initial) {
    const p=(params.get('at')||'').split(',').map(Number);
    if (p.length===2 && p.every(Number.isFinite) && Math.abs(p[0])<=180 && Math.abs(p[1])<85)
      centers=[p,partner(p,0)];
  }
  render();
}

function partner(center, i) {
  if (tab!=='pairs') return center;
  // Equal Web Mercator offsets keep the two downtown anchors aligned.
  const [p,a,b]=[center,anchor(i),anchor(1-i)].map(v=>maplibregl.MercatorCoordinate.fromLngLat(v));
  return new maplibregl.MercatorCoordinate(b.x+p.x-a.x,clamp(b.y+p.y-a.y,0,1)).toLngLat().toArray();
}

function update() {
  slider.value=zoom;
  $('#zoom output').textContent='z '+zoom.toFixed(2);
  all('[data-z]').forEach(b=>b.setAttribute('aria-pressed',Math.abs(+b.dataset.z-zoom)<.01));
  const query=new URLSearchParams({tab,view:view.value,a:modes[0],b:modes[1],z:zoom.toFixed(3),
    at:centers[0].map(v=>v.toFixed(6)).join(','),layout:document.body.dataset.layout});
  window.history.replaceState(null,'','?'+query);
}

function jump() {
  syncing=true;
  panels.forEach((p,i)=>p.map.jumpTo({center:centers[i],zoom}));
  syncing=false;
  update();
}

function clearPoints() {
  ++readId;
  markers.forEach(m=>m.remove());
  all('section output').forEach(el=>el.hidden=true);
}

function inspect(i, point) {
  clearPoints();
  const token=readId;
  panels.forEach(async(p,j)=>{
    const coord=i===j?point:maplibregl.LngLat.convert(partner(point.toArray(),i));
    const dot=document.createElement('div');
    dot.className='point';
    markers[j]=new maplibregl.Marker({element:dot}).setLngLat(coord).addTo(p.map);
    const out=sections[j].querySelector('output');
    out.textContent='Reading…';
    out.hidden=false;
    try {
      const result=await p.read(coord);
      if(token===readId) out.textContent=result==='No sample'?result:'Block '+result;
    } catch {
      if(token===readId) out.textContent='Unavailable';
    }
  });
}

function makePanel(i) {
  const section=sections[i], notice=section.querySelector('.notice');
  panels[i]?.close();
  const error=message=>{
    if (p!==panels[i]) return;
    notice.replaceChildren(message+' ');
    const retry=document.createElement('button');
    retry.textContent='Retry';
    retry.onclick=()=>{clearPoints();makePanel(i)};
    notice.append(retry);
    notice.hidden=false;
  };
  notice.hidden=true;
  const p=new Surface(section.querySelector('.map'),modes[i],{center:centers[i],zoom},error);
  panels[i]=p;
  p.ready.catch(()=>error('Map could not load'));
  p.map.on('move',()=>{
    if(syncing || !panels[1-i])return;
    syncing=true;
    zoom=p.map.getZoom();
    centers[i]=p.map.getCenter().wrap().toArray();
    centers[1-i]=partner(centers[i],i);
    panels[1-i].map.jumpTo({center:centers[1-i],zoom});
    syncing=false;
    slider.value=zoom;
    $('#zoom output').textContent='z '+zoom.toFixed(2);
  });
  p.map.on('moveend',()=>{if(!syncing)update()});
  p.map.on('click',e=>inspect(i,e.lngLat));
}

function render() {
  clearPoints();
  $('#prompt').textContent=tab==='pairs'?'Both cities use the same style and zoom. Pan either map.':views[view.value][4];
  caption();
  document.title=locationList()[view.value][0]+' · Map lab';
  sections.forEach((s,i)=>{
    const label=s.querySelector('strong');
    label.hidden=tab!=='pairs';
    if (!label.hidden)label.textContent=views[pairs[view.value][i+1]][0].split(',')[0];
    if (panels[i]?.mode!==modes[i])makePanel(i);
  });
  jump();
}

function caption() {
  const layout=document.body.dataset.layout;
  const i=layout==='a'?0:1;
  $('#note').textContent=tab==='pairs'?'Both cities use the same style. Tap a block to compare scores.':
    tab==='history' && layout==='both'?modes.map((m,j)=>(j?'B · ':'A · ')+releases[m][1]).join('   '):
    (i?'B · ':'A · ')+options()[modes[i]][1];
  sections.forEach((s,j)=>{
    s.querySelector('select').hidden=tab==='pairs' && j===1 && layout!=='b';
  });
}

function layout(mode) {
  document.body.dataset.layout=['a','b'].includes(mode)?mode:'both';
  all('[data-layout]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.layout===document.body.dataset.layout));
  syncing=true;
  panels.forEach(p=>p.map.resize());
  syncing=false;
  if(panels.length){caption();jump()}
}

function scale(v) {
  zoom=clamp(v,1,18);
  jump();
}

all('[data-tab]').forEach(b=>b.onclick=()=>{
  const next=b.dataset.tab;
  if(next===tab)return;
  const keepPosition=next!=='pairs' && tab!=='pairs';
  tab=next;
  controls(tab==='pairs'?previousPair:previousPlace);
  if(keepPosition)render();else reset();
});
view.onchange=()=>reset();
$('#reset').onclick=()=>reset();
all('[data-layout]').forEach(b=>b.onclick=()=>layout(b.dataset.layout));
all('[data-z]').forEach(b=>b.onclick=()=>scale(+b.dataset.z));
slider.oninput=()=>scale(+slider.value);
$('#out').onclick=()=>scale(zoom-1);
$('#in').onclick=()=>scale(zoom+1);
$('#help').onclick=()=>$('dialog').showModal();
for(const [id,list] of [['methods',styles],['releases',releases]]){
  for(const [title,description] of Object.values(list)){
    const p=document.createElement('p'), b=document.createElement('b');
    b.textContent=title;p.append(b,description);$('#'+id).append(p);
  }
}
$('#share').onclick=async()=>{
  update();
  try{
    await navigator.clipboard.writeText(location.href);
    $('#share span').textContent='Copied';
    setTimeout(()=>$('#share span').textContent='Copy link',1600);
  }catch{prompt('Copy this map link',location.href)}
};
controls(params.get('view'),true);
layout(params.get('layout'));
reset(true);
