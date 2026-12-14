// Verify the exported, local file against the display journal and actual decoded seeks.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const path=require('node:path')
const fs=require('node:fs')
const {pathToFileURL}=require('node:url')
const dir=path.resolve(__dirname,'../../..'),html=path.join(dir,'output/Tidal-Vision.html')
const work=path.join(dir,'build/regional/sight/viewer')
fs.mkdirSync(work,{recursive:true})
async function check(){
 const browser=await chromium.launch({channel:'msedge',headless:true})
 try{
  const page=await browser.newPage({offline:true,viewport:{width:1440,height:980},locale:'zh-CN'})
  const errors=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.on('request',q=>{if(/^https?:/.test(q.url()))errors.push(q.url())})
  await page.goto(pathToFileURL(html).href)
  await page.waitForFunction(()=>v.readyState>=2||v.error,null,{timeout:15000})
  assert.equal(await page.locator('#alert').isVisible(),false,'Missing film')
  const [duration,total]=await page.evaluate(()=>[v.duration,frames])
  assert(Math.abs(total/30-duration)<.05,'Movie duration')
  const show=async (f)=>{
    await page.waitForFunction(i=>v.readyState>=2&&!v.seeking&&now===i&&Math.floor(v.currentTime*fps+.0001)===i,f,{timeout:9000})
    const ok=await page.evaluate(()=>{
      const s=scenes[side],r=s.series[now-s.fromFrame]
      return r.slice(2,6).every((v,j)=>v===+document.getElementById(['fWait','tWait','fPass','tPass'][j]).textContent)
           && +document.getElementById('seek').value===now
           && ([3,7].every(k=>now<s.chapters[k]||now>=s.chapters[k+1])
               ||document.getElementById('phase').textContent.endsWith(' '+Math.trunc(r[6]/100)+'%'))
           && (r.length>7?(r[11]===+document.getElementById('f').textContent&&r[12]===+document.getElementById('b').textContent):
               document.getElementById('f').textContent==='—')
    })
    assert(ok,'Queue or camera mismatch at '+f)
  }
  let steps=0
  for(const slot of [1,0]){
    await page.locator(slot?'#pm':'#am').click()
    await show(await page.evaluate(i=>scenes[i].fromFrame,slot))
    const marks=page.locator('#markers button')
    assert.equal(await marks.count(),6)
    for(const index of [5,3,1,0,4,2]){
      const el=marks.nth(index),f=Number(await el.getAttribute('data-frame'))
      await el.click();await show(f);steps++
      if(index===0){
        assert.equal(await page.evaluate(()=>scenes[side].series[now-scenes[side].fromFrame][10]),1)
        if(!slot)await page.screenshot({path:path.join(work,'lens.png'),fullPage:true})
      }
    }
    for(const index of [4,6,8,9]){
      const target=await page.evaluate(i=>{
        const t=scenes[side].chapters[i];seek.value=t;seek.dispatchEvent(new Event('input'));return t
      },index)
      await show(target);steps++
    }
  }
  await page.locator('#markers button').nth(2).click()
  const base=Number(await page.locator('#markers button').nth(2).getAttribute('data-frame'))
  await show(base)
  await page.keyboard.press('ArrowRight');await show(base+1)
  await page.locator('#prev').click();await show(base)
  await page.locator('#next').click();await show(base+1)
  await page.keyboard.press('ArrowLeft');await show(base)
  await page.locator('#speed').selectOption('1.5')
  await page.locator('#play').click()
  await page.waitForFunction(b=>now>=b+29&&v.playbackRate===1.5,base,{timeout:8000})
  await page.locator('#play').click()
  await page.waitForFunction(()=>v.paused)
  await page.locator('#speed').selectOption('1')
  const f=await page.evaluate(()=>{const t=scenes[0].chapters[3]+Math.floor((scenes[0].chapters[4]-scenes[0].chapters[3])*.43);jump(t);return t})
  await show(f)
  await page.evaluate(()=>scrollTo(0,0))
  await page.screenshot({path:path.join(work,'desktop.png'),fullPage:true})
  for(const w of [320,390,765,935,936,1098,1200,1600]){
    await page.setViewportSize({width:w,height:860})
    await page.waitForFunction(()=>document.getElementById('cursor')?.getAttribute('x1')>0)
    const dims=await page.evaluate(()=>[document.body.scrollWidth,innerWidth,document.querySelector('.screen').clientWidth])
    assert.equal(dims[0],dims[1],'overflow at '+w);assert(dims[2]>.48*w)
    if(w===390)await page.screenshot({path:path.join(work,'narrow.png'),fullPage:true})
    if(w===936)await page.screenshot({path:path.join(work,'tablet.png'),fullPage:true})
  }
  await page.locator('#plot').click({position:{x:121,y:63}})
  await page.waitForFunction(()=>!v.seeking&&now>0&&now<scenes[0].chapters[3])
  await show(await page.evaluate(()=>now))
  const bad=fs.readFileSync(html,'utf8').replace('src="Tidal-Vision.mp4"','src="file-not-present.mp4"')
  const test=path.join(work,'missing.html');fs.writeFileSync(test,bad)
  await page.goto(pathToFileURL(test).href)
  await page.waitForSelector('#alert',{state:'visible',timeout:8000})
  await page.locator('#pm').click();await page.locator('#markers button').last().click()
  assert.equal(await page.locator('#tPass').textContent(),'200')
  assert.deepEqual(errors,[])
  const record={total,duration,steps,numberOfWidths:8,seek:'pass',offline:true,missing:'pass',browser:browser.version(),errors}
  console.log(record);fs.writeFileSync(path.join(work,'results.json'),JSON.stringify(record,null,2)+'\n')
 }finally{await browser.close()}
}
check().catch(e=>{console.error(e);process.exitCode=1})
