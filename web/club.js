'use strict'
// The approved offline concept supplies the original vector landscape.
function art(wide=false,flags=false){
 let seed=921,r=()=>((seed=seed*16807%2147483647)/2147483647)
 const x=wide?526:749,y=wide?214:144,rad=wide?140:107
 let svg=`<svg class="art" aria-hidden="true" viewBox="0 0 1000 ${wide?640:380}" preserveAspectRatio="xMidYMid slice">
 <defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="#121933"/><stop offset=".40" stop-color="#605484"/><stop offset=".72" stop-color="#d58a89"/><stop offset="1" stop-color="#f9b28b"/></linearGradient>
 <linearGradient id="sun" x2="0" y2="1"><stop stop-color="#fff2c6"/><stop offset="1" stop-color="#ffad88"/></linearGradient>
 <radialGradient id="glow"><stop stop-color="#fbb381" stop-opacity=".6"/><stop offset="1" stop-color="#eda0a0" stop-opacity="0"/></radialGradient></defs>
 <path fill="url(#sky)" d="M0 0H1000V680H0Z"/><circle cx="${x}" cy="${y}" r="${rad*2.6}" fill="url(#glow)"/>`
 for(let i=0;i<135;i++)svg+=`<circle cx="${r()*1000}" cy="${r()*y*1.45}" r="${.4+r()}" opacity="${.3+r()*.6}" fill="#ffecce"/>`
 svg+=`<circle cx="${x}" cy="${y}" r="${rad}" fill="url(#sun)"/>`
 for(let i=0;i<2;i++)svg+=`<circle cx="${x}" cy="${y}" r="${rad+12+i*17}" fill="none" stroke="#ffe3b7" stroke-opacity=".32"/>`
 for(let i=0;i<20;i++)svg+=`<path d="M${r()*1000} ${y*.68+r()*rad*1.35} q45 -9 96 -2l48 4z" fill="#ffdfcb" opacity="${.08+r()*.18}"/>`
 for(let k=0;k<4;k++){
  const base=wide?285+k*75:187+k*44
  const height=u=>base+27*Math.sin(u/89+k*2.8)+13*Math.sin(u/42+k)+Math.abs(Math.sin(u/12))*9
  let d='M-20 700'
  for(let t=-20;t<=1020;t+=7)d+=' L'+t+' '+(height(t)-r()*8)
  svg+=`<g fill="${['#63517a','#413c69','#292948','#13172f'][k]}"><path d="${d} L1020 700Z"/>`
  if(k>0)for(let t=0;t<1015;t+=6+r()*11){
   let h=6+r()*k*10+Math.pow(Math.abs(t-650)/620,3)*k*26
   svg+=`<path transform="translate(${t},${height(t)+9}) scale(${h/65})" d="M0 -76 L-10 -47 -5 -49 -15 -29 -9 -32 -21 -8 -2 -11 -2 7 2 7 2 -11 21 -8 9 -32 15 -29 5 -49 10 -47Z"/>`
  }
  svg+='</g>'
 }
 if(!wide&&!flags)svg+=`<g fill="#171931"><path d="M489 382L542 353 596 344 643 301 697 291 717 278 769 277 832 308 867 343 1000 380Z"/>
 <path d="M722 281L711 272 716 255 706 232 697 203 699 179 720 153 736 139 745 108 755 119 764 106 772 130 780 132 804 111 810 112 814 120 800 140 780 157 786 184 780 178 789 205 777 198 773 220 783 250 790 270 802 275 805 282 778 282 769 268 755 230 743 244 734 266 744 275 741 282Z"/>
 <path d="M715 166Q682 193 677 232Q674 256 643 266Q690 268 703 240L725 209Z"/><path fill="#73527a" d="M698 192L727 166 716 181 728 176 702 216Z"/><path fill="#ffe9ad" d="M765 133l7 -3 -4 5Z"/></g>`
 if(flags)for(const [a,b,h] of [[672,144,.72],[825,164,.62],[749,83,1]])svg+='<g transform="translate('+a+' '+b+') scale('+h+')" fill="#171931"><path d="M-3 225V0L0 -17 4 0V225ZM4 6Q30 -6 62 8L118 17 88 38 105 66Q49 38 4 65ZM-40 225L-26 192 4 180 47 205 85 231Z"/><path fill="#f9b28b" d="M35 14L48 30 35 45 22 30Z"/></g>'
 return svg+'</svg>'
}
const covers=[art(),art(false,true)]

