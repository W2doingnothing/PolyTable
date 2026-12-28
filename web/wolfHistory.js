'use strict'
// Only the current viewer's transcript is available. Never infer actions from speech.
const wolfHistory=(()=>{
 const tabs={all:'发言',votes:'票型',major:'大事记'}
 const marks=['未标记','存疑','暂时可信','自称预言家','重点观察']
 let tab='all',date='',authorId='',scope='',notes={},positions=new Map(),unread=0
 const isMajor=e=>e.cue&&!['speech','identity'].includes(e.cue.kind)&&!e.private
 const dayOf=e=>String(e.cue?.day||/^第 (\d+) 天/.exec(e.phase)?.[1]||'')
 const active=()=>room?.mode==='wolf'&&cursor!==null
 const key=()=>[tab,date,authorId].join('/')
 function reset(){
  tab='all';date=authorId=scope='';notes={};positions.clear();unread=0
 }
 function enter(){
  if(lobby||room?.mode!=='wolf')return reset()
  const id=[room.id,view,room.my_seat,room.god,data.access].join('/')
  if(scope!==id){reset();scope=id}
 }
 function badge(){
  if(!active())return room.sheriff
  return lines().findLast(e=>['badge','elect'].includes(e.cue?.kind))?.cue.targets[0]
 }
 function role(i){
  const s=room.seats[i]
  if(active()&&!room.god&&i!==room.my_seat&&s.role==='白痴'&&!revealed(i))return ''
  return s.role
 }
 const revealed=i=>lines().some(e=>e.cue?.kind==='reveal'&&e.cue.targets.includes(i))
 function model(i){
  const e=lines().findLast(e=>e.seat===i)
  const label=bindingLabel(e?.executed||e?.credit)
  return label?'<small class="seatModel cut" title="最近一次发言 · '+esc(label)+'">'+esc(label)+'</small>':''
 }
 function personal(i){
  if(room.mode!=='wolf')return ''
  return select('我的判断 · 仅本机本局','wolfMark',marks.map((m,j)=>opt(j,m,j===(notes[i]||0))).join('')).replace('<select ','<select data-seat="'+i+'" ')
 }
 function flag(i){
  return notes[i]?'<span class="wolfFlag" title="'+marks[notes[i]]+'">'+['','?','✓','预','!'][notes[i]]+'</span>':''
 }
 function tools(){
  const days=[...new Set(lines().map(dayOf).filter(Boolean))]
  const actors=tab==='all'?'<select aria-label="筛选发言人" data-wolf="author">'+opt('','全部席位')+room.seats.map((_,i)=>opt(i,author(i),authorId===String(i))).join('')+'</select>':''
  return '<div class="wolfTools"><div class="row">'+Object.entries(tabs).map(([k,v])=>bt('wolfTab:'+k,v,'textbtn','','aria-pressed="'+(tab===k)+'"')).join('')+
   (active()?bt('live',room.task?'返回行动':'返回现场','textbtn'):room.result?bt('recap','复盘','textbtn'):'')+'</div>'+
   '<div class="row"><select aria-label="筛选日期" data-wolf="date">'+opt('','全部日期')+days.map(d=>opt(d,'第 '+d+' 天',date===d)).join('')+'</select>'+actors+
   bt('majorBack','上一件大事','textbtn')+'</div></div>'
 }
 function body(){
  if(tab==='all'&&!date&&!authorId)return transcript()
  const events=lines().filter(e=>(!date||dayOf(e)===date)&&
   (tab==='votes'?e.cue?.kind==='votes':tab==='major'?isMajor(e):!authorId||e.seat===+authorId))
  return events.map(e=>'<section class="wolfItem">'+bt('jump:'+e.id,'#'+e.id+' · '+esc(e.phase)+ic('arrow',14),'textbtn')+
   (tab==='votes'?wolf.tally(e,false,true):message(e))+'</section>').join('')||
   '<p class="muted">当前筛选暂无记录，旧局请查发言原文。</p>'
 }
 function mobile(){
  popup('对局记录',tools()+'<div class="wolfItems">'+body()+'</div>')
 }
 function set(which,value){
  const el=$('.log .stream'),dialog=!!$('dialog[open] .wolfTools')
  const reader=dialog?$('dialog .wolfItems'):el
  if(reader)positions.set(key(),reader.scrollTop)
  if(which==='tab')tab=value
  if(which==='date')date=value
  if(which==='author')authorId=value
  render(true)
  const target=$('.log .stream')
  if(target&&positions.has(key()))target.scrollTop=positions.get(key())
  if(dialog){
   mobile()
   if(positions.has(key()))$('dialog .wolfItems').scrollTop=positions.get(key())
  }
  const root=dialog?modal:app
  root.querySelector(which==='tab'?'[data-act="wolfTab:'+value+'"]':'[data-wolf="'+which+'"]')?.focus({preventScroll:true})
 }
 function jump(id){
  if(!id)return note('找不到更早的记录')
  date=authorId='';tab='all';positions.clear()
  move(id)
 }
 function previous(){
  jump(lines().slice(0,-1).findLast(isMajor)?.id)
 }
 function locate(id,i){
  const e=room.events.slice(0,id-1).findLast(e=>!e.private&&e.seat===i)
  if(e)jump(e.id)
  else note('该席此前没有公开发言')
 }
 function recap(){
  const events=lines().filter(isMajor)
  const reason=events.at(-1)?.cue.reason
  popup('本局复盘','<h2 class="gold">'+esc(room.result)+'</h2><p>'+esc(reason||room.rules)+'</p>'+
   (host()&&room.replay?bt('debrief','AI 复盘','btn primary'):'')+
   '<p class="small">按公布顺序排列，点记录可回看当时的牌桌。</p>'+
   events.map(e=>bt('jump:'+e.id,esc(e.phase)+' · '+esc(e.cue.kind==='votes'?'查看本轮票型':e.text),'who recapRow')).join(''))
 }
 function count(oldCount,atBottom){
  const el=$('.unreadWolf')
  if(!el)return
  unread=atBottom?0:unread+Math.max(0,room.events.length-oldCount)
  el.hidden=!unread
  el.textContent=unread+' 条新记录 ↓'
 }
 document.addEventListener('change',({target:t})=>{
  if(t.dataset.wolf)set(t.dataset.wolf,t.value)
  if(t.name==='wolfMark'){notes[t.dataset.seat]=+t.value;render()}
 })
 return {active,reset,enter,badge,role,revealed,model,personal,flag,tools,body,mobile,set,jump,previous,locate,recap,count}
})()
