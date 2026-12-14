// Play the offline game exposures. Reconcile frame, overlay and event indices.
const {chromium}=require('playwright')
const path=require('node:path')
const {pathToFileURL}=require('node:url')
const fs=require('node:fs')
const assert=require('node:assert/strict')
const root=path.resolve(__dirname,'../..'),file=path.join(root,'output/Tidal-Camera-Lab.html')
const work=path.join(root,'build/regional/vision/held-view')
async function start(){
 const browser=await chromium.launch({channel:'msedge',headless:true})
 try{
  const p=await browser.newPage({viewport:{width:1400,height:935},offline:true})
  const errors=[]
  p.on('pageerror',e=>errors.push(e.message))
  p.on('request',r=>{if(/^https?:/.test(r.url()))errors.push(r.url())})
  await p.goto(pathToFileURL(file).href)
  await p.waitForFunction(()=>v.readyState>=2||v.error)
  assert(await p.locator('#missing').isHidden(),'Camera movie')
  const [n,seconds,total]=await p.evaluate(()=>[scenes.length,v.duration,pack.n])
  assert.equal(n,10);assert.equal(total,8960);assert(Math.abs(seconds-total/24)<.05)
  const synced=async index=>{
    await p.waitForFunction(i=>current===i&&!v.seeking&&v.readyState>=2&&
        Math.floor(v.currentTime*rate+.0001)===i,index,{timeout:8000})
    const ok=await p.evaluate(()=>{
      const k=current-scene.start
      return Number($('position').value)===k&&$('clock').textContent==='#'+k+' / '+(scene.n-1)
        && $('boxes').textContent===scene.model[k].length+' / '+scene.reference[k].length
        && $('id').textContent===scene.key.toUpperCase()
    })
    assert(ok,'Exposure and readout disagree at '+index)
  }
  let count=0,events=0
  const seen=new Set()
  for(let i=0;i<n;i++){
    const home=i*896
    await p.locator('#view').selectOption(String(i));await synced(home)
    const expected=await p.evaluate(()=>scene.stats.true+scene.stats.false)
    assert.equal(await p.locator('#events button').count(),expected)
    events+=expected
    for(const j of [1,2,3,4,5,0]){
      await p.locator('#filters button').nth(j).click()
      const matches=p.locator('#events button')
      const wanted=await p.evaluate(j=>scene.events.filter(groups[j][1]).length,j)
      assert.equal(await matches.count(),wanted)
      if(wanted){
        const first=matches.first(),target=Number(await first.getAttribute('data-pos'))
        await first.click();await synced(home+target);count++;seen.add(j)
        assert(await p.locator('.event.current').count()>0)
      }
    }
    await p.locator('#position').evaluate(el=>{el.value=442;el.dispatchEvent(new Event('input'))})
    await synced(home+442)
    await p.locator('#truth').check()
    if([0,4,6,8].includes(i))await p.screenshot({path:path.join(work,'view-'+i+'.png'),fullPage:true})
    await p.locator('#clean').click()
    const nonempty=()=>p.evaluate(()=>c.getImageData(0,0,1280,720).data.some(k=>k!==0))
    assert(!await nonempty())
    await p.locator('#errors').check()
    assert(await nonempty())
    await p.locator('#errors').uncheck()
    await p.locator('#truth').uncheck()
  }
  await p.locator('#left').click();await synced(8*896)
  await p.locator('#right').click();await synced(9*896)
  await p.locator('#step').click();await synced(9*896+1)
  await p.locator('#back').click();await synced(9*896)
  await p.keyboard.press('ArrowLeft');await synced(9*896-1)
  await p.locator('#play').click()
  await p.waitForFunction(()=>active===9&&local>10)
  await p.locator('#play').click()
  for(const w of [320,390,580,834,836,1020,1220,1560]){
    await p.setViewportSize({width:w,height:900})
    assert(await p.evaluate(()=>document.body.scrollWidth<=innerWidth),'overflow at '+w)
    if(w===390)await p.screenshot({path:path.join(work,'mobile.png'),fullPage:true})
    if(w===836)await p.screenshot({path:path.join(work,'mid.png'),fullPage:true})
  }
  assert.deepEqual(errors,[])
  const result={frames:total,clips:n,events,decodedSeeks:count,filters:[...seen].sort(),widths:8,
            offline:true,errors,browser:browser.version()}
  console.log(result)
  fs.writeFileSync(path.join(work,'checks.json'),JSON.stringify(result,null,2)+'\n')
 }finally{await browser.close()}
}
start().catch(e=>{console.error(e);process.exitCode=1})
