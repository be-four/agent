import * as T from './vendor/three.module.js';
const host=document.querySelector('#viewport'), err=document.querySelector('#error');
let renderer;
try {
 renderer=new T.WebGLRenderer({antialias:true,alpha:false,preserveDrawingBuffer:false,powerPreference:'high-performance'});
} catch(e) {err.hidden=false;err.textContent='WebGL2 is unavailable on this device. Update Android System WebView.';throw e;}
renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,2));
renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;
renderer.outputColorSpace=T.SRGBColorSpace;renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.13;
host.appendChild(renderer.domElement);
const scene=new T.Scene();scene.background=new T.Color(0xa4bdc5);scene.fog=new T.FogExp2(0xa4bdc5,.009);
const camera=new T.PerspectiveCamera(49,1,.1,240);
const eye=new T.PerspectiveCamera(78,1,.1,17);
const hemi=new T.HemisphereLight(0xd4e6f3,0x5d5742,2.0);scene.add(hemi);
const sun=new T.DirectionalLight(0xffe5c2,3.1);sun.position.set(-36,65,-28);sun.castShadow=true;
sun.shadow.mapSize.set(2048,2048);Object.assign(sun.shadow.camera,{left:-58,right:58,top:58,bottom:-58,near:1,far:150});
sun.shadow.normalBias=.035;sun.shadow.bias=-.00018;scene.add(sun);
const fill=new T.DirectionalLight(0x9bbfdc,.6);fill.position.set(35,18,35);scene.add(fill);
let rngState=77531;function rnd(){rngState=(Math.imul(rngState,1664525)+1013904223)>>>0;return rngState/4294967296;}
const mat=(c,r=.72,m=0)=>new T.MeshStandardMaterial({color:c,roughness:r,metalness:m});
// High-dynamic-range-style procedural environment for physically based metal/cloth reflections.
const envCanvas=document.createElement('canvas');envCanvas.width=512;envCanvas.height=256;
const envContext=envCanvas.getContext('2d');
const skyGradient=envContext.createLinearGradient(0,0,0,256);
for(const [t,c] of [[0,'#7299b5'],[.34,'#a8c5d3'],[.48,'#f0e2c6'],[.53,'#a6a28d'],[1,'#4c5048']])skyGradient.addColorStop(t,c);
envContext.fillStyle=skyGradient;envContext.fillRect(0,0,512,256);
const glow=envContext.createRadialGradient(130,72,0,130,72,62);glow.addColorStop(0,'#ffffff');glow.addColorStop(.18,'#fff0ce');glow.addColorStop(1,'#fff0ce00');
envContext.fillStyle=glow;envContext.fillRect(0,0,512,256);
const envMap=new T.CanvasTexture(envCanvas);envMap.colorSpace=T.SRGBColorSpace;envMap.mapping=T.EquirectangularReflectionMapping;
const pmrem=new T.PMREMGenerator(renderer);scene.environment=pmrem.fromEquirectangular(envMap).texture;scene.environmentIntensity=.48;envMap.dispose();pmrem.dispose();
const rockMat=mat(0x777c75,.92), bark=mat(0x54483a,.95), pine=mat(0x314b3a,.89), leaf=mat(0x50684c,.94);
const concrete=mat(0x9a9d90,.82), graphite=mat(0x344243,.53,.26), steel=mat(0x8a9b9a,.4,.55);
const amber=new T.MeshStandardMaterial({color:0xe6aa51,emissive:0xc27b24,emissiveIntensity:.35,roughness:.42});
const mint=new T.MeshStandardMaterial({color:0x9fe2c9,emissive:0x4dbb99,emissiveIntensity:.65,roughness:.3});
function mesh(g,m,parent,x=0,y=0,z=0,shadow=true){
 const o=new T.Mesh(g,m);o.position.set(x,y,z);o.castShadow=shadow;o.receiveShadow=true;parent.add(o);return o;
}
function box(parent,w,h,d,m,x,y,z,shadow=true){return mesh(new T.BoxGeometry(w,h,d),m,parent,x,y,z,shadow);}
function cyl(parent,r1,r2,h,m,x,y,z,n=14){return mesh(new T.CylinderGeometry(r1,r2,h,n),m,parent,x,y,z);}
function sphere(parent,sx,sy,sz,m,x,y,z,n=20){const o=mesh(new T.SphereGeometry(1,n,14),m,parent,x,y,z);o.scale.set(sx,sy,sz);return o;}
function groundY(x,z){return .18*Math.sin(x*.11)*Math.cos(z*.12)+.12*Math.sin((x+z)*.19);}
function noiseTexture(){
 const c=document.createElement('canvas');c.width=c.height=256;const ctx=c.getContext('2d'), im=ctx.createImageData(256,256);
 for(let i=0;i<im.data.length;i+=4){let q=170+rnd()*75;im.data[i]=q;im.data[i+1]=q;im.data[i+2]=q;im.data[i+3]=255;}
 ctx.putImageData(im,0,0);const tex=new T.CanvasTexture(c);tex.wrapS=tex.wrapT=T.RepeatWrapping;tex.repeat.set(45,45);tex.colorSpace=T.SRGBColorSpace;tex.anisotropy=8;return tex;
}
const terrain=new T.PlaneGeometry(116,116,128,128);terrain.rotateX(-Math.PI/2);
const verts=terrain.attributes.position,colors=[],grass=new T.Color(0x73845b),sand=new T.Color(0x9e9a79),slate=new T.Color(0x7f8988);
for(let i=0;i<verts.count;i++){
 const x=verts.getX(i),z=verts.getZ(i);verts.setY(i,groundY(x,z));
 const c=grass.clone().lerp(sand,T.MathUtils.smoothstep(x,-13,24)).lerp(slate,T.MathUtils.smoothstep(-z,4,30)*.86);
 c.multiplyScalar(.83+.22*rnd());colors.push(c.r,c.g,c.b);
}
terrain.setAttribute('color',new T.Float32BufferAttribute(colors,3));terrain.computeVertexNormals();
mesh(terrain,new T.MeshStandardMaterial({vertexColors:true,map:noiseTexture(),roughness:.98}),scene,0,0,0,false);
// Walkable paths connect wooded west, dry east, and research basin.
const road=mat(0x96988b,.96);
for(const [x,z,w,d] of [[0,0,4,52],[0,-5,49,3.4],[0,23,30,2.8]]){
 box(scene,w,.025,d,road,x,.25,z,false);
}
// Perimeter mountain silhouettes and forest, kept outside the collision-free research area.
for(let i=0;i<28;i++){
 const a=i*Math.PI*2/28, r=76+rnd()*14, h=10+rnd()*19;
 const o=mesh(new T.ConeGeometry(13+rnd()*15,h,6),rockMat,scene,Math.cos(a)*r,h*.39-2,Math.sin(a)*r,false);o.rotation.y=rnd()*3;
}
const trunkGeo=new T.CylinderGeometry(.15,.29,3.6,8), crownGeo=new T.ConeGeometry(1.8,4.7,10);
const trunks=new T.InstancedMesh(trunkGeo,bark,90), crowns=new T.InstancedMesh(crownGeo,pine,180);
trunks.castShadow=true;crowns.castShadow=true;trunks.receiveShadow=true;crowns.receiveShadow=true;scene.add(trunks,crowns);
const dummy=new T.Object3D();
for(let i=0;i<90;i++){
 let a=rnd()*Math.PI*2,r=50+rnd()*11,x=Math.cos(a)*r,z=Math.sin(a)*r,s=.7+rnd()*.8;
 dummy.position.set(x,1.8*s,z);dummy.rotation.set(0,rnd()*6,0);dummy.scale.set(s,s,s);dummy.updateMatrix();trunks.setMatrixAt(i,dummy.matrix);
 for(let j=0;j<2;j++){dummy.position.set(x,(4+j*1.8)*s,z);dummy.scale.set(s*(1-j*.26),s,s*(1-j*.26));dummy.updateMatrix();crowns.setMatrixAt(i*2+j,dummy.matrix);}
}
const stones=new T.InstancedMesh(new T.IcosahedronGeometry(1,1),rockMat,64);
for(let i=0;i<64;i++){const a=rnd()*6.283,r=50+rnd()*9;dummy.position.set(Math.cos(a)*r,.1,Math.sin(a)*r);dummy.rotation.set(rnd(),rnd()*6,rnd());dummy.scale.set(.35+rnd()*1.4,.25+rnd(),.5+rnd());dummy.updateMatrix();stones.setMatrixAt(i,dummy.matrix);}
stones.castShadow=true;stones.receiveShadow=true;scene.add(stones);
// Lake outside playable bounds, reflective shader-like ripples.
const lakeMat=new T.MeshPhysicalMaterial({color:0x426f80,roughness:.23,metalness:.24,clearcoat:1,clearcoatRoughness:.15,transparent:true,opacity:.92});
const lake=mesh(new T.PlaneGeometry(44,24,60,32),lakeMat,scene,0,-.15,65,false);lake.rotation.x=-Math.PI/2;
const wavePos=lake.geometry.attributes.position;
const grassGeo=new T.ConeGeometry(.075,.43,3),grassMat=mat(0x697d51,.99),blades=new T.InstancedMesh(grassGeo,grassMat,700);
for(let i=0;i<700;i++){let x=(rnd()-.5)*98,z=(rnd()-.5)*98;if(Math.abs(x)<3)x+=4;if(Math.abs(z+5)<2)z+=3;dummy.position.set(x,groundY(x,z)+.18,z);dummy.rotation.set(.13*rnd(),rnd()*6,.2*rnd());dummy.scale.set(1,.5+rnd(),1);dummy.updateMatrix();blades.setMatrixAt(i,dummy.matrix);}scene.add(blades);
// Survey shelter: detailed architectural model and visible mechanical gate.
const shelter=new T.Group();scene.add(shelter);shelter.position.set(0,.18,-23);
box(shelter,10,.35,8,concrete,0,.15,0);
box(shelter,10,3.2,.24,concrete,0,1.85,-3.8);
for(const x of [-4.9,4.9])box(shelter,.23,3.2,7.6,concrete,x,1.85,0);
for(const x of [-4.4,4.4])box(shelter,1,3.25,.35,graphite,x,1.85,3.8);
box(shelter,10.4,.35,8.4,graphite,0,3.65,0);
for(let i=-4;i<=4;i++)box(shelter,.12,.12,8.1,steel,i,3.88,0);
const door=box(shelter,7.6,3.0,.26,graphite,0,1.78,3.85);
for(let i=-3;i<=3;i++)box(door,.025,2.9,.03,steel,i,.0,.145);
const gateLamp=box(shelter,3.2,.11,.1,amber,0,3.45,4.08);
for(const x of [-3.9,3.9]){box(shelter,.15,2.7,.13,steel,x,1.75,4.02);box(shelter,.15,.3,.2,mint,x,2.7,4.05);}
function sign(parent,label,x,y,z,color='#d7e9df'){
 const c=document.createElement('canvas');c.width=256;c.height=64;const ct=c.getContext('2d');
 ct.fillStyle='#17262bd9';ct.fillRect(0,0,256,64);ct.strokeStyle='#8faeac';ct.strokeRect(2,2,252,60);
 ct.fillStyle=color;ct.font='bold 25px sans-serif';ct.textAlign='center';ct.fillText(label,128,41);
 const map=new T.CanvasTexture(c);map.colorSpace=T.SRGBColorSpace;
 const s=new T.Sprite(new T.SpriteMaterial({map,depthTest:true,transparent:true}));s.scale.set(3.2,.8,1);s.position.set(x,y,z);parent.add(s);return s;
}
sign(shelter,'STORM SHELTER',0,4.7,0);
const relays=new Map(),resources=new Map();
function relay(r){
 const g=new T.Group();g.position.set(r.x,groundY(r.x,r.z),r.z);scene.add(g);
 cyl(g,1.05,1.2,.22,concrete,0,.11,0,24);cyl(g,.21,.34,2.2,graphite,0,1.2,0);
 box(g,.83,.53,.46,steel,0,1.24,.23);box(g,.55,.28,.04,mint,0,1.26,.48);
 cyl(g,.56,.4,.1,steel,0,2.38,0);sphere(g,.19,.19,.19,amber,0,2.58,0);
 for(let i=0;i<4;i++){const a=i*Math.PI/2;cyl(g,.035,.035,1.2,steel,.56*Math.cos(a),.7,.56*Math.sin(a));}
 sign(g,r.id.toUpperCase(),0,3.45,0);return g;
}
const foodMat=mat(0x9a6740),waterMat=mat(0x559bad,.32,.22),supplyMat=mat(0xada483);
function resource(r){
 const g=new T.Group();scene.add(g);g.position.set(r.x,groundY(r.x,r.z),r.z);
 if(r.kind==='water'){
  cyl(g,.31,.34,.9,waterMat,0,.45,0,16);cyl(g,.32,.32,.045,steel,0,.76,0);cyl(g,.1,.1,.09,graphite,0,.94,0);
 } else {
  box(g,.8,.6,.66,r.kind==='food'?foodMat:supplyMat,0,.3,0);
  for(const x of [-.27,.27])box(g,.085,.63,.7,graphite,x,.3,0);
  box(g,.25,.17,.02,r.kind==='food'?amber:mint,0,.37,.34);
 }
 return g;
}
const uniforms=[0x526a72,0x695b48,0x4f6e61,0x766457,0x5c5875],skins=[0xb98562,0x8e5d43,0xd1a27f,0xa77956,0x754c38];
function citizen(i){
 const root=new T.Group();scene.add(root);
 const rig=new T.Group();root.add(rig);
 const cloth=mat(uniforms[i],.83), pants=mat(0x3b4546,.91), skin=mat(skins[i],.76),hair=mat(i===2?0x4e3426:0x272722,.96),boots=mat(0x282e2e,.84);
 // Adult human proportions, articulated shoulder/elbow and hip/knee groups.
 sphere(rig,.23,.32,.13,cloth,0,1.22,0);
 sphere(rig,.19,.17,.115,pants,0,.97,0);
 box(rig,.37,.07,.24,boots,0,1.02,0);
 box(rig,.065,.055,.025,steel,0,1.02,.138);
 cyl(rig,.066,.081,.13,skin,0,1.55,0);
 const head=new T.Group();head.position.y=1.7;rig.add(head);
 sphere(head,.112,.146,.115,skin,0,0,0,28);
 sphere(head,.116,.076,.112,hair,0,.095,-.012,24);
 for(const x of [-.108,.108])sphere(head,.023,.046,.024,skin,x,-.002,0);
 const eyeWhite=mat(0xddd7c9,.5),eyeDark=mat(0x2f302a,.48);
 for(const x of [-.042,.042]){
  sphere(head,.022,.011,.011,eyeWhite,x,.018,.103,12);sphere(head,.008,.009,.006,eyeDark,x,.018,.113,10);
  sphere(head,.028,.005,.008,hair,x,.041,.103,10);
 }
 sphere(head,.023,.036,.025,skin,0,-.007,.112,14);
 sphere(head,.039,.006,.006,mat(0x725448),0,-.064,.104,12);
 // Layered garment details, pack, collar and utility straps.
 const pack=box(rig,.28,.37,.14,graphite,0,1.3,-.17);
 box(pack,.23,.11,.03,cloth,0,.08,-.08);
 for(const x of [-.13,.13])box(rig,.037,.42,.026,graphite,x,1.28,.13);
 box(rig,.13,.10,.025,graphite,.09,1.35,.14);box(rig,.026,.16,.026,steel,0,1.31,.146);
 const arms=[],legs=[];
 for(const s of [-1,1]){
  const shoulder=new T.Group();shoulder.position.set(s*.225,1.43,0);rig.add(shoulder);
  sphere(shoulder,.083,.09,.085,cloth,0,-.025,0);
  cyl(shoulder,.075,.06,.25,cloth,0,-.15,0);
  const elbow=new T.Group();elbow.position.y=-.28;shoulder.add(elbow);
  sphere(elbow,.061,.055,.061,cloth,0,0,0);cyl(elbow,.058,.043,.23,cloth,0,-.12,0);
  sphere(elbow,.048,.075,.035,skin,0,-.28,0);arms.push({shoulder,elbow});
  const hip=new T.Group();hip.position.set(s*.105,.98,0);rig.add(hip);
  cyl(hip,.10,.074,.40,pants,0,-.2,0);
  const knee=new T.Group();knee.position.y=-.43;hip.add(knee);
  sphere(knee,.076,.068,.079,pants,0,0,0);cyl(knee,.071,.051,.35,pants,0,-.18,0);
  sphere(knee,.078,.07,.135,boots,0,-.415,.045);box(knee,.145,.034,.22,boots,0,-.46,.045);
  legs.push({hip,knee});
 }
 const ring=mesh(new T.RingGeometry(.37,.43,48),new T.MeshBasicMaterial({color:0xb5e4d3,transparent:true,opacity:.65,side:T.DoubleSide,depthWrite:false}),root,0,.025,0,false);ring.rotation.x=-Math.PI/2;
 const label=sign(root,'CITIZEN 0'+(i+1),0,2.25,0);label.scale.set(1.55,.39,1);
 return {root,rig,head,arms,legs,ring,label,x:0,z:0,tx:0,tz:0,active:true,pose:-1,heading:0,phase:i*1.5,initialized:false,action:'ready'};
}
const people=Array.from({length:5},(_,i)=>citizen(i));
const drops=new T.BufferGeometry(), rainData=new Float32Array(600*6);
for(let i=0;i<600;i++){const x=(rnd()-.5)*100,y=rnd()*24,z=(rnd()-.5)*100;rainData.set([x,y,z,x+.08,y-.6,z+.1],i*6);}
drops.setAttribute('position',new T.BufferAttribute(rainData,3));
const rain=new T.LineSegments(drops,new T.LineBasicMaterial({color:0xbcd7e5,transparent:true,opacity:.25}));rain.visible=false;scene.add(rain);
let latest=null,focusId=-1,theta=.75,phi=.73,radius=77,clock=0,last=performance.now(),dragging=false;
const center=new T.Vector3(),aim=new T.Vector3();
function resize(){const w=Math.max(1,host.clientWidth),h=Math.max(1,host.clientHeight);renderer.setSize(w,h);camera.aspect=w/h;camera.updateProjectionMatrix();}
new ResizeObserver(resize).observe(host);resize();
const pointers=new Map();
renderer.domElement.addEventListener('pointerdown',e=>{renderer.domElement.setPointerCapture(e.pointerId);pointers.set(e.pointerId,[e.clientX,e.clientY]);dragging=true;});
renderer.domElement.addEventListener('pointermove',e=>{
 if(!pointers.has(e.pointerId))return;const old=pointers.get(e.pointerId);const prev=[...pointers.values()];pointers.set(e.pointerId,[e.clientX,e.clientY]);
 if(pointers.size===2){const now=[...pointers.values()];const a=Math.hypot(prev[0][0]-prev[1][0],prev[0][1]-prev[1][1]),b=Math.hypot(now[0][0]-now[1][0],now[0][1]-now[1][1]);if(b>0)radius=T.MathUtils.clamp(radius*a/b,4,115);}
 else{theta-=(e.clientX-old[0])*.009;phi=T.MathUtils.clamp(phi+(e.clientY-old[1])*.007,.14,1.3);}
});
for(const ev of ['pointerup','pointercancel'])renderer.domElement.addEventListener(ev,e=>{pointers.delete(e.pointerId);dragging=pointers.size>0;});
renderer.domElement.addEventListener('wheel',e=>{radius=T.MathUtils.clamp(radius+e.deltaY*.06,4,115);e.preventDefault();},{passive:false});
function update(s){
 latest=s;
 for(const [i,a] of s.agents.entries()){
  const p=people[i];p.tx=a.x;p.tz=a.z;p.active=a.alive;p.pose=a.pose;p.action=a.last;
  if(!p.initialized){p.x=p.tx;p.z=p.tz;p.initialized=true;}
  p.ring.material.color.set(a.health<30?0xea8166:0xa6e5ce);p.ring.visible=a.alive;
 }
 for(const r of s.relays)if(!relays.has(r.id))relays.set(r.id,relay(r));
 const active=new Set();
 for(const r of s.resources){if(r.quantity>0){active.add(r.id);if(!resources.has(r.id))resources.set(r.id,resource(r));resources.get(r.id).visible=true;}}
 for(const [id,g] of resources)if(!active.has(id))g.visible=false;
 gateLamp.material=s.shelter_open?mint:amber;
 rain.visible=s.hazard==='storm'||(s.weather.rain||0)>1;
 document.querySelector('#environment').textContent='ROUND '+String(s.tick).padStart(3,'0')+' / '+s.hazard.toUpperCase();
}
function posePerson(p,dt){
 const dx=p.tx-p.x,dz=p.tz-p.z,d=Math.hypot(dx,dz),moving=d>.04&&p.active;
 const k=Math.min(1,dt*4);p.x+=dx*k;p.z+=dz*k;
 if(moving){let target=Math.atan2(dx,dz);let delta=Math.atan2(Math.sin(target-p.heading),Math.cos(target-p.heading));p.heading+=delta*Math.min(1,dt*8);p.phase+=dt*10;}
 p.root.position.set(p.x,groundY(p.x,p.z)+.025,p.z);p.root.rotation.y=p.heading;
 p.rig.rotation.z=T.MathUtils.lerp(p.rig.rotation.z,p.active?0:Math.PI/2,Math.min(1,dt*4));
 p.rig.position.y=p.active?(moving?.025*Math.abs(Math.sin(p.phase)):0):.15;
 for(let i=0;i<2;i++){
  const wave=moving?Math.sin(p.phase+i*Math.PI):0;
  const arm=p.arms[i],leg=p.legs[i];
  arm.shoulder.rotation.x=wave*-.45;arm.shoulder.rotation.z=(i?1:-1)*.12;arm.elbow.rotation.x=-.12;
  leg.hip.rotation.x=wave*.52;leg.knee.rotation.x=Math.max(0,-wave)*.65;
  if(p.pose>=0&&!moving&&p.active){const bit=(p.pose>>i)&1;arm.shoulder.rotation.z=(i?1:-1)*(bit?1.6:.18);arm.elbow.rotation.x=((p.pose>>2)&1)?-1.35:-.25;}
  if(!moving&&p.action==='hold'){arm.shoulder.rotation.x=-.9;arm.elbow.rotation.x=-.6;}
  if(!moving&&p.action==='rest'){leg.hip.rotation.x=-.17;leg.knee.rotation.x=.3;}
  if(!moving&&(p.action==='drink'||p.action==='eat')&&i===1){arm.shoulder.rotation.x=-.72;arm.elbow.rotation.x=-1.9;}
  if(!moving&&(p.action==='gather'||p.action==='assist')){leg.hip.rotation.x=-.38;leg.knee.rotation.x=.65;arm.shoulder.rotation.x=-.8;arm.elbow.rotation.x=-.4;}
 }
}
function cameraPose(){
 if(focusId>=0){const p=people[focusId];aim.set(p.x,1.1,p.z);}else aim.set(0,0,0);
 center.lerp(aim,.12);
 camera.position.set(center.x+radius*Math.cos(phi)*Math.sin(theta),center.y+radius*Math.sin(phi),center.z+radius*Math.cos(phi)*Math.cos(theta));camera.lookAt(center);
}
let renderingEnabled=true;
function frame(now){
 if(!renderingEnabled){last=now;requestAnimationFrame(frame);return;}
 const dt=Math.min(.05,(now-last)/1000);last=now;clock+=dt;
 for(const p of people)posePerson(p,dt);
 const storm=rain.visible,night=new Date().getHours()<6||new Date().getHours()>19;
 const sky=storm?0x667d89:night?0x435568:0xa4bdc5;
 scene.background.lerp(new T.Color(sky),.02);scene.fog.color.copy(scene.background);scene.fog.density=storm?.021:.009;
 sun.intensity=T.MathUtils.lerp(sun.intensity,storm?1.05:night?.8:3.1,.02);
 hemi.intensity=T.MathUtils.lerp(hemi.intensity,night?1.35:2,.02);
 door.position.y=T.MathUtils.lerp(door.position.y,latest?.shelter_open?4.8:1.78,.08);
 if(storm){for(let i=0;i<rainData.length;i+=6){rainData[i+1]-=dt*15;rainData[i+4]-=dt*15;if(rainData[i+1]<0){rainData[i+1]+=24;rainData[i+4]+=24;}}drops.attributes.position.needsUpdate=true;}
 for(let i=0;i<wavePos.count;i++)wavePos.setZ(i,.07*Math.sin(wavePos.getX(i)*.32+clock)+.045*Math.sin(wavePos.getY(i)*.7-clock*1.4));wavePos.needsUpdate=true;lake.geometry.computeVertexNormals();
 cameraPose();renderer.render(scene,camera);requestAnimationFrame(frame);
}
requestAnimationFrame(frame);
// Actual individual camera snapshots, not fabricated observations. Nearby labels only.
function capture(){
 if(!latest)return {};
 const oldSize=renderer.getSize(new T.Vector2()),oldRatio=renderer.getPixelRatio(),out={};
 const hidden=people.map(p=>p.root.visible);
 const oldShadows=renderer.shadowMap.enabled;
 try{
  renderer.setPixelRatio(1);renderer.setSize(320,320,false);renderer.shadowMap.enabled=false;
  for(let i=0;i<people.length;i++){
   const p=people[i],a=latest.agents[i];if(!a.alive)continue;
   // Use authoritative coordinates even if observer interpolation is still underway.
   const x=a.x,z=a.z;eye.position.set(x,groundY(x,z)+1.68,z);
   eye.lookAt(x+Math.sin(p.heading)*6,groundY(x,z)+1.15,z+Math.cos(p.heading)*6);
   p.root.visible=false;renderer.render(scene,eye);
   out[a.id]=renderer.domElement.toDataURL('image/jpeg',.67).split(',')[1];p.root.visible=hidden[i];
  }
 }finally{
  people.forEach((p,i)=>p.root.visible=hidden[i]);renderer.shadowMap.enabled=oldShadows;
  renderer.setPixelRatio(oldRatio);renderer.setSize(oldSize.x,oldSize.y,false);renderer.render(scene,camera);
 }
 return out;
}
window.neuralis={ready:true,update,capture,setRendering(enabled){renderingEnabled=Boolean(enabled);if(renderingEnabled)last=performance.now();},focus(i){focusId=i;radius=i<0?77:9;phi=i<0?.73:.4;}};
