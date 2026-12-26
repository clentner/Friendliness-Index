const assert = require('node:assert/strict');
const {test} = require('node:test');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const worker = readFileSync(require.resolve('../web/national/tiles.js'),'utf8');
const effects = readFileSync(require.resolve('../web/qa/effects.js'),'utf8');
for (const mode of ['fade','wash','streets','peaks']) {
  test(mode+' reduces low-score opacity and preserves hotspot colors and scores', ()=>{
    const {makePalette,palettes:live,intensity,restyle,sample} = runInNewContext(
      worker + '\n' + effects + '\n({makePalette,palettes,intensity,restyle,sample})');
    const palettes = live.map((_, z)=>makePalette(z,false));
    const before = palettes.map(p=>p.slice());
    restyle(palettes,intensity,mode);
    for (let z=2; z<=12; z++) {
      if(mode==='wash') assert.deepEqual(live[z],palettes[z]);
      assert.equal(palettes[z][0],0);
      assert.equal(palettes[z][1]>>>24,0);
      assert.equal(sample(Uint8Array.of(1),0,0,z,1),1);
      for (let i=1; i<512; i++) {
        const a = before[z][i], b = palettes[z][i];
        assert.equal(a & 0xffffff,b & 0xffffff);
        assert((b>>>24)<=(a>>>24));
        if(i>255 || intensity(i,z)>=114)assert.equal(a,b);
      }
    }
  });
}
