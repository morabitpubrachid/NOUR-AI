// Voice in and out, and the task mode that talks to agent.py. Loaded after app.js.
const token=new URLSearchParams(location.hash.slice(1)).get('token')||'';
if(token)$('#agent-label').hidden=false;
$('#shutdown').hidden=!token;
$('#shutdown').addEventListener('click',()=>agent('shutdown',{}).then(()=>bubble('NOUR كيتسد وكيشفّر الملفات. تقدر تغلق هاد الصفحة من بعد ما تسد النافذة السوداء.','assistant')).catch(e=>bubble(e.message,'assistant')));
function say(text){
 if(!$('#speak').checked||!window.speechSynthesis)return;
 speechSynthesis.cancel();const u=new SpeechSynthesisUtterance(text);u.lang=$('#lang').value;speechSynthesis.speak(u);
}
const Recognition=window.SpeechRecognition||window.webkitSpeechRecognition;
let recognition=null;
$('#mic').hidden=!Recognition;
// Prefer recognition on this computer when the server offers it: the recording then stays on the machine.
let localSpeech=false,recorder=null;
if(token&&navigator.mediaDevices&&window.MediaRecorder)fetch('/agent/stt',{headers:{'X-Nour-Token':token}})
 .then(r=>r.json()).then(j=>{if(j.available){localSpeech=true;$('#mic').hidden=false}}).catch(()=>{});
async function record(){
 if(recorder){if(recorder.state==='recording')recorder.stop();return}
 recorder={state:'starting'};
 try{
  window.speechSynthesis?.cancel();
  const stream=await navigator.mediaDevices.getUserMedia({audio:true}),parts=[],language=$('#lang').value.slice(0,2);
  recorder=new MediaRecorder(stream);
  recorder.ondataavailable=e=>parts.push(e.data);
  const limit=setTimeout(()=>{if(recorder?.state==='recording')recorder.stop()},30000);
  recorder.onstop=async()=>{
   clearTimeout(limit);stream.getTracks().forEach(t=>t.stop());const dropped=recorder.dropped;recorder=null;$('#mic').setAttribute('aria-pressed','false');
   if(dropped)return;
   try{
    const r=await fetch('/agent/stt?lang='+language,{method:'POST',headers:{'X-Nour-Token':token},body:new Blob(parts)});
    const j=await r.json();if(!r.ok)throw new Error(j.error||'HTTP '+r.status);
    if(!j.text){bubble('ما سمعت والو، عاود.','assistant');return}
    promptBox.value=j.text;if(!busy)form.requestSubmit();
   }catch(e){bubble('تعذر التعرف على الصوت: '+e.message,'assistant')}
  };
  recorder.start();$('#mic').setAttribute('aria-pressed','true');
 }catch(e){recorder=null;bubble('تعذر استعمال الميكروفون: '+e.message,'assistant')}
}
$('#mic').addEventListener('click',()=>{
 if(localSpeech){record();return}
 if(recognition){recognition.stop();return}
 window.speechSynthesis?.cancel();
 recognition=new Recognition();recognition.lang=$('#lang').value;recognition.interimResults=false;
 recognition.onresult=e=>{promptBox.value=e.results[0][0].transcript;if(!busy)form.requestSubmit()};
 recognition.onerror=e=>bubble('تعذر التعرف على الصوت: '+e.error,'assistant');
 recognition.onend=()=>{recognition=null;$('#mic').setAttribute('aria-pressed','false')};
 $('#mic').setAttribute('aria-pressed','true');recognition.start();
});
async function agent(path,body){
 const r=await fetch('/agent/'+path,{method:body?'POST':'GET',headers:{'X-Nour-Token':token,'Content-Type':'application/json'},body:body&&JSON.stringify(body)});
 const j=await r.json().catch(()=>({}));
 // 409 on decide only means the step was already answered
 if(!r.ok&&!(r.status===409&&path==='decide'))throw new Error(j.error||'HTTP '+r.status);
 return j;
}
let pending=null;
function decide(allow){if(!pending)return;const id=pending.id;pending=null;$('#approval').hidden=true;agent('decide',{id,allow}).catch(e=>bubble(e.message,'assistant'))}
$('#allow').addEventListener('click',()=>decide(true));
$('#deny').addEventListener('click',()=>decide(false));
$('#stop').addEventListener('click',()=>{
 window.speechSynthesis?.cancel();recognition?.abort();abort?.abort();
 if(recorder?.state==='recording'){recorder.dropped=true;recorder.stop()}
 if(token)agent('cancel',{}).catch(()=>{});
});
async function runTask(goal,out){
 try{
  let s=await agent(goal?'start':'state',goal?{goal}:undefined),asked=0;
  while(s.status==='running'||s.status==='waiting'){
   const done=s.steps.map((x,i)=>(i+1)+'. '+(x.agent?x.agent+': ':'')+x.tool).join('\n');out.textContent='NOUR AI خدام…\n'+done;
   pending=s.pending;$('#approval').hidden=!pending;
   if(pending){$('#approval-text').textContent='بغيت ندير: '+pending.tool+(pending.target?' — '+pending.target:'')+'\n'+JSON.stringify(pending.args,null,2);if(asked!==pending.id){asked=pending.id;say('خاصني الموافقة ديالك')}}
   await new Promise(r=>setTimeout(r,700));s=await agent('state');
  }
  out.textContent=s.status==='cancelled'?'تلغات المهمة.':s.answer;say(out.textContent);
 }catch(e){out.textContent='فشلت المهمة: '+e.message}
 finally{pending=null;$('#approval').hidden=true}
}
// Reattach to a task that is still running (page reload or server restart).
if(token)agent('state').then(async s=>{
 if(s.status!=='running'&&s.status!=='waiting')return;
 busy=true;send.disabled=true;await runTask('',bubble('NOUR AI خدام…','assistant'));busy=false;send.disabled=false;
}).catch(()=>{});
