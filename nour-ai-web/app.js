const $=s=>document.querySelector(s);
const status=$('#status'),chat=$('#chat'),form=$('#composer'),promptBox=$('#prompt'),send=$('#send');
let model='';
function bubble(text,who){const el=document.createElement('div');el.className='bubble '+who;el.textContent=text;chat.append(el);chat.scrollTop=chat.scrollHeight;return el}
async function connect(showError=true){
 status.textContent='جارٍ الفحص…';status.classList.remove('ok');
 try{const r=await fetch('/api/v1/models');if(!r.ok)throw new Error('HTTP '+r.status);const j=await r.json();model=j.data?.[0]?.id||'local-model';status.textContent='متصل';status.classList.add('ok');$('#intro').hidden=true;$('#connection-detail').textContent='المحرك المحلي متصل والنموذج جاهز.';$('#model-label').textContent='النموذج: '+model;return true}
 catch(e){status.textContent='غير متصل';status.classList.remove('ok');$('#connection-detail').textContent='لم يتم العثور على المحرك المحلي. شغّل NOUR AI من Termux.';if(showError)bubble('تعذر الاتصال بالمحرك المحلي. تأكد أن llama-server وواجهة NOUR AI يعملان في Termux. التفاصيل: '+e.message,'assistant');return false}
}
$('#connect').addEventListener('click',()=>connect());
form.addEventListener('submit',async e=>{
 e.preventDefault();const text=promptBox.value.trim();if(!text)return;promptBox.value='';bubble(text,'user');send.disabled=true;const wait=bubble('NOUR AI يفكر…','assistant');
 try{const r=await fetch('/api/v1/chat/completions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({model:model||'local-model',messages:[{role:'system',content:'You are NOUR AI, a helpful multilingual assistant. Reply in the language used by the user.'},{role:'user',content:text}],temperature:0.7,max_tokens:512})});if(!r.ok)throw new Error('HTTP '+r.status);const j=await r.json();wait.textContent=j.choices?.[0]?.message?.content||'لم يصل رد من النموذج.'}
 catch(err){wait.textContent='فشل الاتصال بالمحرك المحلي: '+err.message+' — تأكد من تشغيل النموذج المحلي.'}
 finally{send.disabled=false;chat.scrollTop=chat.scrollHeight}
});
promptBox.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();form.requestSubmit()}});
$('#clear').addEventListener('click',()=>{chat.replaceChildren();bubble('بدأنا محادثة جديدة. كيف نقدر نعاونك؟','assistant')});
connect(false);
