// Workshop cutaways share a single hinged clock and articulated operator.
let clockStage;
function initClock(){
 if(clockStage){clockStage.root.visible=true;return}
 const root=group(scene), brassGold='#f4b644', enamel='#15344a';
 const hub=group(root,.45,1.53,.32);
 timber(root,.59,.92,.23,.85,.087,.48,2);
 for(const x of [-.14,1.3])plank(root,wood,x,.45,.24,.075,.46,.19);
 plank(hub,wood,0,-.46,0,.46,.064,.198);
 plank(hub,brassGold,0,-.411,0,.425,.014,.18);
 function coin(p,c,x,y,z,r,h){
   const a=disc(p,c,x,y,z,r,h);a.rotation.x=pi/2;return a;
 }
 coin(hub,wood,0,0,0,.469,.145);
 coin(hub,brassGold,0,0,.144,.457,.016);
 coin(hub,enamel,0,0,.161,.423,.009);
 const hinge=group(hub,.45,0,.23),face=group(hinge,-.45,0,0);
 coin(face,brassGold,0,0,0,.454,.026);
 coin(face,'#fff0c7',0,0,.026,.411,.007);
 const cv=document.createElement('canvas');cv.width=cv.height=512;
 const ctx=cv.getContext('2d');
 ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillStyle=enamel;ctx.font='bold 54px Georgia';
 for(let j=1;j<=12;j++){
   const a=j*pi/6;
   ctx.fillText(String(j),256+198*sin(a),256-198*cos(a));
 }
 const numerals=new T.Mesh(new T.PlaneGeometry(.813,.813),new T.MeshBasicMaterial({map:new T.CanvasTexture(cv),transparent:true,depthWrite:false}));
 face.add(numerals);numerals.position.z=.036;
 for(let j=0;j<60;j++){
   const a=j*pi/30;
   plank(face,enamel,.387*sin(a),.387*cos(a),.038,j%5?.002:.005,j%5?.009:.018,.002).rotation.z=-a;
 }
 const minute=group(face),hour=group(face);
 plank(minute,'#cf3621',0,.148,.058,.014,.212,.008);
 plank(hour,enamel,0,.104,.049,.022,.142,.006);
 coin(face,brassGold,0,0,.071,.039,.012);
 const knob=oval(face,brassGold,-.386,0,.071,.044,.044,.036);
 const key=group(hub,-.506,0,0);
 rod(key,brassGold,.023)(vec(.08,0,0),vec(-.075,0,0));
 plank(key,brassGold,-.07,0,0,.024,.108,.028);
 const handle=oval(key,wood,-.07,.11,0,.032,.036,.038);
 const wheels=[];
 for(const [x,y,r,n,col] of [[-.215,0,.128,16,'#e2ab59'],[0,0,.087,11,'#ff5422'],[.238,0,.151,19,'#ffe09a'],[-.035,.227,.141,18,'#ba8542'],[-.02,-.238,.15,19,'#ce9759']]){
   const w=group(hub,x,y,.183);
   for(let k=0;k<n;k++){
     const a=k*2*pi/n;
     plank(w,col,r*sin(a),r*cos(a),0,.012,.017,.013).rotation.z=-a;
   }
   coin(w,col,0,0,0,r-.008,.012);
   coin(w,enamel,0,0,.013,r*.66,.003);
   for(let k=0;k<3;k++)plank(w,col,0,0,.018,.009,r*.8,.004).rotation.z=k*pi/3;
   coin(w,col,0,0,.02,.029,.01);
   coin(w,dark,0,0,.035,.012,.004);
   wheels.push({w,n});
 }
 clockStage={root,hub,minute,hour,hinge,key,handle,knob,wheels};
}
function directClock(s,t,u,v){
 const {minute,hour,hinge,key,handle,knob,wheels}=clockStage;
 const winding=s.motion==='windClock',opening=s.motion==='openCase',reveal=s.motion==='showGears';
 const reverse=s.motion==='reverseHands';
 props.visible=bow.visible=false;
 floorGroup.visible=true;
 if(mineStage)mineStage.root.visible=false;
 minute.rotation.z=-1.15+Math.floor(t*8)*.16;
 hour.rotation.z=1.02+t*.11;
 key.rotation.x=winding?4*pi*v:0;
 hinge.rotation.y=reveal?2.88:opening?2.88*sm((u-.2)/.65):0;
 wheels.forEach(({w,n},i)=>w.rotation.z=(i===1?-1:1)*t*8/n);
 const contact=winding?handle:opening&&u<.45?knob:null;
 const grip=contact?.getWorldPosition(vec());
 const actor=cast[0];
 const expression=reverse&&u<.4?'focus':s.emotion;
 pose(actor,{...s,emotion:expression},t,u,-.56,1,true,grip);
 actor.head.rotation.z-=.13*sin(pi*u);
 if(grip&&actor.limbs[1].hand.getWorldPosition(vec()).distanceTo(grip)>.012)throw Error('Clock contact lost');
 const close=reverse||reveal;
 const distance=reveal?2.49-.51*v:reverse?3.62-.66*v:winding?5.88-.61*v:5.1-.72*v;
 const cx=close?.45:0, cy=close?1.42:1.43;
 const pan=close?.12-.21*v:-.17+.27*v;
 camera.position.set(cx+distance*sin(pan),cy+.25+.18*sin(pi*u),.615+distance*cos(pan));
 camera.lookAt(cx,cy,.615);
 expose(distance,close);
 important=[vec(.45,1.53,.61)];
 if(!close)important.push(actor.head.getWorldPosition(vec()));
 if(grip)important.push(grip);
}
