// Procedural story stage. One retained rig per cast member, one environment at a time.
import * as T from './lib/three.module.js';
import {rng} from './paint.js';
const {actors,shots,seed,fps}=window.plan;
const renderer=new T.WebGLRenderer({canvas:document.querySelector('#c'),antialias:true,preserveDrawingBuffer:true});
renderer.setSize(1080,1920,false);
renderer.shadowMap.enabled=true;
renderer.shadowMap.type=T.PCFSoftShadowMap;
const scene=new T.Scene(), camera=new T.PerspectiveCamera(38,9/16,.05,120);
const pi=Math.PI, sin=Math.sin, cos=Math.cos, white='#fff5de',ink='#191b38',gold='#ffc040';
const group=(p,x=0,y=0,z=0)=>{const g=new T.Group();p.add(g);g.position.set(x,y,z);return g};
const ball=new T.SphereGeometry(1,24,16), box=new T.BoxGeometry(2,2,2);
const cone=new T.ConeGeometry(1,2,10), rock=new T.DodecahedronGeometry(1,0);
const materials=new Map();
function mesh(p,geo,col,x,y,z,a,b=a,c=a,glow=false){
  const key=col+':'+glow;
  if(!materials.has(key)) materials.set(key,glow?new T.MeshBasicMaterial({color:col}):
    new T.MeshStandardMaterial({color:col,roughness:.68,flatShading:geo===rock}));
  const m=new T.Mesh(geo,materials.get(key));
  m.position.set(x,y,z);m.scale.set(a,b,c);m.castShadow=!glow;m.receiveShadow=true;p.add(m);return m;
}
const oval=(p,...args)=>mesh(p,ball,...args);
function rig(a){
  const root=group(scene), body=group(root,0,.87), head=group(body,0,.59), limbs=[];
  const bot=a.species==='robot', bird=['penguin','owl'].includes(a.species), hue=a.color;
  const width=a.shape==='oval'?.84:a.shape==='square'?1.09:1;
  body.scale.x=width;
  if(a.species==='fox'||a.species==='cat'){
    const tail=group(body,.26,-.16,-.34);
    const fox=a.species==='fox';
    oval(tail,hue,.4,.12,-.23,fox?.22:.08,.58,.14).rotation.z=-.86;
    oval(tail,white,.75,.43,-.23,fox?.145:.085,.18,.12).rotation.z=-.86;
  }
  mesh(body,bot?box:ball,hue,0,0,0,.49,.65,.44);
  oval(body,white,0,-.04,.25,.39,.51,.25);
  mesh(head,bot?box:ball,hue,0,.1,0,.66,.58,.55);
  if(a.seed%2===0){
    const crest=group(head,0,.59,.045);
    for(const k of [-1,1])oval(crest,hue,k*.06,.03,0,.078,.135,.068).rotation.z=-k*.37;
  }
  if(bot){
    mesh(head,box,ink,0,.1,.54,.56,.38,.06);
    mesh(head,box,ink,0,.82,0,.025,.18,.025);
    oval(head,a.accent,0,.99,0,.105);
  } else oval(head,white,0,-.01,.255,.56,.43,.34);
  const eyes=[];
  for(const side of [-1,1]){
    if(!bird&&!bot){
      const rabbit=a.species==='rabbit', bear=a.species==='bear';
      const ear=group(head,.39*side,.49,0);ear.rotation.z=-side*.24;
      for(const j of [0,1])mesh(ear,rabbit||bear?ball:cone,j?'#ff978d':hue,0,rabbit?.47:.17,j?.11:0,
        j?.125:.23,(rabbit?.64:bear?.22:.34)*(j?.72:1),j?.07:.17);
    }
    if(a.species==='owl')oval(head,a.accent,.234*side,.105,.51,.213,.23,.062);
    if(bot)mesh(head,box,a.accent,.71*side,.05,0,.08,.19,.2);
    const eye=group(head,.236*side,.115,.574);
    eyes.push(eye);
    mesh(eye,ball,bot?'#76fff9':ink,0,0,0,.086,.137,.06,bot);
    oval(eye,white,-.02,.056,.05,.029);
    oval(head,'#ff9487',.37*side,-.055,.495,.085,.044,.042);
    const arm=group(body,.47*side,.22,0),foot=group(root,.24*side,.15,.075);
    oval(arm,hue,0,-.295,0,.146,.395,.164);
    oval(arm,bot?a.accent: white,0,-.60,0,.15,.16,.15);
    oval(foot,bird?gold:ink,0,0,.072,.196,.133,.288);
    limbs.push({arm,foot,side});
  }
  if(bird)oval(head,gold,0,-.056,.63,.127,.084,.144);
  else if(!bot)oval(head,ink,0,-.055,.607,.091,.058,.05);
  else mesh(head,box,'#82fff8',0,-.116,.61,.108,.016,.01,true);
  oval(body,a.accent,0,.358,0,.56,.126,.492);
  const scarf=group(body,-.4,.35,-.21);
  mesh(scarf,box,a.accent,-.34,0,0,.4,.084,.048);
  return {root,body,head,limbs,eyes,scarf};
}
const rigs=actors.map(rig);
const palettes={
 snow:['#abcdec','#f1faff','#7397cc'],moon:['#908aba','#d7cffb','#665098'],
 forest:['#69aa63','#41765a','#174749'],desert:['#f5ab65','#ef7746','#99425d'],
 reef:['#65bdbd','#ff766c','#376b93'],city:['#727994','#56577b','#32305a']
};
const skies={day:['#4794ee','#ffedd2'],sunrise:['#7060c4','#ffbf78'],sunset:['#482583','#ff8060'],night:['#080e39','#6957a4']};
const sky=new T.Mesh(new T.SphereGeometry(80,40,24),new T.ShaderMaterial({
 side:T.BackSide,uniforms:{topC:{value:new T.Color()},bottomC:{value:new T.Color()}},
 vertexShader:'varying vec3 v; void main(){v=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
 fragmentShader:`varying vec3 v;uniform vec3 topC,bottomC;void main(){
 gl_FragColor=vec4(mix(bottomC,topC,smoothstep(-.16,.38,normalize(v).y)),1.);
 #include <colorspace_fragment>
 }`}));
