'use strict';

const $=s=>document.querySelector(s);

const esc=v=>String(v??'').replace(/[&<>"']/g,x=>'&#'+x.charCodeAt(0)+';');

const markers={'clapperboard':'\u25a0','layout-dashboard':'\u25a6','bot':'AI','folders':'\u25a4','film':'\u25a3','activity':'\u223f','circle-check':'\u2713','heart-pulse':'\u2665','cpu':'CPU','monitor':'\u25a1','database':'DB','hard-drive':'HD','memory-stick':'RAM','search':'\u2315','refresh-cw':'\u21bb','arrow-up-right':'\u2197','chevron-right':'\u203a','chevron-down':'\u2304','clock':'\u25f7','circle-alert':'!','play':'\u25b6','check':'\u2713','x':'\u00d7','radio':'\u25c9','video':'\u25b6','layers':'\u2261','zap':'\u26a1','scan-eye':'\u25ce','audio-lines':'\u266a','pencil-line':'\u270e','palette':'\u25cf','network':'\u2234','frame':'\u25a0','send':'\u2197','rotate-ccw':'\u21ba','menu':'\u2630','list-filter':'\u2261','settings':'\u2699','server':'\u25a4','square-play':'\u25b6','circle-dot':'\u25c9'};
const icon=n=>'<span class="icon marker" aria-hidden="true">'+(markers[n]||'\u2022')+'</span>';

const glyph=(n,c='purple')=>'<span class="glyph '+c+'">'+icon(n)+'</span>';

const tag=(s,c='')=>'<span class="badge '+c+'"><i class="dot"></i>'+esc(s)+'</span>';

const meter=n=>'<div class="meter"><i style="width:'+n+'%"></i></div>';

const empty=s=>'<div class="empty">'+esc(s)+'</div>';

const stamp=t=>t?new Date(t*1000).toLocaleString('en-US',{month:'short',day:'numeric',year:'numeric',hour:'2-digit',minute:'2-digit'}):'Unavailable';

const label=s=>s.toLowerCase().replaceAll('_',' ').replace(/^./,x=>x.toUpperCase());

const short=s=>s.length>55?s.slice(0,52)+'…':s;

const pages={overview:['Overview','layout-dashboard'],production:['Production','clapperboard'],projects:['Projects','folders'],agents:['Agents','bot'],render:['Rendering studio','clapperboard'],logs:['Activity logs','activity'],approvals:['Approvals','circle-check'],health:['System health','heart-pulse'],connections:['Connections','settings']};

let data,hw={},selected=sessionStorage.getItem('job')||'',last='',online=false;

const page=()=>Object.hasOwn(pages,location.hash.slice(1))?location.hash.slice(1):'overview';

const pending=j=>j.state==='AWAITING_APPROVAL';

const kit=j=>['kit','studio','stick'].includes(j.backend);

const backend=j=>({stick:'Stick 3D',studio:'Cartoon Short Kit',kit:'Legacy bridge',hardware:'WebGL',illustration:'Illustration'}[j.backend]||label(j.backend));

const status=j=>j.active?tag('Running','blue'):j.plan_review?tag('Review storyboard','amber'):j.failed?tag('Failed','red'):pending(j)?tag('Needs approval','amber'):tag(label(j.state),['APPROVED','PUBLISHED'].includes(j.state)?'green':'');

const stages=['DISCOVERED','VERIFIED','SCRIPTED','STORYBOARDED','ASSETS_READY','RENDERED','QC_PASSED','AWAITING_APPROVAL','APPROVED','PUBLISHING','PUBLISHED'];

const timeline=[

 ['Research','search',1],['Content generation','zap',2],['Story writing','pencil-line',2],['Character design','palette',3],

 ['Storyboard','layers',3],['Animation','clapperboard',4],['Audio generation','audio-lines',4],['Video editing','film',5],

 ['Final rendering','video',5],['Quality control','scan-eye',6],['Approval','circle-check',8],['Publishing','send',10]];

function progress(j){

 const past=Math.max(stages.indexOf(j.state),...j.events.map(e=>stages.indexOf(e.state)));

 const items=timeline.map(([title,ico,step])=>{

   const skip=(j.mode&&!j.research&&step===1)||(!j.mode&&step===3);

   const target=kit(j)&&title==='Animation'?5:step;

   let result=skip?['Not applicable','']:past>=target?['Completed','green']:['Waiting',''];

   if(!skip&&past<target&&target===past+1){

     const phase=j.events.filter(e=>e.agent||e.state==='ASSEMBLY_STARTED').at(-1);

     const working=phase?.state==='AGENT_STARTED'?phase.agent:'';

     const owners={'Character design':j.backend==='stick'?'stick.design_missing':'CharacterDesigner',Storyboard:j.backend==='stick'?'stick.design_missing':'StoryboardAgent',Animation:j.backend==='stick'?'stick_render.render':kit(j)?'kit.render':'AnimationAgent',

        'Audio generation':j.backend==='stick'?'stick_render.voice':'VoiceAudioAgent','Video editing':kit(j)?'FFmpeg':'ShortsEditingAgent','Final rendering':kit(j)?'FFmpeg':'ShortsEditingAgent'};

     const owner=owners[title];

     const matches=!owner||working===owner||(owner==='FFmpeg'&&phase?.state==='ASSEMBLY_STARTED');

     if(j.active&&matches)result=['Running','blue'];

     if(j.failed&&!j.active&&(!owner||!phase?.agent||phase.agent===owner))result=['Failed','red'];

   }

   if(title==='Animation'&&kit(j)&&j.active&&j.events.at(-1)?.state==='ASSEMBLY_STARTED')result=['Completed','green'];

   if(title==='Storyboard'&&j.plan_review)result=['Review needed','amber'];
   if(title==='Approval'&&pending(j))result=['Needs approval','amber'];

   if(title==='Approval'&&['REJECTED','REGENERATION_REQUESTED'].includes(j.state))result=[label(j.state),'red'];

   if(title==='Publishing'&&j.state==='PUBLISHING')result=['Running','blue'];

   const stageAgent={'Story writing':j.backend==='stick'?'stick.write':j.backend==='studio'?'studio.write':'CartoonStoryWriter',
     'Character design':'CharacterDesigner',Storyboard:'StoryboardAgent','Audio generation':j.backend==='stick'?'stick_render.voice':'VoiceAudioAgent',
     Animation:j.backend==='stick'?'stick_render.render':kit(j)?'kit.render':'AnimationAgent','Video editing':kit(j)?null:'ShortsEditingAgent'}[title];
   const completed=stageAgent&&j.events.filter(e=>e.agent===stageAgent&&e.state==='AGENT_COMPLETED').at(-1);
   const duration=completed?completed.seconds+'s':'';
   return {title,ico,result,duration};

 });

 const applicable=items.filter(x=>x.result[0]!=='Not applicable');

 const done=applicable.filter(x=>x.result[0]==='Completed').length;

 return {items,done,total:applicable.length,pct:Math.round(done/applicable.length*100)};

}

function choose(jobs){

 const job=jobs.find(j=>j.id===selected)||jobs.find(j=>j.active)||jobs[0];

 return [job,'<select id="pick" aria-label="Select project">'+jobs.map(j=>'<option value="'+esc(j.id)+'" '+(j===job?'selected':'')+'>'+esc(short(j.title))+' · '+esc(j.id.slice(0,6))+'</option>').join('')+'</select>'];

}

function pipeline(jobs){

 const [j,picker]=choose(jobs);

 if(!j)return empty('No projects recorded yet.');

 const p=progress(j);

 return '<section class="panel pipe pad"><div class="title"><h2>Production pipeline</h2>'+picker+'</div><div class="stages">'+p.items.map(({title,ico,duration,result:[s,c]},i)=>

 '<div class="stage '+c+'"><div class="kv"><span class="tone">'+icon(ico)+'</span><small>'+String(i+1).padStart(2,'0')+'</small></div><h3>'+title+'</h3><small class="tone">'+s+(duration?' · '+esc(duration):'')+'</small></div>').join('')+'</div><div class="kv"><small>'+p.done+' of '+p.total+' applicable milestones · '+esc(backend(j))+'</small><strong>'+p.pct+'%</strong></div>'+meter(p.pct)+'</section>';

}

function row(j){

 return '<button class="row" data-job="'+esc(j.id)+'">'+(j.path?'<img loading="lazy" alt="" src="/poster/'+esc(j.id)+'?v='+esc(j.version)+'">':glyph('film'))+'<span class="grow"><strong class="truncate">'+esc(j.title)+'</strong><small class="truncate">'+esc(backend(j))+' · '+stamp(j.updated)+'</small></span>'+status(j)+icon('chevron-right')+'</button>';

}

const heading=(title,href)=>'<div class="title pad"><h2>'+title+'</h2>'+(href?'<a class="link" href="#'+href+'">View all '+icon('arrow-up-right')+'</a>':'')+'</div>';

function entries(jobs){

 return jobs.flatMap(j=>j.events.map(e=>({...e,j,level:/ERROR|FAILED/.test(e.state)?'Error':/REJECT|REGENERATION/.test(e.state)?'Warning':'Info'}))).sort((a,b)=>b.at-a.at);

}

function eventText(e){

 return [label(e.state),e.agent,e.task,e.index?'Shot '+e.index+' / '+e.total:'',e.error||e.type,e.stage,e.seconds!=null?e.seconds+'s':''].filter(Boolean).join(' · ');

}

function logs(arr){

 return arr.map(e=>'<div class="log">'+glyph(e.level==='Error'?'circle-alert':'activity',e.level==='Error'?'red':e.level==='Warning'?'amber':'purple')+'<div class="grow wrap">'+esc(eventText(e))+'<small class="truncate">'+esc(e.j.title)+'</small></div><time title="'+stamp(e.at)+'">'+new Date(e.at*1000).toLocaleTimeString([], {hour12:false})+'<small>'+new Date(e.at*1000).toLocaleDateString(undefined,{month:'short',day:'numeric'})+'</small></time></div>').join('')||empty('No recorded events.');

}

function overview(jobs){

 const metrics=[['Active projects','folders','purple',jobs.filter(j=>j.active||(!j.failed&&stages.indexOf(j.state)>=0&&stages.indexOf(j.state)<7)).length],

 ['Running jobs','activity','blue',jobs.filter(j=>j.active).length],['Completed (QC)','circle-check','green',jobs.filter(j=>j.events.some(e=>e.state==='QC_PASSED')).length],

 ['Failed jobs','circle-alert','red',jobs.filter(j=>j.failed&&!j.active).length],['Approvals','clock','amber',jobs.filter(pending).length],['Videos','video','purple',jobs.filter(j=>j.path).length]];

 return '<div class="cards">'+metrics.map(([t,i,c,v])=>'<section class="metric panel"><div class="kv">'+glyph(i,c)+'<strong>'+v+'</strong></div><label>'+t+'</label></section>').join('')+'</div>'+pipeline(jobs)+

 '<div class="grid"><section class="panel">'+heading('Recent projects','projects')+jobs.slice(0,5).map(row).join('')+'</section><section class="panel">'+heading('Live activity','logs')+logs(entries(jobs).slice(0,5))+'</section></div>';

}

// Scope selections to visible, unchanged jobs. Use the same guarded routes as the inspector.
const checkedJobs=new Map();
let batchBusy=false,batchMessage='';
const deletable=j=>!!j.delete_version&&!j.active&&!['PUBLISHED','PUBLISHING'].includes(j.state);
const reviewable=j=>pending(j)&&!!j.path&&!!j.version&&!j.active;
const revision=j=>JSON.stringify([j.state,j.delete_version,j.updated]);
function projectList(jobs){
 const visible=jobs.filter(j=>deletable(j)||reviewable(j));
 for(const [id,version] of checkedJobs){
   if(!visible.some(j=>j.id===id&&revision(j)===version))checkedJobs.delete(id);
 }
 const rows=jobs.map(j=>{
   const eligible=deletable(j)||reviewable(j);
   return '<div class="selectRow"><label class="checkArea"><input type="checkbox" aria-label="Select '+esc(j.title)+'" data-select="'+esc(j.id)+'" '+(checkedJobs.has(j.id)?'checked ':'')+(!eligible||batchBusy?'disabled':'')+'></label><div class="grow">'+row(j)+'<div class="pad"><small>Created '+stamp(j.created)+' · '+esc(j.source)+' · '+progress(j).pct+'% milestones · '+(j.path?'Video available':'No output')+' · '+esc(label(j.state))+'</small>'+meter(progress(j).pct)+'</div></div></div>';
 }).join('');
 return '<div class="batch panel"><label class="checkArea"><input type="checkbox" id="allVisible"> Select all shown</label><span id="count"></span><span class="spacer"></span><button id="clearBatch">Clear</button><button id="resendBatch" class="primary">Resend for approval</button><button class="tone red" id="deleteBatch">Delete selected</button><small id="batchNote" role="status"></small></div><div class="panel list">'+(rows||empty('No matching projects.'))+'</div>';
}
function batchControls(){
 if(!$('#allVisible'))return;
 const boxes=[...document.querySelectorAll('[data-select]:enabled')];
 const jobs=data.jobs.filter(j=>checkedJobs.get(j.id)===revision(j));
 const count=jobs.length, reviews=jobs.filter(reviewable).length;
 const all=$('#allVisible');
 all.checked=count>0&&count===boxes.length;
 all.indeterminate=count>0&&count<boxes.length;
 all.disabled=batchBusy||!boxes.length;
 $('#count').textContent=count+' selected';
 $('#clearBatch').disabled=batchBusy||!count;
 $('#deleteBatch').disabled=batchBusy||!count||!jobs.every(deletable);
 $('#resendBatch').disabled=batchBusy||!data.telegram||!reviews;
 $('#resendBatch').textContent='Resend for approval'+(reviews?' ('+reviews+')':'');
 $('#batchNote').textContent=batchMessage||(!data.telegram?'Link Telegram in Connections to send reviews.':count>reviews?'Only videos awaiting approval can be resent.':'');
}
document.addEventListener('change',e=>{
 const box=e.target;
 if(batchBusy||!(box.id==='allVisible'||box.dataset.select))return;
 batchMessage='';
 for(const field of box.id==='allVisible'?document.querySelectorAll('[data-select]:enabled'):[box]){
   const id=field.dataset.select,j=data.jobs.find(item=>item.id===id);
   field.checked=box.checked;
   if(j&&field.checked)checkedJobs.set(id,revision(j));else checkedJobs.delete(id);
 }
 batchControls();
});
async function batch(send){
 if(batchBusy||!online)return;
 const jobs=data.jobs.filter(j=>checkedJobs.get(j.id)===revision(j)&&(send?reviewable(j):deletable(j)));
 if(!jobs.length||(!send&&jobs.length!==checkedJobs.size))return;
 const action=send?'Send '+jobs.length+' video(s) to the authorized Telegram reviewer? Previous review buttons will expire. This tab syncs decisions for 15 minutes. Use a dedicated bot without another poller.':
 'Delete '+jobs.length+' project(s)? Local videos move to .video-trash and approvals are cancelled. Partial files and history remain. Online copies are unchanged.';
 if(!confirm(action+'\n\n'+jobs.map(j=>'• '+short(j.title)+' ['+j.id.slice(0,8)+']').join('\n')))return;
 batchBusy=true;
 const errors=[];
 let done=0;
 try{
   for(const [i,j] of jobs.entries()){
     batchMessage=(send?'Sending ':'Deleting ')+(i+1)+' of '+jobs.length+'…';
     if($('#allVisible'))filter();
     try{
       const url=send?'/review/'+j.id+'/send/'+j.version:'/api/delete/'+j.id+'/'+j.delete_version;
       const res=await fetch(url,{method:'POST',headers:{'X-Studio':send?'review':'delete'}});
       if(!res.ok)throw Error();
       checkedJobs.delete(j.id);
       done++;
       if(send)listen(j.id,Date.now()+900000,null);
       else if(selected===j.id){selected='';sessionStorage.removeItem('job')}
     }catch{errors.push(j.id.slice(0,8))}
   }
 }finally{
   batchBusy=false;
   batchMessage=(send?'Sent for review: ':'Deleted: ')+done+' of '+jobs.length+'.'+(errors.length?' Failed or unconfirmed: '+errors.join(', ')+'. Check before retrying.':'');
   await refresh(true);
   if($('#allVisible'))filter();
 }
}
document.addEventListener('click',e=>{
 const id=e.target.closest('button')?.id;
 if(id==='clearBatch'){checkedJobs.clear();batchMessage='';filter()}
 if(id==='deleteBatch'||id==='resendBatch')batch(id==='resendBatch');
});
window.addEventListener('hashchange',()=>{checkedJobs.clear();if(!batchBusy)batchMessage=''});
function agents(jobs){

 const records=entries(jobs).filter(e=>e.agent);

 return '<div class="gallery">'+data.agents.map(a=>{

 const e=records.find(e=>e.agent===a), active=e?.j.active&&e.state==='AGENT_STARTED';

 const result=!e?'No telemetry':active?'Running':e.state==='AGENT_STARTED'?'Interrupted or unknown':label(e.state).replace('Agent ','');

 return '<button class="tile panel stack" data-agent="'+esc(a)+'"><div class="kv">'+glyph('bot')+tag(result,active?'blue':e?.error?'red':e?.state==='AGENT_COMPLETED'?'green':'')+'</div><h2>'+esc(a)+'</h2><p class="truncate">'+esc(e?.j.title||'No recorded executions')+'</p><small>'+esc(e?.task)+' · '+(active?Math.floor(Date.now()/1000-e.at)+'s':e?e.seconds+'s':'—')+'<br>'+stamp(e?.at)+'</small></button>';

 }).join('')+'</div>';

}

function video(j){

 return j.path?'<video controls playsinline preload="metadata" poster="/poster/'+esc(j.id)+'?v='+esc(j.version)+'" src="/video/'+esc(j.id)+'?v='+esc(j.version)+'"></video>':empty('No rendered video available.');

}

function outputDetails(j){
 const report=j.qc_detail?.phrase_count?'<p>'+esc(j.qc_detail.frames)+' frames · '+esc(j.qc_detail.phrase_count)+' phrases · '+(1000*j.qc_detail.drift_seconds).toFixed(1)+' ms drift</p><small>'+esc(j.qc_detail.visual)+'</small>':'';
 const download=j.path?'<a download="FrameOps-'+esc(j.id)+'.mp4" href="/video/'+esc(j.id)+'?v='+esc(j.version)+'">Export MP4</a>':'';
 return download+report;
}
function renderStudio(jobs){

 const [j,pick]=choose(jobs.filter(kit));

 if(!j)return empty('No Kit projects in these databases.');

 const all=entries([j]).filter(e=>/SHOT_|CAPTURE_|ASSEMBLY_|RENDERED|ERROR/.test(e.state));

 const start=all.find(e=>e.state==='CAPTURE_STARTED');

 const events=all.filter(e=>start&&e.at>=start.at);

 const count=start?.total||j.shots.length||j.scenes.length;

 const done=j.path&&j.shots.length?j.shots.length:events.filter(e=>e.state==='SHOT_COMPLETED').length;

 const current=events[0];

 return '<div class="title list">'+pick+status(j)+'</div><div class="grid review"><section class="panel pad stack">'+video(j)+outputDetails(j)+'<small class="wrap">'+esc(j.path)+'</small></section><section class="panel pad stack"><h2>'+esc(backend(j))+'</h2><p>'+esc(j.gpu||'GPU diagnostics unavailable')+'</p><h3>'+done+' / '+count+' shots completed · '+(start?events.filter(e=>e.state==='SHOT_FAILED').length+' failed':'failure history unavailable')+'</h3>'+meter(count?100*done/count:0)+'<p>'+esc(current?eventText(current):'No live shot telemetry')+'</p>'+

 j.scenes.map((s,i)=>{const e=events.find(e=>e.index===i+1&&e.state.startsWith('SHOT_'));return '<div class="kv"><span>'+String(i+1).padStart(2,'0')+' · '+esc(s.camera||s.action||'Shot')+'</span>'+tag(j.path&&j.shots[i]?'Completed':e?label(e.state):'Unavailable',j.path&&j.shots[i]?'green':'')+'</div>'}).join('')+

 '<div id="renderHealth"></div></section></div><section class="panel list">'+heading('Rendering log')+logs(all)+'</section>';

}

function resources(){

 return [['CPU',hw.cpu],['RAM',hw.ram],['GPU',hw.gpu],['VRAM',hw.vram]].map(([name,n])=>'<div class="kv"><span>'+name+'</span><span>'+(n==null?'—':n+'%')+'</span></div>'+meter(n||0)).join('');

}

function diagnostics(){

 const live=data.jobs.filter(j=>j.active);

 const rows=[['Backend',online?'Online':'Offline'],['Databases',data.databases+' connected'],['Worker service',data.workers.join(', ')||'No active service lease'],['Job leases',live.length],['Agents',data.agents.filter(a=>entries(live).find(e=>e.agent===a)?.state==='AGENT_STARTED').length+' running'],['Kit engine',live.some(j=>kit(j)&&j.state==='ASSETS_READY')?'Render stage active':'No active Kit render'],['FFmpeg',hw.ffmpeg?'Available':'Unavailable'],['Node.js',hw.node],['Python',hw.python],['Telegram',data.telegram?'Configured · delivery unverified':'Not configured']];



 return '<div class="grid"><div class="panel pad stack">'+rows.map(([k,v])=>'<div class="kv"><span>'+k+'</span>'+tag(v??'Unavailable')+'</div>').join('')+'</div><div class="panel pad stack"><h2>Local hardware</h2><p>'+esc(hw.name||'GPU unavailable')+'</p>'+resources()+'<small>'+ (hw.total?hw.used+' / '+hw.total+' MiB VRAM':'')+'</small></div></div>';

}

function filter(){

 const q=$('#q')?.value.toLowerCase()||'',level=$('#level')?.value;

 const jobs=page()==='approvals'?data.jobs.filter(pending):data.jobs;

 $('#results').innerHTML=page()==='logs'?logs(entries(jobs).filter(e=>(!level||level===e.level)&&(eventText(e)+' '+e.j.title).toLowerCase().includes(q))):projectList(jobs.filter(j=>(j.title+' '+j.id+' '+j.backend+' '+j.state+(j.failed?' failed':'')).toLowerCase().includes(q)));
 batchControls();

}

function search(){

 return '<div class="actions list"><input id="q" type="search" placeholder="Search…" aria-label="Search records">'+(page()==='logs'?'<select id="level" aria-label="Severity"><option value="">All levels</option><option>Info</option><option>Warning</option><option>Error</option></select>':'')+'</div><div id="results" class="list"></div>';

}

document.addEventListener('click',async e=>{
 const action=e.target.closest('[data-plan]');
 if(!action||!confirm(action.dataset.plan==='continue'?'Render this storyboard? Final approval remains separate.':'Reject this storyboard?'))return;
 const response=await fetch('/api/plan/'+action.dataset.id+'/'+action.dataset.plan,{method:'POST',headers:{'X-Studio':'plan'}});
 if(!response.ok){alert('Storyboard unavailable or busy. Refresh and inspect the project.');return}
 $('dialog').close();await refresh(true);
});
function review(j){
 const stage=j.plan_review&&!j.active?'<h3>Storyboard review</h3><p>Review each shot below. Rendering does not authorize publishing.</p><button class="primary" data-id="'+esc(j.id)+'" data-plan="continue">Approve storyboard and render</button> <button data-id="'+esc(j.id)+'" data-plan="reject">Reject storyboard</button>':'';



 const controls=pending(j)?'<h3>Telegram review</h3><p>'+(data.telegram?'The reviewer can approve, reject or request a new version in Telegram.':'Link your bot and reviewer in Connections.')+'</p><button class="primary" data-decision="send" '+(!data.telegram||!j.path?'disabled':'')+'>'+icon('send')+' Send to Telegram</button><small id="reviewMsg" role="status">Publishing requires separate approval checks.</small>':'';
 const reason=j.failed&&(j.events||[]).slice().reverse().find(e=>e.state==='STORY_TRACE'&&e.error);
 const diagnosis=reason?'<p role="alert" class="tone red">'+esc(reason.error)+'</p>':'';
 const remove=deletable(j)?'<button class="tone red" id="deleteVideo">'+(j.path?'Delete video':'Delete failed project')+'</button>':'';
 return '<div class="stack wrap"><h2>'+esc(j.title)+'</h2>'+status(j)+'<small> '+esc(j.source)+' · '+esc(j.id)+'</small><div class="grid review"><div class="stack">'+video(j)+outputDetails(j)+'<small class="wrap">'+esc(j.path)+'</small><div>'+remove+'</div></div><div class="stack">'+controls+

 stage+diagnosis+'<h3>Script</h3><p>'+esc(j.script||j.scenes.map(s=>s.narration).join(' ')||'Not recorded')+'</p><h3>Character designs</h3>'+ (j.refs||[]).map(cid=>'<img width="112" alt="Character catalog reference" src="/character/'+esc(j.id)+'/'+esc(cid)+'">').join('')+ (j.cast.map(c=>'<p>'+esc(Object.values(c).join(' · '))+'</p>').join('')||empty('Not recorded'))+'</div></div><h2>Storyboard</h2>'+

 (j.scenes.map((s,i)=>'<div class="storyShot">'+(j.preview?'<img loading="lazy" width="112" alt="Scene '+(i+1)+'" src="/still/'+esc(j.id)+'/'+i+'">':'')+'<section><h3>Shot '+(i+1)+' · '+esc([s.camera,s.location,s.light].filter(Boolean).join(' / '))+'</h3><p>'+esc([s.start!=null?s.start.toFixed(2)+'–'+s.end.toFixed(2)+' s':'',s.action,s.emotion,s.visual,s.sound,s.narration].filter(Boolean).join(' · '))+'</p></section></div>').join('')||empty('No storyboard recorded.'))+'<h2>Production history</h2>'+logs(entries([j]))+'</div>';

}

let opened;

function detail(html){

 $('#detail').innerHTML='<div class="pad"><div class="title"><small>INSPECTOR</small><button id="close" class="ghost" aria-label="Close">'+icon('x')+'</button></div>'+html+'</div>';

 $('dialog').showModal();$('dialog').scrollTop=0;

}

function production(jobs){
 const [j,pick]=choose(jobs);
 if(!j)return empty('Create a video to start monitoring.');
 const events=entries([j]),last=events.find(e=>e.state!=='BENCHMARK');
 const shots=events.find(e=>e.state==='CAPTURE_STARTED');
 const completed=j.path?j.shots.length:shots?new Set(events.filter(e=>e.at>=shots.at&&e.state==='SHOT_COMPLETED').map(e=>e.index)).size:0;
 const total=shots?.total||j.shots.length||j.scenes.length;
 const error=events.find(e=>e.state==='ERROR');
 return '<section class="panel pad stack list"><div class="title"><h2 class="grow truncate">'+esc(j.title)+'</h2>'+status(j)+'</div><div class="actions">'+tag(backend(j),'purple')+(j.model?tag(j.model):'')+(j.voice?tag(j.voice.split(' - ')[0]):'')+'<small>'+esc(j.id.slice(0,8))+'</small></div><p class="wrap">'+esc(j.failed&&error?eventText(error):j.active&&last?eventText(last):pending(j)?'Ready for human review. Publishing remains disabled.':j.plan_review?'Waiting for storyboard review.':label(j.state))+'</p>'+
 (total&&kit(j)?'<div class="kv"><small>'+completed+' of '+total+' shots rendered</small><small>'+Math.floor(100*completed/total)+'%</small></div>'+meter(100*completed/total):'')+
 '<button data-job="'+esc(j.id)+'">'+(pending(j)?'Review video':j.plan_review?'Review storyboard':'Inspect project')+icon('arrow-up-right')+'</button></section>'+pipeline(jobs)+
 '<div class="grid review"><section class="panel pad stack">'+(j.path?video(j):empty('Preview appears after final assembly.'))+'<small class="wrap">'+esc(j.path)+'</small></section><section class="panel">'+heading('Production activity')+logs(events)+'</section></div>';
}
async function createVideo(){
 opened=null;
 detail('<h2>New video</h2><p>Checking local models and voices…</p>');
 let opt;
 try{
   const res=await fetch('/api/options',{signal:AbortSignal.timeout(12000)});
   opt=await res.json();
   if(!opt.voices?.length)throw Error();
 }catch{
   if($('dialog').open)$('#detail p').textContent='Unable to load English voices. Check Windows SAPI and reopen this form.';
   return;
 }
 if(!$('dialog').open||opened)return;
 const choices=list=>list.map(v=>'<option>'+esc(v)+'</option>').join('');
 detail(`<form id="newVideo" class="stack">
 <h1>Create a video</h1><p>Produce an English animated short on this computer.</p>
 <div class="pair"><label>Writing<select name="input_mode"><option value="idea">Generate from idea</option><option value="script">Use my complete script</option><option value="research">Research a factual topic</option></select></label>
 <label>Visual direction<select name="style"><option value="auto">Automatic</option><option value="heritage">Historical</option><option value="noir">Noir</option><option value="sunlit">Sunlit</option></select></label></div>
 <label>Story idea or narration<textarea required rows="6" name="idea" placeholder="A fox and a rabbit bring a lost lantern home before sunset…"></textarea></label>
 <label>Renderer<select name="renderer"><option value="stick">Cartoon Short Kit · Stick 3D</option><option value="kit">Legacy studio · 3D short</option><option value="illustration">Classic · Illustrated 2D</option><option value="comfy">Classic · ComfyUI workflow</option></select></label>
 <small id="hint"></small>
 <div class="pair"><label>Local model<select name="model">${choices(opt.models)}</select></label>
 <label>Narrator<select name="voice">${choices(opt.voices)}</select></label>
 <label>Target seconds · optional<input name="seconds" type="number" step="1" min="1" placeholder="Automatic"></label>
 <label>Frame rate<select name="fps"><option value="24">24 fps</option><option value="30">30 fps</option></select></label></div>
 <label class="checkArea"><input type="checkbox" name="review_plan">Pause for storyboard review before recording</label>
 <p>1080 × 1920 · Final length follows narration. Production stops for human approval.</p>
 <div class="tone red" role="alert" id="formError"></div>
 <div class="title"><button type="button" id="cancel">Cancel</button><button class="primary" type="submit">Start production ${icon('play')}</button></div></form>`);
 const f=$('#newVideo'), fields=f.elements;
 const meter=document.createElement('small');
 fields.idea.after(meter);
 fields.idea.oninput=()=>{
   const size=Array.from(fields.idea.value.trim()).length;
   meter.textContent=size+' characters · '+(fields.idea.value.trim().match(/\S+/g)||[]).length+' words';
 };
 fields.idea.oninput();
 let chosenVoice;
 fields.voice.onchange=()=>{chosenVoice=fields.voice.value};
 function settings(){
   const r=fields.renderer.value;
   const stick=r==='stick',script=stick&&fields.input_mode.value==='script';
   const preferred=chosenVoice??(stick?opt.stick_default:null);
   for(const option of fields.voice.options)option.disabled=!stick&&option.value.startsWith('Qwen3-TTS ');
   fields.voice.value=[...fields.voice.options].find(o=>!o.disabled&&o.value===preferred)?.value??[...fields.voice.options].find(o=>!o.disabled)?.value??'';
   for(const name of ['input_mode' ,'style','review_plan'])fields[name].disabled=!stick;
   fields.seconds.disabled=script;
   fields.model.disabled=false;
   if(script&&!fields.model.querySelector('option[value=""]'))fields.model.add(new Option('Local shapes only',''));
   if(!script)fields.model.querySelector('option[value=""]')?.remove();
   fields.seconds.placeholder=script?'Follows narration':stick?'Automatic':'45';
   fields.idea.placeholder=script?'Paste all narration. Blank lines start chapters.':'Describe the story, people and setting.';
   $('#hint').textContent={stick:fields.input_mode.value==='research'?'Public web research and claim checks require supporting sources. Review facts before sharing.':script?fields.model.value?'Exact wording. The selected model designs the cast, sets and props. Use one motion per sentence (walk, run, sit, react, lift, inspect or hand over). No factual verification.':'Exact wording with preset shapes and keyword animation only. No factual verification.':'Local writing, articulated ink figures and 3D sets. Target duration guides pacing.',studio:'Two characters, six environments and story-directed camera moves.',kit:'Creates a new cast, setting, motion and camera plan from your idea.',illustration:'Drawn locally without a diffusion model.',comfy:'Uses the configured local ComfyUI workflow and weights. Requires a running server.'}[r];
   fields.fps.disabled=['illustration','comfy'].includes(r);
   if(fields.fps.disabled)fields.fps.value='24';
 }
 if(!opt.models.length)fields.input_mode.value='script';settings();fields.renderer.onchange=fields.input_mode.onchange=fields.model.onchange=settings;fields.idea.focus();
 $('#cancel').onclick=()=>$('dialog').close();
 f.onsubmit=async e=>{
   e.preventDefault();
   const btn=f.querySelector('[type=submit]');
   if(btn.disabled)return;
   btn.disabled=true;btn.textContent='Starting…';
   const payload=Object.fromEntries(new FormData(f));
   payload.review_plan=!fields.review_plan.disabled&&fields.review_plan.checked;
   payload.model=payload.model||'';
   payload.seconds=Number(payload.seconds||(payload.renderer==='stick'?0:45));payload.fps=Number(fields.fps.value);
   try{
     const res=await fetch('/api/produce',{method:'POST',headers:{'Content-Type':'application/json','X-Studio':'produce'},body:JSON.stringify(payload)});
     const result=await res.json();
     if(!res.ok)throw Error(result.error);
     selected=result.id;sessionStorage.setItem('job',selected);
     $('dialog').close();location.hash='production';await refresh(true);
   }catch(err){
     f.querySelector('#formError').textContent=err.message||'Unable to start. Check Projects before retrying.';
     btn.disabled=false;btn.textContent='Start production';
   }
 };
}
let links;
function connectionView(){
 if(!links)return empty('Loading connection status…');
 const card=(service,title,ico,help)=>{
   const info=links[service],check=links.checks[service];
   const state=!info.configured?tag('Not linked'):check?.ok?tag('Verified','green'):check?tag('Check failed','red'):tag('Configured','amber');
   return '<section class="panel pad stack"><div class="title"><div class="flex">'+glyph(ico,service==='telegram'?'blue':'red')+'<h2>'+title+'</h2></div>'+state+'</div>'+
   '<p>'+help+'</p>'+(check?'<small>'+esc(check.label)+' · '+stamp(check.at)+'</small>':'<small>No live check this session</small>')+
   (info.environment?'<p>Managed by environment variables.</p>':'')+
   '<div class="actions"><button class="primary" data-link="'+service+'" '+(info.environment?'disabled':'')+'>'+(info.configured?'Relink':'Set up')+' '+title+'</button>'+
   '<button data-check="'+service+'" '+(!info.configured?'disabled':'')+'>Check connection</button></div></section>';
 };
 return '<div class="grid connections">'+card('telegram','Telegram','send','Send preview requests to your bot. Only the assigned reviewer can confirm a decision.')+
 card('youtube','YouTube','square-play','Sign in with Google to check your channel. Linking never uploads a video.')+'</div>'+
 '<section class="panel pad stack list"><div class="kv"><h3>YouTube publishing</h3>'+tag(links.youtube.publishing?'Enabled · approval required':'Disabled',links.youtube.publishing?'amber':'green')+'</div>'+
 '<div class="kv"><h3>Google OAuth libraries</h3>'+tag(links.youtube.dependencies?'Installed':'Missing')+'</div>'+
 '<h3>Telegram decisions</h3><p>Sync after confirming in Telegram. Use a dedicated bot for these workspaces. Sync consumes pending updates. Stop any separate bot poller first.</p><button id="sync" '+(!links.telegram.configured?'disabled':'')+'>Sync decisions</button><p role="status" id="linkResult"></p></section>';
}
async function loadLinks(){
 try{
   const response=await fetch('/api/connections');
   if(!response.ok)throw Error();
   links=await response.json();
   if(page()==='connections')draw();
 }catch{if(page()==='connections')$('#main').innerHTML=empty('Connection status unavailable. Refresh to retry.')}
}
async function accountAction(service,action,body={}){
 const res=await fetch('/api/connections/'+service+'/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-Studio':'connect'},body:JSON.stringify(body)});
 if(!res.headers.get('Content-Type')?.includes('json'))throw Error('Connection request failed. Check the configured services.');
 const value=await res.json();
 if(!res.ok)throw Error(value.error);
 return value;
}
function setup(service){
 opened=null;
 const tg=service==='telegram';
 detail(`<form class="stack" id="setup" autocomplete="off"><h1>Link ${tg?'Telegram':'YouTube'}</h1>
 ${tg?`<p>Create a dedicated bot with <a class="link" href="https://t.me/BotFather" target="_blank" rel="noreferrer">BotFather</a>. Open your bot in Telegram and press Start. For private reviews, use your numeric Telegram user ID in both ID fields.</p>
 <label>Bot token<input name="token" type="password" autocomplete="new-password" required maxlength="130"></label>
 <div class="pair"><label>Chat ID<input name="chat" required pattern="-?[0-9]+"></label><label>Authorized user ID<input name="user" required pattern="[0-9]+"></label></div>`:
 `<p>Enable the <a class="link" href="https://console.cloud.google.com/apis/library/youtube.googleapis.com" target="_blank" rel="noreferrer">YouTube Data API</a> and YouTube Analytics API. Create a <a class="link" href="https://console.cloud.google.com/apis/credentials" target="_blank" rel="noreferrer">Desktop OAuth client</a> and download its JSON.</p>
 <label>Desktop client JSON<input type="file" name="client" accept=".json" required></label>
 <p>Google will request channel read, upload and analytics permissions. Publishing still requires separate configuration and an approved video.</p>`}
 <small>Confirm in Windows. Credentials are stored in Windows Credential Manager. Do not paste secrets into chat.</small>
 <p role="status" id="setupStatus"></p><button class="primary" type="submit">${tg?'Verify and link':'Continue with Google'}</button></form>`);
 const form=$('#setup'),message=$('#setupStatus'),button=form.querySelector('button');
 form.onsubmit=async e=>{
   e.preventDefault();button.disabled=true;
   message.textContent='Check the Windows confirmation prompt.'+(tg?'':' Finish Google sign-in in your browser.');
   try{
     const fields=new FormData(form);
     let body;
     if(tg)body=Object.fromEntries(fields);
     else{
       const file=fields.get('client');
       if(file.size>16384)throw Error('Choose the desktop OAuth JSON file.');
       body=JSON.parse(await file.text());
     }
     form.reset();
     links=await accountAction(service,'link',body);
     if(form.isConnected)$('dialog').close();
     await refresh(true);draw();
   }catch(err){message.textContent=err instanceof SyntaxError?'Invalid JSON file.':err.message;button.disabled=false}
 };
}
document.addEventListener('click',async e=>{
 const btn=e.target.closest('button');
 if(!btn)return;
 if(btn.dataset.link)return setup(btn.dataset.link);
 if(btn.id==='refresh'&&page()==='connections')loadLinks();
 if(btn.dataset.check||btn.id==='sync'){
   btn.disabled=true;
   const sync=btn.id==='sync';
   $('#linkResult').textContent=sync?'Checking Telegram decisions…':'Checking account…';
   let message;
   try{
     const result=await accountAction(btn.dataset.check||'telegram',sync?'sync':'check');
     message=sync?result.applied+' decision(s) applied.':'Account verified.';
   }catch(err){message=err.message}
   await loadLinks();
   if($('#linkResult'))$('#linkResult').textContent=message;
 }
});
window.addEventListener('hashchange',()=>{if(page()==='connections')loadLinks()});
if(page()==='connections')loadLinks();
function draw(){

 if(!data)return;

 const p=page(), jobs=data.jobs;

 const notes={connections:'Manage Telegram reviews and YouTube channel access on this computer.',production:'Follow the selected job from script to human review.',overview:'Monitor production, rendering and review across your local workspaces.',projects:'Inspect project output, milestones and execution history.',agents:'Recorded production components. Older jobs may lack telemetry.',render:'Cartoon Short Kit · Shot capture and final assembly',logs:'Timestamped events across all connected databases.',approvals:'Review each output before confirming your decision in Telegram.',health:'Runtime availability and current resource usage.'};

 $('nav').innerHTML=Object.entries(pages).map(([k,[s,i]])=>'<a href="#'+k+'" '+(p===k?'class="selected" aria-current="page"':'')+'>'+icon(i)+s+(k==='approvals'?'<span class="spacer"></span><span class="badge amber">'+jobs.filter(pending).length+'</span>':'')+'</a>').join('');

 $('#crumb').innerHTML=icon('chevron-right')+pages[p][0];

 const q=$('#q')?.value,l=$('#level')?.value,old=$('main video');

 const view={connections:connectionView,production:()=>production(jobs),overview:()=>overview(jobs),agents:()=>agents(jobs),projects:search,logs:search,approvals:search,render:()=>renderStudio(jobs),health:diagnostics};

 $('#main').innerHTML='<div class="title"><div><h1>'+(p==='overview'?'Production overview':pages[p][0])+'</h1><p>'+notes[p]+'</p></div>'+'<div class="actions">'+(p==='overview'?'<button id="queue">'+icon('circle-check')+'Review queue · '+jobs.filter(pending).length+'</button>':'')+'<button class="primary" id="create">＋ New video</button></div>' +'</div>'+

 (data.errors.length?'<p class="tone red">'+esc(data.errors.join(' · '))+'</p>':'')+view[p]();

 if(old&&$('main video')?.src===old.src)$('main video').replaceWith(old);

 if($('#results')){

   $('#q').value=q||'';if($('#level'))$('#level').value=l||'';filter();

 }

 if($('#renderHealth'))$('#renderHealth').innerHTML=resources();

}

