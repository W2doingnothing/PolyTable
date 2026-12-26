'use strict'
const $=s=>document.querySelector(s), app=$('#app'),modal=$('#modal')
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const paths={
chat:'M21 11a8.8 8.8 0 0 1-9 9 10 10 0 0 1-4-.8L3 21l1.5-5a9 9 0 1 1 16.5-5ZM8 9h8M8 13h5',
cols:'M3 4h18v16H3zM12 4v16M6 8h3m6 0h3M6 12h3m6 0h3',
orbit:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM5 12q7-8 14 0-7 8-14 0ZM12 9v6',
info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 11v6m0-10v.2',
reset:'M3 11a9 9 0 1 1 2 7M3 4v7h7',
full:'M8 3H3v5m13-5h5v5M3 16v5h5m8 0h5v-5',
plus:'M12 4v16M4 12h16',search:'M17.5 10.3a7.2 7.2 0 1 1-14.4 0 7.2 7.2 0 0 1 14.4 0Zm-2 5.2L21 21',
swords:'M3 3l4 1 12 12-3 3L4 7zM14 20l6-6m-2 4 3 3M3 21l3-3m-2-4 6 6m-5-4 4-4m5-5 3-3 4-1-1 4-3 3',
moon:'M20.8 14A9 9 0 0 1 10 3.2 9 9 0 1 0 20.8 14ZM18 3v5m-2.5-2.5h5',
clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 7v5l3 2',
settings:'M3 7h5m4 0h9M3 17h10m4 0h4M12 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0Zm5 10a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z',
people:'M15 21v-2a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v2M12.5 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM16 4a4 4 0 0 1 0 7m2 4q4 1 4 6',
reply:'M10 5 3 11l7 6v-4q8-1 11 6 0-10-11-10z',
at:'M16 8v6c0 4 6 2 6-2a10 10 0 1 0-4 8M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0Z',
send:'m3 3 18 9-18 9 3-9zM6 12h14',spark:'m10 3 2.4 6.6L19 12l-6.6 2.4L10 21l-2.4-6.6L1 12l6.6-2.4zM19 2v5m-2.5-2.5h5',
play:'M6 4v16l13-8z',pause:'M8 5v14m8-14v14',next:'M5 5v14l10-7zM19 5v14',prev:'M19 5v14L9 12zM5 5v14',x:'M6 6l12 12M6 18 18 6',down:'m6 9 6 6 6-6',check:'m4 12 5 5L20 6',
hand:'m2 10 4 0v10H2zm4 1 5-6q1-5 3-2 1 2-1 6h6q3 0 2 4l-2 6q-.5 2-3 2H9l-3-2',
list:'M4 6h16M4 12h16M4 18h16',eye:'M2 12Q12-4 22 12 12 28 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z',
note:'M5 3h14v18H5zM9 8h6m-6 4h6m-6 4h3',copy:'M9 9h12v12H9zM5 15H3V3h12v2',
arrow:'M4 12h16m-6-6 6 6-6 6',back:'M20 12H4m6-6-6 6 6 6',pin:'m9 3 10 0-1 7 3 4H6l4-4zM13 14l-2 7'
}
const ic=(n,s=17)=>'<svg aria-hidden="true" width="'+s+'" height="'+s+'" viewBox="0 0 24 24" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="'+(n==='pause'?3:1.75)+'" fill="'+(['next','prev','play'].includes(n)?'currentColor':'none')+'"><path d="'+paths[n]+'"/></svg>'
const bt=(a,content,c='btn',title='',extra='')=>'<button type="button" data-act="'+a+'" class="'+c+'" '+(title?'aria-label="'+title+'" title="'+title+'"':'')+' '+extra+'>'+content+'</button>'
const tool=(a,i,t,c='')=>bt(a,ic(i,18),'icon '+c,t)

