'use strict'
const debrief=(()=>{
 let ctx,review
 const fields={roles:'揭晓身份',night:'夜间行动（可能推断身份）',pack:'包含狼队原话',global_review:'启用白泽分析'}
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
 function renderReview(){
  const {options:o,state:s,spent,outcome}=review
  const settings=Object.entries(fields).map(([key,title])=>'<label><input type="checkbox" name="'+key+'" '+(o[key]?'checked':'')+'>'+title+'</label>').join('')
  const report=(s.points||[]).map(p=>'<p>'+esc(p.text)+'</p>'+evidence(p.refs)).join('')
  popup('赛后 · AI 复盘',`<p class="small">仅房主可见 · 本局复盘已用及预留 ${money(spent)} · 上限 ${o.budget?money(o.budget):'未另限'}</p>
   <details><summary>本局材料与费用 · ${outcome?'仅战果':review.facts.events.length+' 条证据'}</summary>
   <p class="small">${outcome?'管理员设置仅战果，优先于下方材料选项。':'公开发言和票型随请求发送。勾选的赛后材料会一并交给所选模型。'}</p>
   ${panel('reviewSettings',settings+input('本局复盘上限（元，0 不另限）','budget',o.budget,'type="number" min="0" step="any" required')+submit('保存设置'))}</details>
   <h3>白泽 · 全局分析</h3>
   ${report?'<p class="small">'+esc(s.analyst)+' · 判断请对照证据核实</p>'+report+bt('review:undo','撤回报告','textbtn'):
    o.global_review?bt('review:global','预估并生成分析','btn primary'):'已关闭'}
   <div class="rule"></div>${bt('recap','返回本局复盘','btn outline')}`)
 }
 async function open(){
  const id=room.id,club=clubId
  const result=await action('debrief',{op:'read',id,club})
  if(room?.id!==id||club!==clubId)return
  review=result;ctx={id,club,revision:result.revision}
  renderReview()
 }
 async function run(task){
  if(ctx.id!==room?.id||ctx.club!==clubId)throw Error('请重新打开复盘')
  const payload={...ctx,task}
  if(task==='undo'){
   if(!confirm('撤回本局白泽分析？费用不会退回。'))return
   payload.op='undo'
  }else if(task==='settings'){
   const f=new FormData($('#reviewSettings'))
   payload.op='settings'
   payload.options={...Object.fromEntries(Object.keys(fields).map(k=>[k,f.has(k)])),budget:Number(f.get('budget'))}
  }else{
   if($('#reviewSettings').closest('details').open)throw Error('请先保存设置或收起材料选项')
   const q=await action('debrief',{...payload,op:'quote'})
   const scope=review.outcome?'仅战果':['公开记录',...['roles','night','pack'].filter(k=>review.options[k]).map(k=>fields[k])].join('、')
   if(!confirm(scope+'\n'+q.labels.join('、')+' · 预估预留 '+money(q.cost)+'\n演练仅摘录事实。注册模型可能计费，实际以服务商为准。继续？'))return
   payload.op='run';payload.confirm=true
  }
  await action('debrief',payload)
  await sync()
  if(modal.open&&room?.id===payload.id&&$('#reviewSettings'))await open()
 }
 return {open,run}
})()
