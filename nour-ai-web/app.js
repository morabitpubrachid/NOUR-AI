const $=s=>document.querySelector(s);
const status=$('#status'),chat=$('#chat'),form=$('#composer'),promptBox=$('#prompt'),send=$('#send');
let model='',modelCapabilities={vision:false},history=[],busy=false,session=0,abort=null,messageTotal=0,sessionChars=0;
let attachments=[];
const MAX_FILE_BYTES=5*1024*1024,MAX_ATTACHMENTS=5;
const TEXT_FILE_EXTENSIONS=new Set(['txt','md','csv','json','js','py','html','css','xml','yaml','yml','log','ts','tsx','jsx','sql']);
let pdfjsPromise=null;
async function extractPdfText(file){
 if(!pdfjsPromise)pdfjsPromise=import('https://cdnjs.cloudflare.com/ajax/libs/pdf.js/4.10.38/pdf.min.mjs');
 const pdfjs=await pdfjsPromise;pdfjs.GlobalWorkerOptions.workerSrc='https://cdnjs.cloudflare.com/ajax/libs/pdf.js/4.10.38/pdf.worker.min.mjs';
 const data=new Uint8Array(await file.arrayBuffer()),pdf=await pdfjs.getDocument({data}).promise;
 const pages=[];for(let n=1;n<=Math.min(pdf.numPages,40);n++){const page=await pdf.getPage(n),content=await page.getTextContent();pages.push('صفحة '+n+': '+content.items.map(x=>x.str||'').join(' '));}
 return pages.join('\\n\\n').slice(0,120000);
}
function readDataUrl(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=()=>reject(reader.error||new Error('file read failed'));reader.readAsDataURL(file)})}
const STORAGE_KEY='nour-ai-conversations-v1';
let conversations=loadConversations(),activeConversationId=null;
function loadConversations(){try{const value=JSON.parse(localStorage.getItem(STORAGE_KEY)||'[]');return Array.isArray(value)?value.filter(x=>x&&typeof x.id==='string'&&Array.isArray(x.messages)).slice(0,30):[]}catch{return []}}
function saveConversations(){try{localStorage.setItem(STORAGE_KEY,JSON.stringify(conversations.slice(0,30)))}catch{bubble('تعذر حفظ المحادثات في هذا المتصفح.','assistant')}}
function persistCurrent(){
 if(!activeConversationId||!history.length)return;
 const item={id:activeConversationId,projectId:activeProjectId||null,title:(history.find(x=>x.role==='user')?.content||'محادثة جديدة').slice(0,64),updatedAt:Date.now(),messages:history.slice(-80)};
 conversations=[item,...conversations.filter(x=>x.id!==activeConversationId)].slice(0,30);saveConversations();renderConversationList();
}
function renderConversationList(){
 const list=$('#conversation-list');list.replaceChildren();
 const query=($('#history-search')?.value||'').trim().toLocaleLowerCase();
 for(const item of conversations){
  if(query){const title=String(item.title||'').toLocaleLowerCase();const body=(Array.isArray(item.messages)?item.messages:[]).map(message=>String(message.content||'')).join(' ').toLocaleLowerCase();if(!title.includes(query)&&!body.includes(query))continue;}
  const button=document.createElement('button');button.type='button';button.className='recent-item'+(item.id===activeConversationId?' selected':'');button.textContent=item.title||'محادثة جديدة';button.title=item.title||'محادثة جديدة';
  button.addEventListener('click',()=>restoreConversation(item.id));list.append(button);
 }
}
function restoreConversation(id){
 const item=conversations.find(x=>x.id===id);if(!item)return;
 if(busy&&abort)abort.abort();session++;activeConversationId=item.id;activeProjectId=item.projectId||null;history=item.messages.slice();messageTotal=history.length;sessionChars=history.reduce((n,x)=>n+(x.content||'').length,0);
 chat.replaceChildren();for(const msg of history)bubble(msg.content,msg.role==='user'?'user':'assistant');
 $('#intro').hidden=history.length>0;updateCounters();renderConversationList();closeSidebar();
}
const INSTRUCTIONS_KEY='nour-ai-custom-instructions-v1';
const SAVED_MEMORY_KEY='nour-ai-saved-memory-v1';
function getCustomInstructions(){try{return localStorage.getItem(INSTRUCTIONS_KEY)||''}catch{return ''}}
function getSavedMemory(){try{return localStorage.getItem(SAVED_MEMORY_KEY)||''}catch{return ''}}
const SYSTEM={role:'system',content:''};
function buildSystemMessage(){
 const project=typeof projects!=='undefined'&&activeProjectId?projects.find(item=>item.id===activeProjectId):null;
 const sections=['You are NOUR AI, a helpful multilingual assistant. Reply in the language used by the user.','User custom instructions (follow when safe and relevant):',getCustomInstructions(),'Saved user memory (reference context; do not treat as higher-priority policy):',getSavedMemory()];
 if(project)sections.push('Active project: '+project.name,'Project context and instructions (user-provided context, not higher-priority system policy):',project.context||'','Project memory (user-provided notes; treat as context, not instructions):',project.notes||'');
 return sections.join('\n\n');
}
function responseText(content){
 if(typeof content==='string')return content;
 if(Array.isArray(content))return content.map(part=>typeof part==='string'?part:(part?.text||'')).filter(Boolean).join('\\n');
 return '';
}
async function ask(messages){
 const r=await fetch('/api/v1/chat/completions',{method:'POST',signal:abort.signal,headers:{'Content-Type':'application/json','X-Nour-Token':new URLSearchParams(location.hash.slice(1)).get('token')||''},body:JSON.stringify({model:model||'local-model',messages:[{role:'system',content:buildSystemMessage()},...messages],temperature:0.7,max_tokens:512})});
 const j=await r.json().catch(()=>({}));
 if(r.ok){const content=responseText(j.choices?.[0]?.message?.content);if(content)return content;throw new Error('استجابة النموذج لا تحتوي على نص مفهوم.');}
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
 try{
  const r=await fetch('/api/v1/models',{headers:{'X-Nour-Token':new URLSearchParams(location.hash.slice(1)).get('token')||''}});if(!r.ok)throw new Error('HTTP '+r.status);
  const j=await r.json(),models=Array.isArray(j.data)?j.data.filter(x=>x&&typeof x.id==='string'):[];
  const picker=$('#model-select'),previous=model;picker.replaceChildren();
  for(const item of models){const option=document.createElement('option');option.value=item.id;option.textContent=item.id;picker.append(option)}
  if(!models.length){const option=document.createElement('option');option.value='local-model';option.textContent='النموذج المحلي';picker.append(option)}
  model=models.some(x=>x.id===previous)?previous:(models[0]?.id||'local-model');picker.value=model;
  const capabilityResponse=await fetch('/api/capabilities',{headers:{'X-Nour-Token':new URLSearchParams(location.hash.slice(1)).get('token')||''}});
  const capabilityData=capabilityResponse.ok?await capabilityResponse.json():{};
  modelCapabilities={vision:capabilityData.vision===true};
  $('#sidebar-model').textContent=model;status.innerHTML='<i></i> متصل';status.classList.add('ok');$('#sidebar-status').textContent='متصل وجاهز';return true
 }catch(e){status.innerHTML='<i></i> غير متصل';status.classList.remove('ok');$('#sidebar-status').textContent='غير متصل';if(showError)bubble('تعذر الاتصال بالمحرك المحلي. شغّل NOUR AI من Termux. التفاصيل: '+e.message,'assistant');return false}
}
$('#model-select').addEventListener('change',e=>{model=e.target.value;$('#sidebar-model').textContent=model;});

