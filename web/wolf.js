'use strict'
// The stage consumes projected events only. Animation never submits a game action.
const wolf=(()=>{
 const key='polytable-motion',reduce=matchMedia('(prefers-reduced-motion: reduce)')
 const modes={normal:'正常',fast:'快速',off:'关闭'}
 const beat={votes:600,seat:350,hold:640,fade:140,max:1500}
 let speedName='normal',scope='',seen=0,queue=[],timer,layer,current
 try{speedName=localStorage.getItem(key)||speedName}catch{}
 const rate=()=>reduce.matches||speedName==='off'?0:speedName==='fast'?2:1
 function preferences(){
  popup('行动动效','<p class="small">仅本设备 · 系统减少动效优先</p><div class="row">'+
   Object.entries(modes).map(([v,name])=>bt('speed:'+v,name,'btn '+(speedName===v?'primary':'outline'),'','aria-pressed="'+(speedName===v)+'"')).join('')+'</div>')
 }
 function speed(v){
  speedName=v
  try{localStorage.setItem(key,v)}catch{}
  cancel()
  modal.close()
 }
 function label(s,alive){
  return esc(s.name)+(alive?'':' · 出局')+(s.role?' · '+esc(s.role):'')+
   (alive&&s.role==='白痴'&&room.events.some(e=>e.cue?.kind==='reveal')?' · 无票':'')
 }
 function tally(e,compact=false){
  const groups=new Map()
  for(const [v,target,weight] of e.cue.votes){
   const group=groups.get(target)||{total:0,voters:[]}
   group.total+=weight
   group.voters.push((v+1)+(weight===3?' ×1.5':''))
   groups.set(target,group)
  }
  const sorted=[...groups].sort((a,b)=>b[1].total-a[1].total||a[0]-b[0])
  const max=sorted[0]?.[1].total||1
  const rows=compact?sorted.slice(0,3):sorted
  return '<section class="tally"><b>'+esc(e.phase)+' · 票型</b>'+rows.map(([target,{total,voters}])=>
   '<div class="tallyRow"><div class="spread"><b>'+(target<0?'弃票':(target+1)+' 号')+'</b><strong>'+
   (target<0?voters.length+' 人':total/2+' 票')+'</strong></div>'+
   (target<0?'':'<i style="width:'+total/max*100+'%"></i>')+
   (compact?'':'<small>来自 '+voters.join('、')+' 号</small>')+'</div>').join('')+
   (compact&&sorted.length>rows.length?'<small>完整票型见记录</small>':'')+'</section>'
 }
 function cancel(){
  clearTimeout(timer)
  queue=[]
  current=null
  layer?.remove()
  layer=null
 }
 function reset(){cancel();scope='';seen=0}
 function animate(el,frames,duration,delay=0){
  if(rate())el.animate(frames,{duration:duration/rate(),delay:delay/rate(),fill:'backwards',easing:'ease-out'})
 }
 function seatBox(i){
  return document.querySelectorAll('.orbit .seat>button')[i]?.getBoundingClientRect()
 }
 function ring(i,kind,delay=0){
  const box=seatBox(i)
  if(!box)return
  const circle=document.createElement('i')
  circle.className='wolfRing '+kind
  Object.assign(circle.style,{left:box.left+'px',top:box.top+'px',width:box.width+'px',height:box.height+'px'})
  layer.append(circle)
  animate(circle,kind==='reveal'?[{transform:'rotateY(90deg)'},{transform:'rotateY(0)'}]:
   [{transform:'scale(.82)',opacity:0},{transform:'scale(1.15)',opacity:1},{transform:'scale(1)'}],beat.seat,delay)
 }
 const icons={elect:'spark',badge:'spark',shot:'swords',dawn:'moon',blast:'spark',finish:'check',direction:'arrow',reveal:'eye'}
 function showEvent(e){
  const c=e.cue
  if(c.kind==='votes')return tally(e,true)
  return '<div class="center">'+ic(icons[c.kind]||'info',22)+'<b>'+esc(e.text)+'</b></div>'+
   (c.reason?'<small>'+esc(c.reason)+'</small>':'')
 }
 function travel(c){
  const from=seatBox(c.source),to=seatBox(c.targets?.find(j=>j!==c.source))
  if(!from)return
  ring(c.source,c.kind)
  if(!to||$('.theatre').clientWidth<660)return
  const x=from.left+from.width/2,y=from.top+from.height/2
  const u=to.left+to.width/2,v=to.top+to.height/2
  const bend=Math.abs(x-u)<from.width?(x>innerWidth/2?-1:1)*from.width:0
  const arc=document.createElementNS('http://www.w3.org/2000/svg','svg')
  arc.classList.add('wolfArc',c.kind)
  arc.innerHTML='<path d="M'+x+' '+y+' Q'+((x+u)/2+bend)+' '+((y+v)/2-from.height)+' '+u+' '+v+'" pathLength="1" stroke-dasharray=".2 .8" opacity="0"/>'
  layer.append(arc)
  animate(arc.firstChild,[{strokeDashoffset:.2,opacity:0},{opacity:1,offset:.18},{opacity:1,offset:.8},{strokeDashoffset:-1,opacity:0}],beat.seat)
 }
 function play(){
  layer?.remove()
  current=queue.shift()
  if(!current||!rate())return
  const e=current,{kind,targets=[]}=e.cue,table=$('.theatre')
  if(!table)return cancel()
  layer=document.createElement('div')
  layer.className='wolfLayer'
  const box=table.getBoundingClientRect()
  layer.innerHTML='<div class="wolfBanner">'+showEvent(e)+'</div>'
  document.body.append(layer)
  const banner=layer.firstChild
  Object.assign(banner.style,{left:box.left+box.width/2+'px',top:box.top+box.height/2+'px'})
  animate(banner,[{opacity:0},{opacity:1}],beat.fade)
  for(const bar of banner.querySelectorAll('.tallyRow i'))animate(bar,[{transform:'scaleX(0)'},{transform:'scaleX(1)'}],beat.votes)
  const c=e.cue
  if(c.source!=null)travel(c)
  targets.filter(i=>i!==c.source).forEach(i=>ring(i,kind,c.source!=null?beat.fade:0))
  if(kind==='dawn')animate($('.night'),[{opacity:.4},{opacity:1}],beat.seat)
  if(kind==='direction'&&c.order.length)ring(c.order[0],kind)
  if(['elect','badge'].includes(kind)&&targets.length){
   const badge=$('.sheriffMark')
   if(badge)animate(badge,[{transform:'translateY(-12px) scale(.6)',opacity:0},{transform:'none'}],beat.seat)
  }
  timer=setTimeout(play,Math.min(beat.hold/rate(),beat.max/(queue.length+1)))
 }
 function sync(fresh){
  if(lobby||room?.mode!=='wolf'||!$('.theatre')||cursor!==null)return reset()
  const id=[room.id,data.access,room.my_seat,view,room.god].join('/')
  const count=room.events.length
  if(fresh||scope!==id||seen>count||document.hidden||room.error||!rate()){
   cancel()
  }else if(count>seen){
   queue.push(...room.events.slice(seen).filter(e=>e.cue))
   if(queue.length>4)queue=queue.slice(-3)
   if(!current)play()
  }
  scope=id
  seen=count
 }
 document.addEventListener('visibilitychange',cancel)
 window.addEventListener('resize',cancel)
 reduce.addEventListener('change',cancel)
 return {reset,sync,preferences,speed,label,tally}
})()
