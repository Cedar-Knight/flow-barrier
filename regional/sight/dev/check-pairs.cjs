// Validate the numerical replay across every published session in offline Edge.
const { chromium }=require('playwright')
const assert=require('node:assert/strict'),crypto=require('node:crypto')
const {pathToFileURL}=require('node:url')
const path=require('node:path'),fs=require('node:fs')
const root=path.resolve(__dirname,'../../..')
const work=path.join(root,'build/regional/sight/comparison')
const live=!process.argv.includes('--preview')
const file=live?path.join(root,'output/Tidal-Comparison.html'):path.join(work,'preview.html')
const hash=f=>crypto.createHash('sha256').update(fs.readFileSync(f)).digest('hex')
async function test(){
 const b=await chromium.launch({channel:'msedge',headless:true})
 try{
  const status=JSON.parse(fs.readFileSync(path.join(work,live?'page.json':'preview.json'),'utf8'))
  assert.equal(status.complete,live)
  assert.equal(hash(file),status.page)
  const p=await b.newPage({viewport:{width:1420,height:900},offline:true})
  const errors=[]
  p.on('pageerror',e=>errors.push(e.message))
  p.on('request',r=>{if(!r.url().startsWith('file:'))errors.push(r.url())})
  await p.goto(pathToFileURL(file).href)
  assert.deepEqual(errors,[])
  const result=await p.evaluate(()=>{
    const ok=(q,msg)=>{if(!q)throw Error(msg)}
    const perArm=arm=>arm.events.reduce((sum,e)=>sum+e[3]-e[0],0)
    if(raw.sensitivity){
      const examine=raw.sensitivity.peaks
      ok($('sensitivity').rows.length===methods.length,'sensitivity table')
      for(const [i,method] of methods.entries()){
        const entry=examine.methods[method.id]
        ok(Math.abs(entry.gain-method.gain)<1e-7&&$('sensitivity').rows[i].cells[4].textContent===ratio(1-entry.active/examine.fixed),'fixed control arithmetic')
      }
    }
    let paths=0,rawTicks=0,knots=0,scans=0,stepCount=0
    ok(pins.length===417&&pins.every(q=>q.length===69),'rig')
    for(const shape of pins){
      for(let i=1;i<shape.length;i++){
        const [x,z]=shape[i],[a,b]=shape[i-1]
        ok(Math.abs(Math.hypot(x-a,z-b)-2)<1e-10,'rigid link')
      }
    }
    let ticks=0,actions=0
    if(raw.subset){
      const q=raw.subset
      ticks=q.clock.length;actions=q.changes
      ok(ticks===q.trials&&q.clock.every(x=>x[6].length===16),'subset count')
      ok(q.independent_checks===15*ticks,'isolated inputs')
      const cells=[...document.querySelectorAll('#siteMap button')]
      ok(cells.length===25&&q.rigs.length===16&&q.locations.length===5,'site selection')
      const evaluated=new Set()
      for(let i=0;i<=25;i++){
        const a=i===25?15:q.rigs.findIndex(z=>z.sites.length===(Math.floor(i/5)===(i%5)?1:2)&&
          z.sites.includes(q.locations[i%5])&&z.sites.includes(q.locations[Math.floor(i/5)]))
        evaluated.add(a)
        const button=i===25?$('allSites'):cells[i];button.click()
        const words=$('response').textContent
        ok(button.getAttribute('aria-pressed')==='true'&&words&&!words.includes('undefined')&&$('design').textContent,'active design')
        let changes=0,venn=0,offers=0,hit=0,agree=0,valid=0
        for(const [b,p,t,w,ref,mask,orders] of q.clock){
          const actual=trials.find(k=>k.profile===p&&b===k.block&&k.method==='array')
          const poll=actual.ballots[t/128]
          ok(poll[0]===t&&poll[1]===w&&poll[2]==='sensor'&&poll[5]===orders[15],'array provenance')
          changes+=Number(ref!==w);offers+=Number(orders[a]!==w)
          hit+=Number(ref!==w&&ref===orders[a]);agree+=Number(ref===orders[a])
          venn+=Number(ref!==w||orders[a]!==w);valid+=(mask>>a)&1
        }
        const s=q.rigs[a].score
        ok(s.usable===valid&&changes===s.changes&&offers===s.requests&&s.matched===hit&&s.agreed===agree,'subset arithmetic')
        ok($('opportunity').options.length===venn,'event projection')
        if(offers+changes)ok($('actionScore').textContent.includes((2*hit/(offers+changes)).toFixed(2)),'subset F1')
        for(const v of Array.from($('opportunity').options)){
          $('opportunity').value=v.value;$('opportunity').onchange()
          const [b,p,t]=q.clock[Number(v.value)]
          $('inspectVote').onclick()
          ok(run.method==='array'&&run.profile===p&&run.block===b&&seek===t,'wrong exposure jump')
        }
      }
      ok(evaluated.size===16,'missing rig')
      cells[12].click()
    }
    let count=0,segments=0,vehicle=0,requests=0,steps=0,sites=0
    const refs=new Set()
    for(const r of trials){
      navigate(r.method,r.profile,r.block)
      ok(run===r,'wrong trial')
      refs.add(r.tape)
      const a=r.directions[0],b=r.directions[1]
      ok($('vehicle').options.length===a.n&&a.n===b.n,'request count')
      ok($('gain').textContent===ratio(1-perArm(b)/perArm(a)),'time saving')
      for(const [j,q] of lines.entries()){
        ok(Math.max(...q.q)===r.directions[j].peak,'queue peak')
        ok(q.q.reduce((s,x)=>s+x,0)===r.directions[j].queue_time,'queue integral')
      }
      for(const t of [0,128,511,3072,5376,r.end]){
        show(t)
        const vals=[...$('counts').rows].map(x=>[...x.cells].slice(1).map(c=>Number(c.textContent)))
        ok(vals[1].every((n,j)=>n===lines[j].q[t]),'queue counter')
        ok(vals[0].every((n,j)=>n===vals.slice(1).reduce((a,r)=>a+r[j],0)),'stock')
        if(t===r.end)ok(vals[4].every(n=>n===a.n),'incomplete')
      }
      for(const [i,z] of r.ballots.entries()){
        const [tick,lanes,reason,ready,request,order,why,polls]=z
        explain(tick)
        ok(i*128===tick&&$('iteration').textContent==='帧 '+tick,'decision clock')
        ok($('voters').children.length===run.sensors&&polls.length===run.sensors,'station count')
        ok(!$('decision').innerText.includes('undefined')&&!$('voting').innerText.includes('NaN'),'label')
        if(why==='joint'){
          ok(polls.length>=2&&$('voters').querySelectorAll('.receiver').length===1,'receiving end')
          ok($('voters').querySelectorAll('.supports').length>=(polls.length===5?4:2),'support')
        }else ok(!$('voters').querySelector('.receiver'),'receiving label on local site')
        for(const [k,rec] of polls.entries()){
           const cells=$('voters').rows[k].cells
           ok(cells.length===7&&Number(cells[0].parentNode.dataset.station)===rec[0],'column order')
           if(rec[1]==='fresh')ok(cells[2].textContent===rec[10]+' / '+rec[11]&&cells[3].textContent===rec[5].toFixed(2)+' / '+rec[6].toFixed(2),'aggregate')
           else ok(cells[2].textContent==='—','stale')
           sites++
        }
        steps++
      }
      show(0)
      $('nextVote').click()
      ok(seek===128,'step iteration')
      $('prevVote').click()
      ok(!seek&&$('prevVote').disabled,'back')
      if(r.moves.length){$('grant').click();ok(seek===r.moves[0][2],'first loan')}
      else ok($('grant').disabled,'unexpected loan')
      ok(r.road.tracks.length===a.n&&$('seeShift').disabled===!r.moves.length,'road coverage')
      for(const [ix,path] of r.road.tracks.entries()){
        paths++
        rawTicks+=path[0]-path[2]+1
        ok(path.length%3===2&&!trackAt(path,path[2]-1,true)&&!trackAt(path,path[0]+1,true),'visible interval')
        const s=b.events[ix][4]===1?-1:1
        ok(trackAt(path,path[1],false)[0]*s>=-.001&&trackAt(path,path[1]-1,false)[0]*s<=.001,'travel direction')
        for(let k=2;k<path.length;k+=3){
          const t0=path[k],x=path[k+1]/1000,y=path[k+2]/1000
          const p0=trackAt(path,t0,false)
          ok(x===p0[0]&&y===p0[1]&&Math.abs(x)<=79.001,'native position')
          if(k>2){
            const t=path[k-3],mid=(t0+t)/2
            const source=trackAt(path,mid,false)
            const smooth=trackAt(path,mid,true)
            ok(source[0]===path[k-2]/1000&&source[1]===path[k-1]/1000&&
                Math.abs(smooth[0]-(x+source[0])/2)<1e-9&&Math.abs(smooth[1]-(y+source[1])/2)<1e-9,'interpolation')
          }
          knots++
        }
      }
      let split=2
      for(const move of r.moves){
        const [old,next,c,d,e,f]=move
        ok(old===split&&e-d===416&&f-e===128,'timing')
        ok(phase(c-1).startsWith(old+'+')&&phase(c)==='封口清空','closing')
        ok(phase(d).includes('移')&&phase(e)==='反向后复核'&&phase(f).startsWith(next+'+'),'moving')
        for(let t=c;t<=f;t++){
          const u=laneState(t)
          scans++
          if(t===f)ok(u.closed===-1&&u.inCount===next,'restored')
          else{
            ok(u.inCount===old&&u.closed===Math.min(old,next)&&u.sign===next-old,'lane access')
            if(t>=d)ok(u.status[1]===0&&u.status[2]===0&&u.status[3]===1,'vehicle present')
          }
          if(t>=d&&t<=e){stepCount++;ok(u.rail===t-d,'hinge time')}
        }
        const mid=d+208
        show(mid)
        ok(hits.length===r.road.tracks.filter(z=>z[2]<=mid&&mid<=z[0]).length,'visible car count')
        ok(hits.every(v=>Math.abs(v[4]-5*(Math.min(old,next)-1.5))>1),'car in closed strip')
        ok($('physical').textContent.includes('已确认清空'),'interlock label')
        split=next;segments++
      }
      ok(split===2,'final split')
      for(const id of [0,a.n-1,Math.floor(a.n/2)]){
        choose(id);$('link').click()
        ok(selected===id&&seek===a.events[id][0],'vehicle clock')
        const cells=$('trip').rows[1].cells
        ok(Number(cells[1].textContent)-Number(cells[2].textContent)===delta[id],'delta')
        vehicle++
      }
      if(r.opposite_p95!==null){
        const k=r.profile==='Morning'?1:0
        const q=e=>e.events.filter(x=>x[4]===k).map(x=>x[3]-x[0]).sort((v,w)=>v-w)[42]
        ok(q(b)/q(a)===r.opposite_p95,'tail P95')
      }
      count++;requests+=a.n
    }
    ok(paths===raw.road.cars&&rawTicks===raw.road.poses&&knots===raw.road.states&&scans===raw.road.scans&&stepCount===raw.road.steps,'native trace totals')
    let stockPolls=0,stockSamples=0
    if(raw.stock){
      for(const key of ['array','ends']){
        const choice=raw.stock.rigs[key],records=trials.filter(t=>t.method===key)
        const accum={}
        let observed=0,neg=0
        for(const r of records){
          ok(r.census.length===2&&r.census.every(c=>c.length===41),'stock length')
          for(let j=0;j<41;j++){
            const t=128*(j+1)
            stockPolls++
            ok((r.census[0][j]?.at??null)===(r.census[1][j]?.at??null),'stock synchronisation')
            for(const axis of r.census){
              const z=axis[j]
              if(!z)continue
              ok(t-28<=z.at&&z.at<=t&&z.entered-z.left===z.truth&&z.incoming-z.outgoing===z.signed,'inventories')
              if(z.signed<0)neg++
              for(const field in choice.all.methods)accum[field]=(accum[field]||0)+Math.abs(z[field]-z.truth)
              observed++
            }
          }
        }
        stockSamples+=observed
        ok(observed===choice.all.samples&&neg===(choice.all.negative||0),'inventory totals')
        for(const [field,total] of Object.entries(accum))ok(Math.abs(total/observed-choice.all.methods[field].mae)<1.e-9,'inventory MAE')
      }
      ok(stockPolls===raw.stock.polls&&stockSamples===raw.stock.valid,'stock ledger')
    }
    return {stockPolls,stockSamples,count,segments,vehicle,steps,sites,ticks,actions,paths,rawTicks,knots,scans,stepCount,trips:requests*2,schedules:refs.size}
  })
  for(const [k,v] of Object.entries({steps:status.steps,count:status.rounds,segments:status.swaps,trips:status.trips,schedules:status.schedules}))assert.equal(result[k],v)
  if(live){assert.equal(result.count,75);assert.equal(result.schedules,15);assert.equal(result.trips,27400);assert.equal(result.stockPolls,1230)}
  await p.locator('#method').selectOption('centre')
  await p.locator('#profiles button').first().click()
  await p.locator('#block').selectOption('1')
  const frame=async()=>await p.evaluate(()=>seek)
  const t=await frame()
  await p.locator('#queue').focus()
  await p.keyboard.press('ArrowRight')
  assert.equal(await frame(),t+1)
  await p.locator('#play').click()
  await p.waitForFunction(t=>seek>=t+8,t)
  await p.locator('#play').click()
  assert.equal(await p.evaluate(()=>anim),0)
  await p.locator('#vehicle').selectOption('98')
  await p.locator('#moments button').nth(2).click()
  assert.equal(await p.locator('#state').textContent(),'护栏横移')
  await p.locator('#moments button').nth(3).click()
  await p.locator('#moments button').last().click()
  await p.evaluate(()=>window.scrollTo(0,0))
  for(const width of [320,390,534,768,844,1000,1210,1420,1600]){
    await p.setViewportSize({width,height:900})
    await p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
    assert(await p.evaluate(()=>document.body.scrollWidth<=innerWidth),'overflow '+width)
    assert(await p.evaluate(()=>['queue','deltas'].every(name=>{
      const c=$(name);return c.width>160&&c.getContext('2d').getImageData(0,0,c.width,c.height).data.some(v=>v)
    })),'empty graph')
    if([390,844,1420].includes(width))await p.screenshot({path:path.join(work,'comparison-'+width+'.png'),fullPage:true})
  }
  await p.locator('#seeShift').click()
  await p.waitForFunction(()=>anim&&seek>run.moves[0][3]+15)
  await p.locator('#pauseStreet').click()
  const stopped=await frame()
  await p.locator('#street').focus()
  await p.keyboard.press('ArrowLeft')
  assert.equal(await frame(),stopped-1)
  await p.locator('#smooth').uncheck()
  assert(await p.evaluate(()=>$('streetNote').textContent.includes('毫米')))
  await p.locator('#seeBack').click()
  await p.waitForFunction(()=>anim&&seek>run.moves[1][2])
  await p.locator('#pauseStreet').click()
  await p.locator('#smooth').check()
  for(const width of [320,390,760,842,1260,1420]){
    await p.setViewportSize({width,height:910})
    await p.evaluate(()=>show(run.moves[0][3]+193))
    assert(await p.evaluate(()=>document.body.scrollWidth<=innerWidth&&hits.length>0&&
        hits.every(([i,x,y])=>x>0&&x<$('street').clientWidth&&y>0&&y<$('street').clientHeight)),'street width '+width)
    if([390,842,1420].includes(width))await p.locator('.corridor').screenshot({path:path.join(work,'road-'+width+'.png')})
  }
  const car=await p.evaluate(()=>hits[Math.floor(hits.length/2)])
  await p.locator('#street').click({position:{x:car[1],y:car[2]}})
  assert.equal(await p.locator('#vehicle').inputValue(),String(car[0]))
  await p.locator('#follow').click()
  await p.waitForFunction(()=>hits.some(v=>v[0]===selected)&&anim)
  await p.waitForFunction(()=>!anim&&seek===run.road.tracks[selected][0],null,{timeout:20000})
  await p.evaluate(()=>{navigate('centre','Evening',1);show(run.moves[0][5]+50)})
  await p.locator('.corridor').screenshot({path:path.join(work,'evening-road.png')})
  await p.evaluate(()=>navigate('centre','Morning',1))
  if(await p.evaluate(()=>!!raw.stock)){
    assert.equal(await p.evaluate(()=>raw.stock.evidence),status.stock)
    await p.locator('#inventory summary').click()
    await p.locator('#openPair').click()
    assert.equal(await p.evaluate(()=>method),'ends')
    assert.equal(await p.locator('#stockRule option').count(),4)
    await p.locator('#stockRule').selectOption('correct_ends')
    await p.locator('#openArray').click()
    assert.equal(await p.locator('#stockRule option').count(),9)
    await p.locator('#stockWay').selectOption('1')
    await p.locator('#stockRule').selectOption('correct_five')
    await p.locator('#stockGraph').click()
    const sample=await p.evaluate(()=>stockIndex)
    await p.locator('#stockGraph').press('ArrowRight')
    assert.equal(await p.evaluate(()=>stockIndex),sample+1)
    await p.locator('#stockPrev').click()
    assert.equal(await p.evaluate(()=>stockIndex),sample)
    const valid=await p.evaluate(()=>{
      let inspected=0,negative=0,absent=0
      for(const r of trials.filter(q=>!!q.census)){
        navigate(r.method,r.profile,r.block)
        const nums=r.census[1]
        for(const index of [nums.findIndex(z=>z),nums.findIndex(z=>z&&z.signed<0),nums.findIndex(z=>!z)]){
          if(index<0)continue
          show(128*(index+1))
          const z=nums[index]
          if(!z){
            if(!$('stockBreakdown').hidden||$('stockDelta').textContent)throw Error('invalid stock render')
            absent++
          }else{
            if($('stockBreakdown').hidden||$('stockFacts').rows.length!==3||Number($('stockFacts').rows[2].cells[2].textContent)!==z.signed)
              throw Error('stock display receipt')
            if(z.signed<0){negative++;if(!$('stockExplain').textContent.includes('负数'))throw Error('missing drift warning')}
            inspected++
          }
        }
      }
      navigate('array','Morning',1)
      $('stockWay').value=0;$('stockRule').value='inlet'
      show(3072);stockDraw(true)
      return {inspected,negative,absent}
    })
    assert(valid.inspected>0)
    result.stockDisplay=valid
    for(const width of [320,350,390,620,880,920,921,1020,1420]){
      await p.setViewportSize({width,height:920})
      assert(await p.evaluate(()=>document.body.scrollWidth<=innerWidth&&$('inventory').open&&
           $('stockGraph').width>=200&&$('stockGraph').getBoundingClientRect().right<=innerWidth&&
           $('stockBreakdown').getBoundingClientRect().right<=innerWidth),'stock layout '+width)
      if([390,921,1420].includes(width))await p.locator('#inventory').screenshot({path:path.join(work,'stock-'+width+'.png')})
    }
    await p.locator('#inventory summary').click()
  }
  if(await p.evaluate(()=>!!raw.subset)){
    await p.locator('#subset summary').click()
    await p.locator('#siteMap button').nth(14).click()
    for(const width of [320,350,390,620,880,881,1020,1420]){
      await p.setViewportSize({width,height:970})
      assert(await p.evaluate(()=>document.body.scrollWidth<=innerWidth&&$('subset').open&&
        [...document.querySelectorAll('#siteMap button')].every(b=>b.scrollWidth<=b.clientWidth&&b.getBoundingClientRect().right<=innerWidth)),'subset overflow '+width)
      if([390,881,1420].includes(width))await p.locator('#subset').screenshot({path:path.join(work,'sites-'+width+'.png')})
    }
    await p.locator('#subset summary').click()
  }
  if(await p.evaluate(()=>!!raw.sensitivity)){
    await p.locator('#baseline summary').click()
    for(const width of [320,540,551,751,1020]){
      await p.setViewportSize({width,height:820})
      assert(await p.evaluate(()=>document.body.scrollWidth<=innerWidth&&!$('baseline').hidden&&$('baseline').open),'sensitivity layout')
    }
    await p.locator('#baseline summary').click()
  }
  if(await p.locator('#method option[value="array"]').count()){
    await p.locator('#method').selectOption('array')
    await p.locator('#grant').click()
    for(const width of [320,390,540,840,861,900,1420]){
      await p.setViewportSize({width,height:950})
      assert(await p.evaluate(()=>document.body.scrollWidth<=innerWidth&&$('voting').getBoundingClientRect().right<=innerWidth),'vote overflow '+width)
      if([390,861,1420].includes(width))await p.locator('.votes').screenshot({path:path.join(work,'ballot-'+width+'.png')})
    }
  }
  await p.locator('#profiles button').last().click()
  assert.equal(await p.locator('#opposite').textContent(),'—')
  await p.locator('#methods button').last().click()
  assert.equal(await p.evaluate(()=>method),await p.evaluate(()=>methods.at(-1).id))
  if(await p.evaluate(()=>!!raw.stock)){
    await p.goto(pathToFileURL(file).href+'#inventory')
    await p.waitForFunction(()=>method==='array'&&block===1&&profile==='Morning'&&seek===3072&&$('inventory').open)
    await p.goto(pathToFileURL(file).href+'#subset')
    await p.waitForFunction(()=>$('subset').open)
    await p.goto(pathToFileURL(file).href+'#baseline')
    await p.waitForFunction(()=>$('baseline').open)
    result.direct=3
    if(!await p.locator('#opening').isHidden()){
      await p.goto(pathToFileURL(file).href+'#opening')
      await p.waitForFunction(()=>$('opening').open)
      const sample=await p.evaluate(()=>trials.filter(x=>x.profile!=='Balanced').map(x=>({key:x.block+'-'+x.profile,id:x.method,day:x.profile,block:x.block,t:x.moves[0][2],opened:x.moves[0][5]})))
      const max=sample.reduce((a,b)=>a.opened>b.opened?a:b)
      const unique=new Set(sample.map(x=>x.key))
      assert.equal(await p.locator('#whichRush option').count(),unique.size)
      assert.equal(await p.locator('#firstLoans button').count(),5)
      for(const key of unique){
        await p.locator('#whichRush').selectOption(key)
        for(const ref of sample.filter(t=>t.key===key)){
          const row=p.locator('#firstLoans button[data-id="'+ref.id+'"]')
          assert.equal(await row.locator('strong small').textContent(),'第 '+ref.opened+' 帧开放')
          assert.equal(await row.locator('.loanBar i').count(),4)
        }
      }
      await p.locator('#slowest').click()
      assert.equal(await p.locator('#whichRush').inputValue(),max.key)
      for(const width of [320,390,540,780,781,950,1420]){
        await p.setViewportSize({width,height:950})
        assert(await p.evaluate(()=>document.body.scrollWidth<=innerWidth&&$('firstLoans').getBoundingClientRect().right<=innerWidth&&
           [...document.querySelectorAll('#firstLoans button')].every(b=>b.scrollWidth<=b.clientWidth+1)),'opening overflow '+width)
        if([390,781,1420].includes(width))await p.locator('#opening').screenshot({path:path.join(work,'opening-'+width+'.png')})
      }
      await p.locator('#firstLoans button[data-id="'+max.id+'"]').click()
      await p.waitForFunction(r=>method===r.id&&block===r.block&&profile===r.day&&seek===r.t-128,max)
      result.direct++
      result.timed=sample.length
    }else if(live)throw new Error('missing opening inspection')
  }
  if(live)for(const ref of await p.locator('a').evaluateAll(el=>el.map(x=>x.getAttribute('href'))))assert(fs.existsSync(path.resolve(path.dirname(file),ref)),ref)
  assert.deepEqual(errors,[])
  const checked={...result,browser:b.version(),widths:9,offline:true,errors,page:status.page}
  fs.writeFileSync(path.join(work,(live?'checked':'checked-preview')+'.json'),JSON.stringify(checked,null,2)+'\n')
  console.log(checked)
 }finally{await b.close()}
}
test().catch(e=>{console.error(e);process.exitCode=1})
