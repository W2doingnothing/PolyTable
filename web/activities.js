function roomPerson(id){
 return id==='host'?'房主':id==='gm'?data.club.gm:memberName(id)
}
function lineups(){
 const g=data.club
 const teams=Object.keys(g.teams||{})
 return `<details><summary>选择角色与保存阵容</summary>
 ${teams.length?select('已保存','saved',teams.map(k=>opt(k,k)).join(''))+bt('useLineup','载入阵容','btn outline'):''}
 <div class="pair">${data.presets.filter(isActive).map(s=>`<label class="seatOrder row"><input name="lineup" type="checkbox" value="${s.character}" ${s.model==='human'?'':'checked'}>${esc(s.name)} · ${esc(bindingLabel(s.model))}</label>`).join('')}</div>
 ${input('阵容名称','team','','maxlength="24"')}<div class="row">${bt('saveLineup','保存阵容','btn outline')}${bt('playLineup','手动开局','btn outline')}</div>
 <p class="small">可勾选真人手动开局。自动计划仅选 AI，人数不足时等待调整。</p></details>`
}
function programPanel(){
 return panel('program',`<div class="pair">
 ${select('活动','activity',opt('series','连续对战')+opt('invite','自主提议与报名')+opt('free','自由交流'))}
 ${select('游戏池','games',opt('clash','三军争衡')+opt('wolf','狼人杀')+opt('both','两种游戏'))}
 ${number('狼人杀人数','size',DEFAULT_SEATS,6,18)}
 ${select('选人','mode',opt('rotate','轮换')+opt('fixed','固定')+opt('random','随机'))}</div>
 ${lineups()}
 <div class="pair">${number('局数或发言次数','count',1,1,100)}${number('每次运行分钟','minutes',30,1,1440)}
 ${number('间隔秒数','interval',10,1,3600)}${number('每局调用上限','limit',DEFAULT_LIMIT,1,REHEARSAL_LIMIT)}</div>
 ${number('每局费用上限（元，0 不限）','budget',0,0,100000,'any')}
 <label class="row"><input type="checkbox" name="reviews">每局结束逐席复盘并允许成长</label>
 <details><summary>赛制与积分</summary>${select('赛制','contest',opt('points','积分')+opt('league','循环赛')+opt('cup','单淘汰'))}
 <div class="pair">${number('获胜积分','win',3,0,100)}${number('并列者积分','tie',1,0,100)}</div>
 <p class="small">循环和淘汰仅限三军争衡连续对战，自动按赛程确定局数。循环为每种三人组合各一次，最多 9 人。淘汰要求奇数人，先到先赛，并列按报名顺序晋级，其他席轮空。</p></details>
 <p class="small">启用注册模型须先设置本房累计金额和次数上限。无人报名或异常时暂停，停止无法撤销已有费用。新计划会将现有赛程与积分归档。</p>${submit('确认并启动','primary wide')}`)
}
function progress(p,running){
 if(!p)return '<p class="small">当前静默 · 未安排自动活动</p>'
 const scores=Object.entries(p.scores).sort((a,b)=>b[1]-a[1]).map(([id,n])=>esc(memberName(id))+' '+n).join('　')
 const party=ids=>ids.map(id=>esc(memberName(id))).join('、')
 const log=p.rounds.map((r,i)=>`<p>${i+1} · ${party(r.seats)} · ${esc(r.result)}
 ${r.advance?' · 晋级 '+esc(memberName(r.advance))+' · 轮空 '+party(r.byes):''}</p>`).join('')
 const rest=p.schedule.slice(p.rounds.length).map(party).join('<br>')
 const controls=running?bt('stopPlan','立即暂停','btn primary')+bt('finishPlan','本局后停','btn outline'):
  p.rounds.length<p.count?bt('resumePlan','确认续行','btn primary')+(p.match?bt('skipRound','无结果重赛','btn outline'):''):''
 return `<p>${running?esc(p.state):p.rounds.length===p.count?'已完成':'待确认 · '+esc(p.state)} · ${p.rounds.length} / ${p.count}</p>
 <p class="small">${scores}</p><details><summary>赛程与结算</summary>${log}${rest}<p class="small">${p.prior.length} 次重赛</p></details>
 <div class="row">${controls}${bt('meeting','刷新','btn outline')}</div>`
}
async function meeting(){
 const d=await action('meeting'),g=data.club
 const chat=d.lines.map(x=>`<p><b>${esc(roomPerson(x.author))}</b>${x.to?' · 私信 '+esc(roomPerson(x.to)):''}　${esc(x.text)}</p>`).join('')
 const past=d.past.map((p,i)=>'<p>计划 '+(i+1)+' · '+p.rounds+' 轮 · '+Object.entries(p.scores).map(([id,v])=>esc(memberName(id))+' '+v).join('、')+'</p>').join('')
 const form=panel('post',select('点名','target',peerList(''))+input('消息','text','','required maxlength="400"')+
 '<label><input type="checkbox" name="private">私聊</label> <label><input type="checkbox" name="respond">请对方回应一次（可能计费）</label>'+submit('发送'))
 const history=d.history.map(r=>'<p class="small">'+esc(r.game)+' · '+esc(r.result)+(r.table?' · '+esc(r.table.join('、')):'')+'</p>').join('')
 const gm=panel('organizer',select('主持播报','model',modelOptions(g.presenter,false).replace('离线演练','程序主持'))+
 input('主持风格','style',g.gm_style||'','maxlength="160"')+
 select('本房 AI 共同记忆','recap',opt('results','最近六场公开战果')+opt('off','不附加房间战果',g.recap==='off')+opt('table','战果、阵容和轮次',g.recap==='table'))+
 select('角色独立复盘材料','review_scope',opt('public','公开片段与本人战果')+opt('outcome','仅本人战果',g.review_scope==='outcome'))+
 '<p class="small">自动对局开局可用模型润色公开规则播报。失败后优先备用，程序始终负责判罚。</p>'+submit('保存主持'))
 popup('大厅与计划 · '+esc(g.name),progress(d.plan,d.running)+(past?'<details><summary>历史计划</summary>'+past+'</details>':'')+
 `<details><summary>大厅交流与私聊</summary>${chat||'<p>还没有消息</p>'}${d.running?'':form}</details>
 <details><summary>本房公开战果</summary>${history||'暂无公开回顾'}</details>
 <details><summary>中立管理员 · ${esc(g.gm)}</summary>${d.running?'':gm}${d.log.map(x=>'<p>'+esc(x.state)+'</p>').join('')}</details>
 <p class="small">本房金额上限 ${d.limits.money||'未设'} · 调用上限 ${d.limits.calls||'未设'}</p>
 ${d.running?'':'<h3>新计划</h3>'+programPanel()}`,true)
 modal.activity={...clubContext()}
 modal.plan=d.plan
}
async function activityAction(a){
 if(a==='meeting')return meeting()
 const f=$('#program')?new FormData($('#program')):null
 const ids=f?.getAll('lineup')
 if(a==='useLineup'){
  const team=data.club.teams[f.get('saved')]
  const boxes=[...document.querySelectorAll('#program [name=lineup]')]
  boxes.forEach(el=>el.checked=team.includes(el.value))
  if(team.length!==boxes.filter(el=>el.checked).length)note('阵容缺员，请勾选替补')
  return
 }
 if(a==='playLineup'){
  if(ids.length!==3&&(ids.length<6||ids.length>18))return note('请选择 3 或 6–18 人')
  return newRoom(ids.length===3?3:2,{seats:ids.map(id=>data.presets.find(s=>s.character===id))})
 }
 if(a==='resumePlan'&&!confirm('确认恢复计划？按原计划继续，可能产生费用。'))return
 if(a==='skipRound'&&!confirm('保留无结果的记录，下次重新开局？'))return
 const values=a==='saveLineup'?{lineup:ids,name:f.get('team')}:{}
 await action(a,{...modal.activity,...values})
 await sync()
 await meeting()
 if(a==='finishPlan')note('当前局结束后停止')
}
async function submitActivity(form,f){
 let cmd=form.id,values={}
 if(cmd==='program'){
  cmd='plan'
  const plan={activity:f.get('activity'),mode:f.get('mode'),contest:f.get('contest'),lineup:f.getAll('lineup'),
   reviews:f.has('reviews'),pool:f.get('games')==='both'?['clash','wolf']:[f.get('games')]}
  for(const key of ['count','minutes','interval','size','budget','limit','win','tie'])plan[key]=+f.get(key)
  const n=plan.lineup.length
  const count=plan.contest==='league'?n*(n-1)*(n-2)/6:plan.contest==='cup'?(n-1)/2:plan.count
  if(!confirm('确定启动 '+count+' 轮活动并替换原计划？所选模型将接收相应资料，可能持续计费。'))return
  values={plan}
 }else if(cmd==='post')values={target:f.get('target'),text:f.get('text'),private:f.has('private'),respond:f.has('respond')}
 else values={model:f.get('model'),style:f.get('style'),recap:f.get('recap'),review_scope:f.get('review_scope')}
 await action(cmd,{...modal.activity,...values})
 await sync()
 await meeting()
}
