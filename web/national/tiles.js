// Each file holds an 8 by 8 group of 256px tiles. Keep decoded memory bounded.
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
  if (grid.length !== 2048 * 2048) throw Error('Incomplete score grid');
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
const palette = new Uint8ClampedArray(1024);
for (let v=1; v<=255; v++) {
  const t=(v-1)*6/254, i=Math.min(5,Math.floor(t));
  for (let c=0;c<3;c++) palette[4*v+c]=stops[i][c]*(1-t+i)+stops[i+1][c]*(t-i);
  palette[4*v+3]=v===1 ? 128 : 215;
}
const canceled=new Set(), active=new Set();
onmessage=async ({data:{id,name,x,y,step,cancel,point}}) => {
  if (cancel) {if(active.has(id))canceled.add(id);return;}
  active.add(id);
  try {
    const grid=await get(name);
    if (canceled.delete(id)) return;
    if (point) {
      postMessage({id,value:grid?.[y*2048+x] || 0});
      return;
    }
    const canvas=new OffscreenCanvas(256,256), ctx=canvas.getContext('2d');
    if (grid) {
      const image=ctx.createImageData(256,256);
      const dest=new Uint32Array(image.data.buffer), colors=new Uint32Array(palette.buffer);
      for (let r=0;r<256;r++) for(let c=0;c<256;c++) {
        const start=(y+r*step)*2048+x+c*step;
        let v=grid[start];
        if(step>1) for(let j=0;j<step;j++) for(let i=0;i<step;i++)
          v=Math.max(v,grid[start+2048*j+i]);
        dest[r*256+c]=colors[v];
      }
      ctx.putImageData(image,0,0);
    }
    const buffer=await (await canvas.convertToBlob()).arrayBuffer();
    if(!canceled.delete(id)) postMessage({id,buffer},[buffer]);
  } catch(e) {postMessage({id,error:e.message});}
  finally {active.delete(id);canceled.delete(id);}
};