const REHEARSAL_LIMIT=500, DEFAULT_LIMIT=60, DEFAULT_SEATS=12
const sampleCrew=['阿橘','墨墨','小北','团子','栗子','小满','松子','星河','南风','沐雨','青禾','阿澈','十七','云桥','初一','长夏','山雀','知秋']
const logoImage=(key='A',size=34)=>`<img width="${size}" height="${size}" src="/logo-${key}.svg" alt="">`
const clubContext=()=>({club:data.club.id,revision:data.club.revision})
const isActive=s=>!data.club.inactive?.includes(s.character)
function applyLogo(){
 const icon=$('link[rel=icon]'),url='/logo-'+(data.logo||'A')+'.svg'
 if(icon.getAttribute('href')!==url)icon.setAttribute('href',url)
}
function identity(){
 popup('众弈 · 应用图标','<div class="marks">'+Object.entries(data.logos).map(([key,name])=>
   bt('mark:'+key,logoImage(key,60)+'<span>'+name+'</span>','mark',name,'aria-pressed="'+(data.logo===key)+'"')).join('')+
   '</div><p class="small">点击选择，网页立即生效。桌面窗口下次启动时使用新图标。</p>'+
   (data.can_sync_logo?bt('shortcut','同步当前图标到桌面快捷方式','btn outline wide'):''))
}
function roomDirectory(){
 popup('我的房间',bt('newClub',ic('plus')+'创建房间','btn primary wide')+
  data.clubs.map(g=>'<div class="row">'+bt('club:'+g.id,ic('orbit')+'<span class="fill cut">'+esc(g.name)+'</span>'+ic(g.id===clubId?'check':'arrow'),'who fill')+
   tool('previewClub:'+g.id,'x','删除房间 '+esc(g.name))+'</div>').join('')+
  '<div class="rule"></div><h3>本房对局</h3>'+menu())
}
function management(){
 const g=data.club
 popup('管理 · '+esc(g.name),`<div class="gmRow">${ic('spark',24)}<div><b>${esc(g.gm)} · 中立管理员</b><p class="small">${g.presenter&&g.presenter!=='demo'?esc(g.presenter)+' 播报':'程序主持'} · 程序裁决</p></div></div>`+
   (room?bt('details',ic('settings')+'对局控制与模型交接','btn outline wide'):'')+
   bt('meeting','房间大厅与对战计划','btn outline wide')+
   (data.running_ids?.length||data.planning?.length?bt('pauseAll','暂停全部','btn outline wide'):'')+
   bt('disclosure','模型知情范围','btn outline wide')+
   bt('expenses',ic('list')+'费用中心与限额','btn outline wide')+
   bt('models',ic('cols')+'模型库','btn outline wide')+
   (data.can_import?bt('previewImport',ic('arrow')+'从围谈导入模型库','btn outline wide'):'')+
   bt('identity',logoImage(data.logo,24)+'应用图标','btn outline wide')+
   bt('rooms',ic('list')+'房间与对局记录','btn outline wide')+
   (data.can_restart?bt('restart',ic('reset')+'重启众弈','btn outline wide'):'')+
   '<p class="small">PolyTable · v'+esc(data.version)+'</p>')
}
async function previewLegacy(){
 const p=await action('previewImport')
 modal.importToken=p.confirm
 popup('从围谈导入模型库','<p>只导入以下 '+p.labels.length+' 条模型配置和原凭据引用。不会发送请求、复制密钥、覆盖已有模型或导入旧房间。请先备份旧存档。</p><p class="small">'+p.labels.map(esc).join(' · ')+'</p>'+
  (p.conflicts.length?'<p class="alert">重名，请先核对 '+p.conflicts.map(esc).join('、')+'</p>':bt('importModels','确认导入','btn primary wide'))+bt('close','取消','btn outline wide'))
}
async function openClub(id){
 modal.close()
 clubId=id;roomId='';cursor=null;draft='';view='self';lobby=true
 await sync(true)
}
async function clubAction(a,arg){
 switch(a){
 case 'meeting':case 'saveLineup':case 'useLineup':case 'stopPlan':case 'resumePlan':case 'finishPlan':case 'skipRound':case 'playLineup':await activityAction(a);break
 case 'home':lobby=true;render();break
 case 'table':if(room){lobby=false;render()}else newRoom(2);break
 case 'clubs':roomDirectory();break
 case 'club':await openClub(arg);break
 case 'newClub':popup('创建房间',panel('newClub',input('房间名','name','','required maxlength="40"')+submit('创建并进入','primary wide')));break
 case 'pauseAll':await change('pauseAll');break
 case 'disclosure':{
  const p=data.club.disclosure||{}
  popup('模型知情范围',panel('disclosure',select('本房下局起','visibility',opt('hidden','对参与者隐藏')+opt('own','仅本席知道自己的模型',p.models==='own')+opt('all','公开全部模型 ID',p.models==='all'))+
    '<label><input type="checkbox" name="ask" '+(p.ask?'checked':'')+'>允许询问模型</label>'+
    '<label><input type="checkbox" name="tell" '+(p.tell?'checked':'')+'>允许自报模型</label>'+
    '<p class="small">房主可管理全部绑定。公开范围影响模型输入、共享与导出。询问及自报通过提示约束，不能阻止模型猜测或自行透露。</p>'+submit('保存')))
  break}
 case 'manage':management();break
 case 'identity':identity();break
 case 'mark':await change('logo',{logo:arg});if(data.can_sync_logo)identity();note('已切换应用图标');break
 case 'shortcut':await change('shortcut',{logo:data.logo});break
 case 'previewImport':await previewLegacy();break
 case 'importModels':await change('importModels',{confirm:modal.importToken});models();break
 case 'previewClub':{
  const p=await action('previewClub',{club:arg})
  modal.clubDelete={club:arg,confirm:p.confirm}
  popup('删除整个房间？','<h3>'+esc(p.name)+'</h3><p>尾号 '+arg.slice(-6)+' · '+p.members+' 位角色 · '+p.portraits+' 个头像 · '+p.count+' 局。此房间内所有角色、对局与记忆将永久删除。其他房间与模型库保留。</p><div class="spread">'+bt('close','取消','btn outline')+bt('deleteClub','确认永久删除','btn primary')+'</div>');break}
 case 'deleteClub':{
  const result=await action('deleteClub',modal.clubDelete)
  await openClub(modal.clubDelete.club===clubId?result.club:clubId);break}
 }
}

