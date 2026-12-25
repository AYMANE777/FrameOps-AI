import {appendFileSync,readFileSync, writeFileSync} from 'node:fs';
import {createRequire,stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';

const root=fileURLToPath(new URL('../',import.meta.url));
const kit=join(root,'vendor/cartoon-short-kit');
// The external kit is not redistributed with FrameOps-AI. Supply your own authorized local copy.
function asset(name,hash){
  const bytes=readFileSync(join(root,'.local',name));
  if(createHash('sha256').update(bytes).digest('hex')!==hash) throw Error('Unexpected asset '+name);
  return bytes.toString();
}
const engine=name=>readFileSync(join(kit,'engine',name),'utf8');
const files=new Map(['index.html','main.js','paint.js','motion.js'].map(n=>[n,engine(n)]));
files.set('lib/three.module.js',asset('three160.js','76dea8151bc9352aef3528b4262e249b2604f62543828328db978d060d61a495'));
const {chromium}=createRequire(import.meta.url)(process.argv[2]);
const plan=JSON.parse(readFileSync(0,'utf8'));
const keys=(obj,names)=>Object.keys(obj).sort().join(',')===names;
const ids=['hook','refuse','collapse','crazy','workers','inside','shock','under'];
const studio=[2,3,4].includes(plan.version);
  const validPart=p=>keys(p,'color,d,h,shape,w,x,y,z')&&
    ['box','sphere','cone','ring','tube'].includes(p.shape)&&
    ['navy','red','amber','teal','ivory','brown','green','pink','silver'].includes(p.color)&&
    ['x','y','z','w','h','d'].every(k=>Number.isFinite(p[k])&&p[k]<=1&&p[k]>=('whd'.includes(k)?.03:-1));
if(plan.version===4){
  const catalog=JSON.parse(readFileSync(join(root,'scripts/stick-catalog.json'),'utf8').replace(/^\uFEFF/,''));
  const validGeometry=(g,names)=>{
    if(!g)return false;
    const {terrain,item,costume,palette,sourceIds,...parts}=g;
    if(sourceIds!==undefined && (names==='body,head'||!Array.isArray(sourceIds)||!sourceIds.length||
       sourceIds.length>5||!sourceIds.every(id=>typeof id==='string'&&/^[a-f0-9]{64}$/.test(id))))return false;
    if(palette!==undefined && (!sourceIds||!Array.isArray(palette)||palette.length<2||palette.length>3||
       !palette.every(c=>['navy','red','amber','teal','ivory','brown','green','pink','silver'].includes(c))))return false;
    const legacy=keys(g,names);
    if(!legacy&&names==='body,head'){
      if(terrain||item||!['custom','eva','apiary'].includes(costume))return false;
    }else if(!legacy&&(costume||!['custom','orchard','martian','harbor','library','lab'].includes(terrain)||
        !['custom','comb','gyro'].includes(item)||(names==='building'&&item!=='custom')))return false;
    return keys(parts,names) && Object.values(parts).every(
    a=>Array.isArray(a)&&a.length>=3&&a.length<=6&&a.every(validPart));
  };
  const moods=['neutral','happy','laughing','angry','scared','surprised','sad','focus','joy','alarm'];
  function validTrack(a,s,i){
    if(!a.track)return keys(a,s.geometry?'geometry,role,seed':'role,seed');
    const t=a.track;
    return s.geometry&&keys(a,'geometry,role,seed,track')&&keys(t,'action,contact,end,start')&&
      moods.includes(t.start)&&moods.includes(t.end)&&(i?t.action==='receive'&&s.motion==='give':t.action===s.motion&&t.end===s.emotion)&&
      t.contact===(s.prop==='none'||s.motion==='look'?'none':s.motion==='reach'?'touch':s.motion==='give'?'transfer':'grip');
  }
  function validTimedShot(s){
    const {sync,...shot}=s;
    if(!keys(shot,s.geometry?'blackout,camera,cast,effect,emotion,frames,geometry,light,motion,prop,set':'blackout,camera,cast,effect,emotion,frames,light,motion,prop,set'))return false;
    return sync===undefined||(sync&&typeof sync==='object'&&!Array.isArray(sync)&&
      Object.entries(sync).every(([k,n])=>['action','camera'].includes(k)&&Number.isSafeInteger(n)&&n>=0&&n<s.frames-1));
  }
  function validDirection(s){
    if(['look','reach','hold','gesture'].includes(s.motion)&&
       (!s.geometry||!s.cast?.[0]?.track||(s.motion!=='gesture'&&s.prop==='none')))return false;
    if(s.prop==='clock')return !s.geometry&&s.set==='workshop'&&Array.isArray(s.cast)&&s.cast.length===1&&
      ['reverseHands','windClock','openCase','showGears'].includes(s.motion)&&catalog.cameras.includes(s.camera)&&
      ['joy','alarm','sad','focus'].includes(s.emotion);
    if(s.geometry && (s.set!=='sculpt'||!['none','sculpt'].includes(s.prop)||
       !validGeometry(s.geometry,s.prop==='none'?'building':'building,object')))return false;
    if(!Object.hasOwn(catalog.actions,s.motion)){
      return catalog.cameras.includes(s.camera)&&moods.includes(s.emotion)&&
        !([s.set,s.prop].includes('sculpt')&&!s.geometry&&!plan.parts.building)&&
        ['sculpt','harbor','workshop','library','lab','observatory','street','village','desert','forest'].includes(s.set)&&
        ['strings','sculpt','lamp','glass','scope','key','dial','letter','book','coin','flask','bread','gear','none'].includes(s.prop)&&
        ['play','sail','walk','run','sit','give','raise','inspect','point','react','idle','look','gesture','reach','hold'].includes(s.motion)&&
        Array.isArray(s.cast)&&s.cast.length>=1&&s.cast.length<=2;
    }
    const a=catalog.actions[s.motion];
    if(a.set!==s.set||a.prop!==s.prop||!a.cameras.includes(s.camera)||!a.moods.includes(s.emotion))return false;
    if(a.subject===false)return Array.isArray(s.cast)&&!s.cast.length;
    return s.frames<=2.5*plan.fps&&Array.isArray(s.cast)&&s.cast.length===1&&
      catalog.sets[s.set].cast.some(id=>{
        const c=catalog.characters[id];
        return c.role===s.cast[0].role&&c.seed===s.cast[0].seed;
      });
  }
  const seed=n=>Number.isInteger(n)&&n>=0&&n<=0xffffffff;
  if(!keys(plan,'fps,offset,parts,preview,seed,shots,style,total,version')||!seed(plan.seed)||
     ![24,30].includes(plan.fps)||!['heritage','noir','sunlit'].includes(plan.style)||
     !Number.isSafeInteger(plan.offset)||plan.offset<0||!Number.isSafeInteger(plan.total)||
     !(keys(plan.parts,'')||keys(plan.parts,'body,building,head,object'))||
     Object.values(plan.parts).some(a=>!Array.isArray(a)||a.length<3||a.length>6||!a.every(validPart))||
     typeof plan.preview!=='boolean'||!Array.isArray(plan.shots)||!plan.shots.length||
     plan.shots.length>10||plan.offset+plan.shots.length>plan.total||
     plan.shots.some(s=>!validTimedShot(s)||
       !Number.isSafeInteger(s.frames)||s.frames<1||
       typeof s.blackout!=='boolean'||!['none','pulse','split'].includes(s.effect)||!['day','night','dawn'].includes(s.light)||
       !validDirection(s)||
       s.cast.some((a,i)=>!validTrack(a,s,i)||(s.geometry&&!validGeometry(a.geometry,'body,head'))||!seed(a.seed)||
        !['captain','artisan','scholar','traveler','merchant'].includes(a.role))))throw Error('Invalid stick plan');
  files.set('motion-stick.js',readFileSync(join(root,'scripts/stick-motion.js'),'utf8'));
  files.set('main.js',['stage-base','stick-world','stick-design','stick-clock','stick-camera-check','stick-optics','stick-mine','stick'].map(n=>readFileSync(join(root,'scripts',n+'.js'),'utf8')).join('\n'));
}else if(plan.version===3){
  const options=JSON.parse(readFileSync(join(root,'scripts/studio.json'),'utf8'));
  const custom=[plan.suit,plan.place,plan.prop].includes('sculpt');
  if(!keys(plan,'accent,blind,dial,fps,parts,place,prop,seed,shelter,shots,suit,version')||
    !['space','chef','jersey','sculpt'].includes(plan.suit)||!['sea','village','court','sculpt'].includes(plan.place)||
    !['sonar','machine','basketball','sculpt'].includes(plan.prop)||typeof plan.dial!=='boolean'||typeof plan.shelter!=='boolean'||typeof plan.blind!=='boolean'||
    !Number.isInteger(plan.seed)||plan.seed<0||plan.seed>0xffffffff||!/^#[a-f0-9]{6}$/i.test(plan.accent)||
    !keys(plan.parts,custom?'body,building,head,object':'')||
    Object.values(plan.parts).some(a=>!Array.isArray(a)||a.length<3||a.length>6||!a.every(validPart))||
    ![24,30].includes(plan.fps)||!Array.isArray(plan.shots)||!plan.shots.length||plan.shots.length>8||
    plan.shots.some(s=>!keys(s,'camera,frames,light,move')||!Number.isInteger(s.frames)||
      s.frames<1||s.frames>20*plan.fps||!options.camera.includes(s.camera)||!options.light.includes(s.light)||
      !['pass','cross','listen','signal','operate','build','speak','discover','travel','run','jump'].includes(s.move))||
    plan.shots.reduce((n,s)=>n+s.frames,0)>60*plan.fps) throw Error('Invalid kit contract');
  const stage = plan.place==='court'?'court.js':'story3d.js';
  files.set('main.js',readFileSync(join(root,'scripts/stage-base.js'),'utf8')+
    readFileSync(join(root,'scripts',stage),'utf8'));
} else if(studio){
  const options=JSON.parse(readFileSync(join(root,'scripts/studio.json'),'utf8'));
  const seed=n=>Number.isInteger(n)&&n>=0&&n<=0xffffffff;
  const color=c=>typeof c==='string'&&/^#[a-f0-9]{6}$/i.test(c);
  if(!keys(plan,'actors,fps,seed,shots,version')||!seed(plan.seed)||![24,30].includes(plan.fps)||
    !Array.isArray(plan.actors)||plan.actors.length!==2||plan.actors.some(a=>
      !keys(a,'accent,color,seed,shape,species')||!options.species.includes(a.species)||
      !['oval','square','round'].includes(a.shape)||!color(a.color)||!color(a.accent)||!seed(a.seed))||
    !Array.isArray(plan.shots)||!plan.shots.length||plan.shots.length>8||
    plan.shots.some(s=>!keys(s,'action,camera,cast,frames,light,prop,world')||
      !Array.isArray(s.cast)||!s.cast.length||s.cast.length>2||new Set(s.cast).size!==s.cast.length||
      s.cast.some(i=>![0,1].includes(i))||!Number.isInteger(s.frames)||s.frames<1||s.frames>plan.fps*20||
      ['world','light','prop','action','camera'].some(k=>!options[k].includes(s[k])))||
    plan.shots.reduce((n,s)=>n+s.frames,0)>60*plan.fps) throw Error('Invalid kit contract');
  files.set('main.js',readFileSync(join(root,'scripts/stage.js'),'utf8'));
} else if(!keys(plan,'fps,shots,version') || plan.version!==1 || ![24,30].includes(plan.fps) ||
   !Array.isArray(plan.shots) || !plan.shots.length || plan.shots.length>10 ||
   plan.shots.some(s=>!keys(s,'frames,id,light') || !ids.includes(s.id) ||
     s.light!==(['collapse','crazy'].includes(s.id)?'golden':'day') ||
     !Number.isInteger(s.frames) || s.frames<1 || s.frames>20*plan.fps) ||
   plan.shots.reduce((sum,s)=>sum+s.frames,0)>60*plan.fps)
  throw Error('Invalid kit contract');
if(!studio) files.set('toon.js',stripTypeScriptTypes(asset('toon.ts','ed6823daad4cc5cdb88a7215502af545fe621efc18d58ea175f7464cc02fd725'),{mode:'transform'})+'\n'+engine('roman.js'));
if(!studio) files.set('story.js',readFileSync(join(kit,'example/soldier/story.js'),'utf8'));
const software=process.env.KIT_WEBGL==='software';
const browser=await chromium.launch({channel:process.env.KIT_BROWSER==='chromium'?undefined:'chrome',
  args:software?['--use-angle=swiftshader','--enable-unsafe-swiftshader']:['--use-angle=d3d11','--enable-gpu']});
try {
  const page=await browser.newPage({serviceWorkers:'block'});
  await page.route('**/*',route=>{
    const name=route.request().url().split('https://kit.invalid/')[1];
    return files.has(name)?route.fulfill({contentType:name.endsWith('.js')?'text/javascript':'text/html',body:files.get(name)}):route.abort();
  });
  if(studio) await page.addInitScript(data=>window.plan=data,plan);
  await page.goto('https://kit.invalid/index.html');
  await page.waitForFunction(()=>window.ready||window.err);
  const info=await page.evaluate(async()=>{
    if(window.err) throw Error(window.err);
    const gl=document.querySelector('canvas').getContext('webgl2');
    return {gpu:gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL),
            shots:window.plan?[]:(await import('./story.js')).SHOTS};
  });
  let count=0;
  let index=plan.offset||0;
  const report=state=>{
    if(!plan.preview&&process.env.SHOT_LOG) appendFileSync(process.env.SHOT_LOG,
      JSON.stringify({state,at:Date.now()/1000,index,total:plan.total||plan.shots.length,count})+'\n');
  };
  if(!plan.offset)report('CAPTURE_STARTED');
  for(const shot of plan.shots){
    index++;
    report('SHOT_STARTED');
    try {
    const src=studio?{light:shot.light,a:count,b:count+shot.frames-1}:info.shots.find(s=>s.id===shot.id);
    if(!src||src.light!==shot.light||!Number.isInteger(shot.frames)||shot.frames<1||(plan.version!==4&&shot.frames>600)) throw Error('Invalid shot');
    for(let i=0;i<shot.frames;i++){
      const frame=src.a+Math.round((src.b-src.a)*i/Math.max(1,shot.frames-1));
      const jpeg=await page.evaluate(f=>{
        window.renderFrame(f);
        if(window.auditFrame) window.auditFrame(f);
        const c=document.querySelector('canvas');
        if(c.getContext('webgl2').isContextLost()) throw Error('Lost WebGL context');
        return c.toDataURL('image/jpeg',.95).split(',')[1];
      },frame);
      writeFileSync(String(count++).padStart(5,'0')+'.jpg',Buffer.from(jpeg,'base64'));
    }
    report('SHOT_COMPLETED');
    } catch(error){ report('SHOT_FAILED'); throw error; }
  }
  console.log(JSON.stringify({count,gpu:info.gpu}));
} finally {await browser.close();}
