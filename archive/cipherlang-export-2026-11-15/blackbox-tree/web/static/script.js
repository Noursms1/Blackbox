// Agentic IDE frontend — EventSource, chat via Aimove, progress, files. textContent only.
let sse=null, currentProject=null, currentJob=null, lastEventId=0, chatJob=null, openFile=null;
let displayPaused=false, pausedBuffer=[];

const $=(id)=>document.getElementById(id);
const term=$('termView'), conn=$('conn');

function termLine(text, cls){
  if(displayPaused){ pausedBuffer.push(text); return; }
  const prev=term.textContent;
  term.textContent=(prev==='Terminal ready. Upload a file or run a job — stderr/stdout stream here from the real subprocess.'?'':prev)+'\n'+text;
  applyFilter(); term.scrollTop=term.scrollHeight;
}
function applyFilter(){
  const q=($('termSearch').value||'').trim().toLowerCase();
  const st=($('termStage').value||'');
  const sev=($('termSev').value||'');
  if(!q && !st && !sev){ if(term.dataset.raw) { /* keep current */ } term.dataset.raw = term.textContent; if(!q && !st && !sev && term.dataset.raw) term.textContent=term.dataset.raw; return }
  if(!term.dataset.raw) term.dataset.raw=term.textContent;
  const lines=term.dataset.raw.split('\n').filter(l=>{
    const low=l.toLowerCase();
    if(q && !low.includes(q)) return false;
    if(st && !l.includes(st)) return false;
    if(sev && !l.toLowerCase().includes(sev.toLowerCase())) return false;
    return true;
  }).join('\n');
  term.textContent=lines||'(no match)';
}
['termSearch','termStage','termSev'].forEach(id=>{
  const el=$(id);
  if(el) el.addEventListener('input',()=>{
    const q=el.value.trim();
    if(!q){ if(term.dataset.raw) term.textContent=term.dataset.raw; }
    else { if(!term.dataset.raw) term.dataset.raw=term.textContent; applyFilter(); }
  });
});
$('termPause').addEventListener('click',()=>{
  displayPaused=!displayPaused;
  $('termPause').textContent=displayPaused?'Resume Display':'Pause Display';
  if(displayPaused){ termLine('[display paused — backend job continues; buffering locally]'); }
  if(!displayPaused && pausedBuffer.length){
    const add=pausedBuffer.join('\n');
    term.textContent=(term.dataset.raw||term.textContent)+'\n'+add;
    term.dataset.raw=term.textContent;
    pausedBuffer=[];
  }
});
$('termExport').addEventListener('click',async()=>{
  if(!currentJob){ termLine('[export] select a job first'); return }
  try{
    const j=await (await fetch('/api/jobs/'+encodeURIComponent(currentJob)+'/events?format=report')).json();
    const blob=new Blob([JSON.stringify(j,null,2)],{type:'application/json'});
    const a=document.createElement('a'); a.href=URL.createObjectURL(blob); a.download='report-'+currentJob+'.json'; a.click();
  }catch(e){ termLine('[export] '+e) }
});
$('termClear').addEventListener('click',()=>{ term.textContent=''; term.dataset.raw=''; });

function setAgentState(s){
  $('agentState').textContent=s;
  $('dots').innerHTML=['THINKING','PLANNING','EXECUTING','INSPECTING','MODIFYING','TESTING','WAITING FOR APPROVAL'].includes(s)
    ?'<span></span><span></span><span></span>':'';
  $('stAgent').textContent=s;
}