function lobbyView(){
 const g=data.club,active=data.rooms.find(r=>!r.done&&games.includes(kind(r.mode)))
 const crew=data.presets.filter(isActive), rival=active?.mode==='clash', mode=rival?3:2
 const card=(i,name,avatar,model)=>bt(i<0?'characters':'editCharacter:'+i,
  av(avatar,52)+'<b class="cut">'+esc(name)+'</b><small class="cut">'+esc(model)+'</small>','crewCard')
 const roster=crew.length?crew.slice(0,6).map(m=>card(data.presets.indexOf(m),m.name,m.avatar,bindingLabel(m.model))).join(''):
  sampleCrew.slice(0,6).map((n,i)=>card(-1,n,i,'演练示例')).join('')
 const recent=data.rooms.slice(0,5).map(r=>bt('room:'+r.id,ic(icons[kind(r.mode)],20)+
  '<span class="fill cut"><b>'+esc(r.title)+'</b><small>'+names[kind(r.mode)]+' · '+(r.done?'已结束':'可继续')+'</small></span>'+ic('arrow'),'matchRow')).join('')
 const start=active?bt('room:'+active.id,ic('play')+'返回牌桌','btn primary choice'):bt('new:2',ic('plus')+'开一局','btn primary choice')
 return `<main class="lobby scroll"><div class="lobbyBox">
 <div class="spread clubHead"><div class="fill"><div class="overline">${ic('orbit',15)} 房间大厅</div><h1 class="cut">${esc(g.name)}</h1></div>${bt('clubs','切换房间'+ic('down'),'btn outline')+bt('newClub',ic('plus')+'新房间','btn outline')}</div>
 <div class="clubGrid"><div class="mainCol"><section class="poster">${covers[Number(rival)]}
 <div class="overline">${ic(icons[mode])} ${active?'本房对局 · 进行中':'推荐玩法 · 12 人预女猎白'}</div>
 <h2>${names[mode]}</h2><p class="cut">${active?esc(active.title):'6–18 人 · 随机身份 · 真人与 AI 同桌'}</p>
 <div class="row">${start}${bt('meeting',ic('clock')+(data.planning?.includes(g.id)?'计划运行中':'大厅与计划'),'btn glass')}</div></section>
 <div class="spread crewHead"><h2>${crew.length?'房间角色':'演练阵容'} <small>${crew.length?crew.length+' 位':'示例'}</small></h2>${textbtn('characters','people','管理角色')}</div>
 <section class="crew">${roster} </section>
 <div class="pair extras">${bt('new:3',ic('swords',23)+'<span class="fill"><b>三军争衡</b><small>3 人 · 回合卡牌</small></span>'+ic('arrow'),'matchRow')+bt('manage',ic('spark',23)+'<span class="fill"><b>'+esc(g.gm)+' · 主持</b><small>本房管理</small></span>'+ic('arrow'),'matchRow')}</div></div>
 <aside class="clubSide"><section><div class="spread"><h2>对局记录</h2>${tool('rooms','list','全部记录')}</div>${recent||'<div class="noneYet">'+ic('clock',30)+'<p>本房还没有对局</p><small>开局后可在这里续局或回看</small></div>'}</section>
 <section><div class="spread"><h2>模型库</h2>${bt('models',ic('settings',16)+'配置','textbtn')}</div>
 <p class="small">${data.models.length?'已注册 '+data.models.length+' 个模型，可供多个角色使用。':'使用离线演练即可开始，无需密钥。'}</p>
 ${data.can_import?bt('previewImport','从围谈导入模型库'+ic('arrow'),'btn outline wide'):bt('models',ic('plus')+'添加模型','btn outline wide')}</section></aside>
 </div></div></main>`
}
function position(n,i){
 const theta=2*Math.PI*i/n
 return [50+50*Math.sin(theta),50-50*Math.cos(theta)]
}