let busy=false;

async function refresh(force=false){

 if(busy)return;

 busy=true;

 try{

  const response=await fetch('/api/status',{signal:AbortSignal.timeout(6500)});

  if(!response.ok)throw Error();

  const body=await response.text();

  data=JSON.parse(body);online=true;
  if($('dialog').open&&opened&&$('#reviewMsg')){
    const fresh=data.jobs.find(j=>j.id===opened.id);
    if(!fresh||fresh.state!==opened.state||fresh.version!==opened.version){
      document.querySelectorAll('[data-decision]').forEach(b=>b.disabled=true);
      $('#reviewMsg').textContent=fresh?'Current state · '+label(fresh.state):'Project removed.';
    }
  }

  if(force||body!==last||page()==='agents'){

    if(['q','level'].includes(document.activeElement.id)){filter()}

    else if(document.activeElement.id!=='pick'){draw();last=body}

  }

 }catch{

  online=false;

  if(!data)$('#main').innerHTML=empty('Unable to reach the dashboard. Retrying…');

 }finally{busy=false;$('#connection').innerHTML=online?tag('System online','green'):tag('Offline · data may be stale','red')}

}

async function hardware(){

 try{hw=await (await fetch('/api/health',{signal:AbortSignal.timeout(5000)})).json()}catch{hw={}}

 $('#mini').innerHTML='<div class="flex">'+icon('cpu')+'<h3>Resources</h3></div>'+resources();

 if($('#renderHealth'))$('#renderHealth').innerHTML=resources();

 if(page()==='health')draw();

}

