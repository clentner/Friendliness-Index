const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const origin=process.argv[2] || 'https://maps.chrislentner.com';
const fixtures=require('../build/fixtures.json');
(async()=>{
  const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']});
  try {
    const page=await browser.newPage({viewport:{width:320,height:568},isMobile:true,hasTouch:true});
    await page.goto(origin+'/?offline=1#invalid');
    await page.waitForFunction(()=>window.qa && qa.map.loaded());
    assert.equal(await page.locator('#state, details#key').count(),0);
    assert(await page.locator('#key').isVisible());
    const home=await page.evaluate(()=>qa.map.getZoom());
    const entries=await page.evaluate(()=>history.length);
    assert.equal(await page.evaluate(()=>Object.keys(qa.manifest.states).length),Object.keys(fixtures).length);
    for (const [state,[lon,lat,expected]] of Object.entries(fixtures)){
      const value=await page.evaluate(([x,y])=>qa.score(x,y),[lon,lat]);
      assert(Math.abs(value-expected)<1e-6,state+' returned '+value+' expected '+expected);
      console.log(state,value);
    }
    for (const code of ['AK','HI']) {
      if (!fixtures[code]) continue;
      const [lon,lat,expected]=fixtures[code];
      await page.evaluate(center=>qa.map.jumpTo({center,zoom:10.25}),[lon,lat]);
      await page.waitForFunction(()=>qa.map.loaded() && location.hash.startsWith('#10.25/'));
      assert.equal(await page.evaluate(()=>history.length),entries);
      const link=page.url();
      await page.reload();
      await page.waitForFunction(()=>window.qa && qa.map.loaded());
      assert.equal(page.url(),link);
      assert.equal(await page.evaluate(()=>qa.map.getZoom()),10.25);
      const [visible,wrapped]=await page.evaluate(async ([lon,lat])=>[
        qa.map.getBounds().contains([lon,lat]),await qa.score(lon+360,lat)
      ],[lon,lat]);
      assert(visible,code+' state view missed its fixture');
      assert(Math.abs(wrapped-expected)<1e-6);
      await page.screenshot({path:'build/'+code+'.png'});
    }
    await page.click('#home');
    await page.waitForFunction(()=>!qa.map.isMoving() && qa.map.loaded());
    await page.waitForFunction(z=>Math.abs(Number(location.hash.slice(1).split('/')[0])-z)<.01,home);
    assert.equal(await page.evaluate(()=>history.length),entries);
    assert.equal(await page.locator('.map-error').count(),0);
    await page.goto(origin+'/');
    await page.waitForLoadState('networkidle');
    await page.screenshot({path:'build/national.png'});
    assert.equal(await page.locator('.map-error').count(),0);
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
