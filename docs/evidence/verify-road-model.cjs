const {chromium} = require('C:/Users/AW.000/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const fs = require('fs');
(async()=>{
  const browser=await chromium.launch({channel:'msedge',headless:true});
  const report=[];
  try {
    for(const width of [736,320]) {
      const page=await browser.newPage({viewport:{width,height:850}});
      const errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      await page.goto('file:///D:/PROGRAM/Tidal/docs/evidence/tidal-road-model-preview.html');
      const frame=page.frameLocator('iframe');
      await frame.locator('#tidal-detail').waitFor();
      await frame.locator('#tidal-road').selectOption('B');
      await frame.locator('#tidal-allocation').selectOption('3');
      const detail=await frame.locator('#tidal-detail').innerText();
      if(!detail.includes('B 入城 3 / 出城 1'))throw Error('Allocation not reflected');
      await frame.locator('#tidal-road').selectOption('A');
      if(await frame.locator('#tidal-allocation').inputValue()!=='2')throw Error('Per-road state lost');
      await frame.locator('#tidal-road').selectOption('B');
      if(await frame.locator('#tidal-allocation').inputValue()!=='3')throw Error('Saved B allocation lost');
      const bounds=await frame.locator('.tidal-map').evaluate(svg=>{
        const box=svg.getBoundingClientRect();
        return {width:box.width,overflow:document.documentElement.scrollWidth>document.documentElement.clientWidth,
          clipped:[...svg.querySelectorAll('text')].filter(el=>{const b=el.getBoundingClientRect();return b.left<box.left-1||b.right>box.right+1||b.bottom>box.bottom+1;}).map(el=>el.textContent)};
      });
      if(bounds.overflow||bounds.clipped.length||errors.length)throw Error(JSON.stringify({width,bounds,errors}));
      await page.screenshot({path:`D:/PROGRAM/Tidal/docs/evidence/road-model-${width}.png`,fullPage:true});
      report.push({width,interaction:'passed',bounds,errors});
      await page.close();
    }
    fs.writeFileSync('D:/PROGRAM/Tidal/docs/evidence/road-model-check.json',JSON.stringify(report,null,2));
    console.log(JSON.stringify(report));
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exit(1);});
