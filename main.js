const $=s=>document.querySelector(s),all=s=>[...document.querySelectorAll(s)]
const enTitle=document.title
function language(zh){
 document.documentElement.lang=zh?'zh-CN':'en'
 document.title=zh?cnTitle:enTitle
 if($('#handoff')) refreshNote()
 if($('#cmd'))$('#cmd').textContent=$('#cmd').textContent.replace(/--lang (en|zh)/,'--lang '+(zh?'zh':'en'))
 $('.lang').textContent=zh?'English':'简体中文'
 all('a[href]').forEach(a=>{if(!a.dataset.raw)a.dataset.raw=a.getAttribute('href')
 const s=a.dataset.raw
 if(/^(index|tour)\.html/.test(s))a.setAttribute('href',s.replace('.html',zh?'.html?lang=zh':'.html'))})
}
language(document.documentElement.lang==='zh-CN')
$('.lang').onclick=()=>{const zh=document.documentElement.lang==='en';language(zh)
 if(location.protocol!=='about:'){const u=new URL(location.href);if(zh)u.searchParams.set('lang','zh');else u.searchParams.delete('lang');try{history.replaceState(null,'',u)}catch{}}
}
if($('#copy'))$('#copy').onclick=async()=>{const zh=document.documentElement.lang!=='en'
 try{await navigator.clipboard.writeText($('#cmd').innerText);$('#copy').textContent=zh?'已复制':'Copied'}catch{let r=document.createRange();r.selectNodeContents($('#cmd'));getSelection().removeAllRanges();getSelection().addRange(r);$('#copy').textContent=zh?'请手动复制':'Copy selection'}
 setTimeout(()=>{$('#copy').textContent=document.documentElement.lang==='en'?'Copy':'复制命令'},1800)}
if($('.tabs')){
function step(n){if(!(n>=0&&n<4&&Number.isInteger(n)))n=0
all('.panel').forEach((p,i)=>p.hidden=i!==n)
all('.tabs button').forEach((p,i)=>p.setAttribute('aria-pressed',i===n))}
all('[data-step]').forEach(b=>b.onclick=()=>{step(+b.dataset.step);if(location.protocol!=='about:')location.hash=+b.dataset.step+1})
addEventListener('hashchange',()=>step(+location.hash.slice(1)-1));step(+location.hash.slice(1)-1)
all('.shot').forEach(s=>s.onclick=()=>{$('dialog img').src=s.querySelector(document.documentElement.lang==='en'?'[data-en]':'[data-zh]').src;$('dialog').showModal()})
$('dialog').onclick=()=>$('dialog').close()
}
function refreshNote(){
 const zh=document.documentElement.lang!=='en'
 const lines=all('#handoff label').filter(n=>n.querySelector('input').checked).map(n=>n.querySelector('strong').innerText+(zh?'　':' — ')+n.querySelector('.detail').innerText)
 $('#note').textContent=lines.length?lines.join('\n\n')+'\n\n'+(zh?'请先复述你理解的要求，有缺失的材料先问我。':'Please repeat the brief and ask me for anything missing before you start.'):(zh?'请至少选一条。':'Select at least one item.')
 $('#copyNote').disabled=!lines.length
}
if($('#handoff')){
 $('#handoff').onchange=refreshNote
 $('#copyNote').onclick=async()=>{
  const zh=document.documentElement.lang!=='en'
  try{await navigator.clipboard.writeText($('#note').textContent);$('#copyNote').textContent=zh?'已复制':'Copied'}
  catch{let r=document.createRange();r.selectNodeContents($('#note'));getSelection().removeAllRanges();getSelection().addRange(r);$('#copyNote').textContent=zh?'请手动复制':'Copy selection'}
  setTimeout(()=>$('#copyNote').textContent=document.documentElement.lang==='en'?'Copy handoff':'复制交接稿',1700)
 }
}