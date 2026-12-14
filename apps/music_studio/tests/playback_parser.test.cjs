"use strict";
const assert = require("node:assert/strict");
const test = require("node:test");
const {parseMidi} = require("../static/music_studio/playback.js");
function vlq(n) {
    const bytes = [n & 127];
    while ((n >>= 7) > 0) bytes.unshift((n & 127) | 128);
    return bytes;
}
function track(bytes) {
    const h = Buffer.alloc(8); h.write("MTrk"); h.writeUInt32BE(bytes.length,4);
    return Buffer.concat([h,Buffer.from(bytes)]);
}
function midi({badOff=false, extra=[]}={}) {
    const h = Buffer.from([77,84,104,100,0,0,0,6,0,1,0,2,1,224]);
    const conductor = track([0,255,81,3,7,161,32,...vlq(480),255,81,3,15,66,64,...vlq(480),255,47,0]);
    const notes = track([0,192,0,0,144,60,90,...vlq(960),128,badOff?61:60,0,0,255,47,0]);
    return Buffer.concat([h,conductor,notes,Buffer.from(extra)]);
}
test("tempo change integrates duration across a held note", () => {
    const p=parseMidi(midi()); assert.equal(p.duration,1.5);
    assert.equal(p.notes.length,1); assert.equal(p.notes[0].start,0);
    assert.equal(p.notes[0].end,1.5); assert.equal(p.notes[0].key,60);
});
test("truncated, trailing, unmatched note-off, unsupported division, oversize refused", () => {
    const badDivision=midi();badDivision[13]=1;
    for(const b of [midi().subarray(0,-1),midi({extra:[0]}),midi({badOff:true}),badDivision,new Uint8Array(262145)]) assert.throws(()=>parseMidi(b));
});

const {readBoundedMidi}=require("../static/music_studio/playback.js");
function response(chunks, length, type="audio/midi") {
    let cancelled=false;
    const body=new ReadableStream({start(c){for(const chunk of chunks)c.enqueue(chunk);c.close();},cancel(){cancelled=true;}});
    return {ok:true,headers:new Headers({"Content-Type":type,"Content-Length":String(length)}),body,get cancelled(){return cancelled;}};
}
test("bounded MIDI stream accepts exactly declared bytes", async()=>{
    const b=midi();
    const result=await readBoundedMidi(response([b.subarray(0,14),b.subarray(14)],b.length));
    assert.deepEqual(result,new Uint8Array(b));
    assert.equal(parseMidi(result).duration,1.5);
});
test("bounded MIDI stream rejects overflow, truncation and invalid headers", async()=>{
    const b=midi();
    for(const r of [response([b],b.length-1),response([b],b.length+1),response([b],262145),response([b],13),response([b],"1e2"),response([b],b.length,"text/html"),{ok:true,headers:new Headers({"Content-Type":"audio/midi","Content-Length":"20"}),body:null}])
        await assert.rejects(readBoundedMidi(r));
});

function denseMidi(rounds=64, extraVoice=false) {
    const channels=extraVoice?[0,1,2,3,4]:[0,1,2,3];
    const h=Buffer.from([77,84,104,100,0,0,0,6,0,1,0,channels.length+1,1,224]);
    const conductor=track([0,255,81,3,7,161,32,...vlq(rounds*120),255,47,0]);
    const tracks=channels.map(ch=>{
        const events=[0,192+ch,0], count=ch===4?1:16;
        for(let i=0;i<rounds;i++){
            for(let k=0;k<count;k++)events.push(...vlq(k?0:i?60:0),144+ch,48+ch*16+k,90);
            for(let k=0;k<count;k++)events.push(...vlq(k?0:60),128+ch,48+ch*16+k,0);
        }
        events.push(...vlq(60),255,47,0);
        return track(events);
    });
    return Buffer.concat([h,conductor,...tracks]);
}
test("4096 notes and 64 simultaneous voices are admitted",()=>{
    const p=parseMidi(denseMidi());
    assert.equal(p.notes.length,4096);assert.equal(p.duration,8);
    assert.equal(p.notes.filter(n=>n.start===0).length,64);
});
test("reject more than 4096 notes or 64 simultaneous voices",()=>{
    assert.throws(()=>parseMidi(denseMidi(65)),/note cap/);
    assert.throws(()=>parseMidi(denseMidi(1,true)),/polyphony/);
});
