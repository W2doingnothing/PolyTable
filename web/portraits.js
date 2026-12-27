'use strict'
// Clients only receive final, server-encoded PNGs. Share one CSS rule per avatar across the log.
const portraitStyle=document.head.appendChild(document.createElement('style'))
const portraitFormats=['image/png','image/jpeg','image/webp']
const maxPortraitFile=5*1024*1024
let portraitKey=''
function clearPortraits(){
 portraitStyle.textContent=''
 portraitKey=''
}
async function loadPortraits(d,serial){
 const ids=d.portraits?.map(p=>p.id)||d.room?.seats.map(s=>s.avatar).filter(i=>i>=members.length)||[]
 const key=JSON.stringify([clientId,d.club?.id||d.room?.id,ids])
 if(key===portraitKey)return
 const pics=ids.length?await api('portraits?club='+encodeURIComponent(d.club?.id||'')):{}
 if(serial!==requestId)return
 portraitStyle.textContent=Object.entries(pics).map(([id,url])=>
  '.face.portrait-'+Number(id)+'{background-image:url("'+url+'")}').join('\n')
 portraitKey=key
}
function gallery(){
 return data.portraits.map(p=>bt('pickPortrait:'+p.id,av(p.id,42)+'<span class="cut">'+esc(p.name)+'</span>',
   'portraitTile',esc(p.name))).join('')
}
function portraitLibrary(){
 if(!data.portrait_side)return '<p class="small">桌面主机升级后可添加头像</p>'
 return `<details class="portraitLibrary"><summary>本房头像库 · ${data.portraits.length} / ${data.portrait_limit}　添加头像</summary>
 <div class="portraitGrid">${gallery()}</div>
 <p class="small">选择本机 PNG、JPG 或 WebP，最多 5 MB。居中裁剪为 ${data.portrait_side} 像素方图。入座后头像对同桌可见。</p>
 <input class="field" type="file" aria-label="选择头像文件" accept="${portraitFormats.join(',')}" data-portrait>
 <div class="row previewPortrait" hidden><canvas width="${data.portrait_side}" height="${data.portrait_side}" aria-label="头像预览"></canvas>
 <label class="fill">头像名称<input class="field" data-picname maxlength="${data.portrait_name}" placeholder="给头像取名"></label></div>
 <div class="row portraitActions" hidden>${bt('discardPortrait','取消','btn outline')}${bt('addPortrait','添加到本房','btn primary')}</div>
 <span class="small portraitStatus" role="status"></span></details>`
}
function resetPortrait(box){
 box.querySelector('[data-portrait]').value=''
 box.querySelector('[data-picname]').value=''
 box.querySelector('.previewPortrait').hidden=box.querySelector('.portraitActions').hidden=true
 box.querySelector('.portraitStatus').textContent=''
}
async function previewPortrait(field){
 const box=field.closest('.portraitLibrary'),file=field.files[0],canvas=box.querySelector('canvas')
 box.querySelector('.previewPortrait').hidden=box.querySelector('.portraitActions').hidden=true
 box.querySelector('.portraitStatus').textContent=''
 if(!file)return
 if(file.size>maxPortraitFile||!portraitFormats.includes(file.type))throw Error('请选择 5 MB 以内的 PNG、JPG 或 WebP')
 let image
 try{
  image=await createImageBitmap(file)
  if(!field.isConnected||file!==field.files[0])return
  const side=Math.min(image.width,image.height),ctx=canvas.getContext('2d')
  ctx.clearRect(0,0,canvas.width,canvas.height)
  ctx.drawImage(image,(image.width-side)/2,(image.height-side)/2,side,side,0,0,canvas.width,canvas.height)
 }catch{throw Error('无法读取这张图片，请重新选择')}finally{image?.close()}
 box.querySelector('.previewPortrait').hidden=box.querySelector('.portraitActions').hidden=false
 box.querySelector('[data-picname]').focus()
}
function pickPortrait(id){
 const field=$('#character [name=avatar]')
 if(!field)return
 field.value=id
 field.dispatchEvent(new Event('change',{bubbles:true}))
 field.focus()
}
async function addPortrait(){
 const box=$('.portraitLibrary'),canvas=box.querySelector('canvas')
 const name=box.querySelector('[data-picname]').value.trim()
 if(!name)throw Error('请先给头像取名')
 if(box.querySelector('.previewPortrait').hidden)throw Error('请先选择图片')
 const bytes=canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data
 const pixels=btoa(String.fromCharCode(...bytes))
 const out=await action('addPortrait',{...clubContext(),name,pixels})
 await sync()
 if(!box.isConnected)return
 resetPortrait(box)
 box.querySelector('.portraitGrid').innerHTML=gallery()
 box.querySelector('summary').textContent='本房头像库 · '+data.portraits.length+' / '+data.portrait_limit+'　添加头像'
 if($('#character')){
  const field=$('#character [name=avatar]')
  field.innerHTML=avatarChoices({avatar:out.avatar})
  pickPortrait(out.avatar)
 }
 box.querySelector('.portraitStatus').textContent='已保存到本房'+($('#character')?'，请保存角色后生效':'')
}
document.addEventListener('change',e=>{
 if(e.target.matches('[data-portrait]'))previewPortrait(e.target).catch(err=>{
  const box=e.target.closest('.portraitLibrary')
  if(box)box.querySelector('.portraitStatus').textContent=err.message
 })
})
document.addEventListener('keydown',e=>{
 if(e.key==='Enter'&&e.target.matches('[data-picname]')&&!e.isComposing){
  e.preventDefault()
  run(addPortrait)
 }
})
