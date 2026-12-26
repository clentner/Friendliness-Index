const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const src = readFileSync(require.resolve('../web/national/blocks.js'),'utf8');
const {fillEnclosed,limits,cellMeters} = runInNewContext(src+'\n({fillEnclosed,limits,cellMeters})');
class TestCanvas {
  getContext(){return this}
  createImageData(){return {data:new Uint8Array(256**2*4)}}
  putImageData({data}){this.pixels=new Uint32Array(data.buffer)}
  convertToBlob(){return {arrayBuffer:()=>this.pixels}}
}
const size=24, top=405300;
const grid = () => new Float64Array(size*size).fill(200);
const at = (x,y) => x+size*y;

test('interpolate only missing interiors and retain measured zero and high scores',()=>{
  const a=grid();
  const middle=at(8,8);
  a[middle]=0;
  a[middle+1]=1;
  a[middle-1]=299.75;
  const before=a.slice();
  assert.equal(fillEnclosed(a,size,top,limits.blocks),1);
  assert.equal(a[middle],175);
  a[middle]=0;
  assert.deepEqual(a,before);
});

test('leave open and diagonally connected gaps unchanged on all four edges',()=>{
  const a=grid();
  for(let i=0;i<5;i++) {
    a[at(i,i)]=a[at(23-i,8)]=a[at(13,i)]=a[at(9,23-i)]=0;
  }
  const before=a.slice();
  assert.equal(fillEnclosed(a,size,top,limits.broad),0);
  assert.deepEqual(a,before);
});

test('reject large parks and narrow corridors even if enclosed',()=>{
  const a=grid();
  for(let i=0;i<8;i++)a[at(2+i,3)]=0;
  for(let i=0;i<5;i++)a.fill(0,at(4,10+i),at(9,10+i));
  assert.equal(fillEnclosed(a,size,top,limits.broad),0);
});

test('apply metric limits and preserve the shape of a gradient across a hole',()=>{
  assert(cellMeters(top)>30 && cellMeters(top)<31);
  const a=grid();
  for(let j=0;j<size;j++)for(let i=0;i<size;i++)a[at(i,j)]=i*10+5;
  const expected=a.slice();
  for(let j=8;j<10;j++)a.fill(0,at(6,j),at(9,j));
  assert.equal(fillEnclosed(a,size,top,limits.tiny),0);
  assert.equal(fillEnclosed(a,size,top,limits.blocks),6);
  assert.deepEqual(a,expected);
});

test('a hole across an output tile edge sees the adjacent pack and reads the same from either side',async()=>{
  const left=new Uint8Array(2048**2).fill(180);
  const right=left.slice();
  left[110*2048+2047]=right[110*2048]=0;
  const runtime={
    get:key=>key==='l'?left:right,detailValue:(g,i)=>g[i],
    palettes:{12:Uint32Array.from({length:256},(_,i)=>i)},colorIndex:v=>v,
    OffscreenCanvas:TestCanvas
  };
  const tile=runInNewContext(src+'\nblockTile',runtime);
  for(const [name,x,near,edge] of [['l',1792,{5:'r'},255],['r',0,{3:'l'},0]]) {
    const out=await tile({name,x,y:0,step:1,z:12,worldY:top,near},limits.blocks);
    assert.equal(out[110*256+edge],180);
  }
  assert.equal(left[110*2048+2047],0);
  assert.equal(right[110*2048],0);
});

test('national renderer paints enclosed gaps but taps return the original samples',async()=>{
  const scores=new Uint8Array(2048**2).fill(180);
  const hole=100*2048+100;
  scores[hole]=0;
  scores[hole+1]=255;
  scores.high=new Map([[hole+1,57.5]]);
  const replies=[];
  const runtime={
    postMessage:message=>replies.push(message),
    OffscreenCanvas:TestCanvas
  };
  runtime.importScripts=(...files)=>{
    for(const file of files) runInNewContext(readFileSync(
      require.resolve('../web/national/'+file.split('?')[0]),'utf8'),runtime);
  };
  runInNewContext(readFileSync(require.resolve('../web/national/worker.js'),'utf8'),runtime);
  const {cache,palettes,scoreValue}=runInNewContext('({cache,palettes,scoreValue})',runtime);
  cache.set('pack',scores);
  const data={id:1,name:'pack',x:0,y:0,step:1,z:12,worldY:top,near:[]};
  await runtime.onmessage({data});
  assert.equal(replies[0].buffer[100*256+100],palettes[12][Math.round((3*180+scoreValue(57.5))/4)]);
  for(const x of [100,101]) await runtime.onmessage({data:{id:x,name:'pack',x,y:100,z:12,step:1,point:true}});
  assert.equal(replies[1].value,0);
  assert.equal(replies[2].score,57.5);
});
