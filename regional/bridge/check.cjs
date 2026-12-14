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
    if(!sync){
      const station=await p.evaluate(()=>{
        const a=scene.install,c=a.choice
        if($('siting').hidden||$('pulses').querySelectorAll('b').length!==c.near+c.far||
           $('pulses').querySelectorAll('i').length!==(a.frame===null?0:2)||
           $('sitRows').querySelector('.winner td').textContent!==(c.placement==='low'?'低位':'原位'))throw Error('site check')
        if(!($('screenAll').textContent.includes(source.survey.screen.matched+' 次')&&
             $('screenNew').textContent.includes(source.additional.high.true+' 次')))throw Error('new map check')
        return a.frame??255
      })
      await p.locator('#look').click();await verify(segment.t+station)
      await p.locator('#testHalf').click();await verify(segment.t+256)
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
  await p.evaluate(()=>scrollTo(0,0))
  if(!sync){
    await p.locator('#curbLink').click()
    const audit=await p.evaluate(async()=>{
      let images=0,diffs=0,both=0
      function activate(id,q){
        const node=$(id);node.value=String(q);node.dispatchEvent(new Event('change'))
      }
      for(const [town,c] of source.curb.entries()){
        activate('curbTown',town)
        if(c.groups.length!==6)throw Error('street count')
        for(const [g,t] of c.groups.entries()){
          activate('curbSite',Math.floor(g/2));activate('curbHeight',g%2)
          if(!$('disagree').disabled){
            $('disagree').click()
            const r=t.frames[+$('pollPosition').value]
            if(r.measure[0][0]===r.measure[1][0])throw Error('difference locator')
          }
          for(const [j,f] of t.frames.entries()){
            const k=$('pollPosition');k.value=String(j);k.dispatchEvent(new Event('input'))
            const photo=$('curbImg');await photo.decode()
            if(photo.naturalWidth!==640||photo.naturalHeight!==360||photo.src!=='data:image/jpeg;base64,'+f.image||
              !$('curbStamp').textContent.includes('图像帧 '+f.id+' ·')||!$('curbClock').textContent.endsWith('模拟帧 '+f.t)||
              $('newBand').getAttribute('points')!==t.road.map(v=>v.join(',')).join(' '))throw Error('image clock')
            const rows=[...$('curbData').rows]
            if(rows.length!==3||rows.some((r,k)=>r.cells[1].textContent!==f.measure[k][1].toFixed(2)||r.cells[2].textContent!==f.measure[k][2].toFixed(2)))throw Error('width accounting')
            if(f.measure[0][0]!==f.measure[1][0])diffs++
            if(f.measure[2][0]!==2)both++
            images++
          }
        }
      }
      activate('curbTown',0);activate('curbSite',1);activate('curbHeight',0)
      return {images,diffs,activeViews:both}
    })
    result.curb=audit
    assert(audit.images>=132)
    const before=Number(await p.locator('#pollPosition').inputValue())
    await p.locator('#nextPoll').click();assert.equal(Number(await p.locator('#pollPosition').inputValue()),before+1)
    await p.locator('#oldPoll').click();assert.equal(Number(await p.locator('#pollPosition').inputValue()),before)
    await p.locator('#linesOn').click();assert(!await p.locator('#bounds').isVisible())
    await p.locator('#linesOn').click();assert(await p.locator('#bounds').isVisible())
    await p.evaluate(()=>scrollTo(0,0))
  }
  const sizes=[320,390,540,695,696,810,842,1090,1420,1600]
  for(const w of sizes){
    await p.setViewportSize({width:w,height:925})
    await p.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
    assert(await p.evaluate(()=>document.body.scrollWidth<=innerWidth&&plates.every(a=>a.lens.clientWidth>250)
      &&$('timeline').width>235),'width '+w)
    if(!sync&&[390,1420].includes(w)){
      await p.locator('#curb').screenshot({path:path.join(stage,'width-'+w+'.png')})
      await p.evaluate(()=>scrollTo(0,0))
    }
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
