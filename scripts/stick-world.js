// Kit v4. Perspective sets and articulated ink figures share the same world space.
import {gaitPose,GAITS,sm} from './motion-stick.js';
const plan=window.plan, night=plan.style==='noir', old=plan.style==='heritage';
const amber='#ffd277', brass='#d59239', dark='#282034', paper='#fff2cf';
const floorGroup=group(scene), props=group(scene);
const hemi=new T.HemisphereLight(0xffefdb,0x68516b,1.7);
const sun=new T.DirectionalLight(0xffd39b,2.5);
sun.position.set(-4,7,4);sun.castShadow=true;sun.shadow.mapSize.set(1536,1536);
Object.assign(sun.shadow.camera,{left:-6,right:6,top:6,bottom:-6});sun.shadow.camera.updateProjectionMatrix();
sun.shadow.normalBias=.012;
const edge=new T.DirectionalLight(0x7bdcff,2);edge.position.set(2,4,-5);
const fire=new T.PointLight(0xffac4e,7,6);fire.position.set(-1.7,2.6,-1);
scene.add(sun,hemi,edge,fire);
const plank=(p,c,x,y,z,w,h,d)=>mesh(p,box,c,x,y,z,w,h,d);
const disc=(p,c,x,y,z,r,h)=>mesh(p,tube,c,x,y,z,r,h,r);
const loop=(p,c,x,y,z,r)=>mesh(p,ring,c,x,y,z,r,r,r);
function rod(parent,color,width){
  const m=mesh(parent,tube,color,0,0,0,width,1,width);
  const up=new T.Vector3(0,1,0);
  return (a,b)=>{
    const v=b.clone().sub(a);m.position.copy(a).lerp(b,.5);m.scale.y=v.length()/2;
    m.quaternion.setFromUnitVectors(up,v.normalize());
  };
}
const vec=(...a)=>new T.Vector3(...a);
function clothTexture(c){
  const cv=document.createElement('canvas');cv.width=512;cv.height=128;
  const ctx=cv.getContext('2d');ctx.fillStyle=c;ctx.fillRect(0,0,512,128);
  for(let i=0;i<360;i++){
    ctx.fillStyle=i%3?'#27101817':'#fff6cd20';
    ctx.fillRect(rnd()*512,rnd()*128,3+rnd()*118,1+rnd()*2);
  }
  const map=new T.CanvasTexture(cv);map.colorSpace=T.SRGBColorSpace;
  return new T.MeshStandardMaterial({map,roughness:.87});
}
const boards=['#955435','#ac704d','#814c3e','#bd8655'].map(clothTexture);
function timber(p,x,y,z,w,h,d,k=0){
  const b=plank(p,wood,x,y,z,w,h,d);b.material=boards[k%4];return b;
}
const haloTex=(()=>{
 const cv=document.createElement('canvas');cv.width=cv.height=128;
 const c=cv.getContext('2d'),g=c.createRadialGradient(64,64,0,64,64,64);
 g.addColorStop(0,'#ffefadcf');g.addColorStop(.28,'#ffbc5044');g.addColorStop(1,'#ff8d2200');
 c.fillStyle=g;c.fillRect(0,0,128,128);return new T.CanvasTexture(cv);
})();
function glow(p,x,y,z,r){
 const s=new T.Sprite(new T.SpriteMaterial({map:haloTex,transparent:true,depthWrite:false,blending:T.AdditiveBlending}));
 s.position.set(x,y,z);s.scale.set(r,r,1);p.add(s);return s;
}
function lantern(parent,x,y,z,size){
 const p=group(parent,x,y,z);p.scale.setScalar(size);
 mesh(p,tube,amber,0,0,0,.142,.196,.142,true);
 for(const sign of [-1,1]){
   disc(p,dark,0,.2*sign,0,.181,.038);
   disc(p,brass,sign*.137,0,.046,.013,.21);
 }
 mesh(p,cone,brass,0,.269,0,.185,.064,.185);
 loop(p,dark,0,.36,0,.073);glow(p,0,0,.16,1.39);
}
function crate(p,x,z,k){
 const g=group(p,x,.35,z);g.rotation.y=k*.19;
 for(let i=0;i<4;i++)timber(g,0,i*.166-.25,0,.392,.081,.334,i);
 for(const s of [-1,1])plank(g,wood,s*.31,0,.34,.045,.365,.026);
 timber(g,0,0,.374,.46,.042,.02).rotation.z=.67;
}
function cottage(p,x,z,h,k){
 const wall=['#b66951','#dec08b','#739b9c','#915044'][k%4];
 plank(p,wall,x,h/2,z,1.1,h/2,.91);
 if(old||k%2)mesh(p,cone,wood,x,h+.5,z,1.59,.85,1.59);
 else plank(p,dark,x,h,z,1.19,.089,1.01);
 for(let j=0;j<Math.floor(h/.98);j++){
  for(const a of [-.55,.55]){
   plank(p,wood,x+a,.69+j,z+.95,.26,.34,.036);
   mesh(p,box,amber,x+a,.69+j,z+.99,.206,.273,.032,true);
   plank(p,wood,x+a,.69+j,z+1.03,.024,.28,.023);
  }
 }
}
const seaWaves=[],boats=[];
let currentSet,towerLight;
function environment(s){
 const terrain=s.geometry?.terrain;
 const which=s.set==='sculpt'&&['harbor','library','lab'].includes(terrain)?terrain:s.set;
 const inside=['workshop','library','lab','observatory'].includes(which);
 const blue=s.light==='night'||(night&&s.light!=='dawn');
 scene.background=new T.Color(inside?'#5d4239':blue?'#203760':s.light==='dawn'?'#ffac78':'#97d1e8');
 scene.fog=new T.FogExp2(scene.background,inside?.045:.06);
 sun.intensity=blue?1.5:2.35;hemi.intensity=blue?1.14:1.7;
 fire.intensity=inside?11:4;
 if(!blue&&terrain==='martian')scene.background=new T.Color('#f2ac80');
 if(!blue&&terrain==='orchard')scene.background=new T.Color('#a2d9dc');
 scene.fog.color.copy(scene.background);
 const palette=s.geometry?.palette?.map(c=>colors[c]);
 const setKey=s.geometry?terrain+JSON.stringify([s.geometry.building,palette]):which;
 if(setKey===currentSet)return;
 floorGroup.clear();seaWaves.length=0;boats.length=0;currentSet=setKey;
 const g=floorGroup;
 if(terrain==='martian'||terrain==='orchard'){
   landscape(g,terrain,rng(seed));
   return;
 }
 if(inside||which==='harbor'){
  for(let j=0;j<26;j++){
   const z=5.88-j*.337;
   timber(g,0,-.068,z,6,.065,.165,j);
   for(const sign of [-1,1])disc(g,wood,sign*1.49,.002,z,.018,.002);
  }
 }else plank(g,which==='forest'?'#6c884d':which==='desert'?'#e7b268':'#b58466',0,-.12,0,25,.12,22);
 if(which==='observatory'){
  // Open dome with a lunar view, meridian ribs and a brass refractor on a tripod.
  mesh(g,box,'#101e44',0,4,-9,14,7,.12,true);
  for(let i=0;i<124;i++){
    const r=.009+rnd()*.022;
    mesh(g,ball,i%3?white:amber,rnd()*14-7,rnd()*8,-8.52,r,r,r,true);
  }
  const moon=group(g,-1.62,3.54,-6.92);
  mesh(moon,ball,'#ffe5ae',0,0,0,.73,.73,.73,true);
  glow(moon,0,0,.66,3.26);
  for(let i=0;i<13;i++){
    const x=rnd()-.5,y=rnd()-.5,r=.025+rnd()*.104;
    mesh(moon,ball,'#dec796',x,y,Math.sqrt(.5329-x*x-y*y),r,r,.021,true);
  }
  for(let j=-4;j<=4;j++){
    const rib=group(g,j*1.65,0,-3.74);
    rib.rotation.z=j*.068;
    plank(rib,dark,0,2.4,0,.047,3.7,.062);
    plank(rib,brass,0,1.02,0,.11,.059,.104);
  }
  for(let j=0;j<5;j++)timber(g,0,.115+j*.206,-3.34,7,.099,.13,j);
  for(const angle of [0,2.094,4.189]){
   rod(g,wood,.058)(vec(1.25,1.74,-1.45),vec(1.25+.68*cos(angle),.012,-1.45+.68*sin(angle)));
  }
  const scope=group(g,1.25,1.94,-1.45);scope.rotation.z=-.86;
  disc(scope,brass,0,0,0,.162,.943);
  for(const y of [-.92,-.6,.49,.86])disc(scope,ink,0,y,0,.182,.039);
  disc(scope,ink,0,-1,0,.074,.145);
  disc(scope,brass,0,.932,0,.231,.096);
  disc(scope,aqua,0,1.038,0,.209,.015);
  crate(g,-1.53,-1.14,1);lantern(g,-1.47,.97,-1.12,.72);
 }else if(inside){
  if(which==='lab'){
   plank(g,palette?.[0]??'#9dcacc',0,3,-3,6,3,.12);
   for(let j=1;j<12;j++)plank(g,'#71969a',0,j*.5,-2.875,6,.009,.006);
  }else for(let j=0;j<22;j++)timber(g,0,.15+j*.295,-3,6,.144,.12,j);
  for(let i=-2;i<=2;i++)plank(g,wood,i*2.1,2.8,-2.8,.092,2.8,.128);
  plank(g,dark,.42,2.46,-2.74,1.01,1.14,.12);
  for(let i=0;i<3;i++)for(let j=0;j<3;j++)
   plank(g,['#598ca9','#508aa7','#39688c'][j],-.18+i*.6,1.77+j*.68,-2.59,.273,.315,.055);
  for(let r=0;r<3;r++){
   timber(g,-1.49,1+r*.78,-2.41,.93,.065,.27,r);
   for(let i=0;i<9;i++){
    const x=-2.27+i*.19,h=.115+rnd()*.187;
    const color=['#13858b','#923434','#d59e53','#254665'][Math.floor(rnd()*4)];
    if(which==='lab'){
      oval(g,color,x,1.19+r*.78,-2.28,.09,.112,.09);
      disc(g,white,x,1.32+r*.78,-2.28,.042,.071);
    }else{
      plank(g,color,x,1.07+r*.78+h,-2.27,.086,h,.138);
      plank(g,brass,x,1.1+r*.78+h,-2.124,.081,.02,.01);
    }
   }
  }
  timber(g,1.71,.92,-1.5,1.34,.086,.42);
  if(palette){
    const [base,accent,trim=dark]=palette;
    plank(g,trim,1.71,.46,-1.5,1.09,.46,.39);
    for(let i=0;i<4;i++){
      const x=.90+i*.54;
      plank(g,i%2?base:accent,x,.45,-1.095,.255,.39,.025);
      plank(g,trim,x,.74,-1.055,.09,.018,.02);
    }
    plank(g,trim,1.71,.95,-1.062,1.34,.048,.019);
    for(let i=0;i<3;i++)plank(g,trim,-1.49,1+i*.78,-2.125,.93,.044,.018);
  }
  for(const x of [.55,2.89])plank(g,wood,x,.45,-1.5,.087,.45,.287);
  for(let k=0;k<4;k++)plank(g,k%2?wood:paper,1.43,1.07+.127*k,-1.41,.328,.06,.212).rotation.y=k*.24;
  lantern(g,-1.7,2.7,-1,1.05);
  disc(g,dark,-1.7,4,-1,.018,.94);
  if(which==='lab'){
   // Reagent vessels sit on the rear bench, clear of the actor's grip.
   plank(g,'#d4e7e7',1.71,1.02,-1.5,1.35,.027,.43);
   ['#009eab','#db6364','#659444'].forEach((color,i)=>{
    const x=.84+i*.54,r=.18+i*.027;
    oval(g,color,x,1.047+r,-1.5,r,r,r);
    disc(g,'#dbfaf9',x,1.047+2*r+.12,-1.5,.067,.16);
    disc(g,color,x,1.047+2*r+.28,-1.5,.09,.024);
   });
  }
  if(which==='library'){
   for(let i=0;i<9;i++){
     const h=.37+rnd()*.21;
     plank(g,[wood,'#186349','#913948'][i%3],.79+i*.192,.96+h,-1.45,.09,h,.182);
     plank(g,brass,.79+i*.192,.98+h,-1.25,.076,.013,.012);
   }
  }
  if(which==='workshop')for(let i=0;i<3;i++)loop(g,brass,1.69+i*.34,2.71-i*.41,-2.24,.29);
 }else if(which==='harbor'){
  plank(g,'#176582',0,-.34,-7,24,.21,6);
  for(let i=0;i<60;i++)seaWaves.push(plank(g,'#76bbbd',rnd()*15-7.5,-.114,-2.7-rnd()*7,.07+rnd()*.46,.016,.021));
  for(const sign of [-1,1]){
   for(const z of [-2,-.85,1]){
    disc(g,wood,sign*1.81,.38,z,.135,.63);
    for(let j=0;j<3;j++)disc(g,'#c39a6d',sign*1.81,.82-j*.059,z,.144,.023);
   }
   for(let j=0;j<2;j++)rod(g,'#daad78',.031)(vec(sign*1.81,.81,1-j*1.5),vec(sign*1.81,.81,-.5-j*1.5));
  }
  for(let k=0;k<3;k++){
   const boat=group(g,0,0,-3.55-k*.76);
   oval(boat,wood,0,.087,0,.62,.19,.249);
   disc(boat,dark,0,.78,0,.028,.73);
   const sail=new T.BufferGeometry();
   sail.setAttribute('position',new T.Float32BufferAttribute([.04,.37,0, .49,.37,0, .04,1.42,0],3));
   boat.add(new T.Mesh(sail,new T.MeshBasicMaterial({color:k===1?amber:paper,side:T.DoubleSide})));
   lantern(boat,-.21,.45,0,.5);boats.push(boat);
  }
  const tower=group(g,1.49,0,-6);
  for(let i=0;i<5;i++)disc(tower,i%2?'#b63e35':paper,0,.42+i*.79,0,.68-i*.058,.4);
  disc(tower,dark,0,4.01,0,.689,.095);
  towerLight=group(tower);lantern(towerLight,0,4.49,0,1.94);
  for(let i=0;i<11;i++)mesh(g,rock,'#3b4959',1.56+sin(i)*1.62,0,-6+cos(i),.67,.54,.77);
  for(let i=0;i<3;i++)cottage(g,-1.8-i*2.3,-9,1.5+i*.38,i);
  crate(g,-1.42,-1.4,2);lantern(g,-1.49,.97,-1.4,.75);
 }else if(which==='sculpt'){
  const layout=s.geometry?rng(seed):rnd;
  for(let j=-3;j<=3;j++){
    const g=group(floorGroup,j*2.84,0,-5-layout()*3);
    g.scale.y=.8+layout()*.88;
    sculpture(g,'building',1.26,1.26,s.geometry);
  }
 }else if(which==='forest'){
  for(let i=0;i<48;i++){
   const x=rnd()*16-8,z=-1.94-rnd()*11;
   disc(g,wood,x,1.64,z,.12,1.65);
   for(let j=0;j<3;j++)mesh(g,cone,j%2?'#36765c':'#214e48',x,2+j*.86,z,1.17-.21*j,1.48,1.17-.21*j);
  }
 }else if(which==='desert'){
  for(let i=0;i<8;i++)mesh(g,rock,'#d2904c',rnd()*18-9,0,-7-rnd()*6,3,rnd()*3,3);
  for(const sign of [-1,1])for(let k=0;k<6;k++){
    const h=2.6+2.9*rnd(),x=sign*(2.62+rnd()*1.71),z=-1.88-k*1.64;
    for(let j=0;j<6;j++)mesh(g,rock,['#9f4632','#ca6441','#db8257'][j%3],x,h*(j+.5)/6,z,
      1.53-j*.086,h*.16,1.83);
  }
 }else{
  for(let k=-4;k<=4;k++)cottage(g,k*2.36,-5-rnd(),(which==='street'?4:2)+rnd()*2,k+4);
  for(let i=-2;i<=2;i++){
    disc(g,wood,i*2.3,1.27,-2.87,.054,1.27);
    lantern(g,i*2.3,2.78,-2.87,.92);
  }
  crate(g,1.48,-1.2,-1);crate(g,-1.93,-2,1);
 }
}


