// Each file holds an 8 by 8 group of tiles, plus two smaller planes for overviews.
const cache = new Map(), pending = new Map(), queue = [];
let busy = 0;
function pump() {
  while (busy < 2 && queue.length) {
    const {name, resolve, reject} = queue.shift();
    busy++;
    load(name).then(resolve, reject).finally(() => {
      busy--;
      pending.delete(name);
      pump();
    });
  }
}
async function load(name) {
  for (let attempt=0; ; attempt++) {
    try {
      const version=attempt ? Date.now() : 2;
      return await readGrid(name,version);
    } catch (error) {
      if (attempt>=3) throw error;
      await new Promise(resolve=>setTimeout(resolve,500*3**attempt));
    }
  }
}
async function readGrid(name,version) {
  const response = await fetch('datasets/' + name + '?v=' + version);
  if (!response.ok || response.headers.get('content-type')?.includes('text/html'))
    throw Error('Score file unavailable');
  const stream = response.body.pipeThrough(new DecompressionStream('gzip'));
  const grid = new Uint8Array(await new Response(stream).arrayBuffer());
  if (grid.length !== 2048**2 && grid.length !== 2048**2+1024**2+512**2)
    throw Error('Incomplete score grid');
  cache.set(name,grid);
  if (cache.size > 6) cache.delete(cache.keys().next().value);
  return grid;
}
function get(name) {
  if (!name) return null;
  if (cache.has(name)) {
    const grid = cache.get(name);
    cache.delete(name);
    cache.set(name,grid);
    return grid;
  }
  if (!pending.has(name)) pending.set(name,new Promise((resolve,reject) => {
    queue.push({name,resolve,reject});
    pump();
  }));
  return pending.get(name);
}
const stops = [[34,62,92],[52,112,133],[92,166,159],[195,215,161],[250,218,126],[246,156,85],[209,80,61]];
function makePalette(alpha){
  const palette = new Uint8ClampedArray(1024);
  for (let v=1; v<=255; v++) {
    const t=(v-1)*6/254, i=Math.min(5,Math.floor(t));
    for (let c=0;c<3;c++) palette[4*v+c]=stops[i][c]*(1-t+i)+stops[i+1][c]*(t-i);
    palette[4*v+3]=alpha(v);
  }
  return new Uint32Array(palette.buffer);
}
const streetColors=makePalette(v=>v===1?128:215);
// Let small, warm cores retain their color against the basemap.
const metroColors=makePalette(v=>v===1?128:204+v*.25);
// Stretch only the yellow-to-red range. Half strength at camera 4 and 9
// eases the transition to the country and block views. Taps use it too.
function warmContrast(v,z){
  if(z<5 || z>10 || v<=171)return v;
  const gain=(z===5 || z===10) ? .45 : .9;
  return Math.round(v+gain*(v-171)*(255-v)/84);
}
const canceled=new Set(), active=new Set();
function sample(grid,x,y,z,step){
  if(!grid)return 0;
  if(z<=9){
    // The overview planes were averaged separately before packing.
    const offset=step===1?0:step===2?2048**2:2048**2+1024**2;
    const v=grid[offset+(y/step)*(2048/step)+x/step];
    if(!v)return 0;
    // Give broad averages more contrast, tapering to the street palette.
    const gain=Math.min(1,(9-z)/3);
    return warmContrast(Math.round(v+gain*(v-1)*(255-v)/254),z);
  }
  if(step===1)return grid[y*2048+x];
  let total=0,valid=false;
  for(let j=0;j<step;j++)for(let i=0;i<step;i++){
    const v=grid[(y+j)*2048+x+i];
    if(v){total+=v-1;valid=true;}
  }
  return valid?warmContrast(1+Math.round(total/(step*step)),z):0;
}

onmessage=async ({data:{id,name,x,y,z,step,cancel,point}}) => {
  if (cancel) {if(active.has(id))canceled.add(id);return;}
  active.add(id);
  try {
    const grid=await get(name);
    if (canceled.delete(id)) return;
    if(grid && (z<=9)!==(grid.length>2048**2))throw Error('Wrong score format');
    if (point) {
      postMessage({id,value:sample(grid,x,y,z,step)});
      return;
    }
    const canvas=new OffscreenCanvas(256,256), ctx=canvas.getContext('2d');
    if (grid) {
      const image=ctx.createImageData(256,256);
      const dest=new Uint32Array(image.data.buffer);
      const colors=z<=7?metroColors:streetColors;
      for (let r=0;r<256;r++) for(let c=0;c<256;c++) {
        const v=sample(grid,x+c*step,y+r*step,z,step);
        dest[r*256+c]=colors[v];
      }
      ctx.putImageData(image,0,0);
    }
    const buffer=await (await canvas.convertToBlob()).arrayBuffer();
    if(!canceled.delete(id)) postMessage({id,buffer},[buffer]);
  } catch(e) {postMessage({id,error:e.message});}
  finally {active.delete(id);canceled.delete(id);}
};