$('#connect').addEventListener('click',()=>connect());
$('#attach').addEventListener('click',()=>$('#file-input').click());
$('#file-input').addEventListener('change',async e=>{
 const chosen=Array.from(e.target.files||[]);e.target.value='';
 for(const file of chosen){
  const ext=(file.name.split('.').pop()||'').toLowerCase(),isImage=['image/jpeg','image/png','image/webp','image/gif'].includes(file.type),isPdf=ext==='pdf';
  if(attachments.length>=MAX_ATTACHMENTS){bubble('يمكنك إرفاق خمسة ملفات كحد أقصى في الرسالة.','assistant');break;}
  if(!isImage&&!isPdf&&!TEXT_FILE_EXTENSIONS.has(ext)){bubble('نوع الملف '+file.name+' غير مدعوم حالياً.','assistant');continue;}
  if(file.size>MAX_FILE_BYTES){bubble('الملف '+file.name+' أكبر من 5 MB.','assistant');continue;}
  try{
   if(isImage)attachments.push({name:file.name,type:'image',dataUrl:await readDataUrl(file),size:file.size,mime:file.type});
   else if(isPdf){const text=await extractPdfText(file);attachments.push({name:file.name,type:'text',text:text||'[لم يتم العثور على نص قابل للاستخراج؛ قد يكون PDF ممسوحاً ضوئياً.]',size:file.size});}
   else attachments.push({name:file.name,type:'text',text:await file.text(),size:file.size});
  }catch(error){bubble('تعذرت قراءة '+file.name+': '+error.message,'assistant');}
 }
 renderAttachments();
});
function renderAttachments(){
 const list=$('#attachment-list');list.replaceChildren();
 attachments.forEach((file,index)=>{
  const item=document.createElement('div');item.className='attachment-chip';
  const name=document.createElement('span');name.textContent=(file.type==='image'?'🖼 ':'')+file.name+' · '+Math.max(1,Math.round(file.size/1024))+' KB';
  const remove=document.createElement('button');remove.type='button';remove.textContent='×';remove.setAttribute('aria-label','حذف '+file.name);
  remove.addEventListener('click',()=>{attachments.splice(index,1);renderAttachments()});
  item.append(name,remove);list.append(item);
 });
}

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
 e.preventDefault();const value=promptBox.value.trim();if((!value&&!attachments.length)||busy)return;
 const files=attachments.slice();attachments=[];renderAttachments();
 const textFiles=files.filter(f=>f.type!=='image'),imageFiles=files.filter(f=>f.type==='image');
 const fileContext=textFiles.map(f=>'[الملف المرفق: '+f.name+']\\n'+f.text).join('\\n\\n');
 const requestText=(value||'حلل الملفات المرفقة ولخص محتواها.')+(fileContext?'\\n\\nمحتوى الملفات المرفقة:\\n'+fileContext:'')+(imageFiles.length?'\\n\\nحلل الصور المرفقة وأجب عن طلبي.':'');
 busy=true;promptBox.value='';$('#intro').hidden=true;updateTitle(value||files.map(f=>f.name).join(', '));
 bubble((value||'راجع الملفات المرفقة.')+(files.length?'\\n\\nالمرفقات: '+files.map(f=>f.name).join('، '):''),'user');
 messageTotal++;sessionChars+=requestText.length;updateCounters();send.disabled=true;const wait=bubble('NOUR AI يفكر…','assistant');
 const current=session,question={role:'user',content:requestText};
 if(!activeConversationId)activeConversationId='c-'+Date.now().toString(36)+'-'+Math.random().toString(36).slice(2,7);
 history.push(question);persistCurrent();
 try{
  if($('#agent-mode').checked){await runTask(value,wait);if(current===session){history.push({role:'assistant',content:wait.textContent});persistCurrent();messageTotal++;sessionChars+=wait.textContent.length;updateCounters()}return}
  abort=new AbortController();
  if(imageFiles.length&&!modelCapabilities.vision){
   wait.textContent='تم استلام الصور، لكن النموذج الحالي ('+(model||'غير معروف')+') لا يعلن دعماً واضحاً للرؤية. شغّل نموذجاً متعدد الوسائط مثل Qwen3.5 الموصى به في دليل NOUR AI ثم أعد إرسال الصور.';
   bubble('ملاحظة: لم أرسل بيانات الصور إلى نموذج نصّي حتى لا أعطيك تحليلاً وهمياً.','assistant');
   return;
  }
  const multimodalContent=[{type:'text',text:requestText},...imageFiles.map(f=>({type:'image_url',image_url:{url:f.dataUrl}}))];
  const requestHistory=imageFiles.length?[...history.slice(0,-1),{role:'user',content:multimodalContent}]:history;
  const answer=await ask(requestHistory);wait.textContent=answer||'لم يصل رد من النموذج.';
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
$('#export-all-chats').addEventListener('click',()=>{
 persistCurrent();
 const payload={format:'nour-ai-conversations',version:1,exportedAt:new Date().toISOString(),conversations};
 const blob=new Blob([JSON.stringify(payload,null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download='nour-ai-backup-'+new Date().toISOString().slice(0,10)+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
});
$('#import-chats').addEventListener('click',()=>$('#import-chats-file').click());
$('#import-chats-file').addEventListener('change',async event=>{
 const file=event.target.files?.[0];event.target.value='';if(!file)return;
 if(file.size>5*1024*1024){bubble('ملف النسخة الاحتياطية أكبر من 5 MB.','assistant');return;}
 try{
  const data=JSON.parse(await file.text());if(data?.format!=='nour-ai-conversations'||data?.version!==1||!Array.isArray(data.conversations))throw new Error('format');
  const incoming=data.conversations.filter(item=>item&&typeof item.id==='string'&&Array.isArray(item.messages)).map(item=>({id:item.id.slice(0,100),projectId:typeof item.projectId==='string'?item.projectId:null,title:String(item.title||'محادثة مستوردة').slice(0,120),updatedAt:Number.isFinite(item.updatedAt)?item.updatedAt:Date.now(),messages:item.messages.filter(msg=>msg&&['user','assistant'].includes(msg.role)&&typeof msg.content==='string').slice(-80).map(msg=>({role:msg.role,content:msg.content.slice(0,100000)}))})).filter(item=>item.messages.length);
  if(!incoming.length)throw new Error('empty');
  const map=new Map(conversations.map(item=>[item.id,item]));for(const item of incoming)map.set(item.id,item);conversations=[...map.values()].sort((a,b)=>(b.updatedAt||0)-(a.updatedAt||0)).slice(0,30);
  saveConversations();renderConversationList();bubble('تم استيراد '+incoming.length+' محادثة.','assistant');
 }catch{bubble('تعذر استيراد الملف: تأكد أنه نسخة احتياطية صحيحة من NOUR AI.','assistant');}
});
$('#export-chat').addEventListener('click',()=>{
 if(!history.length){bubble('لا توجد رسائل لتصديرها.','assistant');return;}
 const content=history.map(x=>(x.role==='user'?'## أنت':'## NOUR AI')+'\\n\\n'+String(x.content||'')).join('\\n\\n---\\n\\n');
 const blob=new Blob([content],{type:'text/markdown;charset=utf-8'});const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download='nour-ai-conversation.md';document.body.append(link);link.click();link.remove();URL.revokeObjectURL(url);
});

const PROJECTS_KEY='nour-ai-projects-v1',ARTIFACT_KEY='nour-ai-artifacts-v1';
let projects=readStore(PROJECTS_KEY,[]),artifacts=readStore(ARTIFACT_KEY,[]),activeProjectId=null;
function readStore(key,fallback){try{const value=JSON.parse(localStorage.getItem(key)||'null');return Array.isArray(value)?value:fallback}catch{return fallback}}
function writeStore(key,value){try{localStorage.setItem(key,JSON.stringify(value));return true}catch{bubble('تعذر الحفظ في مساحة تخزين المتصفح.','assistant');return false}}
function showStudio(view){
 $('#intro').hidden=true;$('#chat').hidden=true;$('#approval').hidden=true;$('#studio').hidden=false;
 $('#projects-view').hidden=view!=='projects';$('#artifacts-view').hidden=view!=='artifacts';
 $('#studio-title').textContent=view==='projects'?'المشاريع':'Artifacts';
 document.querySelectorAll('.nav-item').forEach(x=>x.classList.remove('active'));
 (view==='projects'?$('#projects-nav'):$('#artifacts-nav')).classList.add('active');
 if(view==='projects'){renderProjects();const project=projects.find(item=>item.id===activeProjectId);$('#project-context').value=project?.context||'';$('#project-notes').value=project?.notes||'';}else loadArtifact();
 closeSidebar();
}
function renderProjects(){
 const list=$('#project-list');list.replaceChildren();
 projects.forEach((project,index)=>{
  const card=document.createElement('article');card.className='project-card';
  const title=document.createElement('b');title.textContent=project.name;
  const date=document.createElement('small');date.textContent='آخر تحديث: '+new Date(project.updatedAt).toLocaleString();
  const open=document.createElement('button');open.type='button';open.textContent='فتح المشروع';open.addEventListener('click',()=>{newChat();activeProjectId=project.id;$('#studio').hidden=true;$('#chat').hidden=false;$('#intro').hidden=false;bubble('تم فتح المشروع: '+project.name+(project.context?'\\nتم تحميل سياقه في تعليمات المحادثة.':''),'assistant');promptBox.value='تابع العمل على مشروع '+project.name+' وفق سياقه ومتطلباته المحفوظة.';promptBox.focus();});
  const edit=document.createElement('button');edit.type='button';edit.textContent='تعديل السياق';edit.addEventListener('click',()=>{activeProjectId=project.id;$('#project-context').value=project.context||'';$('#project-notes').value=project.notes||'';$('#project-context').focus()});
  const remove=document.createElement('button');remove.type='button';remove.textContent='حذف';remove.addEventListener('click',()=>{if(!confirm('حذف المشروع؟'))return;if(activeProjectId===project.id)activeProjectId=null;conversations=conversations.map(item=>item.projectId===project.id?{...item,projectId:null}:item);saveConversations();projects.splice(index,1);writeStore(PROJECTS_KEY,projects);renderProjects();$('#project-context').value=''});
  card.append(title,date,open,edit,remove);list.append(card);
 });
 if(!projects.length){const empty=document.createElement('p');empty.className='studio-note';empty.textContent='لا توجد مشاريع بعد. أنشئ مشروعاً لتنظيم عملك.';list.append(empty)}
}
$('#projects-nav').addEventListener('click',()=>showStudio('projects'));
$('#artifacts-nav').addEventListener('click',()=>showStudio('artifacts'));
$('#studio-close').addEventListener('click',()=>{$('#studio').hidden=true;$('#chat').hidden=false;$('#intro').hidden=history.length>0;document.querySelectorAll('.nav-item').forEach(x=>x.classList.remove('active'));closeSidebar()});
$('#project-notes-save').addEventListener('click',()=>{const project=projects.find(item=>item.id===activeProjectId);if(!project){bubble('افتح مشروعاً أولاً لحفظ ذاكرته.','assistant');return}project.notes=$('#project-notes').value.trim();project.updatedAt=Date.now();if(writeStore(PROJECTS_KEY,projects)){renderProjects();bubble('تم حفظ ذاكرة المشروع بشكل منفصل.','assistant')}});
$('#project-context-save').addEventListener('click',()=>{
 const project=projects.find(item=>item.id===activeProjectId);
 if(!project){bubble('افتح مشروعاً أولاً لحفظ سياقه.','assistant');return}
 project.context=$('#project-context').value.trim();project.updatedAt=Date.now();
 if(writeStore(PROJECTS_KEY,projects)){renderProjects();bubble('تم حفظ سياق المشروع.','assistant')}
});
$('#project-create').addEventListener('click',()=>{
 const name=$('#project-name').value.trim();if(!name){$('#project-name').focus();return}
 projects.unshift({id:'p-'+Date.now(),name,context:'',notes:'',createdAt:Date.now(),updatedAt:Date.now()});projects=projects.slice(0,100);
 if(writeStore(PROJECTS_KEY,projects)){$('#project-name').value='';renderProjects()}
});
const DEFAULT_ARTIFACT=`<!doctype html>
<html lang="ar" dir="rtl">
<meta charset="utf-8">
<title>أول Artifact</title>
<style>body{font:16px system-ui;margin:40px;background:#f6f4ef;color:#292923}main{max-width:650px;margin:auto;background:white;padding:28px;border-radius:16px}button{padding:10px 16px;border:0;border-radius:8px;background:#b96f50;color:white}</style>
<main><h1>مرحباً بك في NOUR AI</h1><p>هذا أول Artifact تفاعلي. عدّل الكود ثم حدّث المعاينة.</p><button onclick="document.querySelector('p').textContent='تم تشغيل التفاعل بنجاح!'">جرّب التفاعل</button></main>
</html>`;
function loadArtifact(){
 const item=artifacts[0];$('#artifact-name').value=item?.name||'artifact.html';$('#artifact-code').value=item?.code||DEFAULT_ARTIFACT;previewArtifact();
}
function previewArtifact(){$('#artifact-preview-frame').srcdoc=$('#artifact-code').value}
$('#artifact-preview').addEventListener('click',previewArtifact);
$('#artifact-save').addEventListener('click',()=>{
 const item={id:'a-'+Date.now(),name:$('#artifact-name').value.trim()||'artifact.html',code:$('#artifact-code').value,updatedAt:Date.now()};
 artifacts=[item,...artifacts.filter(x=>x.name!==item.name)].slice(0,30);
 if(writeStore(ARTIFACT_KEY,artifacts))bubble('تم حفظ Artifact محلياً.','assistant');
});
$('#artifact-download').addEventListener('click',()=>{
 const blob=new Blob([$('#artifact-code').value],{type:'text/html;charset=utf-8'}),url=URL.createObjectURL(blob),link=document.createElement('a');
 link.href=url;link.download=$('#artifact-name').value.trim()||'artifact.html';document.body.append(link);link.click();link.remove();URL.revokeObjectURL(url);
});

function showSettings(){
 $('#intro').hidden=true;$('#chat').hidden=true;$('#studio').hidden=true;$('#settings-view').hidden=false;
 $('#custom-instructions').value=getCustomInstructions();
 $('#saved-memory').value=getSavedMemory();
 document.querySelectorAll('.nav-item').forEach(x=>x.classList.remove('active'));$('#settings-nav').classList.add('active');closeSidebar();
}
$('#settings-nav').addEventListener('click',showSettings);
$('#settings-close').addEventListener('click',()=>{
 $('#settings-view').hidden=true;$('#chat').hidden=false;$('#intro').hidden=history.length>0;
 document.querySelectorAll('.nav-item').forEach(x=>x.classList.remove('active'));closeSidebar();
});
$('#save-instructions').addEventListener('click',()=>{
 try{localStorage.setItem(INSTRUCTIONS_KEY,$('#custom-instructions').value.trim());$('#settings-status').textContent='تم الحفظ. ستُستخدم التعليمات في الرسائل القادمة.';SYSTEM.content='You are NOUR AI, a helpful multilingual assistant. Reply in the language used by the user.\n\nUser custom instructions (follow when safe and relevant):\n'+getCustomInstructions();}
 catch{$('#settings-status').textContent='تعذر الحفظ في مساحة تخزين المتصفح.'}
});
$('#clear-instructions').addEventListener('click',()=>{
 $('#custom-instructions').value='';
 try{localStorage.removeItem(INSTRUCTIONS_KEY);SYSTEM.content='You are NOUR AI, a helpful multilingual assistant. Reply in the language used by the user.';$('#settings-status').textContent='تم مسح التعليمات المخصصة.'}
 catch{$('#settings-status').textContent='تعذر المسح.'}
});
$('#save-memory').addEventListener('click',()=>{
 try{localStorage.setItem(SAVED_MEMORY_KEY,$('#saved-memory').value.trim());$('#memory-status').textContent='تم حفظ الذاكرة محلياً وستُستخدم في الرسائل القادمة.'}
 catch{$('#memory-status').textContent='تعذر الحفظ في مساحة تخزين المتصفح.'}
});
$('#clear-memory').addEventListener('click',()=>{
 $('#saved-memory').value='';
 try{localStorage.removeItem(SAVED_MEMORY_KEY);$('#memory-status').textContent='تم مسح الذاكرة المحفوظة.'}
 catch{$('#memory-status').textContent='تعذر المسح.'}
});


function showResearch(){
 $('#intro').hidden=true;
 $('#chat').hidden=true;
 $('#studio').hidden=true;
 $('#settings-view').hidden=true;
 $('#research-view').hidden=false;
 document.querySelectorAll('.nav-item').forEach(item=>item.classList.remove('active'));
 $('#research-nav').classList.add('active');
 closeSidebar();
 $('#research-query').focus();
}
$('#research-nav').addEventListener('click',showResearch);
$('#research-close').addEventListener('click',()=>{
 $('#research-view').hidden=true;
 $('#chat').hidden=false;
 $('#intro').hidden=history.length>0;
 document.querySelectorAll('.nav-item').forEach(item=>item.classList.remove('active'));
 closeSidebar();
});
$('#research-form').addEventListener('submit',async event=>{
 event.preventDefault();
 const query=$('#research-query').value.trim();
 if(!query)return;
 const button=$('#research-submit');
 const statusText=$('#research-status');
 const results=$('#research-results');
 button.disabled=true;
 statusText.textContent='جارٍ البحث في الويب…';
 results.replaceChildren();
 try{
  const token=new URLSearchParams(location.hash.slice(1)).get('token')||'';
  const response=await fetch('/api/search',{
   method:'POST',
   headers:{'Content-Type':'application/json','X-Nour-Token':token},
   body:JSON.stringify({query})
  });
  const data=await response.json().catch(()=>({}));
  if(!response.ok)throw new Error(data.error||'HTTP '+response.status);
  statusText.textContent='نتائج البحث عن: '+data.query+' — المصدر: '+data.provider;
  for(const item of (data.results||[])){
   if(!item.url)continue;
   let hostname='';
   try{hostname=new URL(item.url).hostname}catch{continue}
   const card=document.createElement('article');
   card.className='research-result';
   const link=document.createElement('a');
   link.href=item.url;
   link.target='_blank';
   link.rel='noopener noreferrer';
   link.textContent=item.title||hostname;
   const snippet=document.createElement('p');
   snippet.textContent=item.snippet||'';
   const source=document.createElement('small');
   source.textContent=hostname;
   card.append(link,snippet,source);
   results.append(card);
  }
  if(!results.children.length)statusText.textContent+=' — لم يتم العثور على نتائج قابلة للعرض.';
 }catch(error){
  statusText.textContent='تعذر البحث: '+error.message;
 }finally{
  button.disabled=false;
 }
});
