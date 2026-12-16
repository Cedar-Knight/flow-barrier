// Exercise only the exported, local files. Requires Playwright and installed Edge.
const {chromium}=require('playwright');
const fs=require('node:fs');
const {pathToFileURL,fileURLToPath}=require('node:url');
const assert=require('node:assert/strict');
const path=require('node:path');
const root=path.resolve(__dirname,'../../..');
const source=pathToFileURL(path.join(root,'output/Tidal-City-Day1.html')).href;
const scratch=path.join(root,'build/regional/city');
async function test(){
    const browser=await chromium.launch({channel:'msedge',headless:true,args:['--mute-audio','--disable-extensions','--no-first-run']});
    try{
        const session=await browser.newContext({viewport:{width:1440,height:970},offline:true});
        const page=await session.newPage();
        page.setDefaultTimeout(8000);
        let requests=[],errors=[];
        page.on('pageerror',err=>errors.push(err.message));
        page.on('console',m=>{if(m.type()==='error')errors.push(m.text())});
        page.on('request',r=>requests.push(r.url()));
        const loaded=async()=>page.waitForFunction(()=>document.querySelector('video').readyState>=2);
        const seek=async n=>page.waitForFunction(frame=>{
            const v=document.querySelector('video');
            return v.readyState>=2 && !v.seeking && v.paused && Number(document.querySelector('#seek').value)===frame;
        },n);
        await page.goto(source);
        await loaded();
        const screen=async (name,width,height)=>{
            await page.setViewportSize({width,height});
            assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
            assert(await page.locator('button:visible').evaluateAll(ls=>ls.every(e=>e.scrollWidth<=e.clientWidth+1)));
            fs.mkdirSync(scratch,{recursive:true});
            await page.screenshot({path:path.join(scratch,name+'.png'),fullPage:true});
        };
        await screen('deck-wide',1440,955);
        const links=await page.locator('a').evaluateAll(all=>all.map(a=>a.href));
        for(const link of links){
            assert(link.startsWith('file:'));
            assert(fs.statSync(fileURLToPath(link)).size>100);
        }
        const urls=[];
        const list=await page.evaluate(()=>films);
        assert.equal(list.length,4);
        let count=0;
        for(let i=0;i<list.length;i++){
            const {file,indices,frames,fps}=list[i];
            await page.locator('nav button').nth(i).click();
            await loaded();
            const v=await page.locator('video').evaluate(v=>[v.currentSrc,v.duration,v.muted,v.paused,v.videoWidth,v.videoHeight]);
            assert(v[0].endsWith(file) && Math.abs(v[1]*fps-frames)<.1 && v[2] && v[3] && v[4]>=1280 && v[5]>=720,JSON.stringify(v));
            assert.equal(await page.locator('#raw').getAttribute('href'),file);
            urls.push(v[0]);
            for(let j=0;j<indices.length;j++){
                const [at,label]=indices[j];
                await page.locator('#points button').nth(j).click();
                await seek(at);
                const seconds=await page.locator('video').evaluate(v=>v.currentTime);
                assert(Math.abs(seconds*fps-at)<.2,label);
                assert((await page.locator('#points [aria-current=true]').textContent()).includes(label));
                count++;
                if(i===2 && j===3){
                    await screen('deck-incident',1280,800);
                    await screen('deck-mobile',390,840);
                    await page.setViewportSize({width:1240,height:850});
                }
            }
            assert.equal(await page.locator('#metrics').isVisible(),i===0);
            if(i===0){
                const moves=await page.evaluate(()=>{
                    const covered=new Set();
                    for(let k=0;k<1500;k++){
                        renderWindow(k);
                        const j=k<100||k>=1375?255:Math.floor((k-100)/5);
                        const [a,b]=now.windows[j].slice(2);
                        for(let n=0;n<4;n++){
                            if((a[n][0]<8||b[n][0]<8)!==(valueRows[2][n].textContent==='—'))throw Error('Empty display '+k);
                        }
                        if(j===255&&valueRows[2].map(d=>d.textContent).join('/')!=='+0.733/+8.052/+0.176/+6.191')throw Error('Wrong totals');
                        covered.add(shownWindow);
                    }
                    draw();
                    return covered.size;
                });
                assert.equal(moves,257);
                await page.locator('#points button').first().click();await seek(0);
                await page.click('#newer');await seek(100);
                assert.equal(await page.locator('#period').textContent(),'1 – 256 刻');
                assert.equal(await page.locator('#values tbody tr').first().locator('td').last().textContent(),'—');
                assert((await page.locator('#points [aria-current=true]').textContent()).includes('申请前'));
                for(const width of [320,375,650,720,959,961,1024,1151,1366,1920]){
                    await page.setViewportSize({width,height:790});
                    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'paired width '+width);
                }
                await screen('deck-window',390,844);
                await page.setViewportSize({width:1240,height:850});
                await page.click('#older');await seek(0);
                await page.locator('#points button').last().click();await seek(indices.at(-1)[0]);
                assert.equal(await page.locator('#newer').isDisabled(),true);
                assert.equal(await page.locator('#period').textContent(),'全程 32,768 刻');
                assert.deepEqual(await page.locator('#values tr td:first-of-type').allTextContents(),
                                 ['16.032%','16.765%','+0.733']);
                console.log('Checked 1500 synchronized frames and 255 paired windows.');
            }
            assert.equal(await page.locator('#passage').isVisible(),i===1);
            if(i===1){
                await page.click('#meet');await seek(657);
                assert.deepEqual(await page.locator('.tracer span').allTextContents(),['165.2 m','159.2 m','146.2 m']);
                assert.equal(await page.locator('.tracer em:visible').count(),3);
                assert((await page.locator('#sampletime').textContent()).includes('39,984'));
                await screen('deck-cars',1440,960);
                await screen('deck-cars-small',390,844);
                await page.setViewportSize({width:1240,height:850});
                let n=await page.evaluate(()=>{
                    let count=0;
                    for(let k=0;k<1195;k++){
                        renderTraces(k);
                        const ref=now.passage.active[k];
                        const marks=document.querySelectorAll('.tracer em');
                        for(let j=0;j<3;j++){
                            const value=ref&&ref[j+1];
                            if(marks[j].hidden!==(value==null))throw Error('Missing sample '+k);
                            if(value!=null){
                                if(Math.abs(parseFloat(marks[j].style.left)*3.28-value)>.005)throw Error('Distance '+k);
                                count++;
                            }
                        }
                    }
                    draw();
                    return count;
                });
                assert.equal(n,747);
                await page.click('#toggle');
                await page.waitForFunction(()=>!movie.paused && movie.currentTime>33.1 &&
                    el('sampletime').textContent!=='采样刻 39,984');
                await page.click('#toggle');
                await page.locator('#points button').last().click();
                await seek(indices.at(-1)[0]);
                assert.equal(await page.locator('.tracer em:visible').count(),0);
                console.log('Checked 1195 overlay frames,',n,'time-aligned marker appearances.');
            }
            let end=indices.at(-1)[0];
            await page.click('#prev');await seek(end-1);
            await page.click('#next');await seek(end);
            await page.selectOption('#rate','.25');
            await page.click('#toggle');
            await page.waitForFunction(t=>{const v=document.querySelector('video');return v.playbackRate===.25&&v.currentTime>t+.05},end/fps);
            await page.click('#toggle');
            assert(await page.locator('video').evaluate(v=>v.paused));
            await page.focus('#seek');await page.keyboard.press('End');await seek(frames-1);
            assert(await page.locator('#next').isDisabled());
            await page.keyboard.press('Home');await seek(0);
            assert(await page.locator('#prev').isDisabled());
        }
        if(await page.locator('#expand').isVisible()){
            await page.click('#expand');
            await page.waitForFunction(()=>document.fullscreenElement);
            await page.click('#expand');
            await page.waitForFunction(()=>!document.fullscreenElement);
        }
        for(let w of [320,375,650,720,959,961,1024,1151,1366,1920]){
            await page.setViewportSize({width:w,height:780});
            assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),'width '+w);
        }
        assert(requests.every(r=>r.startsWith('file:')));
        assert.deepEqual(errors,[]);
        console.log('Local Edge offline, muted.',new Set(urls).size,'films,',count,'chapters,',links.length,'links. Seeking, rate, play, pause, frame steps and width checks passed.');
    }finally{await browser.close()}
}
test().catch(e=>{console.error(e);process.exitCode=1});
