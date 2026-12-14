// Offline QA for the local file page built by viewer.py.
const { chromium } = require('playwright')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { pathToFileURL } = require('node:url')
const root = path.resolve(__dirname, '../../..')
const work = path.join(root,'build/regional/show/viewer')
fs.mkdirSync(work, { recursive:true })

async function test(){
  const browser = await chromium.launch({channel:'msedge',headless:true})
  try {
    const page=await browser.newPage({viewport:{width:1440,height:990},offline:true})
    const errors=[]
    page.on('pageerror',e=>errors.push(e.message))
    page.on('request',r=>{if(/^https?:/.test(r.url()))errors.push('Network access '+r.url())})
    const file=path.join(root,'output/Tidal-Regional.html')
    const url=pathToFileURL(file).href
    await page.goto(url)
    await page.waitForFunction(()=>video.readyState>=1||video.error,{},{timeout:18000})
    assert.equal(await page.locator('#offline').isVisible(),false,'MP4 unavailable')
    const [duration,n]=await page.evaluate(()=>[video.duration,data.frames])
    assert(Math.abs(duration-n/30)<.06)
    const ledger = page.locator('#trials tr')
    for(let d=0;d<3;d++){
      await page.locator('#demand button').nth(d).click()
      assert.equal(await ledger.count(),4)
      const values=await ledger.evaluateAll(trs=>trs.map(r=>[...r.cells].map(c=>c.innerText)))
      assert.equal(new Set(values.map(v=>v.slice(0,2).join(' '))).size,4)
      if(d===2)assert(values.every(v=>v[6]==='0'))
    }
    let tested=0
    for(let d=0;d<2;d++){
      await page.locator('#shift button').nth(d).click()
      for(const target of [2,3,4,5,7,10]){
        await page.locator('#chapters button[data-chapter="'+target+'"]').click()
        await page.waitForFunction(([d,target])=>!video.seeking&&video.readyState>=2&&
          data.clips[d].chapters[target].title.endsWith(document.getElementById('phase').innerText),[d,target],{timeout:9500})
        const match=await page.evaluate(d=>{
          const scene=data.clips[d], sample=scene.frames[Math.floor(video.currentTime*30)-scene.start]
          return sample.slice(1,5).every((v,j)=>v===+document.getElementById(['fw','aw','fp','ap'][j]).textContent)
        },d)
        assert(match)
        tested++
      }
    }
    await page.locator('#shift button').first().click()
    await page.locator('#chapters button[data-chapter="3"]').click()
    await page.waitForFunction(()=>!video.seeking)
    await page.locator('#chart').focus()
    await page.keyboard.press('ArrowRight')
    await page.waitForFunction(()=>!video.seeking)
    await page.evaluate(()=>window.scrollTo(0,0))
    await page.screenshot({path:path.join(work,'desktop.png'),fullPage:true})
    await page.locator('#chart').click({position:{x:150,y:59}})
    const t=Number(await page.locator('#chart').getAttribute('aria-valuenow'))
    assert(t>900&&t<4000)
    for(const width of [390,780,1100,1580]){
      await page.setViewportSize({width,height:890})
      const sizes=await page.evaluate(()=>[document.body.scrollWidth,innerWidth])
      assert.equal(sizes[0],sizes[1])
      if(width===390)await page.screenshot({path:path.join(work,'narrow.png'),fullPage:true})
    }
    const html=fs.readFileSync(file,'utf8').replace('src="Tidal-Regional.mp4"','src="unavailable-film.mp4"')
    const backup=path.join(work,'offline.html')
    fs.writeFileSync(backup,html)
    await page.goto(pathToFileURL(backup).href)
    await page.waitForSelector('#offline',{state:'visible'})
    await page.locator('#shift button').last().click()
    await page.locator('#chapters button[data-chapter="10"]').click()
    assert.equal(await page.locator('#ap').textContent(),'200')
    assert.deepEqual(errors,[])
    console.log('Passed',n,'frames in',duration,'s /',tested,'chapter seeks, 12 controls, 4 widths, keyboard and missing media.')
  }finally{await browser.close()}
}
test().catch(e=>{console.error(e);process.exitCode=1})
