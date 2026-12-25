const sky=sea?'#056288':'#ffd5a1';
scene.background=new T.Color(sky);
scene.fog=new T.FogExp2(sky,sea?.085:.055);
scene.add(new T.HemisphereLight(sea?0xb4f7ff:0xfff2de,0x653553,1.67));
const key=new T.DirectionalLight(sea?0xb8faff:0xffdda5,2.55);
key.position.set(4,7,3);key.castShadow=true;key.shadow.normalBias=.018;
key.shadow.mapSize.set(1536,1536);
Object.assign(key.shadow.camera,{left:-5,right:5,top:5,bottom:-5});key.shadow.camera.updateProjectionMatrix();
const rim=new T.DirectionalLight(sea?0x48faff:0xffae64,3.6);
rim.position.set(-3,5,-5);scene.add(key,rim);
brick(scene,sea?'#125471':'#bd7952',0,-.17,0,35,.16,35);

// Articulated character, including separate shoulders, elbows and boots.
const hero=group(scene,-.45),torso=group(hero,0,.74),head=group(torso,0,.95);
const limbs=[];
const cloth=space?'#e2ecff':white, trim=space?'#ff7022':'#39758a';
if(suit==='sculpt'){
  // Anchor arbitrary costume assemblies to a continuous face and spine.
  oval(torso,colors[parts.body[0].color],0,.31,0,.343,.465,.285);
  cyl(torso,trim,0,.054,0,.337,.054,.286);
  sculpture(torso,'body',.35,.365);
  sculpture(head,'head',.145,.405);
  oval(head,skin,0,0,.212,.338,.337,.256);
  for(const side of [-1,1]){
    oval(head,blind?'#afdae8':ink,side*.121,0,.451,.038,blind?.015:.062,.023);
    oval(head,hair,side*.12,.105,.43,.072,.018,.019).rotation.z=.14*side;
  }
  oval(head,hair,0,-.103,.455,.067,.018,.012);
}else{
  oval(torso,cloth,0,.32,0,.39,.49,.31);
  cyl(torso,trim,0,.15,0,.38,.054,.315);
  oval(head,skin,0,0,0,.4,.43,.386);
  for(const side of [-1,1]){
    oval(head,skin,.375*side,0,0,.075,.105,.07);
    oval(head,hair,.145*side,.125,.348,.096,.026,.03).rotation.z=side*.16;
    oval(head,blind?'#b1d5de':ink,.14*side,.035,.36,.046,blind?.017:.071,.032);
    oval(head,'#ed876e',.228*side,-.05,.312,.066,.032,.034);
  }
  oval(head,'#bd604b',0,-.035,.381,.06,.054,.054);
  oval(head,hair,0,-.149,.361,.079,.025,.024);
}
if(space){
  brick(torso,ink,0,.39,-.34,.39,.44,.19);
  for(const side of [-1,1]){
    cyl(torso,trim,side*.375,.4,-.35,.09,.35,.1);
    cyl(head,ink,side*.51,0,0,.185,.085,.185).rotation.z=pi/2;
    cyl(head,aqua,side*.606,0,0,.105,.015,.105,true).rotation.z=pi/2;
  }
  oval(head,cloth,0,.045,-.15,.56,.56,.435);
  hoop(head,ink,0,0,.118,.472);
  hoop(head,white,0,0,.15,.522);
  const glass=new T.Mesh(ball,new T.MeshPhysicalMaterial({color:0x51deff,transparent:true,opacity:.15,roughness:.18}));
  glass.scale.set(.48,.48,.36);glass.position.z=.14;head.add(glass);
  brick(torso,ink,0,.35,.294,.215,.137,.04);
  for(let i=-1;i<=1;i++)brick(torso,i?trim:aqua,i*.113,.35,.341,.04,.06,.012,true);
}else if(suit==='chef'){
  oval(head,hair,0,.22,-.096,.434,.31,.365);
  cyl(head,white,0,.4,0,.41,.15,.41);
  for(let i=0;i<7;i++)oval(head,white,.28*cos(i*2*pi/7),.58,.28*sin(i*2*pi/7),.238,.22,.24);
  oval(head,white,0,.66,0,.29,.2,.29);
  brick(torso,trim,0,.17,.28,.263,.344,.039);
  brick(torso,'#5899a1',0,.09,.327,.16,.1,.01);
  for(const side of [-1,1])brick(torso,trim,side*.174,.52,.24,.045,.158,.046);
  oval(torso,'#b43233',0,.689,.208,.189,.076,.108);
}
for(const side of [-1,1]){
  const leg=group(hero,.182*side,.8),arm=group(torso,.39*side,.55);
  cyl(leg,space?cloth:hair,0,-.33,0,.14,.31,.144);
  oval(leg,ink,0,-.662,.058,.167,.136,.226);
  cyl(arm,suit==='sculpt'?accent:cloth,0,-.16,0,.126,.166,.128);
  cyl(arm,trim,0,-.26,0,.133,.055,.131);
  const elbow=group(arm,0,-.32);
  oval(elbow,cloth,0,-.13,0,.13,.21,.135);
  oval(elbow,space?ink:skin,0,-.354,0,.137,.155,.132);
  limbs.push({arm,elbow,leg,side});
}
// Seeded settlement with depth layers.
const city=group(scene), motes=[], choir=[];
for(let i=0;i<16;i++){
  const x=(i%8-3.5)*2.45,z=-3.2-4*Math.floor(i/8)-rnd()*1.7;
  const g=group(city,x,0,z),h=1.15+rnd()*2.2;
  if(sea){
    const blue=i%2?'#15416b':'#196282';
    cyl(g,blue,0,h,0,.71,h,.71);
    oval(g,'#44a5aa',0,2*h,0,.74,.64,.74);
    mesh(g,cone,gold,0,2*h+.71,0,.16,.51,.16);
    for(let k=0;k<4;k++)cyl(g,aqua,0,2*h-k*.41,0,.727,.032,.727,true);
    if(i%2)hoop(g,'#56c1ce',1.2,1.1,0,1.29,1.95,.91);
  }else if(place==='village'){
    brick(g,i%2?'#e89959':'#ffe2a7',0,h/2,0,1,h/2,1);
    mesh(g,new T.ConeGeometry(1,2,4),i%2?'#853947':'#b94933',0,h+.77,0,1.72,.85,1.72).rotation.y=pi/4;
    brick(g,wood,0,h*.41,1,.241,h*.41,.05);
    for(const side of [-1,1]){
      brick(g,wood,side*.908,h/2,1,.065,h/2,.063);
      brick(g,wood,side*.57,h*.6,1,.215,.295,.06);
      brick(g,'#ffdc77',side*.57,h*.6,1.07,.17,.25,.01,true);
    }
    brick(g,wood,0,h,1,.99,.07,.064);
  }else {
    g.scale.set(.76,h*.52,.84);
    g.rotation.y=.33*(rnd()-.5);
    sculpture(g,'building',1.26,1.26);
  }
}
for(let i=0;i<60;i++){
  const x=(rnd()-.5)*14,z=2-rnd()*10;
  if(Math.abs(x)<1.5&&z>-2)continue;
  if(sea){
    const g=group(scene,x,0,z);
    mesh(g,rock,'#24516c',0,0,0,.43,.21,.31);
    for(let k=-1;k<=1;k++)oval(g,i%2?'#f27080':'#43c8ac',k*.12,.26,0,.065,.19+rnd()*.46,.071).rotation.z=-k*.36;
  }else mesh(scene,rock,i%2?'#d59364':'#e1a374',x,0,z,.34,.043,.22);
}
if(sea){
  for(let i=0;i<70;i++)motes.push(oval(scene,aqua,rnd()*8-4,rnd()*6,rnd()*6-4,.008+rnd()*.014,.021,.018,true));
  for(let i=0;i<3;i++){
    const g=group(city,.45+i*.45,1.55,-1.55-i*.49);
    oval(g,'#34bdc2',0,0,0,.28,.38,.245);
    for(const side of [-1,1]){
      oval(g,ink,side*.102,.032,.216,.063,.086,.034);
      oval(g,aqua,side*.102,.055,.247,.023,.036,.016,true);
      oval(g,'#d072cc',side*.29,.045,0,.08,.216,.07).rotation.z=-side*.8;
    }
    for(let k=-1;k<=1;k++)oval(g,aqua,.1*k,-.382,0,.043,.2,.04);
    choir.push(g);
  }
}
const device=group(scene,.548,1,.36),wheels=[],waves=[];
if(prop==='machine'){
  brick(device,wood,0,-.33,0,.54,.066,.369);
  for(const x of [-.4,.4])for(const z of [-.24,.24])brick(device,wood,x,-.67,z,.057,.33,.057);
  brick(device,'#205269',0,-.027,0,.422,.254,.257);
  for(const side of [-1,1])brick(device,copper,side*.402,0,0,.038,.285,.28);
  for(const x of [-.16,.192]){
    const g=group(device,x,0,.279);wheels.push(g);
    hoop(g,gold,0,0,0,.14);
    for(let k=0;k<8;k++)brick(g,gold,.157*cos(k*pi/4),.157*sin(k*pi/4),0,.034,.038,.035).rotation.z=k*pi/4;
    cyl(g,copper,0,0,0,.062,.042,.062).rotation.x=pi/2;
  }
  cyl(device,copper,0,.254,0,.283,.046,.283);
  oval(device,'#ba74ff',0,.414,0,.22,.232,.22,true);
  for(let i=0;i<3;i++)waves.push(oval(device,'#ffd3f1',0,.7,0,.121,.094,.096,true));
  // Scored loaves on the bakery stall.
  brick(scene,wood,-1.51,.48,-1,.655,.48,.539);
  for(let i=0;i<3;i++){
    const x=-1.92+i*.41;
    oval(scene,'#d9883e',x,1.067,-1,.198,.145,.406);
    for(let j=-1;j<=1;j++)oval(scene,'#ffe396',x,1.2,-1+j*.145,.104,.014,.027);
  }
}else if(prop==='sonar'){
  cyl(device,ink,0,0,0,.286,.11,.286);
  cyl(device,trim,0,.09,0,.302,.034,.302);
  oval(device,aqua,0,.144,0,.192,.074,.192,true);
  for(let i=0;i<4;i++)waves.push(hoop(device,aqua,0,0,0,.22,.22,.018,true));
}else {
  sculpture(device,'object',0,.42);
  if(window.plan.dial){
    cyl(device,white,0,.03,.426,.294,.024,.294).rotation.x=pi/2;
    hoop(device,gold,0,.03,.455,.299);
    for(let k=0;k<12;k++)brick(device,ink,.237*sin(k*pi/6),.03+.237*cos(k*pi/6),.456,.009,.027,.006).rotation.z=-k*pi/6;
    const hand=group(device,0,.03,.469);
    brick(hand,ink,0,.096,0,.013,.109,.012);
    brick(device,ink,.06,.04,.472,.085,.018,.012);
    wheels.push(hand);
  }
}
// A mechanical dream projector shows a miniature shelter before its construction.
const vision=group(device,0,1.23),shelter=group(scene,1.02,0,-1.33);
if(prop==='machine'){
  for(const g of [vision,shelter]){
    for(const side of [-1,1]){
      brick(g,wood,side*.44,.39,0,.06,.39,.35);
      brick(g,copper,side*.31,.91,0,.411,.067,.48).rotation.z=-side*.51;
    }
    brick(g,'#e7a660',0,.4,-.31,.45,.4,.065);
    brick(g,gold,0,.46,-.237,.16,.14,.01,true);
  }
  vision.scale.setScalar(.36);
  shelter.scale.setScalar(1.54);
}
const lamp=new T.PointLight(sea?0x33faff:0xea8dff,1,3);
lamp.position.set(0,.6,.17);device.add(lamp);
window.renderFrame=f=>{
  let i=0,n=f;
  while(n>=shots[i].frames)n-=shots[i++].frames;
  const s=shots[i],u=n/Math.max(1,s.frames-1),v=u*u*(3-2*u),t=f/fps;
  const pulse=sin(t*4),m=s.move;
  const walk=['run','travel'].includes(m),stride=walk?sin(t*(m==='run'?12:7)):0;
  hero.position.x=-.45+(walk?(v-1)*.61:0);
  hero.position.y=sea?.135+.084*sin(t*2):.048*Math.abs(stride)+(m==='jump'?.59*Math.abs(sin(pi*u*3)):0);
  torso.rotation.y=.31+.114*sin(t*2);
  head.rotation.y=.26*sin(t*2.12)+(m==='speak'?-.41:.15);
  head.rotation.z=m==='listen'?-.23:.05*pulse;
  head.rotation.x=(m==='discover'?-.36*v:.12)+.09*sin(t*3);
  for(const {arm,elbow,leg,side} of limbs){
    leg.rotation.x=side*(sea?.35*sin(t*3)+.25:.62*stride);
    arm.rotation.x=-side*.52*stride-.12;arm.rotation.z=side*.17;
    elbow.rotation.x=-.26;
    if(m==='listen'&&side===-1){
      arm.rotation.z=-1.27;arm.rotation.x=-.3;elbow.rotation.z=-2.07;elbow.rotation.x=-.25;
    }else if(side===1&&['operate','build','signal','discover'].includes(m)){
      arm.rotation.z=1.16+.26*pulse;arm.rotation.x=-.85;
      elbow.rotation.x=-.59;elbow.rotation.z=m==='signal'?.76+.43*pulse:-.57;
    }else if(m==='speak'||m==='signal'){
      arm.rotation.z=side*(.84+.39*pulse);elbow.rotation.x=-1.35;
    }else if(sea)arm.rotation.z=side*(.62+.34*sin(t*2));
  }
  if(m==='operate'||m==='build'){
    // Aim the right glove at the controls in the device's coordinate frame.
    const {arm,elbow}=limbs[1];
    const target=torso.worldToLocal(device.localToWorld(new T.Vector3(-.39,.19,.15)));
    arm.quaternion.setFromUnitVectors(new T.Vector3(0,-1,0),target.sub(arm.position).normalize());
    elbow.rotation.set(.22*pulse,0,0);
  }
  key.intensity=s.light==='night'?1.48:2.55;
  scene.background.set(s.light==='night'?(sea?'#052950':'#745886'):sky);
  scene.fog.color.copy(scene.background);
  city.position.y=sea&&m==='discover'?-.85*(1-v):0;
  choir.forEach((g,k)=>{g.position.y=1.78+.32*sin(t*2+k);g.rotation.y=-.48+.2*sin(t+k)});
  motes.forEach((b,k)=>b.position.y=(k*1.453+t*.42)%6);
  if(prop==='sonar')device.position.y=1+.09*sin(3*t);
  wheels.forEach((g,k)=>g.rotation.z=t*(k?1:-1)*2);
  waves.forEach((g,k)=>{
    const phase=(t*.62+k/waves.length)%1;
    g.position.y=(prop==='machine'?.56:.22)+phase*1.13;
    g.scale.setScalar((prop==='machine'?.072: .36)*(.3+sin(pi*phase)));
    if(prop==='machine')g.position.x=.15*sin(t*3+k);
    else {g.rotation.x=pi/2;g.scale.z=.033}
  });
  vision.visible=window.plan.shelter&&prop==='machine'&&i>0&&m!=='build';
  vision.rotation.y=.56*sin(t*2);
  vision.position.y=1.17+.08*pulse;
  shelter.visible=window.plan.shelter&&prop==='machine'&&m==='build';
  shelter.position.y=-1.78*(1-v);
  lamp.intensity=.77+.42*pulse;
  const close=(s.camera==='portrait'||m==='listen')&&m!=='build';
  const angle=({orbit:-.52+v*1.04,track:.37-v*.58,low:-.23,crane:.24}[s.camera]??-.12+.23*v);
  const radius=close?4.3-v*.59:s.camera==='push'?8.1-2*v:s.camera==='pull'?6+v*2:6.95;
  const cx=close?-.26:0;
  camera.position.set(cx+radius*sin(angle),s.camera==='crane'?4.6-2.9*v:s.camera==='low'?.71:1.93+.34*sin(pi*u),radius*cos(angle));
  camera.lookAt(cx,close?1.62:1.28,0);
  renderer.render(scene,camera);
};
window.ready=true;