document.addEventListener('input',e=>{if(e.target.id==='q')filter()});

document.addEventListener('change',e=>{

 if(e.target.id==='level')filter();

 if(e.target.id==='pick'){selected=e.target.value;sessionStorage.setItem('job',selected);draw()}

});

document.addEventListener('click',async e=>{

 const b=e.target.closest('button');

 if(!b)return;

 if(b.id==='menu')$('#rail').classList.toggle('open');

 if(b.id==='create')createVideo();
 if(b.id==='queue')location.hash='approvals';

 if(b.id==='close')$('dialog').close();

 if(b.id==='refresh'){refresh(true);hardware()}

 if(b.dataset.job){opened=data.jobs.find(j=>j.id===b.dataset.job);detail(review(opened))}

 if(b.dataset.agent){

   const records=entries(data.jobs).filter(e=>e.agent===b.dataset.agent);

   detail('<h2>'+esc(b.dataset.agent)+'</h2><p>Per-task progress is unavailable unless logged. Durations are measured on completion or failure.</p>'+logs(records));

 }

 if(b.id==='deleteVideo'){
   const job=opened;
   const warning=job.path?'This moves the local MP4 to .video-trash and cancels approvals. Telegram copies and online videos are unchanged.':'This removes the failed project from the dashboard and queue. Partial files and history are kept.';
   if(!confirm('Delete “'+job.title+'” from FrameOps? '+warning))return;
   b.disabled=true;
   const v=$('dialog video');
   if(v){v.pause();v.removeAttribute('src');v.load()}
   try{
     const r=await fetch('/api/delete/'+job.id+'/'+job.delete_version,{method:'POST',headers:{'X-Studio':'delete'}});
     if(!r.ok)throw Error();
     if(selected===job.id){selected='';sessionStorage.removeItem('job')}
     $('dialog').close();await refresh(true);
   }catch{b.disabled=false;alert('Cannot delete this project. Check for changes, active work or an open file.')}
 }
 if(b.dataset.decision){

   const job=opened;

   if(!online||!confirm('Send this video to the authorized Telegram reviewer? This tab will sync responses for 15 minutes. Use a dedicated bot without another poller.'))return;

   const msg=$('#reviewMsg');document.querySelectorAll('[data-decision]').forEach(x=>x.disabled=true);

   msg.textContent='Sending review request…';

   try{

     const r=await fetch('/review/'+job.id+'/'+b.dataset.decision+'/'+job.version,{method:'POST',headers:{'X-Studio':'review'}});

     if(!r.ok)throw Error();

     msg.textContent='Sent. Approve or reject in Telegram. Listening for 15 minutes…';
     listen(job.id,Date.now()+900000,msg);

   }catch{b.disabled=false;msg.textContent='Request failed. Check Telegram configuration and refresh the project before retrying.'}

 }

});

