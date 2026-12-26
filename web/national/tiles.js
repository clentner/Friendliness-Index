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
  const grid=decodeGrid(await new Response(stream).arrayBuffer());
  cache.set(name,grid);
  if (cache.size > 6) cache.delete(cache.keys().next().value);
  return grid;
}
function decodeGrid(buffer){
  const size=2048**2;
  if(buffer.byteLength===size || buffer.byteLength===size+1024**2+512**2)
    return new Uint8Array(buffer);
  const view=new DataView(buffer);
  // FI01 follows a standard detail plane. Each pair holds a pixel index
  // and its original float score, including values above the visual limit.
  if(buffer.byteLength<size+12 || view.getUint32(size)!==0x46493031 ||
     (buffer.byteLength-size-4)%8)throw Error('Incomplete score grid');
  const grid=new Uint8Array(buffer,0,size);
  grid.high=new Map();
  for(let offset=size+4;offset<buffer.byteLength;offset+=8){
    const index=view.getUint32(offset,true), score=view.getFloat32(offset+4,true);
    if(grid[index]!==255 || !Number.isFinite(score) || score<0)throw Error('Invalid score');
    grid.high.set(index,score);
  }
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
const hotStops = [[249,22,37],[252,0,92],[255,0,173]];
function intensity(v,z){
  if(!v || z>=11)return v;
  // Give broad averages more contrast. Stretch yellow to red at middle zooms.
  const gain=Math.min(1,(9-z)/3);
  if(gain>0)v=Math.round(v+gain*(v-1)*(255-v)/254);
  if(z<5 || z>10 || v<=171)return v;
  const warm=(z===5 || z===10) ? .45 : .9;
  return Math.round(v+warm*(v-171)*(255-v)/84);
}
function makePalette(z){
  const palette=new Uint8ClampedArray(4*512);
  // Use the stored value here. Contrast can push very different scores
  // to the same red. Narrow the hottest band as we approach single blocks.
  const redLimit=z<=9 ? 229 : z===10 ? 242 : 248;
  // The view picks up this zoom's last ordinary color as the loop fills it.
  const hot=[palette.subarray(4*redLimit,4*redLimit+3),...hotStops];
  for(let raw=1;raw<=255;raw++){
    const v=intensity(raw,z);
    const colors=raw>redLimit ? hot : stops;
    const t=raw>redLimit ? (raw-redLimit)*hotStops.length/(255-redLimit) : (v-1)*6/254;
    const i=Math.min(colors.length-2,Math.floor(t));
    for(let c=0;c<3;c++)palette[4*raw+c]=colors[i][c]*(1-t+i)+colors[i+1][c]*(t-i);
    palette[4*raw+3]=v===1 ? 128 : z<=7 ? 204+v*.25 : 215;
  }
  for(let i=1;i<=256;i++){
    const p=i/256;
    palette.set([255,189*p,173+47*p,215],4*(255+i));
  }
  return new Uint32Array(palette.buffer);
}
const palettes=Array.from({length:13},(_,z)=>makePalette(z));
function detailValue(grid,index){
  const v=grid[index];
  if(v!==255 || !grid.high)return v;
  const score=grid.high.get(index);
  return score>30 ? 1+254*Math.log1p(score)/Math.log(31) : v;
}
function colorIndex(value){
  if(value<=255)return value;
  const fraction=(value-255)*Math.log(31)/(254*Math.log(101/31));
  return 255+Math.round(256*Math.min(1,fraction));
}
const canceled=new Set(), active=new Set();
function sample(grid,x,y,z,step){
  if(!grid)return 0;
  if(z<=9){
    // The overview planes were averaged separately before packing.
    const offset=step===1?0:step===2?2048**2:2048**2+1024**2;
    return grid[offset+(y/step)*(2048/step)+x/step];
  }
  if(step===1)return detailValue(grid,y*2048+x);
  let total=0,valid=false;
  for(let j=0;j<step;j++)for(let i=0;i<step;i++){
    const v=detailValue(grid,(y+j)*2048+x+i);
    if(v){total+=v-1;valid=true;}
  }
  if(!valid)return 0;
  const mean=1+total/(step*step);
  return mean>255 ? mean : Math.round(mean);
}

onmessage=async ({data:{id,name,x,y,z,step,cancel,point}}) => {
  if (cancel) {if(active.has(id))canceled.add(id);return;}
  active.add(id);
  try {
    const grid=await get(name);
    if (canceled.delete(id)) return;
    if(grid && (z<=9)!==(grid.length>2048**2))throw Error('Wrong score format');
    if (point) {
      const value=Math.min(255,sample(grid,x,y,z,step));
      const score=z===12 ? grid?.high?.get(y*2048+x) : undefined;
      postMessage({id,value:intensity(value,z),score});
      return;
    }
    const canvas=new OffscreenCanvas(256,256), ctx=canvas.getContext('2d');
    if (grid) {
      const image=ctx.createImageData(256,256);
      const dest=new Uint32Array(image.data.buffer);
      const colors=palettes[z];
      for (let r=0;r<256;r++) for(let c=0;c<256;c++) {
        const v=sample(grid,x+c*step,y+r*step,z,step);
        dest[r*256+c]=colors[colorIndex(v)];
      }
      ctx.putImageData(image,0,0);
    }
    const buffer=await (await canvas.convertToBlob()).arrayBuffer();
    if(!canceled.delete(id)) postMessage({id,buffer},[buffer]);
  } catch(e) {postMessage({id,error:e.message});}
  finally {active.delete(id);canceled.delete(id);}
};
