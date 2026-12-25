const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
  const [origin,code,lon,lat]=process.argv.slice(2);
  const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']});
  try {
    const page=await browser.newPage({viewport:{width:360,height:760},isMobile:true,hasTouch:true});
    const errors=[];
    page.on('requestfailed',r=>console.log(r.url(),r.failure()));
    page.on('response',r=>{if(r.status()>=400)console.log(r.url(),r.status())});
    page.on('pageerror',e=>{console.error(e);errors.push(e.message)});
    page.on('console',m=>{if(m.type()==='error'&&!m.text().includes('favicon'))console.error(m.text())});
    await page.goto(origin+'/?offline=1');
    await page.waitForFunction(()=>window.qa);
    await page.waitForFunction(()=>qa.map.loaded());
    await page.screenshot({path:'build/overview.png'});
    assert.equal(await page.textContent('#measure'),'City cores');
    assert(await page.evaluate(()=>qa.map.getLayer('walk').minzoom===6));
    const core=await page.evaluate(()=>{
      const [best]=qa.map.queryRenderedFeatures({layers:['cores']})
        .sort((a,b)=>b.properties.share-a.properties.share);
      const {lon,lat,share}=best.properties;
      const {x,y}=qa.map.project([lon,lat]);
      return {x,y,share};
    });
    await page.touchscreen.tap(core.x,core.y);
    assert.equal(await page.textContent('.core-popup strong'),core.share+'% coverage');
    await page.click('.core-popup button');
    await page.waitForFunction(()=>!qa.map.isMoving() && qa.map.getZoom()>12 && qa.map.loaded());
    assert.equal(await page.textContent('#measure'),'Walking score');
    assert(await page.evaluate(()=>qa.score(...qa.map.getCenter().toArray()))>=5);
    await page.selectOption('#state',code);
    await page.waitForTimeout(500);
    await page.waitForFunction(()=>qa.map.loaded());
    const result=await page.evaluate(async ([lon,lat])=>{
      const value=await qa.score(lon,lat);
      qa.map.jumpTo({center:[lon,lat],zoom:13});
      return value;
    },[+lon,+lat]);
    console.log(code,result);
    assert(result>0);
    await page.waitForFunction(()=>qa.map.loaded());
    await page.screenshot({path:'build/detail.png'});
    await page.touchscreen.tap(180,380);
    await page.waitForSelector('.maplibregl-popup-content:has-text("Walking score")');
    await page.uncheck('#overlay');
    assert.equal(await page.evaluate(()=>qa.map.getLayoutProperty('walk','visibility')),'none');
    assert.equal(await page.evaluate(()=>qa.map.getLayoutProperty('cores','visibility')),'none');
    assert.equal(await page.evaluate(()=>qa.map.getLayoutProperty('coverage','visibility')),'none');
    assert.equal(await page.locator('.map-error').count(),0);
    assert.equal(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),true);
    assert.deepEqual(errors,[]);
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

