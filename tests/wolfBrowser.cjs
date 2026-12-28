const assert=require('node:assert/strict')
const path=require('node:path')
const {spawn}=require('node:child_process')
const {once}=require('node:events')

module.exports=async (browser,root)=>{
 const results=[]
 for(const width of [320,390,360]){
  const proc=spawn(path.join(root,'.venv/Scripts/python.exe'),['tests/wolf_fixture.py',width===360?'review':'ballot'],
   {cwd:root,windowsHide:true,stdio:['pipe','pipe','inherit']})
  const p=await browser.newPage({hasTouch:true,viewport:{width,height:width===320?640:844}})
  const errors=[]
  p.on('pageerror',e=>errors.push(e.message))
  p.setDefaultTimeout(6000)
  try{
   const url=await Promise.race([once(proc.stdout,'data').then(([data])=>data.toString().trim()),
    once(proc,'exit').then(()=>{throw Error('fixture startup failed')})])
   await p.goto(url)
   await p.tap('[data-act=table]')
   await p.waitForSelector('.seats18')
   if(width===360){
    p.on('dialog',d=>d.accept())
    await p.tap('[data-act=log]')
    await p.tap('dialog [data-act=recap]')
    await p.tap('dialog [data-act=debrief]')
    await p.tap('#reviewSettings >> xpath=../summary')
    await p.fill('#reviewSettings [name=budget]','1')
    await p.check('#reviewSettings [name=exchange]')
    await p.fill('#reviewSettings [name=turns]','4')
    await p.tap('#reviewSettings button')
    await p.waitForFunction(()=>!sending&&modal.innerText.includes('1.000000'))
    await p.tap('[data-act="review:global"]')
    await p.waitForSelector('[data-act="review:undo"]')
    assert.match(await p.innerText('dialog'),/演练摘录/)
    await p.tap('[data-act="review:learn"]')
    await p.waitForFunction(()=>!sending&&modal.querySelectorAll('[data-act^="review:withdraw-"]').length===17)
    assert.match(await p.innerText('dialog'),/17 号.*真人/)
    await p.getByText(/1 号 · .*已复盘/).first().tap()
    await p.tap('[data-act="review:withdraw-1"]')
    await p.waitForFunction(()=>!sending&&modal.innerText.includes('补齐 1 席'))
    await p.fill('#reviewPost [name=text]','合成复盘问题')
    await p.keyboard.press('Enter')
    await p.waitForFunction(()=>!sending&&modal.innerText.includes('合成复盘问题'))
    await p.tap('[data-act="review:discuss"]')
    await p.waitForFunction(()=>!sending&&modal.innerText.includes('本局交流已达上限'))
    await p.tap('[data-act="review:undoLine"]')
    await p.waitForFunction(()=>!sending&&modal.innerText.includes('3 / 4'))
    await p.tap('[data-act="review:invite"]')
    await p.waitForFunction(()=>!sending&&modal.innerText.includes('本局交流已达上限'))
    assert.equal(await p.evaluate(()=>modal.scrollWidth<=modal.clientWidth+1),true)
    await p.getByText(/证据 #/).first().tap()
    await p.getByText('回到原场景').first().tap()
    await p.waitForFunction(()=>cursor!==null&&!modal.open)
    assert.match(await p.evaluate(()=>lines().at(-1).text),/公开发言/)
    assert.deepEqual(errors,[])
    continue
   }
   await p.evaluate(w=>wolf.speed(w===320?'off':'normal'),width)
   assert.equal(await p.evaluate(()=>room.events.some(e=>e.cue?.kind==='votes')),false)
   await p.tap('[data-act=act]')
   await p.tap('#act input[value="18"]')
   await p.tap('#act button[type=submit]')
   await p.waitForFunction(()=>!sending&&!modal.open&&room.events.some(e=>e.cue?.kind==='votes'))
   assert.equal(await p.evaluate(()=>room.seats[17].alive),false)
   await p.tap('[data-act=log]')
   await p.tap('dialog [data-act="wolfTab:votes"]')
   const row=p.locator('dialog .tally')
   assert.match(await row.innerText(),/16 票/)
   assert.match(await row.innerText(),/2 人/)
   assert.equal(await p.evaluate(()=>modal.scrollWidth<=modal.clientWidth+1),true)
   if(process.env.TALK_SHOTS)await p.screenshot({path:path.join(process.env.TALK_SHOTS,'WolfVote'+width+'.png')})
   await p.tap('dialog [data-act="wolfTab:all"]')
   await p.selectOption('dialog [data-wolf=author]','16')
   assert.match(await p.locator('dialog .wolfItems').innerText(),/第 17 席公开发言/)
   await p.keyboard.press('Escape')
   await p.reload()
   await p.tap('[data-act=table]')
   assert.equal(await p.evaluate(()=>room.events.filter(e=>e.cue?.kind==='votes').length),1)
   assert.equal(await p.locator('.wolfLayer').count(),0)
   results.push(await p.evaluate(()=>({alive:room.seats.map(s=>s.alive),calls:room.calls,cost:room.cost,
    stage:room.stage,events:room.events.map(e=>[e.cue,e.text,e.alive])})))
   if(process.env.WOLF_TIMINGS&&width===390){
    await p.setViewportSize({width:1366,height:768})
    const samples=await p.evaluate(async()=>{
     const out={}
     const frame=()=>new Promise(resolve=>requestAnimationFrame(()=>resolve(performance.now())))
     const initial=room.events.slice()
     for(const mode of ['off','normal']){
      wolf.speed(mode)
      room.events=initial.slice()
      render(true)
      const renderTimes=[],frames=[]
      for(let n=0;n<22;n++){
       const t=await frame()
       room.events.push({...initial.at(-1),id:room.events.length+1,seat:n%18,text:'合成发言',cue:{kind:'speech',source:n%18,day:1}})
       render()
       void document.body.offsetHeight
       const elapsed=performance.now()-t
       const interval=(await frame())-t
       if(n>=2){renderTimes.push(elapsed);frames.push(interval)}
      }
      const report=times=>[.5,.95].map(q=>times.sort((a,b)=>a-b)[Math.ceil(q*times.length)-1].toFixed(1))
      out[mode]={render:report(renderTimes),frame:report(frames)}
     }
     return out
    })
    console.log(JSON.stringify(samples))
   }
   assert.deepEqual(errors,[])
  }finally{
   await p.close()
   if(proc.exitCode===null){
    const done=once(proc,'exit')
    proc.stdin.end()
    await done
   }
  }
 }
 assert.deepEqual(results[0],results[1])
 console.log('Restored 18-seat ballot submitted, reviewed and reloaded at 320 and 390 OK')
}
