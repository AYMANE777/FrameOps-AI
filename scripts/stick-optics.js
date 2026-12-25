// Depth-aware lens pass. Keep silhouettes sharp and shade nearby recesses.
const buffer=new T.WebGLRenderTarget(1080,1920,{samples:2});
buffer.depthTexture=new T.DepthTexture(1080,1920,T.UnsignedIntType);
const lens=new T.Scene(),quadCamera=new T.OrthographicCamera(-1,1,1,-1,0,1);
const lensShader=new T.ShaderMaterial({
 depthWrite:false,depthTest:false,
 uniforms:{image:{value:buffer.texture},depthMap:{value:buffer.depthTexture},
   focus:{value:7},aperture:{value:1},nearPlane:{value:camera.near},farPlane:{value:camera.far}},
 vertexShader:`varying vec2 pos;
 void main(){pos=uv;gl_Position=vec4(position.xy,0.,1.);}`,
 fragmentShader:`varying vec2 pos;
 uniform sampler2D image, depthMap;
 uniform float focus,aperture,nearPlane,farPlane;
 float distanceAt(vec2 uv){
   float z=texture2D(depthMap,uv).r;
   return nearPlane*farPlane/(farPlane-z*(farPlane-nearPlane));
 }
 void main(){
   float d=distanceAt(pos);
   float blur=aperture*smoothstep(.62,4.2,abs(d-focus));
   vec3 col=texture2D(image,pos).rgb;
   float weight=1.,occluded=0.;
   for(int i=0;i<10;i++){
     float k=float(i)+.5;
     vec2 dir=vec2(cos(k*2.39996),sin(k*2.39996))*sqrt(k*.1)/vec2(1080.,1920.);
     float dz=d-distanceAt(pos+dir*9.);
     occluded+=smoothstep(.012,.09,dz)*(1.-smoothstep(.12,.53,dz));
     vec2 at=pos+dir*blur;
     float w=1.-smoothstep(.42,1.54,abs(d-distanceAt(at)));
     col+=texture2D(image,at).rgb*w;weight+=w;
   }
   vec2 delta=pos-.5;
   gl_FragColor=vec4(col/weight*(1.-.032*occluded)*(1.-.37*dot(delta,delta)),1.);
   #include <colorspace_fragment>
 }`
});
lens.add(new T.Mesh(new T.PlaneGeometry(2,2),lensShader));
function expose(distance,close){
 lensShader.uniforms.focus.value=distance;
 lensShader.uniforms.aperture.value=close?5.3:2.3;
 renderer.setRenderTarget(buffer);
 renderer.render(scene,camera);
 renderer.setRenderTarget(null);
 renderer.render(lens,quadCamera);
}
