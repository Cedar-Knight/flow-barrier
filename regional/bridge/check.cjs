// Check both camera panels and event clocks against actual local video seeks.
const {chromium}=require('playwright')
const fs=require('node:fs'),path=require('node:path')
const {pathToFileURL}=require('node:url'),assert=require('node:assert/strict')
const digest=file=>require('node:crypto').createHash('sha256').update(fs.readFileSync(file)).digest('hex')
const sync=process.argv.includes('--sync-test'),root=path.resolve(__dirname,'../..')
const stage=path.join(root,'build/regional/bridge',sync?'synchronization':'media')
const page=path.join(sync?stage:path.join(root,'output'),'Tidal-Mounts.html')
async function check(){
 const browser=await chromium.launch({channel:'msedge',headless:true})
 try{
  const p=await browser.newPage({viewport:{width:1420,height:940},offline:true})
  const errors=[]
  p.on('pageerror',e=>errors.push(String(e)))
  p.on('request',r=>{if(!r.url().startsWith('file:'))errors.push(r.url())})
  const report=JSON.parse(fs.readFileSync(path.join(stage,'page.json'),'utf8'))
  assert.equal(report.html,digest(page))
  assert.equal(report.sync,sync)
  await p.goto(pathToFileURL(page).href)
  await p.waitForFunction(()=>v.readyState>=2&&!v.seeking&&frame>=0)
  const seeks=[]
  async function verify(number){
   await p.waitForFunction(n=>!v.seeking&&v.readyState>=2&&frame+scene.start===n&&Math.floor(v.currentTime*source.fps+1e-5)===n,number,{timeout:9000})
   assert(await p.evaluate(()=>plates.every(a=>a.check.textContent.length>2&&a.lens.width===640&&a.lens.height===360)&&
     $('seek').value===String(frame)&&!$('detail').textContent.includes('undefined')))
   seeks.push(number)
  }
  const result=await p.evaluate(()=>{
    if(v.videoWidth!==1280||v.videoHeight!==360||Math.abs(v.duration-source.total/source.fps)>.05)throw Error('movie')
    let count=0
    for(const [i,t] of sets.entries()){
      populate(i)
      if(!source.sync&&$('original').getAttribute('href')!=='Tidal-Camera-Lab.html#'+t.location.toLowerCase())throw Error('original site')
      if(plates.length!==2||$('pick').options.length!==t.events.length)throw Error('event list')
      for(const [k,e] of t.events.entries()){
        inspect(k);count++
        if(!$('detail').textContent.includes(labels[ncase(e)])||$('pick').value!==String(k))throw Error('label')
      }
      for(const [j,eye] of t.eyes.entries()){
        const all=t.events.reduce((a,b)=>a+b[j+2],0)
        if(all!==eye.result.matched||eye.result.true!==t.events.length||eye.lines[0]<=eye.lines[1])throw Error('truth')
      }
    }
    return {events:count,frames:source.total,sites:sets.length,video:source.hash}
  })
  for(const key of ['events','frames','sites'])assert.equal(report[key],result[key])
  assert.equal(result.video,digest(page.replace('.html','.mp4')))
  for(const s of [0,2,1]){
    await p.locator('#where button').nth(s).click()
    const segment=await p.evaluate(i=>({t:sets[i].start,n:sets[i].times.length,c:sets[i].events.length}),s)
    await verify(segment.t)
    for(const i of [Math.floor(segment.n/2),segment.n-1]){
      await p.locator('#seek').evaluate((a,f)=>{a.value=f;a.dispatchEvent(new Event('input'))},i)
      await verify(segment.t+i)
    }
    if(segment.c){
      await p.locator('#pick').selectOption('0')
      const first=await p.evaluate(()=>scene.start+scene.events[0][0])
      await verify(first)
      const choices=await p.locator('#filter').evaluate(n=>[...n.options].filter(z=>!z.disabled).map(z=>z.value))
      for(const k of choices){
        await p.locator('#filter').selectOption(k)
        const info=await p.evaluate(()=>[ncase(scene.events[focus]),scene.start+scene.events[focus][0]])
        if(k!=='-1')assert.equal(info[0],Number(k))
        await verify(info[1])
      }
      await p.locator('#filter').selectOption('-1')
    }
  }
  await p.locator('#where button').first().click()
  await verify(0)
  await p.locator('#step').click();await verify(1)
  await p.locator('#timeline').focus();await p.keyboard.press('ArrowRight');await verify(2)
  await p.locator('#back').click();await verify(1)
  await p.locator('#rate').selectOption('1.5')
  await p.locator('#play').click()
  await p.waitForFunction(()=>frame>18&&v.playbackRate===1.5,null,{timeout:6500})
  await p.locator('#play').click();await p.waitForFunction(()=>v.paused)
  await p.locator('#clean').click()
  assert(await p.evaluate(()=>clean))
  await p.locator('#clean').click()
  const present=await p.evaluate(()=>{
    const i=sets.findIndex(r=>r.events.some(e=>ncase(e)===1))
    let n=0
    if(i<0)n=Math.floor(sets[0].events.length/2)
    else n=sets[i].events.findIndex(e=>ncase(e)===1)
    const scene0=sets[Math.max(0,i)],t=scene0.start+(scene0.events[n]?.[0]||0)
    jump(t,scene0.events[n]?n:undefined);return t
  })
  await verify(present)
  const sizes=[320,390,540,695,696,810,842,1090,1420,1600]
  for(const w of sizes){
    await p.setViewportSize({width:w,height:925})
    await p.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
    assert(await p.evaluate(()=>document.body.scrollWidth<=innerWidth&&plates.every(a=>a.lens.clientWidth>250)
      &&$('timeline').width>235),'width '+w)
    if([390,696,1420].includes(w))await p.screenshot({path:path.join(stage,'mounts-'+w+'.png'),fullPage:true})
  }
  if(!sync){
    const links=await p.locator('a').evaluateAll(el=>el.map(x=>x.getAttribute('href')))
    for(const ref of links)assert(fs.existsSync(path.resolve(path.dirname(page),ref.split('#')[0])),ref)
  }
  const broken=path.join(stage,'missing.html')
  fs.writeFileSync(broken,fs.readFileSync(page,'utf8').replace('src="Tidal-Mounts.mp4"','src="absent.mp4"'))
  await p.goto(pathToFileURL(broken).href)
  await p.waitForSelector('#missing',{state:'visible',timeout:7000})
  await p.locator('#where button').last().click()
  assert(await p.evaluate(()=>broken&&side===2&&!$('missing').hidden))
  assert.deepEqual(errors,[])
  const output={...result,offline:true,sync,seeks:seeks.length,widths:sizes.length,missing:true,
                version:browser.version(),errors,html:digest(page)}
  fs.writeFileSync(path.join(stage,'checked.json'),JSON.stringify(output,null,2)+'\n')
  console.log(output)
 }finally{await browser.close()}
}
check().catch(e=>{console.error(e);process.exitCode=1})