async function refreshHealth(){
  try{
    const r=await fetch('/api/health'); const j=await r.json();
    $('stFabric').textContent=j.fabric.status; $('stPy').textContent=j.python; $('stGit').textContent=(j.os||'')+'';
    conn.textContent='● live';
  }catch(e){ $('stFabric').textContent='offline'; }
}
async function refreshProjects(){
  try{
    const j=await (await fetch('/api/projects')).json();
    const box=$('projects'); box.innerHTML='';
    (j.projects||[]).forEach(p=>{
      const b=document.createElement('button'); b.textContent=p.project_id+' ('+p.file_count+' files)';
      b.className=p.project_id===currentProject?'sel':'';
      b.onclick=()=>{currentProject=p.project_id; $('stProject').textContent=p.project_id; refreshFiles(); refreshProjects()};
      box.appendChild(b);
    });
    if((j.projects||[]).length===0) box.textContent='No projects yet — upload one.';
  }catch(e){}
}
async function refreshFiles(){
  const box=$('files'); if(!currentProject){box.textContent='Select a project.';return}
  box.textContent='Loading…';
  try{
    const j=await (await fetch('/api/projects/'+encodeURIComponent(currentProject)+'/files')).json();
    box.innerHTML='';
    (j.files||[]).forEach(f=>{
      const b=document.createElement('button'); b.textContent=f.path+' · '+f.size+'b · '+f.sha256_prefix+'…';
      b.onclick=()=>openFileView(f.path);
      box.appendChild(b);
    });
  }catch(e){ box.textContent='Error '+e }
}
async function openFileView(path){
  openFile=path; $('tabs').textContent=path;
  $('editor').textContent='Loading…';
  try{
    const j=await (await fetch('/api/projects/'+encodeURIComponent(currentProject)+'/file?path='+encodeURIComponent(path))).json();
    $('editor').textContent=j.content||j.error||'(empty)';
  }catch(e){ $('editor').textContent='Error '+e }
}
async function refreshJobs(){
  try{
    const j=await (await fetch('/api/jobs?limit=30')).json();
    const box=$('jobHist'); box.innerHTML='';
    const sel=$('termJob'); sel.innerHTML='<option value="">Select job…</option>';
    (j.jobs||[]).forEach(r=>{
      const b=document.createElement('button');
      b.textContent=r.job_id.slice(0,8)+' · '+r.status+' · '+(r.kind||'');
      b.onclick=()=>{currentJob=r.job_id; $('stJob').textContent=r.job_id.slice(0,8); connectSSE(r.job_id); refreshChanges()};
      box.appendChild(b);
      const o=document.createElement('option'); o.value=r.job_id; o.textContent=r.job_id.slice(0,8)+' '+r.status; sel.appendChild(o);
    });
    if((j.jobs||[]).length===0) box.textContent='—';
  }catch(e){}
}
$('termJob').addEventListener('change',e=>{ if(e.target.value){currentJob=e.target.value; connectSSE(currentJob); refreshChanges();} });

