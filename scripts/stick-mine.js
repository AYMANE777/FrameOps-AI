// Retained props in world coordinates, shared by all mine performances.
let mineStage;
function buildMine(){
 const root=group(scene),gun=group(root),sample=group(root),pouch=group(root),cover=group(root);
 const random=rng(47),stone=['#394058','#55465a','#625165','#33384c'];
 const boulder=(p,x,y,z,r)=>mesh(p,rock,stone[Math.floor(random()*4)],x,y,z,r,r*.83,r*.79);
 plank(root,'#493745',0,-.14,0,12,.14,14);
 for(let i=0;i<9;i++){
   for(let j=0;j<7;j++)boulder(root,-4+i,j*.8,-8,.87);
   timber(root,0,.005,1-i,.84,.038,.104,i);
 }
 for(const d of [-1,1]){
   plank(root,'#85929f',d*.52,.07,-3,.038,.047,4.5);
   for(let i=0;i<4;i++){
     const z=-1.55-i*2;
     timber(root,d*1.39,1.65,z,.126,1.7,.163,i).rotation.z=-d*.044;
     timber(root,d*1.14,2.96,z,.096,.52,.14,i).rotation.z=d*.76;
     timber(root,0,3.34,z,1.8,.154,.169,i);
     if(d===1)lantern(root,-1.01,2.77,z+.21,.72);
   }
   for(let j=0;j<54;j++)boulder(root,d*(2.13+random()*.39),j%6*.74,-Math.floor(j/6),.88);
 }
 for(let i=0;i<60;i++)boulder(root,random()*4-2,.025,1-random()*4,.03+random()*.104);
 const seam=group(root,1.54,1.48,.27);
 boulder(seam,.21,0,-.12,.53);
 const ore=(p,x,y,z,r)=>mesh(p,rock,'#ffcf43',x,y,z,r,r*.68,r*.85,true);
 const flecks=Array.from({length:47},()=>ore(seam,random()*.52-.24,random()*.52-.26,.24+random()*.095,.013+.032*random()));
 boulder(sample,0,0,0,.233);
 for(let i=0;i<20;i++)ore(sample,random()*.28-.14,random()*.19-.09,.144,.013+random()*.026);
 const ledge=group(root),rubble=group(root);
 for(let j=0;j<5;j++){
   boulder(ledge,.51+.065*sin(j*2),j*.46,-.014,.386);
   boulder(ledge,.81,j*.49,.132,.35);
 }
 boulder(ledge,.275,1.35,.23,.33);
 boulder(rubble,0,.12,.43,.266);
 const spark=glow(sample,0,.06,.213,.64);
 const stock=plank(gun,'#a95728',-.29,0,0,.24,.083,.067);
 stock.rotation.z=.12;
 plank(gun,brass,-.52,-.03,0,.023,.107,.075);
 plank(gun,'#506075',0,0,0,.147,.079,.079);
 loop(gun,brass,-.035,-.096,.036,.062);
 for(const d of [-1,1]){
   disc(gun,'#283249',.526,.043,d*.045,.047,.404).rotation.z=pi/2;
   disc(gun,brass,.897,.043,d*.045,.052,.019).rotation.z=pi/2;
 }
 plank(gun,'#b35f26',.357,-.035,0,.196,.052,.092);
 const flash=glow(gun,1.01,.055,.018,1);
 oval(pouch,'#bc652e',0,.103,0,.124,.145,.098);
 disc(pouch,brass,0,0,0,.071,.034);
 const chips=Array.from({length:88},()=>({m:ore(root,0,0,0,.013+.025*random()),
    phase:random(),dx:random(),dy:random(),dz:random()}));
 crate(cover,0,0,0);cover.position.set(.16,0,.77);cover.scale.set(2.05,1.43,1);
 return {root,ledge,rubble,gun,pouch,sample,cover,flash,spark,flecks,chips};
}

function mineHand(figure,index,target){
 const limb=figure.limbs[index],side=index?1:-1;
 const hand=target.clone().sub(figure.root.position);
 const shoulder=vec(side*figure.wide*.813,figure.body.position.y+.459,.049);
 const elbow=shoulder.clone().lerp(hand,.48);
 elbow.y-=.185;elbow.x+=side*.118;elbow.z+=.136;
 limb.upper(shoulder,elbow);limb.lower(elbow,hand);
 limb.hand.position.copy(hand);limb.elbow.position.copy(elbow);
}

