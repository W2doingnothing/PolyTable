'use strict'
// Templates are opt-in. Neither the template nor the name determines the provider.
const templates=[
 {name:'天枢',avatar:0,persona:'善推演，精谋略。会追查前后矛盾，重视盘面和行动顺序。',intro:'先看局势，再落一子。',hint:'GPT'},
 {name:'豆姐',avatar:1,persona:'善察言观色，喜欢直接问出关键问题。',intro:'都别急，咱们先把话说清。',hint:'豆包'}
]
function characterLibrary(){
 const rows=data.presets.map((s,i)=>bt('editCharacter:'+i,face(s,40)+'<span class="fill"><b>'+esc(s.name)+'</b><small class="small cut">'+esc(s.intro||s.persona||'未填写介绍')+'</small></span><span class="badge cut">'+(isActive(s)?esc(bindingLabel(s.model)):data.club.archived?.includes(s.character)?'已归档':'已停用')+'</span>','who')).join('')
 popup(esc(data.club.name)+' · 角色',bt('editCharacter:new',ic('plus')+'新建角色','btn primary')+
  portraitLibrary()+'<h3>我的角色</h3>'+(rows||'<p class="small">角色与往绩仅属于当前房间。</p>')+
  '<div class="rule"></div><h3>从模板开始</h3><div class="row models">'+templates.map((t,i)=>bt('template:'+i,face(t,30)+t.name+' · '+t.hint,'btn outline')).join('')+'</div>')
}
function bindingLabel(model){return model==='demo'?'离线演练':model==='human'?'真人':model}
function avatarChoices(s){return members.map((z,j)=>opt(j,z[0],j===s.avatar)).join('')+data.portraits.map(p=>opt(p.id,p.name,p.id===s.avatar)).join('')}
function editCharacter(s={avatar:0,model:'demo'}){
 const results=Object.entries(data.standings[s.character]||{}).map(([mode,t])=>
  names[kind(mode)]+' '+t.wins+' 胜 '+(t.games-t.wins)+' 负').join(' · ')
 popup(s.character?'编辑角色':'新建角色',panel('character',
  (s.character?'<p class="small">本房战绩　'+(results||'暂无胜负记录')+'</p>'+bt('journal:'+s.character,'记忆、成长与关系','btn outline wide'):'')+
  '<input name="character" type="hidden" value="'+(s.character||'')+'">'+
  '<div class="row">'+face(s,50)+input('名号','name',s.name||'','placeholder="留空分配临时名号" maxlength="20"')+select('头像','avatar',avatarChoices(s))+'</div>'+
  portraitLibrary()+select('默认绑定', 'm', modelOptions(s.model))+
  '<label class="row"><input type="checkbox" name="active" '+(isActive(s)?'checked':'')+'>激活角色，允许参加本房对局</label>'+
  '<label>性格与角色描述<textarea class="field" name="p" maxlength="600">'+esc(s.persona||'')+'</textarea></label>'+
  input('登场宣言（公开）','intro',s.intro||'','maxlength="120"')+
  '<p class="small">模型自拟会向所选模型发送一次独立命名请求，可能计费。预览后再采用。已入座角色保留原快照。</p>'+
  '<div class="row models">'+bt('suggest:demo','本地随机','btn outline')+bt('suggest:model','模型自拟','btn outline')+'</div><div id="proposal" aria-live="polite"></div>'+
  '<div class="spread">'+bt('characters','返回','btn outline')+submit('保存角色')+'</div>'))
}
async function suggestCharacter(local){
 const form=$('#character'),model=local?'demo':form.elements.m.value
 if(!local&&['human','demo'].includes(model))return problem('请先选择已保存的模型，或使用本地随机')
 const suggestion=await action('suggest',{model})
 if(!form.isConnected)return
 form.proposal=suggestion
 $('#proposal').innerHTML='<div class="row">'+face(suggestion,40)+'<span class="fill">'+esc(suggestion.name)+' · '+esc(suggestion.intro)+'</span>'+bt('adopt','采用','btn primary')+'</div>'
}
function adoptCharacter(){
 const form=$('#character'),s=form.proposal
 for(const k of ['name','avatar','intro'])form.elements[k].value=s[k]
 form.querySelector('.face').outerHTML=face(s,50)
 $('#proposal').replaceChildren()
}
async function previewDelete(id){
 const inDialog=modal.open
 const preview=await action('previewDelete',{id})
 if(inDialog&&!modal.open)return
 popup('删除对局？','<h3>'+esc(preview.title)+'</h3><p>对局尾号 '+esc(id.slice(-6))+'，含 '+preview.events+' 条记录、'+preview.calls+' 次调用。该局回放与派生战绩将永久移除。房间、角色和模型不受影响。</p><div class="spread">'+bt('rooms','取消','btn outline')+bt('confirmDelete','确认永久删除','btn primary')+'</div>')
 modal.deletion={id,confirm:preview.confirm}
}
async function confirmDelete(){
 const payload=modal.deletion
 if(!payload)return
 await action('deleteRoom',payload)
 modal.deletion=null
 if(roomId===payload.id){roomId='';view='self';draft='';cursor=null}
 modal.close()
 await sync(true)
 note('对局已删除')
}