function connectSSE(jobId){
  if(sse) sse.close();
  lastEventId=0;
  conn.textContent='● connecting '+jobId.slice(0,8)+' …';
  const url='/api/terminal_stream?job_id='+encodeURIComponent(jobId)+(currentProject?'&project_id='+encodeURIComponent(currentProject):'')+(lastEventId?('&last_event_id='+lastEventId):'');
  sse=new EventSource(url);
  const dispatch=(type)=> (ev)=>{
    if(ev.lastEventId) lastEventId=Number(ev.lastEventId);
    let d={}; try{d=JSON.parse(ev.data||'{}')}catch(e){d={text:ev.data||''}}
    handleEvent(type,d);
  };
  ['connected','job_started','stdout','stderr','agent_status','file_inspected','file_modified','command_started','command_completed','test_started','test_result','progress','approval_required','error','job_completed','heartbeat','stage','agent_status'].forEach(t=>{
    sse.addEventListener(t, dispatch(t));
  });
  sse.onopen=()=>{conn.textContent='● live SSE'; termLine('[sse] connected job='+jobId)};
  sse.onerror=()=>{conn.textContent='● reconnecting…'; setTimeout(()=>{ if(currentJob) connectSSE(currentJob)}, 2500)};
}
function handleEvent(type,d){
  $('termCount').textContent='last #'+lastEventId;
  if(type==='stage'){ termLine('['+(d.timestamp||'')+'] '+(d.stage||'')+' — '+(d.what||'')+' Why: '+(d.why||'')+' Result: '+(d.result||'')+' ['+(d.status||'')+' '+(d.duration_ms??'')+'ms]'); addActivity('● '+(d.stage||'')+': '+(d.result||'')); if(d.stage==='ORIGINAL_HASH_VERIFICATION') refreshPreservation(); return; }
  if(type==='stdout'||type==='stderr'){ termLine((d.text||'').toString().slice(0,2000)); }
  else if(type==='progress'){
    const pct=d.percentage; $('pfill').style.width=(pct==null?0:pct)+'%';
    $('ptext').textContent='Progress: '+(pct==null?'unknown':pct+'%')+' · '+(d.completed||0)+'/'+(d.total||0)+(d.current_file?(' · '+d.current_file):'')+' · '+d.status;
    $('stProgress').textContent=(pct==null?'unknown':pct+'%');
  }
  else if(type==='agent_status'){ setAgentState(d.phase||'EXECUTING'); addActivity('● '+(d.text||d.phase||'')); if(d.text) termLine(d.text); }
  else if(type==='file_inspected'){ setAgentState('INSPECTING'); addActivity('👁 '+ (d.path||'')); termLine('[AGENT] INSPECTING: '+(d.path||'')); }
  else if(type==='file_modified'){ setAgentState('MODIFYING'); addActivity('✎ '+(d.path||'')+' modified'); termLine('[AGENT] DONE: '+(d.path||'')); refreshChanges(); }
  else if(type==='test_result'){ addActivity('✓ tests '+(d.passed||0)+' passed, '+(d.failed||0)+' failed'); termLine('[test] '+JSON.stringify(d)); }
  else if(type==='error'){ addActivity('✖ '+(d.text||'error')); termLine('[error] '+(d.text||'')); }
  else if(type==='approval_required'){ addActivity('⚠ approval '+d.approval_id); termLine('[approval] '+d.approval_id+' '+(d.action||'')); renderApproval(d.approval_id); }
  else if(type==='job_completed'){ setAgentState(d.status||'COMPLETED'); termLine('[job] '+JSON.stringify(d)); refreshJobs(); refreshChanges(); if(chatJob===currentJob) pollChat(); }
  else if(type==='heartbeat'){ /* keepalive */ }
  else if(type==='connected'){ termLine('[sse] connected'); }
  else if(type==='job_started'){ termLine('[job_started] '+JSON.stringify(d)); }
  else if(type==='command_started'||type==='command_completed'){ termLine('['+type+'] '+JSON.stringify(d)); }
}
function addActivity(text){
  const box=$('activity'); box.textContent=(box.textContent==='No events yet.'?'':box.textContent+'\n')+text;
  box.scrollTop=box.scrollHeight;
}
async function refreshChanges(){
  const box=$('changes'); if(!currentJob){box.textContent='—';return}
  try{
    const j=await (await fetch('/api/jobs/'+encodeURIComponent(currentJob)+'/changes')).json();
    box.innerHTML='';
    (j.changes||[]).forEach(c=>{
      const b=document.createElement('button'); b.textContent=c.path+' · '+c.operation+' · '+String(c.new_hash).slice(0,8);
      b.onclick=()=>loadDiff(c.path); box.appendChild(b);
    });
    if((j.changes||[]).length===0) box.textContent='No verified changes yet.';
  }catch(e){ box.textContent='Error' }
}
async function loadDiff(path){
  $('diffView').hidden=false; $('diffView').textContent='Loading diff…'; $('diffInfo').textContent=path;
  try{
    const j=await (await fetch('/api/jobs/'+encodeURIComponent(currentJob)+'/diff?path='+encodeURIComponent(path))).json();
    $('diffView').textContent=j.diff||j.error||'(no diff)';
  }catch(e){ $('diffView').textContent='Error '+e }
}
$('diffBtn').addEventListener('click',()=>{ if(currentJob && openFile) loadDiff(openFile); else $('diffView').textContent='Select a job + changed file first.'; $('diffView').hidden=false; });

