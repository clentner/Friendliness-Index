// Run with the Pages origin (or the QA build on a local test server).
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const host = process.argv[2] || 'https://maps.chrislentner.com';

(async()=>{
  const browser = await chromium.launch({channel:'chrome', args:['--enable-unsafe-swiftshader']});
  try {
    const context = await browser.newContext({viewport:{width:1170,height:715},
      permissions:['clipboard-write','clipboard-read']});
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', e=>errors.push(e.message));
    page.on('response', r=>{if (r.url().startsWith(host) && r.status()>=400) errors.push(r.url())});
    const check = async name=>{
      await page.waitForFunction(()=>document.querySelectorAll('.map canvas').length===2);
      await page.waitForTimeout(1250);
      assert.equal(await page.locator('.notice:visible').count(),0);
      assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
      await page.screenshot({path:'build/check-'+name+'.png'});
      console.log(name, page.url());
    };
    await page.goto(host+'/qa/?view=sfblocks&a=wash&b=blocks&v=blocks1');
    await page.waitForSelector('section select option',{state:'attached'});
    for (const menu of await page.locator('section select').all()) {
      const labels=await menu.locator('option').allTextContents();
      for(const label of ['Before wash','Small gaps','Block interiors','Larger blocks'])
        assert(labels.includes(label), 'Missing experiment '+label);
    }
    assert.equal(await page.locator('section select').last().inputValue(),'blocks');
    await check('blocks');
    await page.goto(host+'/qa/');
    await check('oneonta');
    await page.mouse.click(293,441);
    await page.waitForFunction(()=>[...document.querySelectorAll('section output')].every(el=>
      !el.hidden && el.textContent.startsWith('Block ')));
    const values=await page.locator('section output').allTextContents();
    assert.equal(values[0], values[1]);
    await page.mouse.move(330,330);
    await page.mouse.down();
    await page.mouse.move(410,390,{steps:8});
    await page.mouse.up();
    await page.waitForTimeout(800);
    await page.click('#in');
    await page.click('#share');
    const link = await page.evaluate(()=>navigator.clipboard.readText());
    assert.equal(link,page.url());
    await page.goto(link);
    await page.reload();
    await check('shared');
    assert.equal(page.url(),link);
    await page.click('[data-tab="pairs"]');
    await check('texas');
    await page.setViewportSize({width:390,height:820});
    await page.click('[data-tab="history"]');
    await page.selectOption('#view','oneonta');
    await page.selectOption('select[aria-label="Left style"]','metro');
    await page.selectOption('select[aria-label="Right style"]','ny');
    await check('history');
    await page.click('[data-tab="styles"]');
    await page.selectOption('#view','mateo');
    await check('mateo');
    await page.click('[data-layout="b"]');
    await page.selectOption('select[aria-label="Right style"]','peaks');
    await check('peaks');
    await page.click('[data-layout="both"]');
    await page.selectOption('#view','marin');
    await check('marin');
    await page.click('#help');
    assert(await page.locator('dialog').isVisible());
    assert.deepEqual(errors,[]);
  } finally {
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1});
