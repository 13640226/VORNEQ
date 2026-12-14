"use strict";
// LAB-only deterministic procedural preview; no provider, soundfont or I/O.
const RATE=48000, MAX_SECONDS=60, MAX_NOTES=4096, MAX_VOICES=64, MAX_WORK=24000000;
function valid(x,lo,hi){return typeof x==="number"&&Number.isFinite(x)&&x>=lo&&x<=hi}
function family(ch,p){if(ch===9)return "drums";if(p<8)return "piano";if(p>=24&&p<32)return "guitar";if(p>=40&&p<56)return "strings";if(p>=32&&p<40)return "bass";return "other"}
function voiceSample(kind,phase,t,length,key,index,freq){
 const fade=Math.min(1,t/0.008,Math.max(0,(length-t)/0.012)), sin=Math.sin, h=k=>freq*k<RATE/2?sin(k*phase):0;
 let signal;
 if(kind==="drums"){
  let seed=Math.imul(index+1,0x9e3779b1)^Math.imul(key+1,0x85ebca6b);seed=Math.imul(seed^(seed>>>16),0x7feb352d);seed=Math.imul(seed^(seed>>>15),0x846ca68b);const noise=(((seed^(seed>>>16))>>>0)/4294967295)*2-1;
  signal=(key<37?sin(2*Math.PI*(55*t+35*(1-Math.exp(-18*t))/18)):0.55*noise+0.45*h(1))*Math.exp(-18*t);
 }else if(kind==="piano") signal=(0.7*h(1)+0.2*h(2)+0.1*h(3))*Math.exp(-2.2*t);
 else if(kind==="guitar")signal=(0.65*h(1)+0.23*h(2)+0.12*h(4))*Math.exp(-4*t);
 else if(kind==="strings")signal=(0.65*h(1)+0.2*h(2)+0.15*h(3))*Math.min(1,t/0.09);
 else if(kind==="bass")signal=0.85*h(1)+0.15*h(2);
 else signal=h(1);
 return signal*fade;
}
function render(piece,mix={}){
 if(!piece||!valid(piece.duration,1/RATE,MAX_SECONDS)||!Array.isArray(piece.notes)||!piece.notes.length||piece.notes.length>MAX_NOTES)throw Error("score bounds");
 if(!mix||typeof mix!=="object"||Array.isArray(mix)||Object.keys(mix).length>16)throw Error("mixer");
 const channels=new Map();
 for(const [ch,v] of Object.entries(mix)){
  if(!/^(?:[0-9]|1[0-5])$/.test(ch)||!v||typeof v!=="object"||Array.isArray(v)||Object.keys(v).some(k=>!["gain","pan","mute","solo"].includes(k)))throw Error("mixer channel");
  const {gain=1,pan=0,mute=false,solo=false}=v;
  if(!valid(gain,0,1)||!valid(pan,-1,1)||typeof mute!=="boolean"||typeof solo!=="boolean")throw Error("mixer value");
  channels.set(Number(ch),{gain,pan,mute,solo});
 }
 const frames=Math.ceil(piece.duration*RATE), timeline=[], notes=[];let work=0;
 for(const n of piece.notes){
  if(!n||!valid(n.start,0,piece.duration)||!valid(n.end,0,piece.duration)||n.end<=n.start||
   !Number.isInteger(n.key)||!valid(n.key,0,127)||!Number.isInteger(n.vel)||!valid(n.vel,1,127)||
   !Number.isInteger(n.ch)||!valid(n.ch,0,15)||!Number.isInteger(n.program)||!valid(n.program,0,127))throw Error("note");
  if(n.ch!==9&&440*2**((n.key-69)/12)>=RATE/2)throw Error("nyquist");
  const a=Math.round(n.start*RATE),b=Math.round(n.end*RATE);if(b<=a)throw Error("sample duration");
  timeline.push([a,1],[b,-1]);work+=b-a;if(work>MAX_WORK)throw Error("work cap");notes.push({...n,a,b});
 }
 timeline.sort((a,b)=>a[0]-b[0]||a[1]-b[1]);let active=0,polyphony=0;
 for(const [,d] of timeline){active+=d;polyphony=Math.max(polyphony,active);if(active>MAX_VOICES||active<0)throw Error("polyphony")}
 const used=new Set(notes.map(n=>n.ch));
 for(const ch of channels.keys())if(!used.has(ch))throw Error("unknown mixer channel");
 const solo=[...channels.values()].some(v=>v.solo);
 const left=new Float32Array(frames),right=new Float32Array(frames);
 for(const n of notes){
  const m=channels.get(n.ch)||{gain:1,pan:0,mute:false,solo:false};
  if(m.mute||(solo&&!m.solo)||m.gain===0)continue;
  const angle=(m.pan+1)*Math.PI/4,lg=m.gain*Math.cos(angle)*0.035*n.vel/127,rg=m.gain*Math.sin(angle)*0.035*n.vel/127;
  const freq=440*2**((n.key-69)/12),kind=family(n.ch,n.program),len=(n.b-n.a)/RATE;
  for(let i=n.a;i<n.b;i++){
   const j=i-n.a,t=j/RATE,phase=2*Math.PI*freq*t;
   // For high notes use a sine to avoid additive partials above Nyquist.
   const v=voiceSample(kind,phase,t,len,n.key,j,freq);
   left[i]+=v*lg;right[i]+=v*rg;
  }
 }
 let peak=0;for(let i=0;i<frames;i++)peak=Math.max(peak,Math.abs(left[i]),Math.abs(right[i]));
 const attenuation=peak>0.95?0.95/peak:1;
 const wav=new Uint8Array(44+frames*6),d=new DataView(wav.buffer);
 const tag=(i,s)=>{for(let k=0;k<s.length;k++)wav[i+k]=s.charCodeAt(k)};
 tag(0,"RIFF");d.setUint32(4,wav.length-8,true);tag(8,"WAVE");tag(12,"fmt ");d.setUint32(16,16,true);d.setUint16(20,1,true);d.setUint16(22,2,true);d.setUint32(24,RATE,true);d.setUint32(28,RATE*6,true);d.setUint16(32,6,true);d.setUint16(34,24,true);tag(36,"data");d.setUint32(40,frames*6,true);
 const pcm24=(at,x)=>{const v=Math.round(x*attenuation*8388607);wav[at]=v&255;wav[at+1]=(v>>>8)&255;wav[at+2]=(v>>>16)&255};
 for(let i=0;i<frames;i++){pcm24(44+6*i,left[i]);pcm24(47+6*i,right[i])}
 return {wav,frames,rate:RATE,polyphony,work,peak,attenuation};
}
if(typeof module!=="undefined"&&module.exports)module.exports={render,family,RATE,MAX_SECONDS,MAX_WORK};
else if(typeof self!=="undefined"&&typeof self.postMessage==="function"&&typeof document==="undefined"){
 self.onmessage=e=>{
  try {
   const r=render(e.data.piece,e.data.mix);
   self.postMessage({ok:true,wav:r.wav,frames:r.frames,rate:r.rate,peak:r.peak,attenuation:r.attenuation},[r.wav.buffer]);
  }catch(_){self.postMessage({ok:false});}
 };
}
