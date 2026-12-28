'use strict'
const modes=['chat','debate','wolf','clash'], names=['自由讨论','主题辩论','狼人杀','三军争衡'], icons=['chat','swords','moon','swords']
const games=[2,3]
let clubId='',lobby=true
const tokenKey='talk-session'
let token=location.hash.slice(1)||sessionStorage.getItem(tokenKey)||''
history.replaceState(null,'','/')
let data={},room=null,view='self',layout=0,noticeTimer,rev=-1,ws,again,requestId=0,draft='',sending=false
let cursor=null,roomId='',clientId=0,online=false
const host=()=>data.access==='host'
const kind=m=>modes.indexOf(m)
const face=(s,n=38)=>av(s.avatar,n)
const textbtn=(act,icon,label)=>bt(act,ic(icon,16)+label,'textbtn')
const opt=(id,label,on=false)=>`<option value="${esc(id)}" ${on?'selected':''}>${esc(label)}</option>`
const input=(label,key,value='',attrs='')=>`<label>${label}<input class="field" name="${key}" value="${esc(value)}" ${attrs}></label>`
const select=(label,key,options)=>`<label>${label}<select class="field" name="${key}">${options}</select></label>`
const submit=(label,cls='primary')=>`<button class="btn ${cls}" type="submit">${label}</button>`
const panel=(id,body)=>`<form id="${id}">${body}<div class="alert" role="alert"></div></form>`
const roomModels=()=>room?.setup?.seats.map(s=>s.model)||[]
const modelOptions=(key,person=true)=>opt('demo','离线演练',key==='demo')+(person?opt('human','真人操作',key==='human'):'')+data.models.map(m=>opt(m.label,m.label,key===m.label)).join('')
function popup(title,body,wide=false){
 modal.className=wide?'large':''
 modal.innerHTML=`<div class="modalhead spread"><h2 id="modalTitle">${title}</h2>${tool('close','x','关闭')}</div><div class="body">${body}</div>`
 if(!modal.open)modal.showModal()
 modal.scrollTop=0
}
function problem(message){
 let alert=$('dialog[open] .alert')||$('#login .alert')
 if(alert){alert.textContent=message;alert.scrollIntoView({block:'nearest'})}
 else if(modal.open){modal.querySelector('.body').insertAdjacentHTML('beforeend',`<p class="alert" role="alert">${esc(message)}</p>`);modal.scrollTop=modal.scrollHeight}
 else note(message)
}
function login(message=''){
 wolfHistory.reset();wolf.reset()
 document.body.classList.remove('clean');clearInterval(hunterTimer);clearPortraits();modal.close();sessionStorage.removeItem(tokenKey)
 data={};room=null;clubId='';lobby=false;draft='';roomId='';rev=-1;cursor=null;view='self'
 document.body.dataset.v=0
 app.innerHTML=`<main class="login center"><section><div class="brand">${logoImage(data.logo)}众弈</div><h1>加入共享房间</h1><p>在电脑的「局域网共享」中查看本次访问口令。</p>${panel('login',input('访问口令','token','','type="password" required autocomplete="off"')+submit('进入房间','primary wide'))}</section></main>`
 if(message)problem(message)
}
async function api(path,payload){
 const res=await fetch('/api/'+path,{method:payload?'POST':'GET',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:payload?JSON.stringify(payload):undefined})
 const value=await res.json()
 if(!res.ok){if(res.status===401)throw Error('口令无效或共享已结束');if(res.status===409){modal.close();await sync()}throw Error(value.detail||'操作失败')}
 return value
}
function disconnect(){
 wolf.reset()
 clientId++;clearTimeout(again);if(ws)ws.close();ws=null;online=false
}
async function sync(fresh=false){
 const serial=++requestId
 const d=await api('state?room='+encodeURIComponent(roomId)+'&club='+encodeURIComponent(clubId)+'&view='+encodeURIComponent(view))
 if(serial!==requestId)return
 if(d.access==='host'&&!d.portraits)d.portraits=[]
 await loadPortraits(d,serial)
 if(serial!==requestId)return
 const changed=room?.id!==d.room?.id
 if(changed){cursor=null;draft='';layout=Math.min(2,kind(d.room?.mode));if(layout<0)layout=0}
 if(!d.club)lobby=false
 clubId=d.club?.id||''
 data=d;applyLogo();room=d.room;rev=d.rev;roomId=room?.id||''
 render(changed||fresh)
}
async function connect(){
 disconnect()
 if(!token)return login()
 const id=clientId
 try{
  await sync()
  if(id!==clientId)return
  sessionStorage.setItem(tokenKey,token)
  ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/events')
  ws.onopen=()=>{if(id===clientId)ws.send(token)}
  ws.onmessage=async e=>{
   if(id!==clientId)return
   online=true
   if($('#net'))$('#net').className='led'
   if(JSON.parse(e.data).rev!==rev)try{await sync()}catch{ws.close()}
  }
  ws.onclose=e=>{
   if(id!==clientId)return
   if(e.code===4001){token='';return login('共享已关闭、授权已撤销或已过期')}
   if($('#net'))$('#net').className='led offline'
   again=setTimeout(connect,1600)
  }
 }catch(e){
  if(e.message.includes('口令')){token='';return login(e.message)}
  login('暂时无法连接主机，正在重试…');again=setTimeout(connect,2500)
 }
}
const action=(action,values={})=>api('do',{action,id:roomId,view,step:room?.step,...(host()&&clubId&&action!=='create'?{club:clubId}:{}),...values})
async function change(a,p={},close=true){
 const out=await action(a,p)
 if(close)modal.close()
 if(out.id){roomId=out.id;view='self';lobby=false}
 cursor=null
 await sync()
 if(a==='create'&&room?.id===out.id&&room.mode==='wolf'){
  $('#toast').classList.remove('on')
  wolf.deal()
 }
 if(out.message)note(out.message)
}
function accessLabel(){
 if(room?.my_seat>=0)return (room.my_seat+1)+' 号 · '+esc(room.seats[room.my_seat].name)
 return {god:'全知 · 只读',director:'导演',player:'参与者'}[data.access]||'旁观者'
}
function header(){
 const onHome=!room||lobby
 const tabs=host()?[['home','大厅'],['table','牌桌'],['characters','角色'],['manage','管理']].map(([k,t])=>
   bt(k,t,'',t,'aria-pressed="'+(k===(onHome?'home':'table'))+'"')).join(''):ic('orbit')+' '+accessLabel()
 const items=host()?(data.can_restart?tool('restart','reset','重启众弈'):'')+tool('models','settings','模型库')+
  tool('rooms','list','对局记录')+(room?tool('share','people',data.share.room?'共享中':'局域网共享'):'')+
  (room&&!onHome?tool('new','plus','开局'):''):bt('logout',ic('back')+'退出','textbtn')
 const logo=host()?bt('identity',logoImage(data.logo),'','切换应用图标'):logoImage(data.logo)
 return `<header class="top"><div class="brand">${logo}众弈<small>PolyTable · v${esc(data.version)}</small></div><nav class="switch" aria-label="桌游">${tabs}</nav><div class="tools row"><i id="net" class="led ${online?'':'offline'}" title="同步连接"></i>${items}</div></header>`
}
function menu(){
 const row=r=>'<div class="row roomline">'+bt('room:'+r.id,ic(icons[kind(r.mode)])+'<span class="cut">'+esc(r.title)+'</span>','room fill '+(r.id===roomId?'active':''))+(host()?tool('previewDelete:'+r.id,'x','删除对局 '+esc(r.title)):'')+'</div>'
 return `<div class="roomtop row">${bt('new',ic('plus')+'开一局','btn fill primary')}${tool('search','search','搜索对局','outline')}</div><div class="scroll fill"><h3>进行中的对局</h3>${data.rooms.filter(r=>!r.done).map(row).join('')||'<p class="muted label">暂无进行中的对局</p>'}<h3>历史记录</h3>${data.rooms.filter(r=>r.done).map(row).join('')}</div>`
}
function sidebar(){
 return `<aside class="rooms col">${host()?menu():'<h2>共享房间</h2><p class="room cut">'+esc(room.title)+'</p><div class="fill"></div>'}<div class="footuser row">${av(-1,36)}<div class="fill"><b>${host()?'本地房主':accessLabel()}</b><div class="small">${host()?'本机存档':'局域网连接'}</div></div>${host()?tool('models','settings','模型库'):''}</div></aside>`
}
function switcher(){
 return textbtn('details','people','成员')+(room.mode==='wolf'?bt('motion','动效','textbtn'):'')+
 (room.reveal?textbtn('view','eye',room.god?'全知':view==='self'?'公开':'席位'):'')
}
const lines=()=>cursor===null?room.events:room.events.slice(0,cursor)
function author(i){
 if(i<0)return ({'-1':room.gm||'法官','-2':'房主','-3':'参与者'})[i]
 const s=room.seats[i]
 return (games.includes(kind(room.mode))?(i+1)+' 号 · ':room.mode==='debate'?['正方 · ','反方 · ','裁判 · '][i]:'')+s.name
}
function modelTag(i,credit){
 if(wolfHistory.active()&&!credit)return ''
 if(i<0)return ''
 const s=room.seats[i],id=roomModels()[i],m=members[s.avatar]||members[i%members.length]
 const label=credit?bindingLabel(credit):s.human?'真人':s.demo?'演练':s.display||id||'AI'
 return `<span class="model cut" style="--mc:${m[4]};--mb:${m[5]}">${esc(label)}</span>`
}
function message(e){
 const i=e.seat
 if(e.cue?.kind==='votes')return wolf.tally(e)
 if(e.cue?.kind==='finish')return '<div class="announcement gold">'+esc(e.text)+' · '+esc(e.cue.reason)+'</div>'
 if(i===-1)return `<div class="announcement ${e.private?'secret':''}">${esc(wolf.text(e))}</div>`
 const s=room.seats[i]
 return `<article class="msg ${i<0?'own':''}">${s?bt('person:'+i,face(s,42),'personbtn','查看成员'):av(-1,34)}<div class="fill"><div class="row meta"><b class="cut">${esc(author(i))}</b>${modelTag(i,e.executed||e.credit)}<time>#${e.id} · ${e.time}</time>${s&&room.mayChat?tool('mention:'+i,'reply','点名回应','reply'):''}</div><p>${e.private?'<strong>私密 · </strong>':''}${esc(e.text)}</p></div></article>`
}
function transcript(){
 let last=''
 return lines().map(e=>{
  const sep=last!==e.phase?`<div class="break">${esc(e.phase)}</div>`:''
  last=e.phase
  return sep+message(e)
 }).join('')||`<div class="empty">${ic(icons[kind(room.mode)],30)}<b>${room.phase}</b><span>${data.running?'正在等待回复…':host()?'点击「开始」自动推进，或单步查看每次行动。':'请等待房主开始。'}</span></div>`
}
function historyBar(){
 const n=room.events.length
 if(!n)return ''
 return `<div class="row history">${tool('prev','prev','上一条')}<input aria-label="回放进度" type="range" min="1" max="${n}" value="${cursor??n}">${tool('next','next','下一条')}${bt('live',cursor===null?'最新':cursor+' / '+n,'textbtn','返回最新')}</div>`
}
function play(){
 if(cursor!==null)return bt('live',ic('arrow')+(room.task?'返回行动':'返回最新'),'btn primary')
 if(room.result)return host()&&games.includes(kind(room.mode))?bt('again',ic('reset')+'再来一局','btn outline'):''
 if(room.task&&(!room.error||data.access==='director'))return bt('act',ic('hand')+'轮到你了','btn primary')
 if(room.waiting_player)return '<span class="small">等待真人行动</span>'
 if(!host()&&data.access!=='director')return '<span class="small">'+(data.running?'进行中':'等待房主')+'</span>'
 if(data.running)return bt('pause',ic('pause')+'暂停','btn primary')
 return `<div class="row play">${bt(room.error?'step':'auto',ic('play',14)+(room.error?'重试本步':room.order==='manual'&&room.mode==='chat'?'下一位':room.calls?'继续':'开始'),'btn primary')}${tool('step','next','单步推进','outline')}</div>`
}
function status(){
 if(cursor!==null)return '回放 · '+lines().at(-1)?.phase
 if(room.error)return room.phase+' · 已暂停'+(room.next>=0?' · 待重试 '+(room.next+1)+' 号':'')
 return room.result||room.phase+(data.running?' · 进行中':room.task?' · 等待行动':room.next>=0?' · 下一位 '+(room.next+1)+' 号':'')
}
function errorBox(){
 if(data.access==='director'&&room.error)return '<p class="small">'+esc(room.error)+'</p>'
 return room.error?bt('repair',ic('info')+'<span class="cut">'+esc(room.error)+'</span>','alert errorbox wide','处理异常'):''
}
function timing(t){
 if(!t||t.ms===undefined)return ''
 const seconds=x=>(x/1000).toFixed(2)+' 秒'
 const values=[t.stage==='shot'?'出局开枪':'最近调用',t.status,'共 '+seconds(t.ms)]
 if(t.headers_ms!==undefined)values.push('响应头 '+seconds(t.headers_ms))
 if(t.content_ms!==undefined)values.push('收到响应头后首段内容 '+seconds(t.content_ms))
 return '<p class="small">'+values.map(esc).join(' · ')+'</p>'
}
function meter(){
 const m=room.meter
 if(!m)return ''
 const values=[]
 if(m.usd!=null)values.push('约 $'+m.usd.toFixed(6))
 if(m.unknown_usd)values.push('未折算 $'+m.unknown_usd.toFixed(6))
 if(m.held)values.push('预留或待核销 ¥'+m.held.toFixed(6))
 return '<p class="small">'+values.join(' · ')+'</p>'+timing(room.timing)+timing(room.shot_timing)
}
function details(){
 return `<div class="spread"><h2 class="row">房间成员 <span class="count">${room.seats.length}</span></h2>${room.reveal?textbtn('view','eye',room.god?'全知视角':'切换视角'):''}</div>${data.expenses?'<p class="small">本局调用 '+data.expenses.calls+' 次 · 已知 ¥'+data.expenses.cost.toFixed(6)+(data.expenses.unknown?' · 有待核对金额':'')+'</p>':''}${room.intervened?'<p class="small">本局有人工接管记录</p>':''}${room.hand?'<p>我的手牌 · '+room.hand.map(esc).join('、')+'</p>':''}${room.hands?room.hands.map((h,i)=>'<p>'+(i+1)+' 号 · '+h.map(esc).join('、')+'</p>').join(''):''}${room.rules?'<details><summary>本局规则</summary><p class="small">'+esc(room.rules)+'</p></details>':''}<div class="people">${room.seats.map((s,i)=>bt('person:'+i,face(s,38)+`<span class="fill"><b class="cut">${esc(author(i))}</b>${modelTag(i)}</span><span class="role">${esc(wolfHistory.role(i)||'')} ${!(cursor===null?s.alive:lines().at(-1)?.alive?.includes(i))?'已出局':cursor===null&&room.next===i?'下一位':''}</span>`,'who')).join('')}</div>
 <div class="rule"></div><div class="controls"><div class="spread"><h2>${esc(cursor===null&&!room.result?room.phase:status())}</h2>${host()&&!room.result?tool('options','settings','房间设置'):''}</div>${errorBox()}${play()}${historyBar()}${textbtn('export','note','导出当前记录')}</div>
 ${host()?`<div class="footstats"><div class="cost spread"><div><small>调用 · ${room.tokens.toLocaleString()} tokens</small><strong>${room.calls} / ${room.limit}</strong></div><div><small>已知费用</small><strong>${'¥ '+room.cost.toFixed(6)+(room.unknown?' + 待核对':'')}</strong></div></div>${meter()}</div>`:''}`
}
function composer(){
 return `<div class="composer"><textarea maxlength="1500" aria-label="输入发言" placeholder="说点什么，或输入 @ 点名…">${esc(draft)}</textarea><div class="spread">${textbtn('at','at','点名')}<div class="row"><span class="small">Enter 发送</span>${bt('send','发送'+ic('send',15),'btn primary send')}</div></div></div>`
}
function chat(){
 const idx=kind(room.mode)
 return `<main class="scene a">${sidebar()}<section class="chat"><div class="spread mobilebar"><div class="row">${switcher()}</div>${play()}</div>
 <div class="hero">${day}<div class="row"><span class="badge">${ic(icons[idx],15)}${names[idx]}</span><i class="sep"></i>${esc(status())}</div><h1>${esc(room.title)}</h1></div>
 <div class="stream scroll">${transcript()}</div>${room.mayChat&&cursor===null?composer():''}</section><aside class="inspector">${details()}</aside></main>`
}
function compare(){
 const debate=room.mode==='debate',mid=Math.ceil(room.seats.length/2)
 const cols=[0,1].map(k=>{
  const voted=room.myVote===k
  const vote=debate?(data.access==='watch'?'<span>支持 '+room.support[k]+'</span>':bt('support:'+k,ic(voted?'check':'hand',15)+(voted?'已支持 ':'支持 ')+room.support[k],'vote '+(voted?'chosen':''),'支持该方，支持票不影响裁决','aria-pressed="'+voted+'"')):''
  const items=lines().filter(e=>e.seat>=0&&(debate?e.seat===k:Number(e.seat>=mid)===k))
  return `<section class="side"><div class="sidehead">${emblem(k)}<div><div class="micro">${items.length} 条发言</div><h2>${debate?['正方','反方'][k]:['前 '+mid+' 席','后 '+(room.seats.length-mid)+' 席'][k]}</h2></div>${vote}</div>${items.map(e=>`<div class="claim"><small>${esc(e.phase)}</small>${message(e)}</div>`).join('')||'<div class="claim muted">等待发言…</div>'}</section>`
 }).join('')
 const rest=lines().filter(e=>e.seat<0||debate&&e.seat===2)
 return `<main class="scene b"><div class="bbar spread wrap"><div class="row">${switcher()}</div>${textbtn('log','list','时间线')}</div>
 <div class="sheet scroll"><div class="wrap"><div class="mast"><div class="kicker"><i></i>${esc(status())}<i></i></div><h1>${esc(room.title)}</h1></div><div class="split">${cols}</div><div class="conclusion">${rest.map(message).join('')}</div></div></div>
 <div class="bfoot"><div class="wrap spread">${historyBar()||'<span></span>'}${play()}${room.mayChat?textbtn('write','chat','插话'):textbtn('details','settings','控制')}</div>${errorBox()}</div></main>`
}
function seatModel(i){
 if(wolfHistory.active())return wolfHistory.model(i)
 if(!host())return room.seats[i].display?'<small class="seatModel cut">'+esc(room.seats[i].display)+'</small>':''
 const label=roomModels()[i],model=data.models.find(m=>m.label===label)
 const full=model?.model||bindingLabel(label)
 const title=model&&full!==label?label+' · '+full:full
 return `<small class="seatModel cut" title="${esc(title)}">${esc(full)}</small>`
}
function stage(){
 const positions={2:[[7,50],[93,50]],3:[[10,25],[90,25],[50,100]],4:[[17,13],[83,13],[83,87],[17,87]],5:[[50,0],[95,35],[82,87],[18,87],[5,35]],6:[[50,0],[94,28],[94,72],[50,100],[6,72],[6,28]]}
 const n=room.seats.length,e=lines().at(-1),badge=wolfHistory.badge()
 const seats=room.seats.map((s,i)=>{
  const [x,y]=positions[n]?.[i]||position(n,i)
  const alive=cursor===null?s.alive:e?.alive?.includes(i)
  return `<div class="seat ${e?.seat===i?'active':''} ${room.mode==='wolf'&&cursor===null&&room.next===i?'nextSeat':''} ${alive?'':'dead'}" style="--x:${x}%;--y:${y}%;--col:${i%2?3:1};--row:${1+Math.floor(i/2)}">${bt('person:'+i,face(s,88)+'<span class="num">'+(i+1)+'</span>'+wolfHistory.flag(i),'',esc('查看 '+s.name+' 的资料'))}<div class="seatMeta"><div class="nameplate cut">${room.my_seat===i?'我 · ':''}${badge===i?'<span class="sheriffMark">警长</span> ':''}${room.mode==='wolf'?wolf.label(s,alive,i):(alive?esc(s.name):'出局')+(s.role?' · '+s.role:'')}</div>${seatModel(i)}</div>${room.mode==='clash'&&cursor===null?'<small class="life">体力 '+s.hp+(s.shield?' · 有盾':'')+' · 伤害 '+s.damage+'</small>':''}</div>`
 }).join('')
 return `<main class="scene c ${room.mode==='wolf'?'wolfTable':''}"><section class="theatre"><div class="night">${night}</div><div class="stagebar spread"><div class="fill"><div class="row">${switcher()}</div><h1>${esc(room.title)}</h1></div>${bt('log',ic('list')+'记录','btn glass')}</div>
 <div class="orbitspace"><div class="orbit ${n===6?'six':''} seats${n} ${n>6?'many':''}" style="--rows:${Math.ceil(n/2)}">${seats}<div class="quote ${data.running&&cursor===null?'playing':''}"><div class="wave">${[6,12,9,18,12,21,15,8,14,10,5].map((h,j)=>`<i style="--h:${h}px;--d:-${j*.23}s"></i>`).join('')}</div><b class="gold">${room.error&&cursor===null?'行动已暂停':e?esc(author(e.seat)):'准备就绪'}</b>${room.error&&cursor===null?errorBox():'<p>'+esc(wolf.text(e)||'开始后将在这里显示发言')+'</p>'}<span class="small">${esc(status())}</span>${room.mode==='wolf'?wolf.order():''}</div></div></div>
 <div class="deck center">${!room.task?tool('clean','eye','纯净观战'):''}${tool('prev','prev','上一条')}${play()}${tool('next','next','下一条')}${room.mayChat?textbtn('write','chat','插话'):tool('details','settings','控制')}</div></section>
 <button type="button" class="btn glass returnControls" data-act="clean">退出纯净观战</button><aside class="log"><div class="spread loghead"><h2>发言记录</h2>${textbtn('details','people','成员与控制')}</div>${room.mode==='wolf'?wolfHistory.tools():''}${cursor===null?errorBox():''}<div class="scroll stream" data-count="${room.events.length}">${room.mode==='wolf'?wolfHistory.body():transcript()}</div>${room.mode==='wolf'?'<button type="button" hidden data-act="latestWolf" class="unreadWolf btn primary"></button>':''}${room.mayChat?composer():''}</aside></main>`
}
let hunterTimer
function showHunterWait(){
 clearInterval(hunterTimer)
 const t=room?.timing
 if(t?.stage!=='shot'||t.status!=='未完成'||!t.requested_at||!data.running||cursor!==null)return
 const target=$('.quote .small')
 if(!target)return
 const start=Date.parse(t.requested_at),label=target.textContent
 const refresh=()=>{target.textContent=label+' · 已等待 '+Math.max(0,Math.floor((Date.now()-start)/1000))+' 秒'}
 refresh()
 hunterTimer=setInterval(refresh,1000)
}
const FOLLOW_TOLERANCE_PX=2
function render(fresh=false){
 wolfHistory.enter()
 if(!room||lobby||room.task||room.error)document.body.classList.remove('clean')
 const old=$('.stream,.sheet'),focus=document.activeElement
 const name=focus?.dataset?.act,selection=focus?.selectionStart,typing=focus?.tagName==='TEXTAREA'&&!modal.open
 // Once innerHTML detaches the old element its scrollTop reads as zero.
 const top=old?.scrollTop??0
 const bottom=!old||top+old.clientHeight>=old.scrollHeight-FOLLOW_TOLERANCE_PX
 document.body.dataset.v=room?layout:0
 app.innerHTML=header()+((lobby||!room)&&host()?lobbyView():[chat,compare,stage][layout]())
 showHunterWait()
 wolf.sync(fresh)
 const el=$('.stream,.sheet')
 if(el)el.scrollTop=fresh?(layout===1?0:el.scrollHeight):bottom?el.scrollHeight:top
 if(room?.mode==='wolf'&&el){
  wolfHistory.count(Number(old?.dataset.count||0),fresh||bottom)
  el.addEventListener('scroll',()=>{
   if(el.scrollTop+el.clientHeight>=el.scrollHeight-FOLLOW_TOLERANCE_PX)wolfHistory.count(0,true)
  })
 }
 if(typing&&$('main textarea')){const t=$('main textarea');t.focus();t.setSelectionRange(selection,selection)}
 else if(name&&!modal.open)app.querySelector('[data-act="'+CSS.escape(name)+'"]')?.focus({preventScroll:true})
}

