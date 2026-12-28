const modelTuning={
 timeout:['超时（秒）',140,5,600],context_limit:['上下文上限（0 不限制）',0,0,2000000],
 output_limit:['单次输出上限',8192,128,8192],retries:['失败重试次数',0,0,3],
 provider_limit:['服务商并发',4,1,32],account_limit:['账号并发',4,1,32],model_limit:['模型并发',4,1,32]
}
function tuneModel(m,editing){
 const choices=data.models.filter(v=>v.label!==m.label)
 const backups=Array.from({length:5},(_,i)=>select('备用 '+(i+1),'backup',opt('','不用')+
  choices.map(v=>opt(v.label,v.label,editing&&m.backups?.[i]===v.label)).join(''))).join('')
 return `<details><summary>账号、并发与异常交接</summary>
 ${input('账号别名（不填密钥）','account',m.account||'','maxlength="40"')}
 <div class="pair">${Object.entries(modelTuning).map(([k,[title,v,min,max]])=>number(title,k,m[k]??v,min,max)).join('')}</div>
 <p class="small">输入按字节保守估算。自动重试和备用均默认关闭。启用后可能重复计费。未知费用立即暂停。备用依次尝试一次，将收到该角色资料、可见记录与个人往绩。</p>
 <div class="pair">${backups}</div></details>`
}
function expenses(d,period,group){
 const options=(k,obj,v)=>select(k==='period'?'统计周期':'分类',k,Object.entries(obj).map(([id,name])=>opt(id,name,v===id)).join(''))
 const limits=(k,title)=>`<h3>${title}</h3><div class="pair">${number('金额（元）',k+'money',d[k].money,0,1000000,'any')}${number('调用次数',k+'calls',d[k].calls,0,1000000)}</div>`
 const amount=v=>Number(v.toFixed(8))
 const line=r=>`<div class="rule"></div><b>${esc(r.label||'合计')} · ${r.calls} 次</b>
 <p>${r.unknown===r.calls?'人民币未知':'¥'+amount(r.cny)}　${r.missing_usd===r.calls?'美元未知':'US$'+amount(r.usd)}</p>
 <p class="small">失败或中断 ${r.failed} · 人民币未定 ${r.unknown} · 美元未定 ${r.missing_usd} · 预留 ¥${amount(r.held)}</p>`
 const recent=d.recent.map(item=>{
  const p=item.price
  return `<p class="small">${esc(new Date(item.requested_at).toLocaleString())} · ${esc(item.model_id)} · ${esc(item.status)}<br>
   ${esc(item.account||'未记录')} · ${esc(item.name||item.purpose||'')} · ${item.usage?.join(' / ')||'用量未知'} token
   <br>${esc(p?.currency||'')} 每百万 ${p?.input??'—'} / ${p?.output??'—'} · 手填汇率 ${p?.fx??'未填'}</p>`
 }).join('')
 popup('费用中心',panel('expenses',`<div class="pair">${options('period',{day:'今日',month:'本月',all:'累计'},period)}
 ${options('group',{model_id:'模型',provider:'服务商',account:'账号',club:'房间',character:'角色',game:'游戏',purpose:'用途',status:'状态'},group)}</div>${submit('查询','outline wide')}`)+
 (d.rows.map(line).join('')||'<p>本期暂无模型账单</p>')+
 (d.average!=null?`<p class="small">有记录的 ${d.matches} 局，期内平均每局 ¥${amount(d.average)}</p>`:'')+
 `<details><summary>最近 50 笔 · 原币与用量</summary>${recent}</details>`+
 panel('limits',limits('global','全局每日')+number('全局并发','parallel',d.global.parallel,1,32)+limits('local','本房累计 · '+esc(data.club.name))+'<div class="pair">'+number('本房密投并发','ballots',d.local.ballots,1,18)+number('自动复盘并发','reviews',d.local.reviews,1,18)+'</div>'+
 '<p class="small">金额和次数设 0 表示不限制。单局限额在牌桌设置。按本机日期和发起时价格统计，只合计已知金额，结算以服务商为准。</p>'+submit('保存限额','primary wide')))
}
async function showExpenses(form){
 const f=form?new FormData(form):null
 const period=f?.get('period')||'day',group=f?.get('group')||'model_id'
 const read=k=>({money:+f.get(k+'money'),calls:+f.get(k+'calls')})
 const values=form?.id==='limits'?{global:{...read('global'),parallel:+f.get('parallel')},local:{...read('local'),ballots:+f.get('ballots'),reviews:+f.get('reviews')}}:null
 const result=await action(values?'limits':'expenses',{period,group,...values})
 expenses(result,period,group)
 if(values)note('已保存限额')
}

// This range illustrates a first round, never a provider-side price guarantee.
function roundEstimate(form,models){
 const out=+form.elements.output.value
 const cfg=form.elements.count?boardValues(form):null
 const report=cfg?inspectBoard(form):null
 const calls=report?report.calls:3
 const choices=new Set(models)
 for(const m of models)for(const label of m.backups||[]){
  const other=data.models.find(o=>o.label===label)
  if(other)choices.add(other)
 }
 const price=(m,input,output)=>(m.input_price*input+m.output_price*Math.min(output,m.output_limit||out))*
  (m.currency==='USD'?m.cny_per_usd:1)/1e6
 const all=[...choices]
 const extra=!cfg&&calls>+form.elements.limit.value?'示例行动数已超过调用上限。':''
 if(all.some(m=>m.input_price==null||m.output_price==null||m.currency==='USD'&&!m.cny_per_usd))
  return extra+'单价或汇率不完整，无法估算人民币金额。'
 const low=calls*Math.min(...all.map(m=>price(m,500,50)))
 const upper=Math.max(...all.map(m=>price(m,4000,out)))
 const high=calls*upper
 const extraPrice=report?'单次追加示例按较高价约 ¥'+upper.toFixed(5)+'，'+report.paid+' 名注册模型角色各复盘一次的示例约 ¥'+(report.paid*Math.max(...all.map(m=>price(m,4000,800)))).toFixed(5)+'。':''
 const gap=+form.elements.budget.value?high-Number(form.elements.budget.value):0
 return extra+'首轮模型请求示例 ¥'+low.toFixed(5)+'–'+high.toFixed(5)+'（每步输入 500–4000、输出 50 至上限，按所选最低与最高价，不含重试和复盘）。'+
  (gap>0?'较高情形超出本局预算 ¥'+gap.toFixed(5)+'。':'')+extraPrice+'实际用量可能更高。'
}
