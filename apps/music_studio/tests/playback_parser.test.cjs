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
