const $=s=>document.querySelector(s);
const status=$('#status'),chat=$('#chat'),form=$('#composer'),promptBox=$('#prompt'),send=$('#send');
let model='',history=[],busy=false,session=0,abort=null,messageTotal=0,sessionChars=0;
const SYSTEM={role:'system',content:'You are NOUR AI, a helpful multilingual assistant. Reply in the language used by the user.'};
async function ask(messages){
 const r=await fetch('/api/v1/chat/completions',{method:'POST',signal:abort.signal,headers:{'Content-Type':'application/json'},body:JSON.stringify({model:model||'local-model',messages:[SYSTEM,...messages],temperature:0.7,max_tokens:512})});
 const j=await r.json().catch(()=>({}));
 if(r.ok)return j.choices?.[0]?.message?.content;
 if(/context/i.test(j.error?.type+' '+j.error?.message)&&messages.length>1)return ask(messages.slice(2));
 throw new Error('HTTP '+r.status+(j.error?.message?' — '+j.error.message:''));
}
function updateCounters(){
 $('#message-count').textContent=messageTotal+' رسالة';
 const approx=Math.ceil(sessionChars/4);$('#context-count').textContent=approx+' رمز تقريباً';
 $('#usage-fill').style.width=Math.min(100,approx/8192*100)+'%';
}
function bubble(text,who){const el=document.createElement('div');el.className='bubble '+who;el.textContent=text;chat.append(el);chat.scrollTop=chat.scrollHeight;return el}
function updateTitle(value){$('#recent-title').textContent=value.trim().slice(0,32)||'محادثة جديدة'}
function closeSidebar(){$('#sidebar').classList.remove('open');$('#scrim').classList.remove('show')}
function openSidebar(){$('#sidebar').classList.add('open');$('#scrim').classList.add('show')}
$('#open-sidebar').addEventListener('click',openSidebar);$('#close-sidebar').addEventListener('click',closeSidebar);$('#scrim').addEventListener('click',closeSidebar);
async function connect(showError=true){
 status.innerHTML='<i></i> جارٍ الفحص';status.classList.remove('ok');$('#sidebar-status').textContent='جارٍ الفحص';
 try{const r=await fetch('/api/v1/models');if(!r.ok)throw new Error('HTTP '+r.status);const j=await r.json();model=j.data?.[0]?.id||'local-model';status.innerHTML='<i></i> متصل';status.classList.add('ok');$('#sidebar-status').textContent='متصل وجاهز';$('#model-label').textContent=model;$('#sidebar-model').textContent=model;return true}
 catch(e){status.innerHTML='<i></i> غير متصل';status.classList.remove('ok');$('#sidebar-status').textContent='غير متصل';if(showError)bubble('تعذر الاتصال بالمحرك المحلي. شغّل NOUR AI من Termux. التفاصيل: '+e.message,'assistant');return false}
}
$('#connect').addEventListener('click',()=>connect());
function newChat(){if(busy&&abort)abort.abort();history=[];session++;messageTotal=0;sessionChars=0;updateCounters();chat.replaceChildren();$('#recent-title').textContent='محادثة جديدة';$('#intro').hidden=false;promptBox.focus();closeSidebar()}
$('#new-chat').addEventListener('click',newChat);
$('#tasks-nav').addEventListener('click',()=>{
 closeSidebar();
 if(!window.nourAgentAvailable){bubble('وضع المهام غير متاح في هذا الرابط. افتح رابط التشغيل المحلي الذي يحتوي على #token= من Termux.','assistant');return}
 const enabled=!$('#agent-mode').checked;$('#agent-mode').checked=enabled;
 bubble(enabled?'تم تفعيل وضع المهام. اكتب المهمة وسأعرض عليك العمليات التي تحتاج موافقتك.':'تم إيقاف وضع المهام.','assistant');
 promptBox.focus();
});
form.addEventListener('submit',async e=>{
 e.preventDefault();const value=promptBox.value.trim();if(!value||busy)return;busy=true;promptBox.value='';$('#intro').hidden=true;updateTitle(value);bubble(value,'user');messageTotal++;sessionChars+=value.length;updateCounters();send.disabled=true;const wait=bubble('NOUR AI يفكر…','assistant');
 const current=session,question={role:'user',content:value};
 try{
  if($('#agent-mode').checked){await runTask(value,wait);return}
  abort=new AbortController();const answer=await ask([...history,question]);wait.textContent=answer||'لم يصل رد من النموذج.';
  if(answer){say(answer);if(current===session){history.push(question,{role:'assistant',content:answer});messageTotal++;sessionChars+=answer.length;updateCounters()}}
 }catch(err){wait.textContent=err.name==='AbortError'?'توقف.':'فشل الاتصال بالمحرك المحلي: '+err.message+' — تأكد من تشغيل النموذج المحلي.'}
 finally{busy=false;send.disabled=false;chat.scrollTop=chat.scrollHeight}
});
promptBox.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();form.requestSubmit()}});
document.querySelectorAll('.suggestion').forEach(b=>b.addEventListener('click',()=>{promptBox.value=b.dataset.prompt;promptBox.focus()}));
updateCounters();connect(false);
