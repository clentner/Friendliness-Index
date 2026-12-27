// Verify the actual source, renderer and precise street readouts at each release.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const [origin,points]=process.argv.slice(2);
const checks=JSON.parse(points);
(async()=>{
  const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']});
  try{
    const page=await browser.newPage({viewport:{width:390,height:810},isMobile:true,hasTouch:true});
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    await page.goto(origin+'/?offline=1');
    await page.waitForFunction(()=>window.qa && qa.map.loaded());
    for(const [code,samples] of Object.entries(checks)){
      assert(await page.evaluate(c=>!!qa.manifest.countries?.[c],code),'Missing '+code);
      for(const [lon,lat,expected] of samples){
        const value=await page.evaluate(async center=>{
          qa.map.jumpTo({center,zoom:13});
          return qa.score(...center);
        },[lon,lat]);
        assert(value>0 && Math.abs(value-expected)<1e-6,code+' got '+value+' expected '+expected);
        await page.waitForFunction(()=>qa.map.loaded());
        const area=await page.evaluate(()=>qa.areaAccess(qa.map.getCenter(),8.5));
        assert(area!==null && area>=0 && area<=100,'Missing overview for '+code);
        console.log(code,lon,lat,value,area);
      }
      await page.screenshot({path:'build/world/'+code+'.png'});
    }
    assert.equal(await page.locator('.map-error').count(),0);
    assert.deepEqual(errors,[]);
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