scene.add(sky);
const fill=new T.HemisphereLight(0xfffaff,0x9b94ec,1.72),sun=new T.DirectionalLight(0xffe4bc,2.25);
sun.position.set(5,8,4);sun.castShadow=true;sun.shadow.mapSize.set(1024,1024);
Object.assign(sun.shadow.camera,{left:-6,right:6,top:6,bottom:-6,near:.1,far:30});
sun.shadow.normalBias=.025;
const rim=new T.DirectionalLight(0x94ffff,2.15);rim.position.set(-3,4,-5);scene.add(fill,sun,rim);
const land=group(scene), particles=group(scene);
function landscape(s){
  land.clear();particles.clear();
  const w=s.world, [ground,hi,lo]=palettes[w], night=s.light==='night';
  const r=rng(seed+w.charCodeAt(0)*913+w.length);
  const [top,bottom]=w==='reef'?['#0172a6','#36bfc8']:skies[s.light];
  sky.material.uniforms.topC.value.set(top);sky.material.uniforms.bottomC.value.set(bottom);
  scene.fog=new T.FogExp2(bottom,w==='reef'?.066:.035);
  sun.intensity=night?1.2:2.35;
  sun.color.set(night?'#adbaff':'#ffe6bf');
  mesh(land,box,ground,0,-.21,0,50,.2,50);
  for(let i=0;i<38;i++){
    const x=(r()-.5)*70,z=-11-r()*17,h=2+r()*7;
    mesh(land,cone,i%2?lo:hi,x,0,z,5,h,5);
    if(w==='snow')mesh(land,cone,white,x,h*.77,z,1.18,h*.24,1.18);
  }
  for(let i=0;i<58;i++){
    const x=(r()-.5)*30,z=-2-r()*13,h=.48+r()*1.45;
    const g=group(land,x,0,z);g.scale.setScalar(h);
    if(w==='snow'||w==='forest'){
      mesh(g,box,'#6a453e',0,.6,0,.1,.7,.1);
      for(let j=0;j<3;j++)mesh(g,cone,w==='snow'&&j===2?white:['#184b52','#206965','#43a26d'][j],
        0,1+j*.61,0,.89-j*.14,1,.89-j*.14);
    }else if(w==='city'){
      mesh(g,box,lo,0,2,0,.68,2,.62);
      for(let j=0;j<5;j++)for(const k of [-1,1])mesh(g,box,r()<.5?gold:'#95ffff',k*.29,.5+j*.75,.63,.13,.2,.01,true);
    }else if(w==='reef'||w==='desert'){
      for(let j=-1;j<=1;j++)oval(g,w==='reef'?(i%2?hi:'#fdbe54'):'#339372',j*.26,.42,0,.12,.35+r()*.6,.12).rotation.z=-j*.38;
    }else mesh(g,rock,i%2?hi:lo,0,.22,0,.65,.32+r(),.67);
  }
  for(let i=0;i<90;i++){
    const x=(r()-.5)*20,z=(r()-.68)*12;
    if(Math.abs(x)<2.4&&Math.abs(z)<1.9)continue;
    mesh(land,rock,i%2?hi:lo,x,.015,z,.07+r()*.2,.04+r()*.11,.13);
  }
  if(w!=='reef')mesh(land,ball,night?'#fff5c4':'#ffe6a1',4,6,-18,2.1,2.1,2.1,true);
  for(let i=0;i<120;i++)mesh(particles,ball,white,(r()-.5)*24,r()*12,-r()*18,.014+r()*.024,.026,.024,true);
}
const prop=group(scene),halo=new T.PointLight(0xffb53f,4,5);
scene.add(halo);
const star=new T.Shape();
for(let i=0;i<10;i++){
 const a=pi/2+i*pi/5,r=i%2?.19:.4;
 star[i?'lineTo':'moveTo'](r*cos(a),r*sin(a));
}
star.closePath();
const starMesh=new T.ExtrudeGeometry(star,{depth:.09,bevelThickness:.03,bevelSize:.03,bevelSegments:3});
function makeProp(type){
 prop.clear();
 if(type==='star')mesh(prop,starMesh,'#ffdf52',0,0,0,1,1,1,true);
 else if(type==='heart'){
  for(const k of [-1,1])oval(prop,'#ff355a',k*.1,0,0,.155,.29,.12).rotation.z=-k*.55;
 }else if(type==='lantern'){
  mesh(prop,box,gold,0,0,0,.18,.25,.16,true);
  for(const k of [-1,1])mesh(prop,box,ink,0,.27*k,0,.21,.04,.19);
 }else if(type==='seed'){
  oval(prop,'#99cd43',0,0,0,.18,.24,.18);
  oval(prop,'#379550',.1,.23,0,.18,.06,.09).rotation.z=.5;
 }else mesh(prop,type==='crystal'?rock:ball,'#74ffff',0,0,0,.24,type==='crystal'?.44:.24,.24,true);
}
let active;
const smooth=x=>{x=Math.max(0,Math.min(1,x));return x*x*(3-2*x)};
window.renderFrame=f=>{
 let i=0,n=f;
 while(n>=shots[i].frames)n-=shots[i++].frames;
 const s=shots[i],u=n/Math.max(1,s.frames-1),v=smooth(u),t=f/fps;
 if(active!==s){
  if(active?.world!==s.world||active?.light!==s.light)landscape(s);
  if(active?.prop!==s.prop)makeProp(s.prop);
  active=s;
 }
 const a=s.action, dual=s.cast.length===2, moving=['walk','run','swim'].includes(a);
 const dx=moving?(v-1)*1.4:0,phase=t*(a==='run'?13:7);
 const reach=['lift','reach','release'].includes(a),lift=a==='release'?1-v:a==='lift'?smooth((u-.18)*1.4):0;
 const jumping=a==='jump'?Math.abs(sin(u*2*pi)):0,dance=a==='dance';
 const flight=a==='release'?v:0;
 prop.position.set((dual?0:.43),.48+lift*1.21+flight*3.3+.04*sin(4*t),.55);
 rigs.forEach(({root,body,head,eyes,limbs,scarf},idx)=>{
  const j=s.cast.indexOf(idx);
  root.visible=j!==-1;
  if(!root.visible)return;
  const sign=dual?j*2-1:-1,offset=actors[idx].seed%12;
  root.position.set(dx+sign*(dual?.84:.39),jumping*.95+(a==='swim'?.56+.23*sin(4*t):0),j*.09);
  root.rotation.y=moving?.47:sign*-.4+.11*sin(2*t+offset);
  body.position.y=.87+(moving?.082*Math.abs(sin(phase)):.024*sin(3*t+offset));
  body.rotation.z=dance?.32*sin(6*t):.04*sin(3*t+offset);
  head.rotation.y=a==='search'?.85*sin(4*t):.19*sin(2*t+offset);
  head.rotation.x=.14-.46*lift-(a==='release'?.52*v:0);
  head.rotation.z=.08*sin(3*t+offset);
  scarf.rotation.z=.16*sin(8*t)+.11;
  for(const e of eyes)e.scale.y=.08+.92*Math.min(1,Math.abs(sin(t*1.34+offset))*19);
  root.updateMatrixWorld(true);
  for(const {arm,foot,side} of limbs){
    arm.scale.y=1;
    const stride=side*sin(phase);
    arm.rotation.x=reach?-.98-1.48*lift:a==='swim'?-phase:moving?.8*stride:-.18;
    arm.rotation.z=side*(dance?1.6+.75*sin(t*6):jumping*1.5+.22+.12*sin(phase));
    if(reach&&side===-sign){
      const hand=prop.position.clone();
      hand.x+=sign*.2;
      const target=body.worldToLocal(hand).sub(arm.position);
      const weight=a==='release'?1-smooth(u*4):a==='lift'?smooth(u*6):.85*sin(pi*u);
      arm.quaternion.slerp(new T.Quaternion().setFromUnitVectors(new T.Vector3(0,-1,0),target.clone().normalize()),weight);
      arm.scale.y=1+weight*(target.length()/.61-1);
    }
    foot.position.z=.07+(moving?.24*stride:0);
    foot.position.y=.15+(moving||dance?.21*Math.max(0,side*cos(phase)):0);
  }
 });

 prop.rotation.set(.15*sin(t),.51*sin(t*2),.2*sin(3*t)+flight*2*pi);
 halo.position.copy(prop.position);halo.position.z+=.22;
 halo.intensity=2.1+.63*sin(t*5)+flight*4;
 particles.rotation.y=.04*t;
 particles.position.y=.25*sin(t);
 if(s.world==='snow'){
   particles.children.forEach((m,k)=>{m.position.y=12-((k*3.714+t*.68)%12)});
 }
 const angle={orbit:-.74+1.48*v,track:.36-.55*v,portrait:.3,low:-.27}[s.camera]??.13*sin(t);
 let radius={push:9-3.1*v,pull:5.8+4*v,portrait:4.9,crane:7.2,track:7,low:7.5,orbit:7.6}[s.camera];
 if(dual)radius=Math.max(radius,8.75);
 else radius=Math.max(5.85,radius*.83);
 if(s.camera==='push')radius+=1.7*(1-v);
 if(s.camera==='pull')radius+=1.6*v;
 if(s.camera==='portrait')radius-=.46*v;
 const height={low:.37,crane:6-4.6*v,portrait:1.72}[s.camera]??(2.25+.45*sin(u*pi));
 const target=1.03+flight*1.42+jumping*.45+(a==='swim'?.58:0)+(s.camera==='portrait'?.28:0);
 camera.position.set(dx+sin(angle)*radius,height+flight,radius*cos(angle));
 camera.lookAt(dx,target,0);
 renderer.render(scene,camera);
};
window.ready=true;
