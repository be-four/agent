// Synthetic fixture only for renderer validation. Never used in the APK agent engine.
import { chromium } from 'playwright';
import { spawn } from 'node:child_process';
import { mkdir, writeFile } from 'node:fs/promises';
import assert from 'node:assert/strict';
const server=spawn('python3',['-m','http.server','8765','--bind','127.0.0.1','--directory','app/src/main/assets'],{stdio:'ignore'});
let browser;
await mkdir('visual-output',{recursive:true});
try {
  for(let i=0;i<50;i++){try{if((await fetch('http://127.0.0.1:8765/index.html')).ok)break;}catch{}await new Promise(r=>setTimeout(r,100));}
  browser=await chromium.launch({headless:true,args:['--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-dev-shm-usage']});
  const page=await browser.newPage({viewport:{width:960,height:600},deviceScaleFactor:1});
  const errors=[];page.on('pageerror',e=>errors.push(String(e)));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
  await page.goto('http://127.0.0.1:8765/index.html',{waitUntil:'load'});
  await page.waitForFunction(()=>window.neuralis?.ready===true,{},{timeout:30000});
  const agents=Array.from({length:5},(_,i)=>({id:'a'+(i+1),x:(i-2)*4,z:i%2?4:-3,alive:true,health:100,pose:-1,last:'ready'}));
  const resources=Array.from({length:12},(_,i)=>({id:'resource'+i,kind:['water','food','material'][i%3],x:(i%4-1.5)*8,z:(Math.floor(i/4)-1)*10,quantity:3}));
  const relays=[{id:'relay1',x:-22,z:-5},{id:'relay2',x:22,z:-5},{id:'relay3',x:0,z:23}];
  await page.evaluate(s=>window.neuralis.update(s),{agents,resources,relays,hazard:'clear',weather:{rain:0},shelter_open:false,tick:0});
  await page.waitForTimeout(1200);
  await page.screenshot({path:'visual-output/01-overview.png'});
  await page.evaluate(()=>window.neuralis.focus(0));
  await page.waitForTimeout(900);
  await page.screenshot({path:'visual-output/02-citizen.png'});
  await page.evaluate(()=>{window.neuralis.setRendering(false);window.neuralis.setRendering(true);});
  const captures=await page.evaluate(()=>window.neuralis.capture());
  assert.equal(Object.keys(captures).length,5);
  for(const [id,frame] of Object.entries(captures)){
    const bytes=Buffer.from(frame,'base64');assert(bytes.length>1000);assert.equal(bytes[0],255);assert.equal(bytes[1],216);
    await writeFile('visual-output/'+id+'-camera.jpg',bytes);
  }
  await page.evaluate(s=>window.neuralis.update(s),{agents:agents.map((a,i)=>({...a,x:a.x+2,pose:i,last:'hold'})),resources,relays,hazard:'storm',weather:{rain:4},shelter_open:true,tick:1});
  await page.waitForTimeout(800);
  await page.screenshot({path:'visual-output/03-storm.png'});
  assert.deepEqual(errors,[]);
  console.log('PASS: scene initialization, five JPEG vision captures, focus, storm and movement updates');
}finally{if(browser)await browser.close();server.kill();}