function renderApproval(id){
  const box=$('approvals'); const d=document.createElement('div');
  d.textContent='Approval '+id+' ';
  const ok=document.createElement('button'); ok.textContent='Approve'; ok.onclick=()=>resolveApproval(id,'APPROVED');
  const no=document.createElement('button'); no.textContent='Deny'; no.onclick=()=>resolveApproval(id,'DENIED');
  d.append(ok); d.append(no); box.appendChild(d);
}
async function resolveApproval(id,state){
  const r=await fetch('/api/approvals/'+id,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({state})});
  termLine('[approval] '+id+' → '+state);
}

// upload
const dz=$('drop'), inp=$('file');
$('pick').onclick=e=>{e.stopPropagation(); inp.click()};
dz.onclick=()=>inp.click();
dz.ondragover=e=>{e.preventDefault(); dz.classList.add('over')};
dz.ondragleave=()=>dz.classList.remove('over');
dz.ondrop=e=>{e.preventDefault(); dz.classList.remove('over'); inp.files=e.dataTransfer.files; doUpload()};
inp.onchange=doUpload;
async function doUpload(){
  if(!inp.files.length) return;
  const fd=new FormData(); fd.append('file', inp.files[0]);
  $('upStatus').textContent='uploading '+inp.files[0].name+'…';
  const r=await fetch('/api/upload',{method:'POST',body:fd}); const j=await r.json();
  if(!j.job_id){ $('upStatus').textContent='✖ '+(j.error||'failed'); return }
  currentProject=j.project_id; currentJob=j.job_id; $('stProject').textContent=j.project_id; $('stJob').textContent=j.job_id.slice(0,8);
  $('upStatus').textContent='✓ job '+j.job_id.slice(0,8)+' running';
  termLine('[upload] '+inp.files[0].name+' → '+j.job_id);
  connectSSE(j.job_id); refreshProjects(); refreshFiles(); refreshJobs(); scheduleProgress();
}
function scheduleProgress(){
  const iv=setInterval(async()=>{
    if(!currentJob){clearInterval(iv);return}
    try{
      const j=await (await fetch('/api/progress?job_id='+encodeURIComponent(currentJob))).json();
      const pct=j.percentage; $('pfill').style.width=(pct==null?0:pct)+'%';
      $('ptext').textContent='Progress: '+(pct==null?'unknown':pct+'%')+' · '+j.completed+'/'+j.total+' · '+(j.current_file||'')+' · '+j.status;
      $('stProgress').textContent=(pct==null?'unknown':pct+'%');
      if(['COMPLETED','FAILED','CANCELLED','TIMED_OUT'].includes(j.status)) clearInterval(iv);
    }catch(e){}
  },2000);
  scheduleProgress._iv=iv;
}