function models(index=-1,clone=false){
 const source=data.models[index],editing=!!source&&!clone
 const m=source||{protocol:'closeai',url:data.providers.closeai.url,stream:true}
 const label=editing?m.label:''
 popup('模型库',`<div class="models row">${bt('models','＋ 新连接','btn '+(editing?'outline':'primary'))}${data.models.map((o,j)=>bt('models:'+j,esc(o.label),'btn '+(j===index&&editing?'primary':'outline'))).join('')}</div>`+
 panel('model',`<input type="hidden" name="source" value="${esc(source?.label||'')}">
 <input type="hidden" name="editing" value="${editing?'yes':'no'}">
 ${select('服务商','protocol',Object.entries(data.providers).map(([id,s])=>opt(id,s.name,id===m.protocol)).join(''))}
 ${input('接口地址','url',m.url,'type="url" required maxlength="500"')}
 ${input('API Key · 仅保存在本机 Windows 凭据管理器','secret','','type="password" autocomplete="off" placeholder="'+(m.saved?(clone?'留空可沿用「'+esc(m.label)+'」的密钥':'已保存，留空沿用'):'填写所选平台的调用密钥')+'"')}
 <div class="spread catalog-bar">${bt('catalog',ic('list')+'获取模型','btn outline')}<span class="small" id="providerTip"></span></div>
 <div id="catalog" hidden><input class="field" type="search" name="filter" aria-label="搜索模型" placeholder="搜索模型名称，例如 gpt、claude、gemini">
 <div class="catalog-scroll" role="group" aria-label="接口返回的模型"></div><div class="small" id="selection" aria-live="polite"></div></div>
 <div class="pair">${input('模型 ID','model',editing?m.model:'','required maxlength="180" placeholder="从列表选取或手动输入"')}${input('席位中显示的名称','label',label,'required maxlength="48" '+(editing?'readonly':'placeholder="自动生成，可修改"'))}</div>
 ${data.running_ids?tuneModel(m,editing):''}
 <details><summary>计费与请求选项</summary>
 <div class="pair" ${data.can_fx?'':'hidden'}>${select('单价币种','currency',opt('CNY','人民币 ¥',m.currency!=='USD')+opt('USD','美元 $',m.currency==='USD'))}${input('手动汇率 · 1 美元兑人民币','cny_per_usd',m.cny_per_usd??'','type="number" min="0.000001" max="1000000" step="any"')}</div>
 <div class="pair">${input('输入单价 / 百万 token','input_price',clone?'':m.input_price??'','type="number" min="0" step="any"')}${input('输出单价 / 百万 token','output_price',clone?'':m.output_price??'','type="number" min="0" step="any"')}</div>
 <label><input name="stream" type="checkbox" ${m.stream?'checked':''}> 流式接收</label> <label id="thinking"><input name="thinking" type="checkbox" ${m.thinking?'checked':''}> DeepSeek 思考模式</label> ${editing&&m.saved?'<label><input type="checkbox" name="clear"> 清除旧密钥</label>':''}
 <p class="small">多选时单价统一应用，可保存后逐项修改。思考模式可能需要更高的输出上限。兼容服务不支持用量流时请取消流式接收。</p></details>
 <p class="small">获取列表不发起对话。测试只调用当前模型 ID，可能计费。保存后在新建房间时给不同席位选择模型。</p>
 ${editing?bt('clone:'+index,'用此连接添加其他模型','btn outline wide'):''}
 <div class="spread catalog-actions">${editing?bt('remove:'+index,'删除','textbtn'):'<span></span>'}<div class="row">${bt('test','测试连接','btn outline')}${submit('保存模型')}</div></div>`),true)
 const form=$('#model')
 form.chosen=new Set()
 configureProvider(form,false)
}
function configureProvider(form,reset){
 const el=form.elements,kind=el.protocol.value,pre=data.providers[kind]
 if(reset){
  el.source.value='';el.secret.value='';el.secret.placeholder='填写此平台的调用密钥'
  el.url.value=pre.url;el.model.value=pre.model||''
  el.input_price.value='';el.output_price.value='';el.currency.value='CNY';el.cny_per_usd.value=''
  el.thinking.checked=false
  if(!el.label.readOnly){el.label.value='';form.manualName=false}
  clearCatalog(form)
 }
 el.url.readOnly=kind==='deepseek'
 $('#thinking').hidden=kind!=='deepseek'
 $('#providerTip').textContent={
  closeai:'使用 CloseAI 调用密钥。选择支持 Chat Completions 的模型，可多选。',
  deepseek:'直连 DeepSeek。默认使用非思考模式，模型可从列表更新。',
  openai:'填入兼容接口的基址。列表不可用时，可手动输入模型 ID。',
  ollama:'读取本机已下载的模型，无需填写密钥。'
 }[kind]
 labelFor(form)
}
function clearCatalog(form){
 form.chosen.clear()
 $('#catalog').hidden=true
 $('.catalog-scroll').replaceChildren()
 form.querySelector('[type=submit]').textContent='保存模型'
}
function labelFor(form){
 const el=form.elements
 if(!el.label.readOnly&&!form.manualName){
  const prefix=({deepseek:'DeepSeek',closeai:'CloseAI',openai:'兼容接口',ollama:'Ollama'})[el.protocol.value]
  el.label.value=el.model.value?(prefix+' · '+el.model.value.trim()).slice(0,48):''
 }
}
function listChoices(form){
 const filter=form.elements.filter.value.toLowerCase().trim()
 const el=$('.catalog-scroll')
 let count=0
 for(const line of el.children){
  line.hidden=!line.textContent.toLowerCase().includes(filter)
  if(!line.hidden)count++
 }
 const n=form.chosen.size
 $('#selection').textContent=`匹配 ${count} 项 · 已选 ${n} 项${form.elements.label.readOnly?' · 编辑时单选':' · 每个 ID 独立保存'}`
 form.querySelector('[type=submit]').textContent=n>1?'保存 '+n+' 个模型':'保存模型'
}
function choose(form,item){
 const el=form.elements
 if(el.label.readOnly)form.chosen.clear()
 if(item.checked)form.chosen.add(item.value)
 else form.chosen.delete(item.value)
 el.model.value=Array.from(form.chosen)[0]||''
 labelFor(form)
 listChoices(form)
}
async function fetchModels(){
 const form=$('#model'),el=form.elements
 if(!el.url.reportValidity())return
 const payload=modelPayload(form)
 const status=$('#model .alert')
 status.textContent='正在读取模型列表…'
 clearCatalog(form)
 const {ids}=await action('catalog',payload)
 if(form!==$('#model')||el.url.value!==payload.model.url||el.protocol.value!==payload.model.protocol||el.secret.value!==payload.secret)return
 status.textContent=''
 $('#catalog').hidden=false
 el.filter.value=''
 const type=el.label.readOnly?'radio':'checkbox'
 $('.catalog-scroll').innerHTML=ids.map(id=>`<label><input name="choice" type="${type}" value="${esc(id)}"> <span>${esc(id)}</span></label>`).join('')
 listChoices(form)
 el.filter.focus()
}
const defaults={2:'迷雾森林 · 狼人杀',3:'三军争衡 · 风起渡口'}
const number=(label,key,v,min,max,step=1)=>input(label,key,v,`type="number" min="${min}" max="${max}" step="${step}" required`)
function limits(o){return `<div class="pair">${number('调用上限（含重试）','limit',o.limit??DEFAULT_LIMIT,1,REHEARSAL_LIMIT)}${number('费用阈值（元，0 为关闭）','budget',o.budget??0,0,100000,'any')}</div>`}
function newRoom(k=2,o={}){
 if(!games.includes(k))k=2
 const active=data.rooms.find(r=>!r.done&&games.includes(kind(r.mode)))
 if(active)return popup('本房已有未结束对局','<p>暂停中的对局也会保留席位。可返回原对局，或在另一间房开局。</p>'+bt('room:'+active.id,'返回对局','btn primary wide')+bt('newClub','新建房间','btn outline wide'))
 const wolf=k===2,n=wolf?o.seats?.length||DEFAULT_SEATS:3
 const crew=data.presets.filter(isActive),known=new Set(data.presets.map(s=>s.name))
 const cards=sampleCrew.map((m,i)=>{
  const last=o.seats?.[i]
  const person=last?crew.find(p=>p.character===last.character):crew[i]
  let name=m,suffix=1
  while(known.has(name))name=m+(++suffix)
  const s=person||{name,avatar:i%members.length,persona:'',model:'demo'}
  const presets=crew.map(p=>opt(p.character,p.name,p.character===s.character)).join('')
  return `<fieldset class="seatForm" data-i="${i}" ${i>=n?'hidden disabled':''}><div class="row">${face(s,32)}<b>${i+1+' 号'}</b>
  <input class="field fill" name="name${i}" required maxlength="20" aria-label="成员昵称" value="${esc(s.name)}">
  <select name="m${i}" class="field" aria-label="选择模型">${modelOptions(s.model)}</select></div>
  <input type="hidden" name="cid${i}" value="${s.character||''}"><details><summary>选择本房角色与编辑资料</summary>
  <select aria-label="选择角色" name="preset${i}" class="field">${opt('','创建房间角色')+presets}</select>
  ${input('登场宣言（公开）','intro'+i,s.intro||'','maxlength="120"')}${select('头像','avatar'+i,avatarChoices(s))}
  <label>角色说明<textarea name="p${i}" maxlength="600" class="field">${esc(s.persona)}</textarea></label><p class="small">选用已有角色时，本局调整不改原卡。新建角色会随开局保存在本房。</p></details></fieldset>`
 }).join('')
 popup('开一局 · '+esc(data.club.name),`<div class="row models">${games.map(j=>bt('new:'+j,names[j],'btn '+(j===k?'primary':'outline'))).join('')}</div>`+
 panel('create',`<input type="hidden" name="mode" value="${modes[k]}">${input('对局名称','title',o.title||defaults[k],'required maxlength="120"')}
 ${wolf?select('参与人数','count',data.boards.map(b=>opt(b.size,b.size+' 人 · '+b.wolves+' 狼 '+b.gods.length+' 神 '+b.civilians+' 民'+(b.size>12?' · 实验':''),b.size===n)).join('')):''}
 ${wolf&&data.gods?boardEditor():''}
 <label class="row seatOrder" ${data.can_shuffle?'':'hidden'}><input type="checkbox" name="shuffle" ${o.shuffle===false?'':'checked'}>随机座号 · 同房上局的角色换座</label>
 <label class="row seatOrder"><input type="checkbox" name="remote_only" ${o.remote_only?'checked':''}>所有真人通过邀请入座</label>
 <p class="small" id="rules"></p><p class="small">可选择多个真人。默认由桌面操作名单中的首位真人，其余通过局域网邀请。开局后点开始才会调用模型。仅离线演练时不收费。</p>
 ${cards}<details><summary>预算与输出限制</summary>${limits(o)}${number('单次最大输出 token','output',o.output??800,128,8192)}<label><input name="local" type="checkbox" ${o.local?'checked':''}> 仅允许本机模型</label></details>
 ${wolf?'<div id="boardReport" class="small"></div>':''}<p class="small" id="estimate"></p>${submit('创建对局','primary wide')}`),true)
 if(wolf&&data.gods)$('#create').drafts=o.board?{[n]:o.board}:{}
 $('#create').customLimit=!!o.limit&&(o.limit!==REHEARSAL_LIMIT||o.seats?.some(s=>!['demo','human'].includes(s.model)))
 estimate()
}
function seatValue(f,i){return {character:f.get(i===''?'character':'cid'+i)||'',intro:f.get('intro'+i)||'',name:f.get('name'+i),model:f.get('m'+i),avatar:+f.get('avatar'+i),persona:f.get('p'+i)}}
function estimate(){
 const form=$('#create')
 if(!form)return
 const n=Number(form.elements.count?.value||3),cfg=data.boards.find(b=>b.size===n)
 form.querySelectorAll('fieldset').forEach((e,i)=>e.hidden=e.disabled=i>=n)
 const used=data.models.filter(m=>Array.from(form.querySelectorAll('fieldset:not([disabled]) select[name^="m"]')).some(x=>x.value===m.label))
 $('#rules').textContent=cfg?(data.gods?refreshBoard(form,cfg):cfg.gods.join('、')+' · '+cfg.win):'三方各自为战。每人 3 点体力，突进、架盾或休整。'
 if(!form.customLimit)form.elements.limit.value=used.length?DEFAULT_LIMIT:REHEARSAL_LIMIT
 const report=$('#boardReport')
 if(report&&data.gods){
  const expanded=report.querySelector('details')?.open
  report.innerHTML=boardReport(form)
  if(expanded)report.querySelector('details').open=true
 }
 $('#estimate').textContent=used.length?'服务　'+used.map(m=>new URL(m.url).hostname).join('、')+'。'+roundEstimate(form,used):'无外部请求 · 离线演练最多 '+form.elements.limit.value+' 步'
}
function grantPanel(s){
 modal.shared=s.room
 return '<p class="small">单次邀请码 15 分钟有效。领取后本标签页可重连 12 小时。桌面未参赛时可单独邀请全知观众和导演。</p>'+
 (s.grants.some(g=>g.role==='director')&&data.models.length?'<details><summary>可交接模型 · 签发导演邀请前选择</summary><p class="small">仅授权所选模型 ID，默认无。更换配置后需重发。不会开放密钥和永久绑定。</p>'+data.models.filter(m=>!m.backups?.length).map(m=>'<label class="row"><input type="checkbox" name="grantModel" value="'+esc(m.label)+'">'+esc(m.label)+' · '+esc(m.model)+'</label>').join('')+'</details>':'')+
 s.grants.map(g=>`<div class="spread"><b class="cut">${esc(g.title)}${g.claimed?' · 已领取':''}</b>
 ${bt('issue:'+g.role,g.invite||g.claimed?'重发':'邀请','btn outline')}${g.claimed||g.invite?bt('revoke:'+g.role,'撤销','textbtn'):''}</div>
 ${g.invite?'<code data-invite="'+g.role+'">'+esc(g.invite)+'</code>':''}`).join('')
}
async function share(){
 const s=data.share
 if(s.room){
  popup('局域网共享',`<h3>${esc(data.rooms.find(r=>r.id===s.room)?.title)}</h3><p>同一局域网浏览器打开</p><code>${esc(s.url)}</code>
  <p>旁观口令</p><code>${esc(s.watch)}</code>
  ${s.grants?grantPanel(s):'<p>参与口令</p><code>'+esc(s.player)+'</code>'}
  <p class="small">请只将个人邀请码交给本人。关闭共享使所有口令立即作废。</p>
  <details><summary>核对本次自签名证书 SHA-256 指纹</summary><code>${s.fingerprint}</code></details>${bt('closeShare','关闭共享','btn primary wide')}`)
  return
 }
 if(!room)return note('请先创建房间')
 const {ips}=await action('addresses')
 popup('共享当前房间',panel('share',`<h3>${esc(room.title)}</h3><p>仅共享这一间房，网页不能管理模型或获取密钥。本房桌游支持分席邀请，开通后逐人发码。请在可信网络使用。</p>
 ${select('监听地址','ip',[...ips,'127.0.0.1'].map(ip=>opt(ip,ip+(ip==='127.0.0.1'?' · 仅本机测试':''))).join(''))}
 <p class="small">浏览器可能提示自签名证书。先核对主机显示的证书指纹。退出桌面程序后共享停止。</p>${submit('开启共享','primary wide')}`))
}
function act(){
 const t=room.task
 if(!t)return note('当前没有待提交的操作')
 const memo=room.my_seat===t.seat&&games.includes(kind(room.mode))?input('本席备忘（仅本局）','memo',room.memo||'','maxlength="200"'):''
 if(t.options){
  popup('选择行动',panel('act','<input type="hidden" name="step" value="'+t.step+'"><div class="row models">'+t.hand.map(v=>'<span class="badge">'+esc(v)+'</span>').join('')+'</div><p class="small">'+esc(t.label)+'</p>'+t.options.map((v,i)=>'<label class="move row"><input type="radio" required name="target" value="'+(i+1)+'">'+esc(v)+'</label>').join('')+memo+submit('打出','primary wide')))
  return
 }
 if(room.mode==='wolf'&&['vote','revote','elect','reelect'].includes(room.stage)){
  const choices=t.targets.map(n=>`<label class="move row"><input type="radio" required name="target" value="${n}">${n?face(room.seats[n-1],30)+esc(author(n-1)):ic('x',18)+'弃票'}</label>`).join('')
  popup(room.stage.endsWith('elect')?room.phase:room.stage==='vote'?'放逐投票':'平票复投',panel('act',`<input type="hidden" name="step" value="${t.step}"><p class="small">票型将在本轮投票结束后公布。弃票不计入任何人的得票。</p><div class="ballot">${choices}</div>${memo}${submit('确认投票','primary wide')}`))
  return
 }
 const judge=room.stage==='judge'
 const scores=['逻辑','回应','证据','表达']
 const table=judge?[0,1].map(k=>`<h3>${k?'反方':'正方'}</h3>`+[40,30,20,10].map((max,i)=>`<div class="pair">${number(scores[i]+' / '+max,'s'+k+i,max,0,max)}${select('发言编号','r'+k+i,room.events.filter(e=>e.seat===k).map(e=>opt(e.id,'#'+e.id+' '+e.text.slice(0,18))).join(''))}</div>`).join('')).join(''):''
 popup(esc(author(t.seat)),panel('act',`<input type="hidden" name="step" value="${t.step}"><p>${esc(t.label)}</p>${table}
 ${t.targets.length?select('选择行动','target','<option value="">请选择</option>'+t.targets.map(n=>opt(n,t.choices?.[n]||author(n-1))).join('')).replace('<select ','<select required '):''}
 ${Object.keys(t.blast||{}).length?select('白天行动','blast',opt('','正常发言')+Object.entries(t.blast).map(([k,v])=>opt(k,v)).join('')):''}
 <textarea name="text" aria-label="发言或说明" class="field" rows="4" maxlength="3000" ${t.targets.length?'placeholder="说明（可选）"':'required placeholder="填写发言或评分理由"'}></textarea>${memo}${submit('确认提交','primary wide')}`),judge)
}
function options(){
 popup('房间设置',panel('limit',limits(room)+number('单次最大输出 token','output',room.setup.output,128,8192)+'<p class="small">按请求字节数估算输入，按最大输出来预留本步费用。实际扣费以供应商为准。设置阈值后，估算超额或用量未知时暂停。</p>'+submit('保存限额'))+
 (room.stage==='judge'?panel('judge',select('替换裁判','judge',modelOptions(roomModels()[2],false))+submit('更换裁判')):'')+
 '<div class="rule"></div>'+bt('end','提前结束本局','btn outline wide'))
}
function write(prefix=''){
 modal.close()
 if(prefix)draft=draft.replace(/@$/,'')+prefix
 if(!$('main textarea')?.offsetWidth)popup('加入讨论',composer())
 const t=$(modal.open?'dialog textarea':'main textarea')
 t.value=draft;t.focus();t.setSelectionRange(draft.length,draft.length)
}
function move(n){
 const len=room.events.length
 cursor=n>=len||!len?null:Math.max(1,n)
 modal.close();render(true)
}
async function restartDesktop(){
 await action('restart')
 disconnect()
 modal.close()
 note('众弈正在重启…')
}
async function dispatch(key){
 const [a,arg]=key.split(':'),i=Number(arg||0)
 switch(a){
 case 'expenses':await showExpenses();break
 case 'issue':case 'revoke':{
  const s=data.share,g=s.grants.find(x=>x.role===arg)
  if(!g||modal.shared!==s.room)throw Error('共享已变化，请重新打开')
  if(!confirm((a==='issue'?'签发':'撤销')+'「'+g.title+'」？原邀请和连接立即失效。'+(arg==='director'?'导演能查看全局、启动计费操作和接管异常 AI。':'')))break
  const options=Array.from(document.querySelectorAll('[name=grantModel]:checked'),el=>el.value)
  await action(a,{role:arg,shared:s.room,options})
  await sync()
  await share()
  break}
 case 'journal':await journalView(arg);break
 case 'reflect':case 'archive':case 'lock':case 'undo':case 'removeNote':case 'noteEdit':await journalAction(a,arg);break
 case 'support':await change('support',{side:room.myVote===i?-1:i});note('支持票仅表示偏好，不影响裁判评分');break
 case 'room':lobby=false;modal.close();roomId=arg;view='self';await sync(true);break
 case 'rooms':roomDirectory();break
 case 'motion':wolf.preferences();break
 case 'speed':wolf.speed(arg);break
 case 'clean':{
  const active=document.body.classList.toggle('clean')
  $(active?'.returnControls':'.deck [data-act=clean]')?.focus({preventScroll:true})
  break}
 case 'search':popup('查找房间',input('搜索','query')+'<div id="results"></div>');$('input[name=query]').dispatchEvent(new Event('input',{bubbles:true}));$('input[name=query]').focus();break
 case 'resetBoard':{
  const f=$('#create')
  f.elements.savedBoard.value=''
  fillBoard(f,data.boards.find(b=>b.size===+f.elements.count.value))
  estimate();break}
 case 'saveBoard':await saveBoard();break
 case 'new':newRoom(i);break
 case 'again':newRoom(kind(room.mode),room.setup);break
 case 'catalog':await fetchModels();break
 case 'clone':models(i,true);break
 case 'models':models(arg===undefined?-1:i);break
 case 'characters':characterLibrary();break
 case 'pickPortrait':if(!$('#character'))editCharacter({avatar:i,model:'demo'});else pickPortrait(i);break
 case 'addPortrait':await addPortrait();break
 case 'discardPortrait':resetPortrait($('.portraitLibrary'));break
 case 'editCharacter':editCharacter(data.presets[i]);break
 case 'template':editCharacter(templates[i]);break
 case 'suggest':await suggestCharacter(arg==='demo');break
 case 'adopt':adoptCharacter();break
 case 'previewDelete':await previewDelete(arg);break
 case 'confirmDelete':await confirmDelete();break
 case 'remove':popup('删除模型','<p>删除 '+esc(data.models[i].label)+' 及其密钥？</p>'+bt('delete:'+i,'确认删除','btn primary'));break
 case 'delete':await change('remove',{label:data.models[i].label});models();break
 case 'test':if($('#model').reportValidity())await saveModel(true);break
 case 'details':popup('成员与控制',details());break
 case 'view':popup('选择视角',bt('as:self','公开','btn outline wide')+bt('as:all','全知','btn outline wide')+(room.replay?room.seats.map((s,j)=>bt('as:'+j,esc(author(j)),'btn outline wide')).join(''):''));break
 case 'as':wolf.reset();view=arg;modal.close();cursor=null;await sync(true);break
 case 'wolfTab':wolfHistory.set('tab',arg);break
 case 'latestWolf':wolfHistory.jump(room.events.length);break
 case 'jump':wolfHistory.jump(i);break
 case 'majorBack':wolfHistory.previous();break
 case 'voter':wolfHistory.locate(...arg.split(',').map(Number));break
 case 'debrief':await debrief.open();break
 case 'review':await debrief.run(arg);break
 case 'recap':wolfHistory.recap();break
 case 'log':if(room.mode==='wolf'){wolfHistory.mobile();break}popup('发言记录',transcript());modal.scrollTop=modal.scrollHeight;break
 case 'person':{
  const s=room.seats[i]
  if(wolfHistory.active()){
   popup('回看 · 成员资料',face(s,56)+'<b>'+esc(author(i))+'</b> '+wolfHistory.model(i)+'<p>'+esc(wolfHistory.role(i)||'')+'</p>'+lines().filter(e=>e.seat===i).map(message).join(''))
   break
  }
  const model=data.models?.find(m=>m.label===roomModels()[i])
  const delegated=data.access==='director'&&data.options.length&&!s.human&&!room.result&&!data.running?
   panel('directorBind','<input type="hidden" name="seat" value="'+i+'"><input type="hidden" name="revision" value="'+data.handoff_revision+'"><input type="hidden" name="step" value="'+room.step+'">'+
   select('房主授权的模型','key',data.options.map(x=>opt(x.key,x.model)).join(''))+
   select('交接范围','scope',opt('once','仅下次行动')+opt('match','本局'))+
   '<p class="small">将向所选模型发送本席资料、获准记录和备忘。可能产生费用。</p>'+submit('确认交接')):''
  const identity=model?'<p class="small modelId">当前模型　'+esc(model.model)+'</p>':''
  const cancel=host()&&!room.result&&room.temporary?.includes(String(i))?bt('restoreBind:'+i,'撤销本步临时交接','btn outline wide'):''
  popup('成员资料',`<div class="row">${face(s,56)}<b>${esc(author(i))}</b>${modelTag(i)}</div>${delegated}${identity}${cancel}${wolfHistory.personal(i)}<p class="identityFace">${esc(s.role||'')}</p><p>${esc(s.intro||'')}</p><p>${esc(room.setup?.seats[i].persona||'')}</p>${host()&&!s.human&&!room.result?panel('bind','<input name="current" type="hidden" value="'+esc(roomModels()[i])+'"><input name="seat" type="hidden" value="'+i+'">'+select('交接模型','model',modelOptions(roomModels()[i],false))+select('生效范围','scope',opt('match','仅本局')+opt('once','仅该角色下一步')+opt('default','本局及以后'))+'<p class="small">新模型将收到该角色的资料、可见的对局记录和个人往绩。本局调用上限仍为 '+room.limit+' 次，使用付费模型前请核对预算。</p>'+submit('更换模型')):''}${room.mayChat?bt('mention:'+i,'点名回应','btn primary'):''}${lines().filter(e=>e.seat===i).map(message).join('')}`)
  if(room.mode==='wolf'&&room.my_seat===i)wolf.turnCard()
  break}
 case 'write':write();break
 case 'at':popup('点名',room.seats.map((s,j)=>bt('mention:'+j,face(s,30)+esc(s.name),'who')).join(''));break
 case 'mention':write('@'+room.seats[i].name+' ');break
 case 'send':if(!draft.trim())return;await change('say',{text:draft});draft='';render(true);break
 case 'prev':move((cursor??room.events.length)-1);break
 case 'next':move((cursor??room.events.length)+1);break
 case 'live':move(room.events.length);break
 case 'export':{
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob([room.title+'\n\n'+lines().map(e=>'#'+e.id+' '+e.phase+' · '+author(e.seat)+(e.credit?' · '+bindingLabel(e.executed||e.credit):'')+'\n'+e.text).join('\n\n')],{type:'text/plain;charset=utf-8'}))
  link.download='PolyTable-'+room.id+'.txt';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),5000);break}
 case 'repair':{
  const seat=room.next
  const handoff=seat>=0&&!room.seats[seat].human?bt('person:'+seat,'交接 '+esc(author(seat))+' 的模型','btn outline wide'):
   room.reveal&&!room.god?bt('as:all','切换全知视角查看故障席位','btn outline wide'):''
  popup('需要处理','<p>'+esc(room.error)+'</p>'+meter()+handoff+bt('step','仅重试本步','btn primary')+bt('options','调整设置','btn outline')+(room.task?bt('act','手动接管','btn outline'):''))
  break}
 case 'restoreBind':await change('bind',{seat:i,scope:'restore',current:roomModels()[i]});break
 case 'act':act();break
 case 'options':options();break
 case 'end':popup('提前结束','<p>将保存已有记录，不判定胜负。此操作不能撤销。</p>'+bt('finish','确认结束','btn primary'));break
 case 'finish':await change('end');break
 case 'restart':
  if(data.active||data.planning?.length||data.share?.room||draft.trim()){
   popup('重启众弈？','<p>已提交的进度会保留。重启将中断当前请求、关闭共享并清空未发送的草稿，已发生的调用可能计费。</p><div class="spread">'+bt('close','取消','btn outline')+bt('restartNow','确认重启','btn primary')+'</div>')
   break
  }
  await restartDesktop();break
 case 'restartNow':await restartDesktop();break
 case 'share':await share();break
 case 'logout':disconnect();token='';login();break
 case 'auto':case 'step':case 'pause':case 'closeShare':await change(a);break
 case 'close':modal.close();break
 default:if(host())await clubAction(a,arg)
 }
}

