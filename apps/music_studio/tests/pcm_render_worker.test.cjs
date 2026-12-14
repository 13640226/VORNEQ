const test=require("node:test"),assert=require("node:assert/strict"),crypto=require("node:crypto");
const {render,family,RATE}=require("../static/music_studio/pcm_render_worker.js");
const n=(ch=0,program=0,key=60,start=0,end=.5)=>({ch,program,key,start,end,vel:100});
const piece={duration:1,notes:[n(),n(1,24,64),n(2,48,67),n(9,0,36)]};
const hash=x=>crypto.createHash("sha256").update(x).digest("hex");
function energy(w){const d=new DataView(w.buffer,w.byteOffset,w.byteLength);let l=0,r=0;const pcm=i=>((w[i]|w[i+1]<<8|w[i+2]<<16)<<8)>>8;for(let i=44;i<w.length;i+=6){l+=pcm(i)**2;r+=pcm(i+3)**2}return [l,r]}
test("valid stereo PCM WAV exact header and size",()=>{const r=render(piece),d=new DataView(r.wav.buffer);assert.equal(Buffer.from(r.wav.slice(0,4)).toString(),"RIFF");assert.equal(d.getUint32(4,true),r.wav.length-8);assert.equal(d.getUint16(22,true),2);assert.equal(d.getUint32(24,true),RATE);assert.equal(d.getUint16(34,true),24);assert.equal(d.getUint32(40,true),RATE*6);assert.deepEqual(r.frames,RATE);assert(energy(r.wav).every(x=>x>0))});
test("deterministic render and immutable input",()=>{const a=JSON.stringify(piece);assert.equal(hash(render(piece).wav),hash(render(piece).wav));assert.equal(JSON.stringify(piece),a)});
test("distinct procedural families",()=>{assert.equal(new Set([0,24,48,32].map(p=>hash(render({duration:1,notes:[n(0,p)]}).wav))).size,4);assert.equal(family(9,0),"drums")});
test("mute, solo, pan, gain",()=>{const mute=Object.fromEntries([0,1,2,9].map(ch=>[ch,{mute:true}]));assert.deepEqual(energy(render(piece,mute).wav),[0,0]);const a=render(piece,{0:{solo:true}}).wav,b=render({duration:1,notes:[n()]}).wav;assert.equal(hash(a),hash(b));const p=energy(render(piece,{0:{solo:true,pan:-1}}).wav);assert(p[0]>0);assert.equal(p[1],0);const half=energy(render(piece,{0:{solo:true,gain:.5}}).wav)[0];assert(half<energy(a)[0]*.26&&half>energy(a)[0]*.24)});
test("invalid inputs fail closed",()=>{for(const bad of [{duration:61,notes:[n()]},{duration:1,notes:[n(16)]},{duration:1,notes:[n(0,128)]},{duration:1,notes:[n(0,0,60,.5,.5)]},{duration:1,notes:Array.from({length:65},(_,i)=>n(i%16,0,i))}])assert.throws(()=>render(bad));for(const mix of [{0:{gain:NaN}},{0:{pan:2}},{0:{solo:"yes"}},{16:{gain:1}}])assert.throws(()=>render(piece,mix))});
test("64 voices bounded, 65 refused",()=>{const notes=Array.from({length:64},(_,i)=>n(i%16,0,48+i%24));const r=render({duration:1,notes});assert.equal(r.polyphony,64);assert(r.peak*r.attenuation<=.950001);assert.throws(()=>render({duration:1,notes:[...notes,n()]}),/polyphony/)});
test("work bound before PCM allocation",()=>{assert.throws(()=>render({duration:60,notes:Array.from({length:10},(_,i)=>n(i,0,60,0,60))}),/work cap/)});
test("dense 4096 notes and bounded output",()=>{const notes=[];for(let i=0;i<64;i++)for(let j=0;j<64;j++)notes.push(n(j%16,0,48+j%24,i/8,i/8+1/16));const r=render({duration:8,notes});assert.equal(r.polyphony,64);assert.equal(r.work,12288000);assert.equal(r.wav.length,2304044);console.log("DENSE",JSON.stringify({notes:notes.length,work:r.work,frames:r.frames,bytes:r.wav.length,peak:r.peak,attenuation:r.attenuation,sha256:hash(r.wav)}))});
test("high MIDI pitch admitted at 48 kHz; unknown mixer channel refused",()=>{assert(render({duration:1,notes:[n(0,0,127)]}).wav.length>44);assert.throws(()=>render(piece,{7:{solo:true}}),/unknown mixer channel/);assert.deepEqual(energy(render(piece,{0:{solo:true,mute:true}}).wav),[0,0])});
test("PCM24 spectral pitch and bounded peak",()=>{
 const r=render({duration:1,notes:[n(0,80,69,0,1)]});
 const pcm=i=>((r.wav[i]|r.wav[i+1]<<8|r.wav[i+2]<<16)<<8)>>8;
 let power=0,peak=0;const project=f=>{let a=0,b=0;for(let i=RATE/4;i<RATE/2;i++){let x=pcm(44+6*i)/8388607,t=2*Math.PI*f*i/RATE;a+=x*Math.sin(t);b+=x*Math.cos(t)}return Math.hypot(a,b)};
 for(let i=0;i<r.frames;i++){let x=pcm(44+6*i)/8388607;power+=x*x;peak=Math.max(peak,Math.abs(x))}
 assert(project(440)>100*project(880));assert(project(440)>100*project(432));assert(project(440)>100*project(448));assert(peak>0&&peak<=.95);
 console.log("QUALITY",JSON.stringify({peak,rms:Math.sqrt(power/r.frames),fundamentalHz:440,harmonicRatio:project(880)/project(440)}));
});
