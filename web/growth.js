const growthFields={style:'语言习惯',strategy:'游戏习惯',identity:'自我认识'}
const attitudes={trust:'信任',affinity:'好感',threat:'威胁',synergy:'默契'}
function memberName(id){return data.presets.find(p=>p.character===id)?.name||'已离席'}
function peerList(id,current=''){
 return opt('','不指定')+data.presets.filter(s=>s.character!==id).map(s=>opt(s.character,s.name,s.character===current)).join('')
}
function noteForm(id,x={}){
 const scores=Object.entries(attitudes).map(([k,title])=>input(title,k,x[k]??'','type="number" placeholder="未知" min="-5" max="5"')).join('')
 return panel('memoryNote',`<input type="hidden" name="key" value="${x.id||''}">
 <label>私有记忆<textarea class="field" name="note" maxlength="400" required>${esc(x.note||'')}</textarea></label>
 <div class="pair">${select('关于','peer',peerList(id,x.peer))}${number('重要程度','importance',x.importance||3,1,5)}</div>
 <details><summary>关系标签与评价</summary>${input('关系标签','tag',x.tag||'','maxlength="30" list="tags"')}
 <datalist id="tags"><option>宿敌</option><option>老搭档</option><option>损友</option><option>冤家</option></datalist>
 <div class="pair">${scores}</div><p class="small">−5 至 5，未形成印象请留空。仅当前角色可使用这份评价。</p></details>
 ${submit(x.id?'更新记忆':'添加记忆')}`)
}
async function journalView(id){
 const d=await action('journal',{character:id})
 const {book:b,games,peers,profile}=d
 const title=key=>games.find(x=>x.id===key)?.title||'手动'
 const fields=Object.entries(growthFields).map(([k,name])=>`${input(name,k,profile[k]||'','maxlength="160"')}
 <label><input type="checkbox" name="lock" value="${k}" ${b.locks.includes(k)?'checked':''}>锁定此项，禁止自动修订</label>`).join('')
 const changes=[...b.changes].reverse().map(x=>`<p>${growthFields[x.field]} · ${esc(x.before||'空')} → ${esc(x.value||'空')}</p>
 <p class="small">${esc(title(x.source))} · ${esc(x.reason)} ${x.undone?'已撤回':bt('undo:'+x.id,'撤回','textbtn')}</p>`).join('')
 const reviews=[...games].reverse().map(x=>`<div class="spread"><span class="cut">${esc(x.title)} · ${x.won?'胜':'负'} · ${x.id.slice(-5)}</span>
 ${b.processed.includes(x.id)?'已复盘':bt('reflect:'+x.id,'独立复盘','btn outline')}</div>`).join('')
 const relations=Object.entries(peers).map(([key,x])=>`<p>${esc(memberName(key))} · 同桌 ${x.games} · 共胜 ${x.wins} · 投我 ${x.against} · 我投 ${x.by_me}</p>`).join('')
 const notes=[...b.notes].reverse().map(x=>`<div class="rule"></div><div class="small">${esc(title(x.source))} · ${esc(x.category||'记忆')} · 重要程度 ${x.importance}
 ${x.peer?' · '+esc(memberName(x.peer)):''} ${esc(x.tag)}</div><p>${esc(x.note)}</p>
 <div class="small">${Object.entries(attitudes).filter(([k])=>x[k]!=null).map(([k,t])=>t+' '+x[k]).join(' · ')}</div>
 <div class="row">${bt('lock:'+x.id,x.locked?'解锁':'锁定','textbtn')}${x.locked?'':bt('noteEdit:'+x.id,'编辑','textbtn')+bt('removeNote:'+x.id,'删除','textbtn')}</div>`).join('')
 const archive=data.club.inactive.includes(id)?bt('archive',data.club.archived?.includes(id)?'恢复为停用':'归档角色','btn outline wide'):''
 popup(esc(memberName(id))+' · 记忆与成长',`<p class="small">本房私有 · 模型交接时带入相关记忆，其他角色不可见。修改有操作记录。</p>
 <details><summary>成长资料与修订</summary>${panel('profile',fields+number('每复盘几局允许更新', 'every',b.every,1,20)+submit('保存资料与锁定'))}${changes}</details>
 <details><summary>共同经历 · ${games.length} 局</summary>${relations||'暂无记录'}${select('本次评价对象','reviewPeer',peerList(id))}${reviews}</details>
 <h3>私有记忆 · ${b.notes.length}</h3><details><summary>新增记忆</summary>${noteForm(id)}</details>${notes}${archive}
 ${bt('characters','返回角色库','btn outline wide')}`)
 modal.journal={character:id,club:clubId,revision:d.revision}
 modal.notes=b.notes
}
async function changeJournal(values,cmd='editJournal'){
 const ctx=modal.journal
 if(ctx.club!==clubId)throw Error('房间已变更，请重新打开')
 await action(cmd,{...ctx,...values})
 await sync()
 await journalView(ctx.character)
}
async function journalAction(op,key){
 if(op==='noteEdit'){
  const x=modal.notes.find(x=>x.id===key)
  popup('编辑私有记忆',noteForm(modal.journal.character,x))
  return
 }
 if(op==='reflect'){
  if(confirm('按该角色当前模型复盘一次？会发送公开片段、个人战果和成长资料，可能计费。已处理的局不会再请求。'))
   await changeJournal({source:key,peer:$('[name=reviewPeer]').value},'reflect')
  return
 }
 if(confirm(({lock:'切换记忆锁定',removeNote:'永久删除这条记忆',archive:'切换角色归档状态',undo:'撤回这项修订'})[op]+'？'))
  await changeJournal({op:op==='removeNote'?'remove':op,key})
}
async function saveJournal(form,f){
 if(!confirm('确认保存本角色的修改？'))return
 if(form.id==='profile'){
  const values=Object.fromEntries(Object.keys(growthFields).map(k=>[k,f.get(k)]))
  return changeJournal({op:'profile',values,every:+f.get('every'),locks:f.getAll('lock')})
 }
 const values={note:f.get('note'),tag:f.get('tag')}
 for(const k in attitudes)values[k]=f.get(k)?+f.get(k):null
 await changeJournal({op:'write',key:f.get('key'),importance:+f.get('importance'),peer:f.get('peer'),values})
}
