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
    assert.equal(await page.evaluate(()=>qa.manifest.aggregation),'area-v1');
    assert(await page.evaluate(()=>!!qa.map.getLayer('walk-wash')), 'Missing blue wash');
    assert(await page.evaluate(c=>!qa.manifest.refreshed || qa.manifest.refreshed.includes(c),code),
           'Browser received a stale state manifest');
    await page.evaluate(center=>qa.map.jumpTo({center,zoom:5.5}),[+lon,+lat]);
    await page.waitForFunction(()=>qa.map.loaded());
    const values=await page.evaluate(async ()=>{
      const point=qa.map.getCenter();
      return Promise.all([5,5.5,6].map(z=>qa.areaAccess(point,z)));
    });
    assert(values.every(v=>v!==null && v>=0 && v<=100));
    assert(Math.abs(values[1]-(values[0]+values[2])/2)<=1);
    await page.touchscreen.tap(180,380);
    await page.waitForSelector('.maplibregl-popup-content:has-text("/100")');
    await page.click('.maplibregl-popup-content div button');
    await page.waitForFunction(()=>!qa.map.isMoving() && qa.map.getZoom()>8 && qa.map.loaded());
    assert.equal(await page.textContent('#measure'),'Local access');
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
    assert(await page.evaluate(()=>qa.map.getStyle().layers.filter(l=>l.id.startsWith('walk-'))
      .every(l=>qa.map.getLayoutProperty(l.id,'visibility')==='none')));
    await page.check('#overlay');
    assert.equal(await page.evaluate(()=>qa.map.getLayoutProperty('walk-wash','visibility')),'visible');
    assert.equal(await page.locator('.map-error').count(),0);
    assert.equal(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),true);
    assert.deepEqual(errors,[]);
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

