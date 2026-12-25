// Reusable grounded scenery and rig attachments. All measurements in stage units.
const cell=new T.CylinderGeometry(1,1,2,6);
const band=new T.TorusGeometry(1,.061,8,48);
function landscape(g,terrain,random){
 const mars=terrain==='martian';
 plank(g,mars?'#c05a32':'#85ac47',0,-.12,0,25,.12,22);
 if(mars){
   mesh(g,ball,'#fff1bd',2.42,4.68,-13,.76,.76,.76,true);
   for(let i=0;i<10;i++){
     const x=i*2.15-10,z=-9-random()*5;
     mesh(g,rock,'#ac4529',x,-.3,z,2.8,.75+random()*2.15,2.2);
   }
   for(const side of [-1,1]){
     const ridge=group(g,side*2.5,0,side<0?-6:-8);
     const h=side<0?3.5:2.3;
     for(let i=0;i<6;i++){
       const w=1.5-i*.13;
       mesh(ridge,rock,['#96381f','#d65c2c','#e88747'][i%3],0,h*(i+.3)/6,0,w,h*.155,w*.86);
     }
   }
   for(let i=0;i<60;i++){
     const x=random()*11-5.5,z=1-random()*8;
     if(Math.abs(x)<.95&&z>-.9)continue;
     const r=.045+random()**3*.33;
     mesh(g,rock,i%2?'#95371e':'#eb8243',x,.24*r,z,r,.68*r,r*.86);
   }
   for(const side of [-1,1]){
     const crater=group(g,side*1.55,.02,-1.9);
     oval(crater,'#8d3925',0,0,0,.58,.01,.49);
     hoop(crater,'#df7847',0,0,0,.57,.57,.38).rotation.x=pi/2;
   }
   return;
 }
 plank(g,'#d2a566',0,-.02,-2,.92,.024,10);
 for(let row=0;row<4;row++)for(const side of [-1,1]){
   const tree=group(g,side*(1.78+.25*random()),0,-1.45-row*2.3);
   tree.scale.setScalar(.94+random()*.22);
   disc(tree,'#6b4023',0,.83,0,.14,.84);
   for(const d of [-1,1])rod(tree,wood,.078)(vec(0,.87,0),vec(d*.56,1.82,.05));
   for(let k=0;k<5;k++){
     const x=(k-2)*.43,y=2.36-.17*Math.abs(k-2);
     mesh(tree,rock,['#397540','#75a932','#94b841','#568b34','#477e33'][k],x,y,0,.77,.79+random()*.31,.78);
   }
   for(let i=0;i<13;i++){
     const x=(random()-.5)*2.18,y=1.54+random()*1.14;
     oval(tree,i%4?'#db381b':'#ffbc28',x,y,.69,.094,.11,.094);
     oval(tree,'#294f1c',x+.04,y+.102,.69,.064,.023,.032).rotation.z=.48;
   }
 }
 for(let i=0;i<75;i++){
   const x=(i%2?1:-1)*(.95+random()*2),z=1-random()*6;
   mesh(g,cone,'#639233',x,.09,z,.07,.14,.07);
   if(i%3===0)oval(g,i%2?white:gold,x,.19,z,.066,.046,.06);
 }
}
function outfit(kind,head,body,hat,tone){
 const eva=kind==='eva';
 oval(body,eva?'#e7ebf3':'#f5c34d',0,.31,.065,.39,.47,.286);
 if(eva){
   hoop(head,'#e4edf5',0,.04,.12,.564,.555,.73);
   hoop(head,'#315273',0,.04,.19,.513,.51,.45);
   for(const d of [-1,1])plank(head,amber,d*.575,.03,0,.059,.128,.12);
   plank(body,'#4b627d',0,.39,-.27,.43,.425,.18);
   plank(body,'#233b60',0,.36,.342,.215,.139,.027);
   for(let i=0;i<3;i++)plank(body,[aqua,'#ff6034',gold][i],(i-1)*.119,.365,.38,.038,.045,.014);
 }else{
   disc(hat,'#eab245',0,.123,0,.433,.157);
   disc(hat,'#664020',0,.06,0,.447,.049);
   disc(hat,'#ffda79',0,.001,0,.66,.039);
   for(const d of [-1,1])rod(head,paper,.015)(vec(.54*d,.45,.1),vec(.46*d,-.44,.12));
   plank(body,'#fff2c3',0,.23,.342,.254,.226,.018);
   for(const d of [-1,1])plank(body,wood,d*.161,.502,.32,.027,.15,.019).rotation.z=d*-.24;
   oval(body,tone,0,.25,.379,.086,.105,.018);
 }
}
function instrument(p,kind){
 const center=group(p,0,.24,0);
 if(kind==='comb'){
   for(let q=-2;q<=2;q++)for(let r=-2;r<=2;r++){
     if(Math.abs(q+r)>2)continue;
     const x=.092*(q+r*.5),y=.0797*r;
     mesh(center,cell,'#ffe076',x,y,0,.053,.048,.053).rotation.x=pi/2;
     mesh(center,cell,(q+r)%2?'#c66b0f':'#e28b0b',x,y,.047,.04,.005,.04).rotation.x=pi/2;
   }
   for(const d of [-1,1]){
     plank(center,wood,0,d*.22,0,.256,.023,.066);
     plank(center,'#8c4824',d*.239,0,0,.015,.22,.062);
   }
 }else{
   disc(p,dark,0,.064,0,.046,.101);
   mesh(center,band,'#183353',0,0,0,.24);
   mesh(center,band,gold,0,0,0,.202).rotation.x=.99;
   const rotor=group(center);
   rotor.name='rotor';
   mesh(rotor,band,'#1fc6c0',0,0,0,.168).rotation.y=.8;
   disc(rotor,'#294366',0,0,0,.016,.216);
   disc(rotor,brass,0,0,0,.134,.041).rotation.z=.21;
   oval(rotor,'#ff662a',0,0,0,.081,.083,.081);
 }
}