// One working fishing vessel. The signal is parented to its wheelhouse.
let offshore;
function fishingGround(){
 const stage=group(scene),boat=group(stage),waves=[];
 plank(stage,'#164968',0,-.24,0,32,.23,32);
 for(let i=0;i<240;i++){
   waves.push(oval(stage,i%4?'#2a7186':'#639eab',rnd()*16-8,0,rnd()*18-12,.06+rnd()*.36,.012,.024));
 }
 mesh(stage,ball,'#ffeac2',-2.5,3.8,-14,.79,.79,.79,true);
 glow(stage,-2.5,3.8,-13.05,5);
 oval(boat,'#ac3828',0,.1,0,1.27,.34,.48);
 oval(boat,'#152139',0,.225,0,1.31,.286,.49);
 oval(boat,paper,0,.355,0,1.27,.096,.477);
 plank(boat,wood,0,.42,0,1.046,.045,.35);
 plank(boat,'#ebae56',.42,.744,0,.365,.3,.312);
 for(let i=-1;i<=1;i++)plank(boat,'#16364a',.42+.222*i,.85,.317,.092,.113,.017);
 plank(boat,'#16364a',.79,.85,0,.02,.113,.25);
 plank(boat,dark,.42,1.067,0,.44,.041,.38);
 disc(boat,dark,.16,1.19,-.13,.069,.14);
 disc(boat,brass,-.14,1,0,.031,.71);
 const cable=(a,b)=>rod(boat,paper,.009)(a,b);
 cable(vec(-.14,1.69,0),vec(1.1,.44,0));
 rod(boat,wood,.034)(vec(-.14,.89,0),vec(-1.18,1.43,0));
 cable(vec(-.14,1.69,0),vec(-1.18,1.43,0));
 cable(vec(-1.18,1.43,0),vec(-1.18,1.19,0));
 // Suspended net, floats and deck life ring
 for(let i=0;i<9;i++){
   const a=i*pi*2/9;
   const rim=vec(-1.18+.215*cos(a),.71,.215*sin(a));
   cable(vec(-1.18,1.19,0),rim);cable(rim,vec(-1.18,.49,0));
   oval(boat,amber,rim.x,rim.y,rim.z,.032,.032,.032);
 }
 oval(boat,'#348487',-1.18,.691,0,.188,.18,.188);
 loop(boat,'#ff5629',.42,.556,.41,.124);
 for(let i=0;i<3;i++)oval(boat,brass,-.35-i*.195,.535,.21,.089,.089,.089);
 const lamp=group(boat,.59,1.23,.18);
 disc(lamp,dark,0,-.08,0,.101,.054);
 oval(lamp,'#dc8839',0,.043,0,.082,.105,.082);
 const flare=glow(lamp,0,.04,.148,1),beam=glow(lamp,0,.04,.15,1);
 const core=mesh(lamp,ball,white,0,.04,.085,.108,.109,.108,true);
 const bounce=new T.PointLight(0xffda81,0,5);bounce.position.set(0,.1,.31);lamp.add(bounce);
 const streaks=Array.from({length:17},(_,i)=>mesh(stage,ball,amber,0,.023,.7+i*.105,.17,.014,.026,true));
 return {stage,boat,waves,lamp,flare,beam,core,bounce,streaks};
}