// chat (real Aimove)
function bubble(text,who){
  const d=document.createElement('div'); d.className='msg '+who; d.textContent=text; $('chatLog').appendChild(d);
  $('chatLog').scrollTop=$('chatLog').scrollHeight;
}
$('chatForm').addEventListener('submit',async e=>{
  e.preventDefault();
  const m=$('chatInput').value.trim(); if(!m) return;
  bubble(m,'user'); $('chatInput').value='';
  setAgentState('THINKING');
  try{
    const r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:m})});
    const j=await r.json();
    if(j.error){ bubble('✖ '+j.error,'err'); setAgentState('FAILED'); return }
    if(j.state==='offline'||r.status===503){ bubble(j.reply||'AIMOVE FABRIC OFFLINE — REAL AGENT EXECUTION UNAVAILABLE.','err'); setAgentState('FAILED'); return }
    chatJob=j.job_id; currentJob=j.job_id; $('stJob').textContent=j.job_id.slice(0,8);
    $('cancelBtn').hidden=false; bubble(j.reply||('accepted '+j.aimove_task_id),'agent');
    connectSSE(j.job_id); setAgentState('EXECUTING');
    $('#chatLog').scrollTop=$('chatLog').scrollHeight;
    pollChat();
  }catch(err){ bubble('✖ '+err,'err'); setAgentState('FAILED') }
});
async function pollChat(){
  if(!chatJob) return;
  try{
    const j=await (await fetch('/api/jobs/'+encodeURIComponent(chatJob))).json();
    const st=j.aimove||{}; const s=st.state||j.status||'';
    if(s==='done'||s==='COMPLETED'){ bubble('✓ '+(st.output||'done').slice(0,4000),'agent'); setAgentState('COMPLETED'); $('cancelBtn').hidden=true; chatJob=null; return }
    if(s==='failed'||s==='FAILED'){ bubble('✖ '+(st.output||'failed').slice(0,2000),'err'); setAgentState('FAILED'); $('cancelBtn').hidden=true; chatJob=null; return }
    setAgentState('EXECUTING'); setTimeout(pollChat, 1500);
  }catch(e){ setTimeout(pollChat, 2000) }
}
$('cancelBtn').addEventListener('click',async()=>{
  if(!chatJob) return;
  const r=await fetch('/api/jobs/'+encodeURIComponent(chatJob)+'/cancel',{method:'POST'});
  const j=await r.json(); bubble('Cancel requested: ok='+j.ok,'agent'); chatJob=null; $('cancelBtn').hidden=true; refreshJobs();
});

refreshHealth(); refreshProjects(); refreshJobs();
setInterval(refreshHealth, 10000); setInterval(refreshJobs, 8000);

// Engine Status — NEXUS remains visible when OFFLINE (truthful, never hardcoded HEALTHY)
async function refreshEngines(){
  const box=document.getElementById('engines');
  try{
    const j=await (await fetch('/api/system/status')).json();
    const engines=j.engines||[];
    document.getElementById('enginesTs').textContent='· '+(j.ts?new Date(j.ts*1000).toLocaleTimeString():'');
    box.innerHTML='';
    if(!engines.length) { box.textContent='No engines registered.'; return }
    engines.forEach(e=>{
      const div=document.createElement('div');
      const status=e.health_status||'UNKNOWN';
      const badge=status==='HEALTHY'?'ONLINE':status;
      div.textContent=e.project_name+' ('+e.engine_id+') · '+badge+' · '+e.api_endpoint+' · verified '+(e.last_verified_at?new Date(e.last_verified_at*1000).toLocaleString():'—')+' · v'+e.engine_version;
      div.title=JSON.stringify(e);
      box.appendChild(div);
    });
  }catch(e){ if(box) box.textContent='Engine fetch failed: '+e; }
}
setInterval(refreshEngines, 10000); refreshEngines();

async function refreshPreservation(){
  const box=document.getElementById('preservation'); if(!currentJob){ box.textContent='Select a job to view snapshot.'; return }
  try{
    const j=await (await fetch('/api/jobs/'+encodeURIComponent(currentJob)+'/preservation')).json();
    box.textContent='Status: '+(j.status||'—')+' · Files: '+(j.count||0)+' · Bytes: '+(j.total_bytes||0)+' · Verified: '+(j.verified?'YES':'NO')+' · Immutable: '+(j.immutable?'YES':'NO')+' · '+ (j.snapshot_location||'');
  }catch(e){ box.textContent='Preservation fetch failed: '+e; }
}

