// A separate draft per table size. Only the submitted rules are frozen.
const boardFlags={sheriff:'首日竞选警长',explode:'白天允许自爆',self_save:'女巫首夜可自救',overlap:'同守同救有效'}
const boardList=()=>opt('','选择本房板型')+Object.keys(data.club.boards||{}).map(k=>opt(k,k)).join('')
function quickBoards(){
 const modes={}
 for(const [size,title] of [[6,'快速局'],[9,'预女猎'],[12,'预女猎白'],[15,'扩展'],[18,'大桌']]){
  modes[size+' 人 · '+title]=data.boards.find(b=>b.size===size)
 }
 const guard={...data.boards.find(b=>b.size===12),gods:['预言家','女巫','猎人','守卫']}
 modes['12 人 · 预女猎守']=guard
 modes['12 人 · 白狼王守卫']={...guard,special:'白狼王'}
 return modes
}
function boardEditor(){
 const toggle=(key,title)=>`<label class="row seatOrder"><input type="checkbox" name="${key}">${esc(title)}</label>`
 return `<details id="board"><summary>自定义板型与警长</summary>
 ${select('快速预设','quickBoard',opt('','选择推荐规则')+Object.keys(quickBoards()).map(k=>opt(k,k)).join(''))}
 <div class="row">${select('已存板型','savedBoard',boardList())}${bt('resetBoard','恢复推荐','btn outline')}</div>
 <div class="pair">${number('狼队总人数','wolves',1,1,8)}${select('狼队特殊身份','special',opt('','全普通狼')+opt('狼王','狼王')+opt('白狼王','白狼王'))}</div>
 ${select('狼队胜利条件','win',['屠边','屠城','人数追平'].map(k=>opt(k,k)).join(''))}
 <div class="pair">${data.gods.map((g,i)=>toggle('god'+i,g)).join('')}</div>
 <div class="pair">${Object.entries(boardFlags).map(([k,v])=>toggle(k,v)).join('')}</div>
 <div class="row">${input('板型名','boardTitle','','maxlength="32"')}${bt('saveBoard','存到本房','btn outline')}</div>
 <p class="small">6 人局固定。特殊狼占一名狼位，其余空位自动填平民。开局后规则锁定。</p></details>`
}
function boardValues(form){
 const e=form.elements,size=+e.count.value,wolves=+e.wolves.value
 const gods=data.gods.filter((_,i)=>e['god'+i].checked)
 const cfg={size,wolves,gods,civilians:size-wolves-gods.length,win:e.win.value,special:e.special.value}
 for(const k in boardFlags)cfg[k]=e[k].checked
 return cfg
}
function fillBoard(form,cfg){
 const e=form.elements
 e.quickBoard.value=''
 e.count.value=cfg.size
 for(const k of ['win','wolves','special'])e[k].value=cfg[k]??''
 e.wolves.max=Math.floor((cfg.size-1)/2)
 for(const k in boardFlags)e[k].checked=!!cfg[k]
 data.gods.forEach((g,i)=>e['god'+i].checked=cfg.gods.includes(g))
 for(const el of form.querySelectorAll('#board input:not([name=boardTitle]),#board select:not([name=savedBoard],[name=quickBoard])'))el.disabled=cfg.size===data.boards[0].size
 form.boardSize=cfg.size
}
function dayVolumes({wolves,gods,size,sheriff}){
 const night=wolves+gods.filter(g=>['预言家','女巫','守卫'].includes(g)).length
 const campaign=sheriff?2*size+Math.ceil(size/3)+1:0
 return {night,campaign,total:night+campaign+2*(size-1)}
}
function refreshBoard(form,base){
 const e=form.elements
 if(base.size!==form.boardSize)fillBoard(form,form.drafts[base.size]||base)
 const cfg=boardValues(form)
 form.drafts[base.size]=cfg
 const {size,wolves,gods,civilians,win,special,sheriff,explode,self_save,overlap}=cfg
 const error=civilians<0?'身份超过席位':win==='屠边'&&(!civilians||!gods.length)?'屠边需要神和民':special==='白狼王'&&!explode?'白狼王需要允许自爆':''
 e.win.setCustomValidity(error)
 if(error)$('#board').open=true
 const {night,campaign,total}=dayVolumes(cfg)
 return [error,`${wolves} 狼${special?"（含"+special+"）":""} ${civilians} 民`,gods.join('、'),win,sheriff?'警长末位发言，放逐 1.5 票':'无警长',explode?'发言可自爆':'',
  gods.includes('女巫')?(self_save?'仅首夜可自救':'不可自救'):'',
  gods.includes('守卫')?(overlap?'同守同救有效':'同守同救失效'):'','中毒禁枪，连锁后判胜',
  `首日全 AI 示例约 ${total} 次行动（夜间 ${night}、警选 ${campaign}、发言及投票各 ${size-1}）。按一人出局、约三分之一上警估算，遗言、平票、重试另计。`].filter(Boolean).join(' · ')
}
async function saveBoard(){
 const form=$('#create'),name=form.elements.boardTitle.value.trim()
 if(!name)return form.elements.boardTitle.focus()
 await action('saveBoard',{...clubContext(),name,board:boardValues(form)})
 await sync()
 form.elements.savedBoard.innerHTML=boardList()
 form.elements.savedBoard.value=name
 note('已保存板型')
}