function modelPayload(form){
 const f=new FormData(form),price=k=>f.get(k)===''?null:+f.get(k)
 const model={label:f.get('label').trim(),protocol:f.get('protocol'),url:f.get('url'),model:f.get('model').trim(),stream:f.has('stream'),thinking:f.has('thinking'),...(data.can_fx?{currency:f.get('currency'),cny_per_usd:price('cny_per_usd')}:{}),input_price:price('input_price'),output_price:price('output_price')}
 if(data.running_ids){
  model.account=f.get('account')
  model.backups=f.getAll('backup').filter(Boolean)
  for(const k in modelTuning)model[k]=+f.get(k)
 }
 return {model,source:f.get('source'),new:f.get('editing')==='no',extra:Array.from(form.chosen).slice(1),secret:f.get('secret'),clear:f.has('clear')}
}
async function saveModel(test){
 const form=$('#model'),payload=modelPayload(form)
 if(!test&&payload.model.backups?.length&&!confirm('允许自动交接至 '+payload.model.backups.join(' → ')+'？备用服务将收到角色资料、获准的往绩和对局上下文，可能产生额外费用。'))return
 if(test)form.querySelector('.alert').textContent='正在测试 '+payload.model.model+'…'
 const result=await action(test?'test':'model',payload)
 if(test){form.querySelector('.alert').textContent=result.message;return}
 modal.close();await sync();note('已保存 '+result.labels.length+' 个模型')
}
async function submitForm(form){
 const f=new FormData(form)
 switch(form.id){
 case 'expenses':case 'limits':await showExpenses(form);break
 case 'login':
  token=f.get('token').trim()
  if(token.startsWith('in.'))token=(await api('claim',{})).token
  await connect();break
 case 'program':case 'post':case 'organizer':await submitActivity(form,f);break
 case 'profile':case 'memoryNote':await saveJournal(form,f);break
 case 'disclosure':await change('disclosure',{...clubContext(),policy:{models:f.get('visibility'),ask:f.has('ask'),tell:f.has('tell')}});note('设置将从下局生效');break
 case 'reviewPost':await debrief.run('post');break
 case 'reviewSettings':await debrief.run('settings');break
 case 'newClub':await openClub((await action('newClub',{name:f.get('name')})).club);break
 case 'character':await action('member',{...clubContext(),active:f.has('active'),seat:seatValue(f,'')});await sync();characterLibrary();break
 case 'directorBind':await change('directorBind',{seat:+f.get('seat'),step:+f.get('step'),revision:+f.get('revision'),scope:f.get('scope'),key:f.get('key')});break
 case 'bind':await change('bind',{current:f.get('current'),seat:+f.get('seat'),model:f.get('model'),scope:f.get('scope')});note('已更新模型，继续时从当前行动接手');break
 case 'model':await saveModel(false);break
 case 'create':{
  const mode=f.get('mode')
  const seats=Array.from(form.querySelectorAll('fieldset:not([disabled])'),(_,i)=>seatValue(f,i))
  const setup={mode,seats,...(data.can_shuffle?{shuffle:f.has('shuffle')}:{}),title:f.get('title'),order:f.get('order')||'round',blind:f.has('blind'),rounds:+f.get('rounds')||1,limit:+f.get('limit'),budget:+f.get('budget'),output:+f.get('output'),local:f.has('local')}
  if(data.running_ids)setup.remote_only=f.has('remote_only')
  if(mode==='wolf'&&data.gods)setup.board=boardValues(form)
  await change('create',{...clubContext(),setup});break}
 case 'limit':await change('limit',{limit:+f.get('limit'),budget:+f.get('budget'),output:+f.get('output')});break
 case 'judge':await change('judge',{model:f.get('judge')});break
 case 'share':await change('share',{ip:f.get('ip')});await share();break
 case 'act':{
  if(f.get('blast')){
   if(confirm('确认自爆并立即结束白天讨论？'))await change('act',{value:{blast:+f.get('blast')},step:+f.get('step')})
   break
  }
  const value={text:f.get('text')||''}
  if(f.has('memo'))value.memo=f.get('memo')
  if(f.has('target'))value.target=+f.get('target')
  const table=a=>[0,1].map(k=>[0,1,2,3].map(i=>+f.get(a+k+i)))
  if(f.has('s00')){value.scores=table('s');value.refs=table('r')}
  const sealed=room.mode==='wolf'&&['vote','revote','elect','reelect'].includes(room.stage)
  await change('act',{value,step:+f.get('step')})
  if(sealed)note('本席选票已提交')
  break}
 }
}
async function run(job){
 if(sending)return note('正在处理上一次操作，请稍后再试')
 sending=true
 try{await job()}catch(e){problem(e.message)}finally{sending=false}
}
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-act]')
 if(b)run(()=>dispatch(b.dataset.act))
 else if(e.target.closest('.quote'))dispatch('log')
})
document.addEventListener('submit',e=>{e.preventDefault();run(()=>submitForm(e.target))})
document.addEventListener('input',e=>{
 const t=e.target
 if(t.closest('.composer')&&t.tagName==='TEXTAREA'){draft=t.value;if(e.data==='@'&&!e.isComposing)dispatch('at')}
 if(t.name==='blast')t.form.elements.text.required=!t.value
 if(t.closest('#create')){
  if(t.name==='quickBoard'&&t.value)fillBoard(t.form,quickBoards()[t.value])
  if(t.name==='savedBoard'&&t.value)fillBoard(t.form,data.club.boards[t.value])
  else if(t.form.elements.savedBoard&&t.name!=='boardTitle')t.form.elements.savedBoard.value=''
  if(t.name==='limit')t.form.customLimit=true
  estimate()
 }
 if(t.form?.id==='model'){
  const f=t.form
  if(t.name==='filter')listChoices(f)
  if(t.name==='label')f.manualName=!!t.value
  if(t.name==='model'){clearCatalog(f);labelFor(f)}
  if(t.name==='url'||t.name==='secret'||t.name==='clear')clearCatalog(f)
  if(t.name==='choice')choose(f,t)
 }
 if(t.name==='query')$('#results').innerHTML=data.rooms.filter(r=>r.title.includes(t.value)).map(r=>bt('room:'+r.id,esc(r.title),'room cut')).join('')||'未找到对局'
})
document.addEventListener('change',e=>{
 const t=e.target
 if(t.type==='range')move(+t.value)
 if(t.name==='avatar')t.form.querySelector('.face').outerHTML=av(+t.value,50)
 else if(t.name?.startsWith('avatar'))t.closest('fieldset').querySelector('.face').outerHTML=av(+t.value,32)
 if(t.name==='protocol')configureProvider(t.form,true)
 if(t.name?.startsWith('preset')){
  const i=t.closest('fieldset').dataset.i,s=data.presets.find(p=>p.character===t.value)
  t.form.elements['cid'+i].value=t.value
  if(!s){estimate();return}
  t.closest('fieldset').querySelector('.face').outerHTML=av(s.avatar,32)
  for(const [key,v] of Object.entries({name:s.name,p:s.persona,avatar:s.avatar,m:s.model,intro:s.intro}))t.form.elements[key+i].value=v
  estimate()
 }
})
document.addEventListener('keydown',e=>{
 if(e.target.name==='filter'&&e.key==='Enter'){e.preventDefault();return}
 if(e.isComposing||e.ctrlKey||e.altKey||e.metaKey)return
 if(e.target.closest('.composer')&&e.key==='Enter'&&!e.shiftKey){e.preventDefault();run(()=>dispatch('send'));return}
})
connect()