// profile + storage (SaaS)
async function refreshProfile(){
  try{
    const j=await (await fetch('/api/auth/me')).json();
    if(j.user){
      document.getElementById('profileName').textContent=j.user.display_name||j.user.email||'';
      if(j.user.avatar_url){ const im=document.getElementById('profileAvatar'); im.src=j.user.avatar_url; im.style.display='inline-block' }
      document.getElementById('loginBtn').hidden=true; document.getElementById('logoutBtn').hidden=false;
    } else {
      document.getElementById('loginBtn').hidden=false; document.getElementById('logoutBtn').hidden=true;
    }
  }catch(e){}
}
document.getElementById('loginBtn').addEventListener('click',()=>{ location.href='/login' });
document.getElementById('logoutBtn').addEventListener('click',async()=>{
  const r=await fetch('/api/auth/logout',{method:'POST',headers:{'Content-Type':'application/json'}}).catch(()=>null);
  location.reload();
});
document.getElementById('storageBtn').addEventListener('click',async()=>{
  const p=document.getElementById('storagePanel'); p.hidden=!p.hidden;
  if(!p.hidden){
    const j=await (await fetch('/api/storage')).json();
    document.getElementById('storageProviders').innerHTML=j.providers.map(function(x){
      return '<div>'+x.id+' — '+JSON.stringify(x.health).slice(0,180)+'</div>';
    }).join('');
  }
});
document.getElementById('driveStatusBtn').addEventListener('click',async()=>{
  const j=await (await fetch('/api/storage/drive/status')).json();
  document.getElementById('storageOut').textContent=JSON.stringify(j,null,2);
});
document.getElementById('driveFoldersBtn').addEventListener('click',async()=>{
  const j=await (await fetch('/api/storage/drive/folders')).json();
  document.getElementById('storageOut').textContent=JSON.stringify(j,null,2);
});
document.getElementById('driveUploadBtn').addEventListener('click',async()=>{
  if(!currentJob){ document.getElementById('storageOut').textContent='Select a job first'; return }
  const j=await (await fetch('/api/storage/drive/upload',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({job_id:currentJob})})).json();
  document.getElementById('storageOut').textContent=JSON.stringify(j,null,2);
});
document.getElementById('driveDisconnectBtn').addEventListener('click',async()=>{
  const j=await (await fetch('/api/storage/drive/disconnect',{method:'POST'})).json();
  document.getElementById('storageOut').textContent=JSON.stringify(j,null,2);
});
refreshProfile(); setInterval(refreshProfile, 15000);


async function refreshAgent(){
  const box=document.getElementById('agentPanel');
  try{
    const j=await (await fetch('/api/agent/status')).json();
    document.getElementById('agentTs').textContent='· '+(j.fabric&&j.fabric.status?j.fabric.status:'');
    box.innerHTML='';
    const lines=[
      'Owner / Founder: '+j.owner+' — '+j.owner_title,
      'Internal AGENT: '+j.agent+' ('+j.role+')',
      'Fabric: '+(j.fabric.status||'—')+' · agents='+(j.fabric.agent_count||0)+' · Gate 5: '+j.gate5,
      'Engines joined: '+(j.engines||[]).map(e=>e.project_name+'['+(e.health_status||'?')+']').join(', '),
      'Workspaces: '+j.workspaces_count+' projects · '+j.workspaces_files+' files'
    ];
    lines.forEach(l=>{ const d=document.createElement('div'); d.textContent=l; box.appendChild(d); });
    const chips=document.getElementById('agentChips');
    if(chips){ chips.innerHTML=''; (j.capabilities||[]).forEach(c=>{ const s=document.createElement('span'); s.className='chip'; s.textContent=c; chips.appendChild(s); });
      const g=document.createElement('span'); g.className='chip warn'; g.textContent='Gate 5: CLOSED'; chips.appendChild(g); }
  }catch(e){ if(box) box.textContent='Agent presence unavailable: '+e; }
}
setInterval(refreshAgent, 10000); refreshAgent();
