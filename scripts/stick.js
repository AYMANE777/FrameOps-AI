// Rounded ink silhouettes, facial acting and joint targets in world coordinates.
const inkLine='#231724';
const figures=new Map();
// A shared ease drives facial features, posture and the unoccupied hand.
function expressionWeights(track,blend){
 const weight=(...names)=>(names.includes(track.start)?1-blend:0)+(names.includes(track.end)?blend:0);
 return {fear:weight('scared'),shock:weight('surprised','scared','alarm'),
   anger:weight('angry'),happy:weight('happy','laughing','joy'),
   laugh:weight('laughing'),sad:weight('sad'),focus:weight('focus')};
}
function faceTexture(){
 const c=document.createElement('canvas');c.width=c.height=384;
 const ctx=c.getContext('2d'),map=new T.CanvasTexture(c);map.colorSpace=T.SRGBColorSpace;
 let previous='';
 function draw(emotion,blink,talk,gaze,w=null){
   const key=[emotion,blink,talk,gaze,...(w?Object.values(w):[])].join('/');
   if(key===previous)return;
   previous=key;map.needsUpdate=true;
   ctx.clearRect(0,0,384,384);ctx.lineCap='round';ctx.strokeStyle=inkLine;
   function line(x,y,a,b,u,v,w=10){
    ctx.lineWidth=w;ctx.beginPath();ctx.moveTo(x,y);ctx.quadraticCurveTo(a,b,u,v);ctx.stroke();
   }
   function egg(x,y,a,b,color){
    ctx.fillStyle=color;ctx.beginPath();ctx.ellipse(x,y,a,b,0,0,2*pi);ctx.fill();
   }
   if(w){
     const {anger,fear,shock,happy,laugh,sad,focus}=w;
     const tilt=-29*anger+26*fear-19*(shock-fear)+18*sad-13*focus;
     const open=blink?0:1-happy;
     for(const d of [-1,1]){
       const x=192+d*66;
       egg(x+d*35,230,27,12,'#f3b19485');
       if(open*shock>.02){
         egg(x,176,42*shock,47*shock*open,inkLine);
         egg(x,176,36*shock,41*shock*open,'white');
       }
       if(open>.05){
         egg(x+gaze*8,177,15-5*fear,open*(26-11*anger-4*shock),inkLine);
         egg(x+gaze*8-4,177-11*open,5*open,7*open,'white');
       }
       if(open<.98)line(x-24,184,x,184-38*happy,x+24,184,11*(1-open));
       line(x-d*31,113-tilt,x,94-32*shock,x+d*27,106+tilt,13);
     }
     const gap=15*(shock-fear)+laugh*(talk?38:25);
     const y=252+16*(fear+anger);
     if(gap>0)egg(192,254,20+24*laugh,gap,inkLine);
     if(laugh>.05)egg(192,254+gap*.55,22*laugh,8*laugh,'#f58277');
     const width=42*(1-shock+fear-laugh);
     if(width>1)line(192-width,y,192,242+69*happy-30*sad-34*fear-8*anger,192+width,y,10);
     return;
   }
   const laugh=emotion==='laughing', angry=emotion==='angry', fear=emotion==='scared';
   const happy=laugh||['happy','joy'].includes(emotion),shock=fear||['surprised','alarm'].includes(emotion),sad=emotion==='sad';
   for(const d of [-1,1]){
    const x=192+d*66,dy=angry?-29:fear?26:emotion==='neutral'?0:['hopeful','intent'].includes(emotion)?1:shock?(gaze>1?12:-19):sad?18:happy?0:-13;
    egg(x+d*35,230,27,12,'#f3b19485');
    if(blink||happy)line(x-24,184,x,happy?146:184,x+24,184,11);
    else{
     if(shock){egg(x,174,42,47,inkLine);egg(x,174,36,41,'white')}
     egg(x+gaze*8,177,fear?10:15,angry?15:shock?22:26,inkLine);
     egg(x+gaze*8-4,166,5,7,'white');
    }
    line(x-d*31,113-dy,x,shock?62:94,x+d*27,106+dy,13);
   }
   if(laugh){
     egg(192,255,44,talk?38:25,inkLine);
     egg(192,talk?276:268,22,8,'#f58277');
   }else if(angry||fear)line(149,268,192,fear?208:234,235,268,13);
   else if(talk||shock)egg(192,254,shock?20:31,talk?24:15,inkLine);
   else line(150,252,192,happy?311:emotion==='hopeful'?278:sad?212:242,234,252,10);
 }
 return {map,draw};
}
function actor(a,index){
 const k=a.seed+'-'+a.role;
 if(figures.has(k))return figures.get(k);
 const root=group(scene),body=group(root),head=group(body,0,.97);
 const tone=['#138482','#c04d35','#394879','#9d4266','#457346','#b07826'][a.seed%6];
 const wide=.30+(a.seed%5)*.019, high=.43+(a.seed%4)*.026;
 const pale=new T.MeshBasicMaterial({color:'#fff6dd'});
 const put=(p,c,x,y,z,w,h,d)=>oval(p,c,x,y,z,w,h,d);
 put(body,inkLine,0,.3,0,wide+.026,.479,.268);
 put(body,tone,0,.3,.028,wide,.455,.259);
 for(const d of [-1,1]){
  plank(body,old?paper:amber,d*.09,.596,.221,.096,.049,.025).rotation.z=d*.54;
 }
 for(let i=0;i<3;i++)put(body,brass,0,.366-i*.146,.294,.032,.032,.022);
 put(head,inkLine,0,.04,0,.529,high+.031,.361);
 put(head,white,0,.04,.044,.499,high,.348).material=pale;
 const face=faceTexture();
 const portrait=new T.Mesh(new T.PlaneGeometry(1,.97),new T.MeshBasicMaterial({map:face.map,transparent:true,depthWrite:false}));
 portrait.position.set(0,.024,.402);head.add(portrait);
 const hat=group(head,0,high-.017);
 if(a.geometry?.costume&&a.geometry.costume!=='custom'){
   outfit(a.geometry.costume,head,body,hat,tone);
 }else if(a.geometry){
   const uniform=group(body,0,.3,.17);
   uniform.scale.set(.35,.39,.16);
   sculpture(uniform,'body',0,1,a.geometry);
   const crown=group(hat,0,.075,0);
   crown.scale.set(.49,.21,.32);
   sculpture(crown,'head',0,1,a.geometry);
 }else if(a.role==='captain'){
   disc(hat,inkLine,0,.04,0,.55,.045);disc(hat,dark,0,.14,0,.455,.118);
   disc(hat,brass,0,.089,0,.46,.026);put(hat,amber,0,.186,.452,.083,.083,.039);
 }else if(a.role==='scholar'){
   for(let j=-2;j<=2;j++)put(hat,inkLine,j*.155,.023+cos(j)*.081,0,.149,.158,.24);
   for(const d of [-1,1])loop(head,inkLine,.166*d,.074,.418,.117);
   plank(head,inkLine,0,.075,.424,.055,.012,.012);
 }else if(a.role==='artisan'){
   disc(hat,tone,0,.038,0,.475,.079);put(hat,tone,0,.136,0,.423,.174,.354);
   plank(body,wood,0,.188,.276,.224,.251,.014);
 }else if(a.role==='merchant'){
   disc(hat,inkLine,0,.019,0,.61,.052);disc(hat,inkLine,0,.211,0,.383,.208);
   disc(hat,tone,0,.12,0,.394,.046);
 }else{
   for(let i=-2;i<=2;i++)put(hat,a.seed%2?wood:inkLine,i*.16,cos(i)*.095,.015,.151,.159,.294);
   disc(body,'#d64f32',0,.637,0,.276,.071);
 }
 const limbs=[-1,1].map(d=>({
   upper:rod(root,inkLine,.039),lower:rod(root,inkLine,.039),
   thigh:rod(root,inkLine,.043),calf:rod(root,inkLine,.041),
   hand:put(root,inkLine,0,0,0,.073,.082,.063),shoe:put(root,inkLine,0,0,0,.12,.046,.086),
   knee:put(root,inkLine,0,0,0,.044,.045,.044),elbow:put(root,inkLine,0,0,0,.044,.044,.044)
 }));
 const shadow=put(root,'#261322',0,.009,0,.451,.008,.182);
 shadow.material=new T.MeshBasicMaterial({color:0x37182a,transparent:true,opacity:.24});
 const stool=group(root,0,0,-.1);
 disc(stool,wood,0,.481,0,.366,.071);
 for(const d of [-1,1])disc(stool,wood,d*.255,.22,0,.041,.23);
 const figure={root,head,body,limbs,face,wide,stool,blink:a.seed%37};
 figures.set(k,figure);return figure;
}
function item(kind,geometry){
 props.clear();
 const p=group(props);
 if(kind==='strings'){
   const fiddle=group(p,-.26,0,0);
   for(const side of [-1,1]){
     oval(fiddle,wood,side*.129,0,0,.177,.175,.079);
     oval(fiddle,'#cd6336',side*.129,0,.022,.159,.162,.072);
     oval(fiddle,inkLine,0,side*.094,.091,.056,.014,.008);
   }
   plank(fiddle,dark,.337,0,.082,.31,.039,.023);
   oval(fiddle,wood,.638,0,.087,.071,.065,.054);
   for(let j=-1;j<2;j++)plank(fiddle,white,.195,.012*j,.111,.419,.003,.004);
 }
 if(geometry?.item&&geometry.item!=='custom'){
   instrument(p,geometry.item);
 }else if(kind==='sculpt'){
   sculpture(p,'object',.14,.215,geometry);
   if(geometry){
     // Anchor disconnected miniature components to the palm through a shared hub.
     const hub=vec(0,.14,0);
     rod(p,inkLine,.022)(vec(0,0,0),hub);
     for(const part of geometry.object){
       const end=vec(part.x,part.y,part.z).multiplyScalar(.215).add(hub);
       if(end.distanceTo(hub)>.01)rod(p,colors[part.color],.024)(hub,end);
     }
   }
 }
 if(kind==='lamp')lantern(p,0,-.24,0,.72);
 if(kind==='letter'||kind==='book'){
   plank(p,kind==='letter'?paper:'#ac4034',0,.102,0,.26,.185,.04);
   for(let i=-1;i<=1;i++)plank(p,kind==='letter'?wood:gold,0,.124-i*.063,.045,.16,.008,.006);
   if(kind==='letter')putSeal(p);
 }
 function putSeal(p){oval(p,'#b22b31',.113,.024,.062,.046,.047,.021)}
 if(['dial','coin','gear'].includes(kind)){
   const disk=disc(p,brass,0,.153,0,.184,.041);disk.rotation.x=pi/2;
   loop(p,amber,0,.153,.04,.16);
   if(kind==='dial'){
    disc(p,paper,0,.153,.053,.146,.012).rotation.x=pi/2;
    plank(p,inkLine,0,.21,.074,.011,.065,.011);plank(p,inkLine,.04,.156,.074,.056,.009,.012);
   }else for(let j=0;j<8;j++)plank(p,gold,.164*sin(j*pi/4),.153+.164*cos(j*pi/4),.034,.024,.024,.023);
 }
 if(kind==='glass'){
   const glass=oval(p,'#75dedf',0,.25,0,.171,.171,.018);
   glass.material=new T.MeshBasicMaterial({color:0x72f6ff,transparent:true,opacity:.46});
   plank(p,white,-.052,.31,.03,.043,.009,.008).rotation.z=.74;
 }
 if(kind==='glass'||kind==='key'){
  loop(p,brass,0,.25,0,kind==='glass'?.182:.081);disc(p,brass,0,.045,0,.029,.17);
  if(kind==='key')plank(p,brass,.05,-.105,0,.047,.027,.02);
 }
 if(kind==='scope'){
   const lens=group(p,0,.048);lens.rotation.z=-.62;
   disc(lens,brass,0,0,0,.063,.32);
   disc(lens,dark,0,.31,0,.09,.042);
   disc(lens,dark,0,-.31,0,.035,.043);
 }
 if(kind==='flask'){
   oval(p,'#32c6bc',0,-.062,0,.151,.158,.151);disc(p,'#b7e7e1',0,.102,0,.057,.11);
   disc(p,wood,0,.213,0,.064,.052);
 }
 if(kind==='bread')oval(p,'#ce8232',0,.084,0,.29,.126,.128);
}
function pose(a,s,t,u,x,dir,main,grip){
 const {limbs,body,head,root,face,wide,stool}=a;
 const tr=s.cast?.[main?0:1]?.track;
 const blend=sm(u/.26),weights=tr?expressionWeights(tr,blend):null;
 const intensity=tr?blend:0,look=main&&s.motion==='look';
 const walk=main&&['walk','run'].includes(s.motion);
 const running=s.motion==='run',g=running?GAITS.run:GAITS.walk;
 const phase=(u*(running?4:2))%1;
 const gait=gaitPose({stance:.11,torsoProfile:[0,0,0,0,.22]},g,phase,g.v0,1,1);
 const sit=main&&s.motion==='sit',react=s.motion==='react',wave=sin(pi*u);
 root.visible=true;root.position.set(x,0,main?0:-.13);
 stool.visible=sit;
 const base=(sit?.71:1.034)+(walk?gait.bob:.016*sin(t*2.8));
 body.position.y=base;body.rotation.z=walk?-gait.lean:dir*(react?.12*wave:.026*sin(t*3));
 head.rotation.z=.058*sin(t*2.7)+dir*(s.motion==='inspect'?-.17*wave:.018);
 head.rotation.y=dir*(.08+.145*wave);
 if(tr){
   body.rotation.z+=dir*(.155*weights.shock-.125*weights.anger)+weights.fear*.025*sin(49*t);
   body.position.y+=.062*weights.laugh*Math.abs(sin(12*t));
   if(look||s.motion==='reach')head.rotation.z-=dir*.19*intensity;
 }
 face.draw(s.emotion,(t+a.blink)%3.46<.134,(weights?.laugh>0||main&&s.motion==='point')&&sin(t*14)>.1,look?dir*2:dir,weights);
 for(let i=0;i<2;i++){
   const l=limbs[i],d=i?1:-1,step=gait.feet[i];
   const foot=vec(walk?step.x:d*(sit?.309:.194),.055+(walk?step.y:0),.018);
   const hip=vec(d*.154,base-.031,0);
   const knee=hip.clone().lerp(foot,.49);knee.x+=walk?.13*step.y:d*.028;knee.z+=sit?.413:walk?.105:.016;
   l.thigh(hip,knee);l.calf(knee,foot);l.shoe.position.copy(foot);l.knee.position.copy(knee);
   const shoulder=vec(d*wide*.813,base+.459,.049);
   const hand=vec(d*(wide+.153),base-.113,.1);
   if(walk){const h=gait.arms[i?'R':'L'].h;hand.set(shoulder.x+h[0],shoulder.y-h[1],.196)}
   if(react){hand.y+=.83*wave;hand.x+=d*.24*wave}
   if(s.motion==='point'&&d===dir){hand.y=base+.54+.21*wave;hand.x=d*.916}
   if(weights){
     const {anger,fear}=weights;
     hand.multiplyScalar(1-anger-fear)
         .addScaledVector(vec(d*.39,base+.18,.25),anger)
         .addScaledVector(vec(d*.32,base+.67,.39),fear);
   }
   if(main&&s.motion==='gesture'&&d===dir)hand.lerp(vec(d*(.73+.12*sin(5*pi*u)),base+.96,.27),sm(u/.24)*sm((1-u)/.24));
   if(grip&&d===dir)hand.lerp(grip.clone().sub(root.position),s.motion==='reach'?sm(u/.7):1);
   if(!grip&&s.motion==='give'&&d===dir)hand.lerp(vec(d*.735,1.32,.38),sin(pi*u));
   const elbow=shoulder.clone().lerp(hand,.49);elbow.x+=d*.133;elbow.y-=.106;elbow.z+=.064;
   l.upper(shoulder,elbow);l.lower(elbow,hand);l.elbow.position.copy(elbow);l.hand.position.copy(hand);
 }
}
const glints=[-1,1].map(d=>glow(scene,d,.9,-1.99,1.5));
let active,cast=[],important=[],particles=[];
const rest=group(scene);
disc(rest,wood,0,.54,0,.073,.54);
disc(rest,brass,0,1.08,0,.37,.045);
disc(rest,wood,0,.05,0,.26,.05);
const bow=group(scene);
plank(bow,wood,0,0,0,.014,.463,.014);
plank(bow,white,.041,0,0,.005,.447,.005);
const fillLight=new T.PointLight(0xffb347,0,2.4);scene.add(fillLight);
for(let j=0;j<45;j++)particles.push(mesh(scene,ball,'#ffdc91',rnd()*7-3.5,rnd()*5,-rnd()*3,.009,.009,.009,true));
window.renderFrame=f=>{
 let i=0,n=f;
 while(n>=shots[i].frames)n-=shots[i++].frames;
 const s=shots[i];
 const cuePhase=(start=0)=>plan.preview?.52:Math.max(0,n-start)/Math.max(1,s.frames-1-start);
 const u=cuePhase(s.sync?.action),cameraPhase=cuePhase(s.sync?.camera),v=sm(cameraPhase),t=f/fps;
 if(active!==s){
   rest.visible=false;
   figures.forEach(a=>a.root.visible=false);
   if(clockStage)clockStage.root.visible=s.prop==='clock';
   if(s.set!=='mine'){environment(s);item(s.prop,s.geometry)}
   if(s.prop==='clock')initClock();
   cast=s.cast.map(actor);active=s;
 }
 if(s.prop==='clock'){directClock(s,t,u,v);return}
 if(mineStage)mineStage.root.visible=s.set==='mine';
 if(s.set==='mine'){
   directMine(s,t,u,v);return;
 }
 if(towerLight)towerLight.visible=!s.blackout;
 glints.forEach((sprite,k)=>{
   sprite.visible=s.effect!=='none';
   const split=s.effect==='split';
   const rise=sm((u-.1)/.65);
   sprite.position.set((split?.66:-1.45)+(k-.5)*rise*.74,split?2.25:1.24,-1.94);
   sprite.material.opacity=split?.82:.16+.84*Math.pow(cos(u*2*pi),8);
   sprite.scale.setScalar(split?1.38:.77);
 });
 boats.forEach((boat,k)=>{
    boat.visible=s.motion==='sail';
    boat.position.x=-2.1+1.28*k+v*.7;
    boat.position.y=.116+.066*sin(t*3+k);
    boat.rotation.z=.09*cos(t*2+k);
 });
 if(offshore)offshore.stage.visible=false;
 floorGroup.visible=true;
 if(s.prop==='fishingBoat'||['readyLamp','liftLamp','holdLamp'].includes(s.motion)){
   bow.visible=false;
   particles.forEach(a=>a.visible=false);
   props.visible=s.prop==='lamp';
   if(props.visible)directLamp(s,t,u,v);
   else directBoat(s,t,u,v,n);
   return;
 }
 particles.forEach(a=>a.visible=true);
 const dual=cast.length>1,walk=['walk','run'].includes(s.motion);
 const gait=s.motion==='run'?GAITS.run:GAITS.walk;
 const stride=2*gait.S0/gait.c*(s.motion==='run'?4:2);
 const x=s.motion==='sail'?.81:(dual?-.747:s.prop==='none'?0:-.21)+(walk?(u-.5)*stride:0);
 const grip=vec(x+(s.geometry ? .78 : .62),1.32+.052*sin(t*3),.34);
 const contact=s.cast[0]?.track?.contact;
 rest.visible=s.motion==='look'||s.motion==='reach';
 if(rest.visible){
   grip.y=1.21;
   rest.position.set(grip.x,0,grip.z);
 }
 if(s.motion==='raise')grip.y+=(s.prop==="glass"?.32:.69)*sm((u-.18)/.43);
 if(s.motion==='inspect')grip.y+=.47*sin(pi*u);
 if(s.motion==='sit')grip.y-=.31;
 if(s.motion==='give'&&dual)grip.x=-.22+.44*sm((u-.29)/.44);
 const handoff=s.motion==='give'&&dual&&u>.52;
 if(s.prop==='strings')grip.set(x+.436,1.477+.11*sin(u*pi),.469);
 bow.visible=s.motion==='play';
 if(s.geometry?.item==='gyro')props.getObjectByName('rotor').rotation.y=t*3;
 props.position.copy(grip);props.rotation.z=.071*sin(t*3.1);
 props.visible=s.prop!=='none';
 fillLight.position.copy(grip);fillLight.position.z+=.22;fillLight.intensity=s.prop==='lamp'?1.28+.14*sin(t*7):0;
 pose(cast[0],s,t,u,x,1,true,props.visible&&!handoff&&contact!=='none'?grip:null);
 if(bow.visible){
   const arm=cast[0].limbs[0];
   const hand=vec(-.057,1.297+.188*sin(t*6),.66);
   const elbow=vec(-.426,1.12,.276);
   arm.upper(vec(-.22,1.48,.049),elbow);arm.lower(elbow,hand);
   arm.hand.position.copy(hand);arm.elbow.position.copy(elbow);
   bow.position.copy(hand).add(vec(x+.129,.312,0));bow.rotation.z=-.38;
 }
 if(dual)pose(cast[1],s,t,u,walk?x+1.48:.747,-1,walk,handoff?grip:null);
 seaWaves.forEach((a,j)=>a.position.y=-.113+.018*sin(j+t*2));
 particles.forEach((a,j)=>{a.position.y=(j*.21+t*.081)%5});
 const close=!dual&&['portrait','detail'].includes(s.camera),wide=s.camera==='wide';
 const radius=s.motion==="sail"?10.74-v:dual?9.56-.62*v:close?5.25-.38*v:wide?9.54-1.42*v:7.74-.91*v;
 const angle=({orbit:-.39+.78*v,reveal:.42-.62*v,track:-.18+.29*v,crane:.22,detail:-.13}[s.camera]??.098*sin(pi*cameraPhase));
 const cx=s.motion==="sail"?-.09:x+(dual?.747:props.visible?.223:0);
 camera.position.set(cx+radius*sin(angle),s.camera==='crane'?4.57-2.5*v:1.86+.26*sin(pi*cameraPhase),radius*cos(angle));
 camera.lookAt(cx,close?1.69:s.motion==='sit'?1.24:1.36,0);
 expose(radius,close);
 important=cast.map(a=>a.head.getWorldPosition(new T.Vector3()));
 if(props.visible){
   important.push(grip);
   const holder=handoff?cast[1].limbs[0]:cast[0].limbs[1];
   if(contact!=='none'&&(contact!=='touch'||u>=.7)&&holder.hand.getWorldPosition(new T.Vector3()).distanceTo(grip)>.01)
     throw Error('Prop grip detached');
 }
 for(const figure of cast)for(const leg of figure.limbs){
   if(leg.shoe.position.y<.045)throw Error('Foot below floor');
 }
};
const checkCamera=cameraGuard();
window.auditFrame=frame=>{
 if(!plan.preview)checkCamera(active,frame,camera.quaternion);
 for(const world of important){
   const v=world.clone().project(camera);
   if(!Number.isFinite(v.x+v.y+v.z)||Math.abs(v.x)>.998||Math.abs(v.y)>.997||Math.abs(v.z)>1)
     throw Error('Action outside camera bounds');
 }
};
window.ready=true;


