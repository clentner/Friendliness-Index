const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fixtures=require('../build/fixtures.json');
(async()=>{
  const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']});
  try {
    const page=await browser.newPage({viewport:{width:320,height:568},isMobile:true,hasTouch:true});
    await page.goto('https://maps.chrislentner.com/?offline=1');
    await page.waitForFunction(()=>window.qa && qa.map.loaded());
    assert.equal(await page.locator('#state option').count(),Object.keys(fixtures).length+1);
    for (const [state,[lon,lat,expected]] of Object.entries(fixtures)){
      const value=await page.evaluate(([x,y])=>qa.score(x,y),[lon,lat]);
      assert(Math.abs(value-expected)<1e-6,state+' returned '+value+' expected '+expected);
      console.log(state,value);
    }
    for (const code of ['AK','HI']) {
      if (!fixtures[code]) continue;
      await page.selectOption('#state',code);
      await page.waitForFunction(()=>!qa.map.isMoving() && qa.map.loaded());
      const [lon,lat,expected]=fixtures[code];
      const [visible,wrapped]=await page.evaluate(async ([lon,lat])=>[
        qa.map.getBounds().contains([lon,lat]),await qa.score(lon+360,lat)
      ],[lon,lat]);
      assert(visible,code+' state view missed its fixture');
      assert(Math.abs(wrapped-expected)<1e-6);
      await page.screenshot({path:'build/'+code+'.png'});
    }
    await page.click('#home');
    await page.waitForFunction(()=>!qa.map.isMoving() && qa.map.loaded());
    assert.equal(await page.locator('#state').inputValue(),'');
    assert.equal(await page.locator('.map-error').count(),0);
    await page.goto('https://maps.chrislentner.com/');
    await page.waitForLoadState('networkidle');
    await page.screenshot({path:'build/national.png'});
    assert.equal(await page.locator('.map-error').count(),0);
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
