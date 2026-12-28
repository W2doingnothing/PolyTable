'use strict'
const debrief=(()=>{
 let ctx,review
 const fields={roles:'揭晓身份',night:'夜间行动（可能推断身份）',pack:'包含狼队原话',global_review:'启用白泽分析',learn:'启用角色独立反思',relations:'允许记录对其他角色的印象',exchange:'开启桌边交流'}
 const money=n=>n==null?'未知':'¥'+n.toFixed(6)
 function evidence(refs){
  return refs.map(i=>{
   const e=review.facts.events[i-1]
   if(!e)return '<p class="small">材料范围已变化</p>'
   const link=e.public?room.events.filter(x=>!x.private)[e.public-1]:null
   return '<details><summary>证据 #'+i+' · '+esc(e.phase)+(e.seat?' · '+e.seat+' 号':'')+'</summary><p>'+esc(e.text)+'</p>'+
    (link?bt('jump:'+link.id,'回到原场景','textbtn'):'')+'</details>'
  }).join('')
 }
 function learning(){
  const {roster,options:o}=review
  const count=roster.filter(x=>x.ai&&!x.done).length
  const rows=roster.map(s=>{
   const notes=s.notes.map(n=>'<p>'+esc([n.category||'简版',n.author,n.peer&&memberName(n.peer),n.tag,n.trust!=null?'信任 '+n.trust:''].filter(Boolean).join(' · '))+'</p><p>'+esc(n.note)+'</p>'+evidence(n.refs||[])).join('')
   const label=s.done?'已复盘':s.ai?'待反思':'真人'
   const button=s.done?bt('review:withdraw-'+s.seat,'撤回该席复盘','textbtn'):o.learn&&s.ai?bt('review:learn-'+s.seat,'仅生成本席','btn outline'):''
   return '<details><summary>'+s.seat+' 号 · '+esc(s.name)+' · '+label+'</summary>'+notes+button+'</details>'
  }).join('')
  return '<div class="rule"></div><h3>角色独立反思</h3><p class="small">逐席发送各自人设、成长资料及获准记录。只写入本人的私有记忆。关闭窗口停止下一席。</p>'+
   (o.learn&&count?bt('review:learn','预估并补齐 '+count+' 席','btn primary'):'')+rows
 }
 function conversation(){
  const {state,options:o,roster,outcome,batch}=review
  const lines=state.lines||[],left=o.turns-lines.length
  const enabled=o.exchange&&!outcome
  const choices=opt(0,'白泽 · 中立主持')+roster.filter(s=>s.ai).map(s=>opt(s.seat,s.seat+' 号 · '+s.name)).join('')
  const history=lines.map(x=>'<p><b>'+esc(x.name)+'</b>　'+esc(x.text)+'</p>'+evidence(x.refs)).join('')
  const form=panel('reviewPost',input('房主发言','text','','required maxlength="400" placeholder="哪次投票让你改变了判断？"')+submit('加入对谈，不调用模型','outline'))
  const buttons=select('邀请回应','speaker',choices)+bt('review:invite','点名回应','btn outline')+
   bt('review:discuss','轮流对谈 · 最多 '+Math.min(batch,left)+' 条','btn primary')
  return '<div class="rule"></div><h3>桌边交流 · '+lines.length+' / '+o.turns+'</h3>'+history+
   '<section id="exchange" tabindex="-1">'+(lines.length?bt('review:undoLine','撤回最后一条','textbtn'):'')+
   (!enabled?'<p class="small">请在材料设置中开启交流。仅战果时不可用。</p>':left?
    '<p class="small">对方可读本桌交流和授权记录，看不到私人笔记。关闭窗口停止后续回应。</p>'+form+buttons:'本局交流已达上限')+'</section>'
 }
 function renderReview(){
  const {options:o,state:s,spent,outcome}=review
  const settings=Object.entries(fields).map(([key,title])=>'<label><input type="checkbox" name="'+key+'" '+(o[key]?'checked':'')+'>'+title+'</label>').join('')
  const report=(s.points||[]).map(p=>'<p>'+esc(p.text)+'</p>'+evidence(p.refs)).join('')
  popup('赛后 · AI 复盘',`<p class="small">仅房主可见 · 本局复盘已用及预留 ${money(spent)} · 上限 ${o.budget?money(o.budget):'未另限'}</p>
   <details><summary>本局材料与费用 · ${outcome?'仅战果':review.facts.events.length+' 条证据'}</summary>
   <p class="small">${outcome?'管理员设置仅战果，优先于下方材料选项。':'公开发言和票型随请求发送。勾选的赛后材料会一并交给所选模型。'}</p>
   ${panel('reviewSettings',settings+number('交流条数上限（含房主）','turns',o.turns,1,review.max_turns)+input('本局复盘上限（元，0 不另限）','budget',o.budget,'type="number" min="0" step="any" required')+submit('保存设置'))}</details>
   <h3>白泽 · 全局分析</h3>
   ${report?'<p class="small">'+esc(s.analyst)+' · 判断请对照证据核实</p>'+report+bt('review:undo','撤回报告','textbtn'):
    o.global_review?bt('review:global','预估并生成分析','btn primary'):'已关闭'}
   ${learning()}
   ${conversation()}
   <div class="rule"></div>${bt('recap','返回本局复盘','btn outline')}`)
 }
 async function open(chat=false){
  const id=room.id,club=clubId
  const result=await action('debrief',{op:'read',id,club})
  if(room?.id!==id||club!==clubId)return
  review=result;ctx={id,club,revision:result.revision}
  renderReview()
  if(chat){
   const section=$('#exchange')
   section.focus({preventScroll:true})
   section.scrollIntoView({block:'center'})
  }
 }
 async function run(key){
  const [task,seat]=key.split('-')
  if(ctx.id!==room?.id||ctx.club!==clubId)throw Error('请重新打开复盘')
  const payload={...ctx,task}
  if(seat)payload.seat=Number(seat)
  const chat=['post','invite','discuss','undoLine'].includes(task)
  if(task==='post'){
   payload.op='post';payload.text=$('#reviewPost [name=text]').value
  }else if(task==='undoLine'){
   if(!confirm('撤回本局最后一条交流？已发出的请求与费用无法撤回。'))return
   payload.op='undoLine';payload.confirm=true
  }else if(task==='withdraw'){
   if(!confirm('撤回本局 '+seat+' 号全部复盘笔记、手动修订过的相关内容和关联成长？费用不会退回。'))return
   payload.op='withdraw';payload.confirm=true
  }else if(task==='undo'){
   if(!confirm('撤回本局白泽分析？费用不会退回。'))return
   payload.op='undo'
  }else if(task==='settings'){
   const f=new FormData($('#reviewSettings'))
   payload.op='settings'
   payload.options={...Object.fromEntries(Object.keys(fields).map(k=>[k,f.has(k)])),turns:Number(f.get('turns')),budget:Number(f.get('budget'))}
  }else{
   if($('#reviewSettings').closest('details').open)throw Error('请先保存设置或收起材料选项')
   if(task==='invite'){payload.task='discuss';payload.seat=Number($('#exchange [name=speaker]').value)}
   const q=await action('debrief',{...payload,op:'quote'})
   const scope=review.outcome?'仅战果':['公开记录',...['roles','night','pack'].filter(k=>review.options[k]).map(k=>fields[k])].join('、')
   const names=q.labels.map((name,j)=>q.seats?(q.seats[j]?q.seats[j]+' 号':'白泽')+' · '+name:name)
   const extra=chat?'，含桌边对谈。按当前上下文预估，每条发送前重新核算。':task==='learn'?'，含各自人设与成长资料。':''
   if(!confirm(scope+extra+'\n'+names.join('、')+' · 预估预留 '+money(q.cost)+'\n演练仅摘录事实。注册模型可能计费，实际以服务商为准。继续？'))return
   payload.op='run';payload.confirm=true
   if(q.seats){
    const form=$('#reviewSettings')
    const status=document.createElement('p')
    status.setAttribute('role','status')
    if(chat)$('#exchange').prepend(status)
    else form.parentElement.after(status)
    status.scrollIntoView({block:'center'})
    const close=modal.querySelector('[data-act=close]')
    close.addEventListener('click',e=>{e.stopPropagation();modal.close()},{once:true})
    try{
     for(const [j,i] of q.seats.entries()){
      if(!modal.open||!form.isConnected||room?.id!==ctx.id)break
      status.textContent='正在回应 · '+(i?i+' 号':'白泽')+' · '+(j+1)+' / '+q.seats.length
      const out=await action('debrief',{...payload,seat:i,label:q.labels[j]})
      payload.revision=out.revision
     }
    }finally{
     await sync()
     if(modal.open&&form.isConnected&&room?.id===ctx.id)await open(chat)
    }
    return
   }
  }
  await action('debrief',payload)
  await sync()
  if(modal.open&&room?.id===payload.id&&$('#reviewSettings'))await open(chat)
 }
 return {open,run}
})()
