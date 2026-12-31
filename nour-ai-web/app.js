const $=s=>document.querySelector(s);
const status=$('#status'),chat=$('#chat'),form=$('#composer'),promptBox=$('#prompt'),send=$('#send');
let model='',history=[],busy=false,session=0,abort=null,messageTotal=0,sessionChars=0;
const STORAGE_KEY='nour-ai-conversations-v1';
let conversations=loadConversations(),activeConversationId=null;
function loadConversations(){try{const value=JSON.parse(localStorage.getItem(STORAGE_KEY)||'[]');return Array.isArray(value)?value.filter(x=>x&&typeof x.id==='string'&&Array.isArray(x.messages)).slice(0,30):[]}catch{return []}}
function saveConversations(){try{localStorage.setItem(STORAGE_KEY,JSON.stringify(conversations.slice(0,30)))}catch{bubble('تعذر حفظ المحادثات في هذا المتصفح.','assistant')}}
function persistCurrent(){
 if(!activeConversationId||!history.length)return;
 const item={id:activeConversationId,title:(history.find(x=>x.role==='user')?.content||'محادثة جديدة').slice(0,64),updatedAt:Date.now(),messages:history.slice(-80)};
 conversations=[item,...conversations.filter(x=>x.id!==activeConversationId)].slice(0,30);saveConversations();renderConversationList();
}
function renderConversationList(){
 const list=$('#conversation-list');list.replaceChildren();
 const query=($('#history-search')?.value||'').trim().toLocaleLowerCase();
 for(const item of conversations){
  if(query&&!String(item.title||'').toLocaleLowerCase().includes(query))continue;
  const button=document.createElement('button');button.type='button';button.className='recent-item'+(item.id===activeConversationId?' selected':'');button.textContent=item.title||'محادثة جديدة';button.title=item.title||'محادثة جديدة';
  button.addEventListener('click',()=>restoreConversation(item.id));list.append(button);
 }
}
function restoreConversation(id){
 const item=conversations.find(x=>x.id===id);if(!item)return;
 if(busy&&abort)abort.abort();session++;activeConversationId=item.id;history=item.messages.slice();messageTotal=history.length;sessionChars=history.reduce((n,x)=>n+(x.content||'').length,0);
 chat.replaceChildren();for(const msg of history)bubble(msg.content,msg.role==='user'?'user':'assistant');
 $('#intro').hidden=history.length>0;updateCounters();renderConversationList();closeSidebar();
}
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
function updateTitle(value){const title=value.trim().slice(0,64)||'محادثة جديدة';if(activeConversationId){const item=conversations.find(x=>x.id===activeConversationId);if(item)item.title=title}renderConversationList()}
function closeSidebar(){$('#sidebar').classList.remove('open');$('#scrim').classList.remove('show')}
function openSidebar(){$('#sidebar').classList.add('open');$('#scrim').classList.add('show')}
$('#open-sidebar').addEventListener('click',openSidebar);$('#close-sidebar').addEventListener('click',closeSidebar);$('#scrim').addEventListener('click',closeSidebar);
async function connect(showError=true){
 status.innerHTML='<i></i> جارٍ الفحص';status.classList.remove('ok');$('#sidebar-status').textContent='جارٍ الفحص';
 try{const r=await fetch('/api/v1/models');if(!r.ok)throw new Error('HTTP '+r.status);const j=await r.json();model=j.data?.[0]?.id||'local-model';status.innerHTML='<i></i> متصل';status.classList.add('ok');$('#sidebar-status').textContent='متصل وجاهز';$('#model-label').textContent=model;$('#sidebar-model').textContent=model;return true}
 catch(e){status.innerHTML='<i></i> غير متصل';status.classList.remove('ok');$('#sidebar-status').textContent='غير متصل';if(showError)bubble('تعذر الاتصال بالمحرك المحلي. شغّل NOUR AI من Termux. التفاصيل: '+e.message,'assistant');return false}
}
$('#connect').addEventListener('click',()=>connect());
function newChat(){if(busy&&abort)abort.abort();persistCurrent();history=[];activeConversationId='c-'+Date.now().toString(36)+'-'+Math.random().toString(36).slice(2,7);session++;messageTotal=0;sessionChars=0;updateCounters();chat.replaceChildren();$('#intro').hidden=false;renderConversationList();promptBox.focus();closeSidebar()}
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
 if(!activeConversationId)activeConversationId='c-'+Date.now().toString(36)+'-'+Math.random().toString(36).slice(2,7);
 history.push(question);persistCurrent();
 try{
  if($('#agent-mode').checked){await runTask(value,wait);if(current===session){history.push({role:'assistant',content:wait.textContent});persistCurrent();messageTotal++;sessionChars+=wait.textContent.length;updateCounters()}return}
  abort=new AbortController();const answer=await ask(history);wait.textContent=answer||'لم يصل رد من النموذج.';
  if(answer){say(answer);if(current===session){history.push({role:'assistant',content:answer});persistCurrent();messageTotal++;sessionChars+=answer.length;updateCounters()}}
 }catch(err){wait.textContent=err.name==='AbortError'?'توقف.':'فشل الاتصال بالمحرك المحلي: '+err.message+' — تأكد من تشغيل النموذج المحلي.'}
 finally{busy=false;send.disabled=false;chat.scrollTop=chat.scrollHeight}
});
promptBox.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();form.requestSubmit()}});
document.querySelectorAll('.suggestion').forEach(b=>b.addEventListener('click',()=>{promptBox.value=b.dataset.prompt;promptBox.focus()}));
if(!activeConversationId)activeConversationId='c-'+Date.now().toString(36)+'-'+Math.random().toString(36).slice(2,7);renderConversationList();updateCounters();connect(false);

$('#history-search').addEventListener('input',renderConversationList);
$('#delete-chat').addEventListener('click',()=>{
 if(!activeConversationId)return;
 const item=conversations.find(x=>x.id===activeConversationId);
 if(item&&!window.confirm('حذف هذه المحادثة نهائياً من هذا المتصفح؟'))return;
 conversations=conversations.filter(x=>x.id!==activeConversationId);saveConversations();
 if(busy&&abort)abort.abort();session++;history=[];activeConversationId=null;messageTotal=0;sessionChars=0;chat.replaceChildren();$('#intro').hidden=false;updateCounters();renderConversationList();closeSidebar();
});
$('#export-chat').addEventListener('click',()=>{
 if(!history.length){bubble('لا توجد رسائل لتصديرها.','assistant');return;}
 const content=history.map(x=>(x.role==='user'?'## أنت':'## NOUR AI')+'\\n\\n'+String(x.content||'')).join('\\n\\n---\\n\\n');
 const blob=new Blob([content],{type:'text/markdown;charset=utf-8'});const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download='nour-ai-conversation.md';document.body.append(link);link.click();link.remove();URL.revokeObjectURL(url);
});