function directMine(s,t,u,v){
 mineStage??=buildMine();
 const {ledge,rubble,gun,pouch,sample,cover,flash,spark,flecks,chips}=mineStage;
 floorGroup.visible=props.visible=bow.visible=false;
 [...particles,...glints].forEach(m=>m.visible=false);
 scene.background=new T.Color('#141326');scene.fog=new T.FogExp2(scene.background,.097);
 fire.position.set(-1.12,2.42,-1.06);fire.intensity=8;
 sun.intensity=1.83;hemi.intensity=1.21;
 const a=cast[0],action=s.motion;
 const loading=action==='load',aim=action==='aim',shoot=action==='fire',hiding=action==='hide';
 const pick=action==='pickUp',react=action==='stare',smile=action==='smile';
 if(!(loading||aim||shoot||hiding||pick||react||smile))throw Error('Unsupported mine action '+action);
 const wide=s.camera==='wide',close=s.camera==='portrait';
 const x=smile?0:react||pick?-.285:wide&&!hiding?-.78:-.43;
 pose(a,s,t,u,x,1,true,null);
 const lift=sm((u-.28)/.57),bend=pick?sin(pi*sm(u/.86))*.37:0;
 a.body.position.y-=bend;
 a.head.rotation.x=pick?.37*(1-lift):react?.27-.2*v:loading?.25:0;
 a.head.rotation.z=react?-.18*sin(pi*u):smile?.11*v:0;
 a.face.draw(react&&u<.21?'intent':smile&&u<.21?'hopeful':s.emotion,false,false,smile?0:react||pick?1.9:1);
 gun.visible=s.prop==='shotgun';pouch.visible=loading;cover.visible=hiding;
 sample.visible=pick||react;
 ledge.visible=react;rubble.visible=pick;
 ledge.position.x=rubble.position.x=x+.74;
 const elapsed=(u-.34)*s.frames/fps;
 const recoil=shoot&&elapsed>0?Math.exp(-elapsed*8):0;
 const blast=shoot&&elapsed>=0?Math.max(0,1-elapsed*6):0;
 flash.visible=blast>0;flash.scale.setScalar(blast*3.34);
 fillLight.position.set(.79,1.54,.82);fillLight.intensity=blast*18+.55;
 const raise=shoot?1:aim?v:0;
 const conceal=hiding?sm((u-.17)/.68):0;
 gun.position.set(x+.365-.19*recoil,1.18+.34*raise+.052*recoil-.74*conceal,.364);
 gun.rotation.z=-.29*(1-raise)+.19*recoil+.29*conceal;
 pouch.position.set(gun.position.x+.045,1.86-.24*sin(pi*u),.396);
 pouch.rotation.z=-.91+.93*sin(pi*u);
 if(gun.visible){
   mineHand(a,0,gun.localToWorld(vec(-.142,-.05,.085)));
   mineHand(a,1,loading?pouch.localToWorld(vec(.092,.08,.057)):gun.localToWorld(vec(.37,-.083,.07)));
 }
 if(sample.visible){
   sample.position.set(x+.74,react?1.41:.45+1.06*lift,.43);
   sample.rotation.y=.38*sin(u*pi);spark.material.opacity=.6+.36*cos(t*9);
   if(pick){
     const grip=sample.position.clone().add(vec(-.082,-.116,.062));
     mineHand(a,1,vec(x+.47,1,.16).lerp(grip,sm(u/.28)));
   }
 }
 const impact=elapsed-.082;
 flecks.forEach((m,i)=>m.visible=shoot&&impact>i*.004);
 chips.forEach(({m,phase,dx,dy,dz})=>{
   m.visible=false;
   if(loading&&u>.13&&u<.8){
     const q=(u*3.5+phase)%1;
     m.visible=true;m.position.copy(pouch.position).lerp(gun.position,q*q);
     m.position.x+=(dx-.5)*.074;m.position.z+=dz*.09;
   }else if(shoot&&impact>=0){
     const k=impact-phase*.115;
     m.visible=k>=0&&k<.68;
     m.position.set(1.32-k*(.36+dx*2.34),1.5+k*(dy*4-1)-5*k*k,.48+k*(dz-.4)*2);
   }
 });
 const radius=smile?4.14-.28*v:react?5.24-.38*v:pick?6.12-.86*lift:
    hiding?(wide?7.68:6.88):wide?8.96:6.39-.22*v;
 const cx=smile?0:react||pick?-.041:wide&&!hiding?.19:0;
 const cy=smile?2.04:react?1.906:pick?1.35+.34*lift:1.42;
 const angle=wide?.03:close?.041:-.17+.22*v;
 camera.position.set(cx+radius*sin(angle),cy+.32,radius*cos(angle));
 camera.lookAt(cx,cy,0);expose(radius,close);
 const face=a.head.getWorldPosition(vec());
 important=[-1,1].flatMap(d=>[-1,1].map(h=>face.clone().add(vec(.536*d,.54*h,.405))));
 if(shoot)important.push(vec(1.54,1.48,.48));
 if(sample.visible)important.push(sample.position.clone());
 if(gun.visible)important.push(gun.localToWorld(vec(.93,.04,0)));
}