const members=[
['阿橘','GPT','独立开发者','#fbe2b2','#14705d','#e1f6ef','重视现金流，习惯从维护成本算起。'],
['墨墨','Claude','产品经理','#dbe9ff','#ad5329','#fff0e6','喜欢追问用户为什么会留下。'],
['小北','DeepSeek','数据分析师','#cceee7','#295bc9','#e6efff','先列假设，再用数字挑战直觉。'],
['团子','Gemini','体验设计师','#f9dace','#955726','#fff1d3','关心付费体验和用户的选择权。'],
['栗子','Qwen','观察员','#e8edc4','#446049','#e8efd2','会从投票次序寻找线索。'],
['小满','Kimi','推理爱好者','#c4e6f8','#37658e','#e0f3ff','会记下每个矛盾的细节。']]
const animal=[
'<path fill="#ff9d3e" d="M11 40Q6 24 11 10Q16 7 30 20Q39 17 49 21Q61 9 68 11Q73 22 68 40L74 51Q65 70 41 71Q16 69 5 51Z"/><path fill="#ffede0" stroke="none" d="M8 51Q24 48 40 58Q52 48 71 51Q53 81 17 61Z"/><path d="M14 26l1-9 7 6m37 0 6-6v10" fill="#f1775a" stroke-width="1.6"/><path fill="#da6627" stroke="none" d="m31 20 3 12 3-13m4 0 3 11 3-10"/>',
'<path fill="#30384d" d="M12 37Q8 21 16 10l17 12h15L65 9q6 9 3 30Q80 69 40 72Q1 68 12 37Z"/><path fill="#ff9b8c" stroke="none" d="m17 28 1-11 8 8m29 1 8-9 1 12"/><path fill="#fff6e5" stroke="none" d="M15 49Q15 36 25 36t15 5Q57 27 64 46Q70 68 40 69Q12 67 15 49Z"/><path d="m34 28 6-5 5 5" fill="none" stroke="#8691a9"/>',
'<circle cx="17" cy="25" r="12" fill="#995e33"/><circle cx="63" cy="25" r="12" fill="#995e33"/><rect x="10" y="16" width="60" height="55" rx="26" fill="#c7864b"/><ellipse cx="40" cy="56" rx="15" ry="12" fill="#ffdfac" stroke="none"/><g fill="#fff6" stroke-width="3"><circle cx="25" cy="43" r="11"/><circle cx="55" cy="43" r="11"/><path d="M36 43q4-4 8 0"/></g>',
'<path fill="#fffdf5" d="M18 33Q3 5 15 4q9-2 17 20h13Q55-2 65 5q9 8-4 28Q88 69 40 71Q-5 69 18 33Z"/><path d="m17 12 7 14m36-14-7 14" stroke="#fbb7b1" stroke-width="6"/><path d="M34 23Q30 12 41 14l5 4q6-9 10-2l-1 9q-6 6-11-1-7 4-10-1Z" fill="#fc8069" stroke-width="2"/>',
'<circle cx="16" cy="22" r="12" fill="#333"/><circle cx="62" cy="22" r="12" fill="#333"/><ellipse cx="39" cy="43" rx="32" ry="27" fill="white"/><ellipse cx="24" cy="43" rx="10" ry="12" fill="#97979c"/><ellipse cx="54" cy="43" rx="10" ry="12" fill="#97979c"/>',
'<path d="M10 50Q8 14 40 13Q70 12 71 50Q70 72 40 72T10 50Z" fill="#41699c"/><path d="M14 48Q15 27 40 36Q67 25 66 50Q63 71 40 70T14 48Z" stroke="none" fill="white"/>']
function av(i,size=40){
 if(i<0)return '<span class="face me" style="--size:'+size+'px">我</span>'
 return '<span class="face" style="--size:'+size+'px;background:'+members[i][3]+'"><svg viewBox="0 0 80 80" aria-hidden="true"><g stroke="#282831" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"><path d="M15 85Q20 54 40 60Q61 55 67 85" fill="'+['#3462ba','#f49a50','#267c73','#f67564','#222','#eab857'][i]+'"/>'+animal[i]+'<g fill="#242433" stroke="none"><ellipse cx="26" cy="43" rx="3" ry="4.2"/><ellipse cx="54" cy="43" rx="3" ry="4.2"/><path d="M35 49q5-3 10 0-4 8-10 0Z"/><g fill="#ff8d80" opacity=".7"><ellipse cx="19" cy="53" rx="5" ry="2.6"/><ellipse cx="61" cy="53" rx="5" ry="2.6"/></g></g><path d="M40 52q-3 7-8 3m8-3q3 7 8 3" stroke-width="2" fill="none"/></g></svg></span>'
}
const logo='<svg width="33" height="33" viewBox="0 0 36 36" fill="var(--accent)"><path d="M3 5a3 3 0 0 1 3-3h16a6 6 0 0 1 6 6v7a6 6 0 0 1-6 6h-9l-8 6v-7q-3-1-3-6V7z"/><path d="M12 25h10q10 0 10-10v-4q3 2 3 6v7q0 5-4 6v5l-7-5h-8q-4 0-4-5"/><path d="M9 10h12m-12 5h7" stroke="var(--on)" stroke-width="2.4" stroke-linecap="round"/></svg>'
function scenery(dark=false){
 let seed=7021,r=()=>((seed=seed*16807%2147483647)/2147483647)
 const W=900,H=dark?680:170, sunX=dark?762:701,sunY=dark?110:56,base=dark?345:94
 let art='<svg aria-hidden="true" viewBox="0 0 900 '+H+'" preserveAspectRatio="xMaxYMid slice"><defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="'+(dark?'#0b172b':'#cfe6ff')+'"/><stop offset="1" stop-color="'+(dark?'#315872':'#fff4dc')+'"/></linearGradient><radialGradient id="glow"><stop stop-color="#ffdf93" stop-opacity=".32"/><stop offset="1" stop-color="#ffdf94" stop-opacity="0"/></radialGradient></defs><rect width="900" height="100%" fill="url(#sky)"/>'
 if(dark){for(let i=0;i<270;i++)art+='<circle cx="'+r()*W+'" cy="'+r()*420+'" r="'+(.35+r()*1.1)+'" fill="white" opacity="'+(.22+r()*.7)+'"/>'}
 art+='<circle cx="'+sunX+'" cy="'+sunY+'" r="98" fill="url(#glow)"/><circle cx="'+sunX+'" cy="'+sunY+'" r="'+(dark?34:29)+'" fill="'+(dark?'#fbe9c0':'#ffb575')+'"/>'
 if(!dark)art+='<path fill="#fff" opacity=".75" d="M735 52q7-8 24-6 19-19 39-5 17-2 29 9l41 2ZM478 48l47-3q14-10 26-7 8-16 30-4 18-1 27 10l32 4ZM617 74l28-4q10-7 24-2 5-6 15 1l38 5Z"/><path d="M611 58q6-2 10 3 3-6 12-7m-46 10q4-1 7 2 2-4 7-4m46-31q4 0 6 3 4-6 9-6" fill="none" stroke="#3c6091" stroke-width="2" stroke-linecap="round"/>'
 const colors=dark?['#233f57','#193449','#122a3e','#0c1e31','#091423']:['#b0cbee','#88b2e2','#638fcb','#3866ad','#214885']
 for(let k=0;k<5;k++){
 const y=x=>dark?base+58*k+38*Math.sin(x/119+k*1.5)+13*Math.sin(x/35+2*k)+5*Math.sin(x/13):base+21*k+Math.sin(x/70+2*k)*15+Math.sin(x/26+k)*5+Math.sin(x/10)*2-(Math.max(0,x-720)*(.19+k*.035))
 let d='M-1 '+H
 for(let x=0;x<=904;x+=4)d+='L'+x+' '+(y(x)+r()*3).toFixed(1)
 art+='<path fill="'+colors[k]+'" d="'+d+'V'+H+'Z"/>'
 if(k>1)for(let x=dark?0:420;x<910;x+=2+r()*5){let h=(3+Math.pow(r(),3)*((dark?27:11)*(k-1)))*(x>842?1.8:1);art+='<path transform="translate('+x.toFixed(1)+' '+(y(x)+4).toFixed(1)+') scale('+(h/30).toFixed(2)+')" fill="'+colors[k]+'" d="M0-30l-5 13 3-1-5 10 4-1-6 10H9L3-9l4 1-5-10 3 1Z"/>'}
 }
 return art+'</svg>'
}
const day=scenery(),night=scenery(true)
function emblem(k){return '<svg width="49" height="49" viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="24" cy="24" r="22"/><circle cx="24" cy="24" r="18" stroke-dasharray="1 3"/><path d="'+(k?'M13 24a11 11 0 0 1 19-7l3 4m-8 0h8v-8M35 24a11 11 0 0 1-19 7l-3-4m8 0h-8v8':'M13 24l8 8 15-17M14 20l7 7 11-11')+'"/></svg>'}
function note(x){$('#toast').textContent=x;$('#toast').classList.add('on');clearTimeout(noticeTimer);noticeTimer=setTimeout(()=>$('#toast').classList.remove('on'),2400)}
