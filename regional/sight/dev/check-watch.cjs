// The same offline route from a local folder with a space and Chinese name.
const assert=require('node:assert/strict')
const {chromium}=require('playwright')
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto')
const {fileURLToPath,pathToFileURL}=require('node:url')
const staging=process.argv[2]||'viewer-kit'
assert(/^[A-Za-z0-9_-]+$/.test(staging))
const stage=path.resolve(__dirname,'../../../build/regional/sight',staging)
const root=path.join(stage,'离线演示 Tidal')
const file=n=>pathToFileURL(path.join(root,n)).href
const manifest=crypto.createHash('sha256').update(fs.readFileSync(path.join(root,'CONTENTS.sha256'))).digest('hex')
async function run(){
 const b=await chromium.launch({channel:'msedge',headless:true})
 try{
  const p=await b.newPage({viewport:{width:1300,height:900},offline:true})
  const errors=[],seen=new Set(),sequences=new Set()
  p.on('pageerror',e=>errors.push(e.message))
  p.on('request',req=>{
    const u=req.url()
    if(!u.startsWith('file:')||!fileURLToPath(u).startsWith(root+path.sep))errors.push('Nonlocal content')
  })
  async function verify(name){
   const current=fileURLToPath(p.url())
   assert.equal(path.basename(current),name+'.html')
   seen.add(name)
   await p.waitForLoadState('domcontentloaded')
   if(name!=='Tidal-Comparison'){
     await p.waitForFunction(()=>{const a=document.querySelector('video');return a&&a.readyState>=2&&!a.seeking&&a.duration>1},null,{timeout:18000})
     sequences.add(name)
     assert.equal(await p.evaluate(()=>document.querySelector('video').error===null),true)
   }
   for(const v of await p.locator('a').evaluateAll(xs=>xs.map(x=>x.href))){
     const f=fileURLToPath(v);assert(f.startsWith(root+path.sep)&&fs.existsSync(f))
   }
   assert(await p.evaluate(()=>document.body.scrollWidth<=innerWidth))
  }
  async function link(locator,expected){
   await Promise.all([p.waitForURL(u=>u.pathname.endsWith('/'+expected+'.html')),p.locator(locator).first().click()])
   await verify(expected)
  }
  await p.goto(file('Tidal-Vision.html'))
  await verify('Tidal-Vision')
  await p.locator('#pm').click()
  await p.waitForFunction(()=>side===1&&v.readyState>=2&&!v.seeking)
  await link('a[href="Tidal-Comparison.html"]','Tidal-Comparison')
  assert.equal(await p.evaluate(()=>raw.rounds),75)
  await p.locator('#subset summary').click()
  await p.locator('#siteMap button').nth(14).click()
  await p.locator('#inspectVote').click()
  assert.equal(await p.locator('#method').inputValue(),'array')
  await link('a[href="Tidal-Camera-Lab.html"]','Tidal-Camera-Lab')
  let sites=0
  for(const [place,url] of [['dam03','spanA'],['dam05','spanB'],['dam02','side']]){
    await p.goto(file('Tidal-Camera-Lab.html')+'#'+place)
    await p.waitForFunction(k=>scene.key===k&&v.readyState>=2&&!v.seeking,place)
    await link('#paired','Tidal-Mounts')
    await p.waitForFunction(id=>scene.id===id&&v.readyState>=2&&!v.seeking,url)
    assert.equal(await p.locator('#original').getAttribute('href'),'Tidal-Camera-Lab.html#'+place)
    await link('#original','Tidal-Camera-Lab')
    await p.waitForFunction(k=>scene.key===k&&v.readyState>=2&&!v.seeking,place)
    sites++
  }
  const reel=JSON.parse(fs.readFileSync(path.join(stage,'../highlights/reel.json'),'utf8'))
  await p.goto(file('Tidal-Highlights.mp4'))
  await p.waitForFunction(()=>document.querySelector('video')?.readyState>=2)
  const response=await p.evaluate(async total=>{
    const v=document.querySelector('video');v.pause()
    for(const t of [.1,total/2,total-.1]){
     const end=new Promise((ok,err)=>{const timer=setTimeout(()=>err(new Error('seek')),6000)
          v.addEventListener('seeked',()=>{clearTimeout(timer);ok()},{once:true})})
     v.currentTime=t;await end
     if(Math.abs(v.currentTime-t)>.04)return false
    }
    return !v.error&&v.videoWidth===1600&&v.videoHeight===900&&Math.abs(v.duration-total)<.05
  },reel.frames/reel.fps)
  assert(response)
  assert.equal(seen.size,4);assert.equal(sequences.size,3);assert.deepEqual(errors,[])
  const log={manifest,offline:true,sites,pages:seen.size,sequences:sequences.size,errors,preview:response,browser:b.version()}
  console.log(log)
  fs.writeFileSync(path.join(stage,'navigation.json'),JSON.stringify(log,null,2)+'\n')
 }finally{await b.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