window.addEventListener('hashchange',()=>{$('#rail').classList.remove('open');$('dialog').close();$('#main').innerHTML='';draw();window.scrollTo(0,0)});

$('#menu').innerHTML=icon('menu');$('#refresh').innerHTML=icon('refresh-cw');

refresh();hardware();setInterval(()=>refresh(),3000);setInterval(hardware,6000);


function syncNotice(item,text){
 if(item.msg?.isConnected)item.msg.textContent=text;
 else if($('#batchNote')&&!batchMessage.includes(text)){batchMessage+=' '+text;batchControls()}
}
const listening=new Map();
async function listen(id,until,msg){
 const running=listening.size>0;
 listening.set(id,{until,msg});
 if(running)return;
 while(listening.size){
   await new Promise(resolve=>setTimeout(resolve,5000));
   for(const [key,item] of listening){
     if(Date.now()>=item.until||!data.jobs.some(j=>j.id===key&&pending(j))){
       if(Date.now()>=item.until)syncNotice(item,'Use Connections → Sync decisions to check Telegram.');
       listening.delete(key);
     }
   }
   if(!listening.size)return;
   try{
     const result=await accountAction('telegram','sync',{});
     if(result.applied)await refresh(true);
   }catch{
     for(const item of listening.values())syncNotice(item,'Sync paused. Check your bot in Connections.');
     listening.clear();
   }
 }
}
