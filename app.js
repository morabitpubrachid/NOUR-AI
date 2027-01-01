const $=s=>document.querySelector(s);
const status=$('#status'),chat=$('#chat'),form=$('#composer'),promptBox=$('#prompt'),send=$('#send');
let model='';
const SYSTEM={role:'system',content:'You are NOUR AI, a helpful multilingual assistant. Reply in the language used by the user.'};
let history=[],busy=false,session=0;
let abort=null;
async function ask(messages){
 const r=await fetch('/api/v1/chat/completions',{method:'POST',signal:abort.signal,headers:{'Content-Type':'application/json'},body:JSON.stringify({model:model||'local-model',messages:[SYSTEM,...messages],temperature:0.7,max_tokens:512})});
 const j=await r.json().catch(()=>({}));
 if(r.ok)return j.choices?.[0]?.message?.content;
 // السياق ممتلئ: احذف أقدم سؤال وجواب ثم أعد المحاولة
 if(/context/i.test(j.error?.type+' '+j.error?.message)&&messages.length>1)return ask(messages.slice(2));
 throw new Error('HTTP '+r.status+(j.error?.message?' — '+j.error.message:''));
}
function bubble(text,who){const el=document.createElement('div');el.className='bubble '+who;el.textContent=text;chat.append(el);chat.scrollTop=chat.scrollHeight;return el}
async function connect(showError=true){
 status.textContent='جارٍ الفحص…';status.classList.remove('ok');
 try{const r=await fetch('/api/v1/models');if(!r.ok)throw new Error('HTTP '+r.status);const j=await r.json();model=j.data?.[0]?.id||'local-model';status.textContent='متصل';status.classList.add('ok');$('#intro').hidden=true;$('#connection-detail').textContent='المحرك المحلي متصل والنموذج جاهز.';$('#model-label').textContent='النموذج: '+model;return true}
 catch(e){status.textContent='غير متصل';status.classList.remove('ok');$('#connection-detail').textContent='لم يتم العثور على المحرك المحلي. شغّل NOUR AI من Termux.';if(showError)bubble('تعذر الاتصال بالمحرك المحلي. تأكد أن llama-server وواجهة NOUR AI يعملان في Termux. التفاصيل: '+e.message,'assistant');return false}
}
$('#connect').addEventListener('click',()=>connect());
form.addEventListener('submit',async e=>{
 e.preventDefault();const text=promptBox.value.trim();if(!text||busy)return;busy=true;promptBox.value='';bubble(text,'user');send.disabled=true;const wait=bubble('NOUR AI يفكر…','assistant');
 if($('#agent-mode').checked){await runTask(text,wait);busy=false;send.disabled=false;return}
 abort=new AbortController();
 const current=session,question={role:'user',content:text};
 try{const answer=await ask([...history,question]);wait.textContent=answer||'لم يصل رد من النموذج.';if(answer)say(answer);if(answer&&current===session)history.push(question,{role:'assistant',content:answer})}
 catch(err){wait.textContent=err.name==='AbortError'?'توقف.':'فشل الاتصال بالمحرك المحلي: '+err.message+' — تأكد من تشغيل النموذج المحلي.'}
 finally{busy=false;send.disabled=false;chat.scrollTop=chat.scrollHeight}
});
promptBox.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();form.requestSubmit()}});
$('#clear').addEventListener('click',()=>{history=[];session++;chat.replaceChildren();bubble('بدأنا محادثة جديدة. كيف نقدر نعاونك؟','assistant')});
connect(false);