function directLamp(s,t,u,v){
 const ready=s.motion==='readyLamp',lift=s.motion==='liftLamp';
 const start=ready?sm(u*2.6):1,high=ready?0:lift?sm(u*1.19):1;
 const grip=vec(.14+.354*start-.13*high,1.02+.42*start+1.47*high+.02*sin(t*4),.31);
 if(s.geometry?.item==='gyro')props.getObjectByName('rotor').rotation.y=t*3;
 props.position.copy(grip);props.rotation.z=.21*sin(t*6)*Math.exp(-1.3*t)+.08*sin(pi*high);
 pose(cast[0],s,t,u,-.39,1,true,grip);
 cast[0].head.rotation.x=.18*(1-high)-.105*high;
 fillLight.position.copy(grip);fillLight.position.z+=.16;fillLight.intensity=1.25+high;
 if(cast[0].limbs[1].hand.getWorldPosition(vec()).distanceTo(grip)>.01)throw Error('Lamp detached');
 const angle=({portrait:.07,track:-.24+.35*v,detail:.33-.24*v,wide:-.47,crane:-.18})[s.camera];
 const r=ready?5.35-.39*v:lift?1.83+.38*v:6.8+1.3*v;
 const target=lift?vec(grip.x-.064,grip.y-.175-.27*sin(pi*high),grip.z):vec(ready?-.074:0,ready?1.56:1.55,0);
 camera.position.copy(target).add(vec(r*sin(angle),s.camera==='crane'?2-v:lift?.14:-.32,r*cos(angle)));
 camera.lookAt(target);
 expose(r,ready||lift);
 important=[grip,grip.clone().add(vec(0,-.39,0))];
 if(!lift)important.push(cast[0].head.getWorldPosition(vec()));
}

