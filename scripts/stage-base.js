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
const {suit,place,prop,blind,parts,accent}=window.plan;
const sea=place==='sea', space=suit==='space', rnd=rng(seed);
const tube=new T.CylinderGeometry(1,1,2,24),ring=new T.TorusGeometry(1,.12,8,32);
const brick=(p,...args)=>mesh(p,box,...args);
const cyl=(p,...args)=>mesh(p,tube,...args);
const hoop=(p,...args)=>mesh(p,ring,...args);
const aqua='#60ffef',copper='#bf602e',skin='#d58a61',hair='#472439',wood='#66302a';
const colors={navy:ink,red:'#de3940',amber:gold,teal:'#109392',ivory:white,brown:wood,
  green:'#649546',pink:'#ff86a1',silver:'#b9cce4'};
function sculpture(parent,key,y,scale,source=parts){
  const g=group(parent,0,y);g.scale.setScalar(scale);
  for(const p of source[key])mesh(g,{box,sphere:ball,cone,ring,tube}[p.shape],
    colors[p.color],p.x,p.y,p.z,p.w,p.h,p.d);
}
