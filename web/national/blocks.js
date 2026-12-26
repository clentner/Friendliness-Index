// Display-only reconstruction in a padded copy of the native street grid.
// A measured zero is code 1. Only code 0 means "no sample".
const limits = {
  tiny:   {area:4000,  span:120},
  blocks: {area:8000,  span:165},
  broad:  {area:15000, span:235}
};

function cellMeters(worldY) {
  return (40075016.69/2**20) / Math.cosh(Math.PI*(1-2*worldY/2**20));
}

function fillEnclosed(grid, size, top, limit) {
  const queue = new Int32Array(grid.length);
  const neighbors = [-size-1,-size,-size+1,-1,1,size-1,size,size+1];
  const sides = [-size,-1,1,size];
  let filled = 0;
  for (let seed=0;seed<grid.length;seed++) {
    if (grid[seed]!==0) continue;
    let left=size, right=0, first=size, last=0, count=1, open=false;
    grid[seed]=-1;
    queue[0]=seed;
    // Diagonal openings also connect a gap to the surrounding empty ground.
    for (let h=0;h<count;h++) {
      const pos=queue[h], x=pos%size, y=Math.floor(pos/size);
      if (x===0 || x===size-1 || y===0 || y===size-1) {
        open=true;
        for(let j=Math.max(0,y-1);j<=Math.min(size-1,y+1);j++) {
          for(let i=Math.max(0,x-1);i<=Math.min(size-1,x+1);i++) {
            const next=j*size+i;
            if(grid[next]===0){ grid[next]=-1; queue[count++]=next }
          }
        }
        continue;
      }
      left=Math.min(left,x); right=Math.max(right,x);
      first=Math.min(first,y); last=Math.max(last,y);
      for (let k=0;k<8;k++) {
        const next=pos+neighbors[k];
        if (grid[next]===0) {
          grid[next]=-1;
          queue[count++]=next;
        }
      }
    }
    if (open) continue;
    const meters=cellMeters(top+(first+last+1)/2);
    if (count*meters*meters>limit.area ||
        Math.max(right-left+1,last-first+1)*meters>limit.span) continue;

    // Start at the mean of the rim. Relax to a harmonic interpolation,
    // keeping every measured value fixed, even a measured score of zero.
    let total=0, n=0;
    for (let j=0;j<count;j++) {
      for (const step of sides) {
        const v=grid[queue[j]+step];
        if (v>0) {total+=v; n++}
      }
    }
    if (!n) continue;
    for (let j=0;j<count;j++) grid[queue[j]]=total/n;
    for (let pass=0;pass<64;pass++) {
      let delta=0;
      for (let j=0;j<count;j++) {
        const p=queue[j];
        const v=(grid[p-1]+grid[p+1]+grid[p-size]+grid[p+size])/4;
        delta=Math.max(delta,Math.abs(grid[p]-v));
        grid[p]=v;
      }
      if (delta<.01) break;
    }
    for (let j=0;j<count;j++) {
      const p=queue[j];
      if(grid[p]<=255) grid[p]=Math.round(grid[p]);
    }
    filled+=count;
  }
  for(let i=0;i<grid.length;i++) if(grid[i]<0) grid[i]=0;
  return filled;
}

async function blockTile({id,name,x,y,step,z,worldY,near}, limit) {
  const side=256*step;
  const scale=Math.min(cellMeters(worldY),cellMeters(worldY+side));
  const pad=Math.ceil(limit.span/scale)+2;
  const size=side+2*pad;
  // Include surrounding packs at a 2048-cell boundary. Components touching
  // the outer edge of this halo are always too wide to affect the tile.
  const jobs=[];
  for(let dy=-1;dy<=1;dy++) for(let dx=-1;dx<=1;dx++) {
    const ox=x-pad-dx*2048, oy=y-pad-dy*2048;
    const x0=Math.max(0,-ox), x1=Math.min(size,2048-ox);
    const y0=Math.max(0,-oy), y1=Math.min(size,2048-oy);
    if(x0>=x1 || y0>=y1)continue;
    const file=dx===0 && dy===0?name:near[4+3*dy+dx];
    if(!file)continue;
    jobs.push(Promise.resolve(get(file)).then(source=>({source,x0,x1,y0,y1,ox,oy})));
  }
  // A z10 scratch grid is over 8 MB. Allocate only after the packs arrive
  // and skip queued work if the user has already panned or zoomed away.
  const parts=await Promise.all(jobs);
  if(id!==undefined && canceled.has(id)) return;
  const grid=new Float64Array(size*size);
  for(const {source,x0,x1,y0,y1,ox,oy} of parts) {
    if(source.length!==2048**2) throw Error('Wrong score format');
    for(let j=y0;j<y1;j++) {
      const start=(j+oy)*2048+ox;
      for(let i=x0;i<x1;i++) grid[j*size+i]=detailValue(source,start+i);
    }
  }
  fillEnclosed(grid,size,worldY-pad,limit);
  const canvas=new OffscreenCanvas(256,256), ctx=canvas.getContext('2d');
  const image=ctx.createImageData(256,256);
  const dest=new Uint32Array(image.data.buffer);
  for(let r=0;r<256;r++) for(let c=0;c<256;c++) {
    const start=(pad+r*step)*size+pad+c*step;
    let v=grid[start];
    if(step>1) {
      let total=0, valid=false;
      for(let j=0;j<step;j++) for(let i=0;i<step;i++) {
        const a=grid[start+j*size+i];
        if(a){total+=a-1;valid=true}
      }
      const mean=1+total/(step*step);
      v=!valid?0:mean>255?mean:Math.round(mean);
    }
    dest[256*r+c]=palettes[z][colorIndex(v)];
  }
  ctx.putImageData(image,0,0);
  return (await canvas.convertToBlob()).arrayBuffer();
}

function enableBlocks(style) {
  const original=onmessage;
  onmessage=async event=>{
    const d=event.data;
    if(d.point || d.cancel || d.z<=9 || !d.name) return original(event);
    const {id}=d;
    active.add(id);
    try {
      const buffer=await blockTile(d,limits[style]);
      if(!canceled.has(id))postMessage({id,buffer},[buffer]);
    } catch(e) {
      if(!canceled.has(id))postMessage({id,error:e.message});
    } finally {
      active.delete(id);
      canceled.delete(id);
    }
  };
}