function directBoat(s,t,u,v,n){
 offshore??=fishingGround();
 const {stage,boat,lamp,flare,beam,core,bounce,waves,streaks}=offshore;
 stage.visible=true;floorGroup.visible=false;fillLight.intensity=fire.intensity=0;
 const reply=s.motion==='replyFlash';
 boat.position.set(reply?.3+.14*u:-.6+.9*u,.054+.053*sin(t*3),0);
 boat.rotation.z=.062*cos(t*3);
 waves.forEach((w,i)=>{w.position.y=.008+.025*sin(i+t*3);w.position.x+=.002});
 // Place the reply near the center of the shot.
 const power=reply?Math.max(0,1-Math.abs(u-.45)*s.frames/fps*4):0;
 core.visible=power>0;core.position.set(.13*sin(.5),.043,.134);bounce.intensity=power*24;
 flare.scale.setScalar(3.9*power);beam.scale.set(7*power,.49*power,1);
 const beacon=lamp.getWorldPosition(vec());
 streaks.forEach((w,i)=>{
   w.visible=power>0;w.position.x=beacon.x+.092*sin(t*8+i);w.scale.x=power*(.17+.12*sin(i*4+t));
 });
 const a=({reveal:-.12+.24*v,wide:.06,orbit:.71-.52*v,detail:.3})[s.camera];
 const r=reply?4.45-.69*v:11.7-4*v;
 const x=reply?.73:0;
 camera.position.set(x+r*sin(a),reply?1.57:2.63-v,r*cos(a));
 camera.lookAt(x,reply?.941:.84,0);
 expose(r,reply);
 important=[beacon];
}
