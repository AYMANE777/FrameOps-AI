// Half court. Passes interpolate between the moving hands of each team.
scene.background=new T.Color('#293761');
scene.add(new T.HemisphereLight(0xffffff,0xffc397,1.94));
const sun=new T.DirectionalLight(0xfff2de,2.3);
sun.position.set(3,8,4);sun.castShadow=true;sun.shadow.normalBias=.024;
sun.shadow.mapSize.set(1024,1024);scene.add(sun);
for(let i=-14;i<=14;i++)brick(scene,i%2?'#d59151':'#e49e59',0,-.06,i*.43,9,.06,.212);
for(let i=0;i<5;i++)brick(scene,i%2?'#374c79':'#293761',0,.32*i,-4-i*.49,12,.23,.285);
for(let i=0;i<68;i++){
  const y=i%4;
  oval(scene,[ink,'#467a94',white,'#cc6644'][i%4],(i%17-8)*.55,.61+y*.32,-4-y*.49,.153,.208,.14);
}
brick(scene,ink,0,1.65,-3.4,.08,1.65,.08);
brick(scene,white,0,3,-3.2,1.07,.62,.068);
brick(scene,'#d05437',0,2.91,-3.11,.46,.31,.02);
brick(scene,white,0,2.91,-3.08,.415,.274,.015);
hoop(scene,'#ff451e',0,2.62,-2.75,.324).rotation.x=pi/2;
hoop(scene,white,0,.014,0,1.67,1.67,.012).rotation.x=pi/2;
function player(i){
  const ape=i===4,dark='#222235',jersey=ape?dark:i<2?white:'#15172b';
  const root=group(scene),skinTone=ape?'#696375':['#aa573b','#e5966a','#904730','#e1a47b'][i];
  const limbs=[];
  oval(root,jersey,0,.89,0,ape?.4:.27,.42,.25);
  oval(root,ape?dark:skinTone,0,1.47,0,.286,.306,.27);
  if(ape){
    oval(root,skinTone,0,1.41,.181,.241,.217,.125);
    oval(root,'#433f51',0,1.34,.286,.16,.115,.082);
    oval(root,skinTone,0,.95,.199,.28,.27,.09);
  }else{
    oval(root,hair,0,1.666,-.03,.299,.151,.284);
    cyl(root,i<2?'#3a69aa':'#c6374d',0,.652,0,.25,.047,.229);
  }
  for(const side of [-1,1]){
    oval(root,ink,side*.1,1.488,ape?.303:.259,.033,.048,.02);
    const leg=group(root,side*.14,.65),arm=group(root,side*.254,1.13);
    cyl(leg,jersey,0,-.25,0,.099,.267,.106);
    oval(leg,ape?dark:white,0,-.563,.048,.115,.092,.19);
    oval(arm,ape?dark:skinTone,0,-.274,0,ape?.154:.088,.326,.106);
    const hand=oval(arm,skinTone,0,-.543,0,.106);
    limbs.push({side,arm,leg,hand});
  }
  return {root,limbs};
}
const team=Array.from({length:5},(_,i)=>player(i));
const balls=[0,1].map(()=>{
  const g=group(scene);
  oval(g,'#f4701c',0,0,0,.163);
  for(let i=0;i<3;i++)hoop(g,wood,0,0,0,.151,.151,.062).rotation.y=i*pi/3;
  return g;
});
window.renderFrame=f=>{
  let i=0,n=f;
  while(n>=shots[i].frames)n-=shots[i++].frames;
  const shot=shots[i],u=n/shot.frames,t=f/fps,cross=shot.move==='cross';
  team.forEach(({root,limbs},k)=>{
    const ape=k===4,side=k%2?1:-1,beat=ape&&u>.36&&u<.66;
    root.visible=!ape||cross;
    root.position.set(ape?3.6*(Math.min(0,u-.36)+Math.max(0,u-.66))*2:
      side*(1.17+.22*sin(t*2+k)),.042*Math.abs(sin(t*6)),ape?0:k<2?.87:-1.06);
    root.rotation.y=ape?(beat?0:1.2):-side*1.09;
    for(const limb of limbs){
      limb.leg.rotation.x=beat?0:.54*sin(t*7+k)*limb.side;
      limb.arm.rotation.x=ape?(beat?-1.65+.48*sin(t*16)*limb.side:-limb.leg.rotation.x):-1.33+.36*sin(t*4+k);
      limb.arm.rotation.z=beat?-.78*limb.side:.17*limb.side;
    }
  });
  balls.forEach((g,k)=>{
    const a=team[2*k].limbs[0].hand.getWorldPosition(new T.Vector3());
    const b=team[2*k+1].limbs[1].hand.getWorldPosition(new T.Vector3());
    const phase=.5-.5*cos(t*3.14+k*2);
    g.position.lerpVectors(a,b,phase);g.position.y+=.41*sin(pi*phase);g.rotation.z=-t*6;
  });
  camera.position.set(.75*sin(t*.6),shot.camera==='crane'?5:2.68,cross?10.8:11.6-u);
  camera.lookAt(0,1.27,0);renderer.render(scene,camera);
};
window.ready=true;
