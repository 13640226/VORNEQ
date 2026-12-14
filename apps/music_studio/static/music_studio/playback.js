/* MUSIC-PLAYBACK-01: restricted native SMF1 reader and local Web Audio preview.
 * Only VORNEQ's generated note/program/tempo subset is admitted. No external
 * MIDI input, soundfonts, Web MIDI, network provider or autoplay.
 */
(function () {
    "use strict";
    const MAX_BYTES = 262144, MAX_NOTES = 4096, MAX_SECONDS = 300, MAX_VOICES = 64;
    const LOOKAHEAD = 2, MAX_SCHEDULED = 512, START_LEAD = 0.1, FETCH_TIMEOUT_MS = 15000;
    async function readBoundedMidi(response) {
        const length = response.headers.get("Content-Length") || "";
        if (!response.ok || response.headers.get("Content-Type") !== "audio/midi" ||
            !/^\d+$/.test(length) || !Number.isSafeInteger(Number(length)) ||
            Number(length) < 14 || Number(length) > MAX_BYTES || !response.body) {
            if (response.body) await response.body.cancel().catch(() => {});
            throw Error("response");
        }
        const data = new Uint8Array(Number(length));
        const reader = response.body.getReader();
        let offset = 0;
        try {
            while (true) {
                const {done, value} = await reader.read();
                if (done) break;
                if (!(value instanceof Uint8Array) || value.length > data.length - offset) throw Error("response size");
                data.set(value, offset); offset += value.length;
            }
            if (offset !== data.length) throw Error("response length");
            return data;
        } catch (error) {
            await reader.cancel().catch(() => {});
            throw error;
        } finally { reader.releaseLock(); }
    }
    function parseMidi(buffer) {
        const a = new Uint8Array(buffer);
        if (a.length < 14 || a.length > MAX_BYTES) throw Error("size");
        let p = 0, end = a.length;
        function read() { if (p >= end) throw Error("truncated"); return a[p++]; }
        function u16() { return read() * 256 + read(); }
        function u32() { return read() * 16777216 + read() * 65536 + read() * 256 + read(); }
        function tag(s) { for (const c of s) if (read() !== c.charCodeAt(0)) throw Error("tag"); }
        function vlq() {
            let v = 0;
            for (let i = 0; i < 4; i++) {
                const b = read(); v = v * 128 + (b & 127);
                if (!(b & 128)) return v;
            }
            throw Error("vlq");
        }
        tag("MThd");
        if (u32() !== 6 || u16() !== 1) throw Error("format");
        const tracks = u16(), ppq = u16();
        if (tracks < 2 || tracks > 17 || ppq !== 480) throw Error("division");
        const tempos = [], notes = [], channels = new Set();
        let finalTick = -1;
        for (let tr = 0; tr < tracks; tr++) {
            end = a.length; tag("MTrk"); const len = u32();
            end = p + len; if (end > a.length) throw Error("track size");
            let tick = 0, done = false, channel = null, program = null;
            const active = new Map();
            while (p < end && !done) {
                tick += vlq(); if (tick > 491520) throw Error("tick");
                const status = read();
                if (status === 255) {
                    const kind = read(), size = vlq();
                    if (p + size > end) throw Error("meta size");
                    if (kind === 47 && size === 0) { done = true; continue; }
                    if (kind === 81 && size === 3 && tr === 0) {
                        const us = read() * 65536 + read() * 256 + read();
                        if (us < 150000 || us > 3000000 || tempos.length >= 256 ||
                            (!tempos.length ? tick !== 0 : tick <= tempos.at(-1).tick)) throw Error("tempo");
                        tempos.push({tick, us}); continue;
                    }
                    if (!((kind === 3 && size <= 40) ||
                          (tr === 0 && ((kind === 88 && size === 4) || (kind === 89 && size === 2))))) throw Error("meta");
                    p += size; continue;
                }
                const cmd = status & 240, ch = status & 15;
                if (tr === 0 || ![128, 144, 192].includes(cmd)) throw Error("event");
                if (channel === null) {
                    if (channels.has(ch)) throw Error("channel");
                    channels.add(ch); channel = ch;
                }
                if (ch !== channel) throw Error("channel");
                const key = read(); if (key > 127) throw Error("data");
                if (cmd === 192) {
                    if (tick !== 0 || program !== null || ch === 9) throw Error("program");
                    program = key; continue;
                }
                if (ch !== 9 && program === null) throw Error("program missing");
                const vel = read(); if (vel > 127) throw Error("velocity");
                if (cmd === 144 && vel !== 0) {
                    if (active.has(key) || notes.length + active.size >= MAX_NOTES) throw Error("note cap");
                    active.set(key, {tick, vel});
                } else {
                    const n = active.get(key);
                    if (!n || tick <= n.tick) throw Error("note off");
                    active.delete(key);
                    notes.push({tick: n.tick, endTick: tick, key, vel: n.vel, ch, program: program || 0});
                    if (notes.length > MAX_NOTES) throw Error("note cap");
                }
            }
            if (!done || p !== end || active.size) throw Error("track end");
            if (tr === 0) finalTick = tick;
            else if (tick !== finalTick) throw Error("duration");
        }
        if (p !== a.length || !tempos.length || !notes.length || tempos.at(-1).tick >= finalTick) throw Error("score");
        let elapsed = 0;
        for (let i = 0; i < tempos.length; i++) {
            if (i) elapsed += (tempos[i].tick - tempos[i-1].tick) * tempos[i-1].us / (ppq * 1e6);
            tempos[i].time = elapsed;
        }
        function seconds(tick) {
            let lo = 0, hi = tempos.length - 1;
            while (lo < hi) {
                const mid = Math.ceil((lo + hi) / 2);
                if (tempos[mid].tick <= tick) lo = mid; else hi = mid - 1;
            }
            const t = tempos[lo]; return t.time + (tick - t.tick) * t.us / (ppq * 1e6);
        }
        const duration = seconds(finalTick);
        if (!(duration > 0 && duration <= MAX_SECONDS)) throw Error("duration cap");
        const timeline = [];
        for (const n of notes) {
            n.start = seconds(n.tick); n.end = seconds(n.endTick);
            timeline.push([n.start, 1], [n.end, -1]);
        }
        timeline.sort((x,y) => x[0]-y[0] || x[1]-y[1]);
        let voices = 0;
        for (const e of timeline) { voices += e[1]; if (voices > MAX_VOICES || voices < 0) throw Error("polyphony"); }
        notes.sort((x,y) => x.start-y.start || x.ch-y.ch || x.key-y.key);
        return {notes, duration};
    }

    function mount(root) {
        const play = root.querySelector("[data-play]"), pause = root.querySelector("[data-pause]"),
            stop = root.querySelector("[data-stop]"), volume = root.querySelector("[data-volume]"),
            progress = root.querySelector("[data-progress]"), time = root.querySelector("[data-time]"),
            status = root.querySelector("[data-status]");
        const Audio = window.AudioContext || window.webkitAudioContext;
        if (!Audio) { status.textContent = root.dataset.error; return; }
        let ctx = null, master = null, piece = null, timer = null, generation = 0,
            controller = null, state = "ready", pos = 0, origin = 0, next = 0, resumeFrom = 0;
        const live = new Set(), buses = new Map(), mix = new Map(), waves = new Map();
        const mixer = root.querySelector("[data-mixer]");
        const exportWav = root.querySelector("[data-export-wav]"), exportStatus = root.querySelector("[data-export-status]");
        let renderWorker = null, renderTimer = null, renderUrl = null, renderUrlTimer = null;
        function exportUi(message) {
            if (!exportWav) return;
            exportWav.disabled = !piece || !!renderWorker || !["playing","paused"].includes(state);
            if (message !== undefined) exportStatus.textContent = exportStatus.dataset[message];
        }
        function cancelRender() {
            if (renderTimer !== null) clearTimeout(renderTimer); renderTimer=null;
            if (renderWorker) renderWorker.terminate(); renderWorker=null;
            if (renderUrlTimer !== null) clearTimeout(renderUrlTimer); renderUrlTimer=null;
            if (renderUrl) URL.revokeObjectURL(renderUrl); renderUrl=null;
        }
        if (exportWav) exportWav.addEventListener("click", () => {
            if (exportWav.disabled || !piece || renderWorker) return;
            cancelRender();
            try {
                const workerUrl = new URL(exportWav.dataset.worker, location.href);
                if (workerUrl.origin !== location.origin) throw Error("worker origin");
                const worker = new Worker(workerUrl);
                renderWorker = worker; exportUi("rendering");
                function finish(message) {
                    if (renderWorker !== worker) return;
                    clearTimeout(renderTimer); renderTimer=null;
                    worker.terminate(); renderWorker=null; exportUi(message);
                }
                worker.onerror = () => finish("error");
                worker.onmessage = e => {
                    if (renderWorker !== worker) return;
                    const r=e.data;
                    if (!r || r.ok !== true || !(r.wav instanceof Uint8Array) ||
                        !Number.isInteger(r.frames) || r.frames < 1 || r.frames > 2880000 ||
                        r.rate !== 48000 || r.wav.length !== 44+6*r.frames ||
                        !Number.isFinite(r.peak) || !Number.isFinite(r.attenuation) ||
                        r.attenuation <= 0 || r.attenuation > 1) { finish("error"); return; }
                    try {
                        renderUrl=URL.createObjectURL(new Blob([r.wav],{type:"audio/wav"}));
                        const a=document.createElement("a"); a.href=renderUrl; a.download="vorneq-preview-48k24.wav";
                        root.append(a); try { a.click(); } finally {a.remove();}
                        renderUrlTimer=setTimeout(()=>{if(renderUrl)URL.revokeObjectURL(renderUrl);renderUrl=null;renderUrlTimer=null;},30000);
                        finish(r.attenuation<1?"attenuated":"done");
                    } catch (_) { cancelRender(); exportUi("error"); }
                };
                renderTimer=setTimeout(()=>finish("error"),30000);
                worker.postMessage({piece,mix:Object.fromEntries([...mix].map(([ch,m])=>[ch,{...m}]))});
            } catch (_) { cancelRender(); exportUi("error"); }
        });
        function updateMix() {
            const solo = [...mix.values()].some(m => m.solo);
            for (const [ch,b] of buses) {
                const m = mix.get(ch);
                b.gain.gain.setTargetAtTime(m.mute || (solo && !m.solo) ? 0 : m.gain, ctx.currentTime, .02);
                b.pan.pan.setTargetAtTime(m.pan, ctx.currentTime, .02);
            }
        }
        function prepareMixer() {
            for (const n of piece.notes) {
                if (!mix.has(n.ch)) mix.set(n.ch, {gain:1,pan:0,mute:false,solo:false});
            }
            if (!mixer) return;
            if (!ctx.createStereoPanner) throw Error("stereo mixer unavailable");
            for (const [ch] of mix) {
                const gain=ctx.createGain(), pan=ctx.createStereoPanner();
                gain.gain.value=mix.get(ch).mute || ([...mix.values()].some(m=>m.solo) && !mix.get(ch).solo) ? 0 : mix.get(ch).gain;
                pan.pan.value=mix.get(ch).pan;
                gain.connect(pan); pan.connect(master); buses.set(ch,{gain,pan});
            }
            if (!mixer.childElementCount) {
                for (const [ch,m] of mix) {
                    const row=document.createElement("fieldset"); row.dataset.channel=String(ch);
                    const legend=document.createElement("legend"); legend.textContent=mixer.dataset.channel+" "+(ch+1); row.append(legend);
                    for (const key of ["gain","pan","mute","solo"]) {
                        const label=document.createElement("label"), input=document.createElement("input");
                        label.textContent=mixer.dataset[key]+" "; input.dataset.mix=key;
                        input.setAttribute("aria-label", legend.textContent+" — "+mixer.dataset[key]);
                        if (key==="gain" || key==="pan") {
                            input.type="range"; input.min=key==="gain"?"0":"-100"; input.max="100"; input.value=String(m[key]*100);
                            input.step="1"; input.dir="ltr";
                        } else {input.type="checkbox";input.checked=m[key];}
                        input.addEventListener("input",()=>{m[key]=input.type==="checkbox"?input.checked:Number(input.value)/100;if(ctx)updateMix();});
                        label.append(input);row.append(label);
                    }
                    mixer.append(row);
                }
            }
            updateMix();
        }
        function fmt(v) { const s = Math.floor(v); return Math.floor(s/60) + ":" + String(s%60).padStart(2,"0"); }
        function ui(s) {
            state = s; status.textContent = root.dataset[s];
            play.disabled = s === "loading" || s === "playing";
            pause.disabled = s !== "playing"; stop.disabled = s === "ready" || s === "error";
            progress.max = piece ? piece.duration : 1;
            progress.value = pos;
            time.textContent = fmt(pos) + " / " + fmt(piece ? piece.duration : 0);
            exportUi();
        }
        function silence() {
            if (timer !== null) clearInterval(timer); timer = null;
            for (const v of live) { try { v.osc.stop(); } catch (_) {} v.osc.disconnect(); v.gain.disconnect(); }
            live.clear();
            for (const b of buses.values()) { b.gain.disconnect(); b.pan.disconnect(); } buses.clear(); waves.clear();
            if (ctx) { const c = ctx; ctx = null; master = null; c.close().catch(() => {}); }
        }
        function reset(s) {
            generation++; if (controller) controller.abort(); controller = null;
            silence(); pos = 0; next = 0; piece = null; mix.clear(); if(mixer)mixer.replaceChildren(); cancelRender(); exportUi("idle"); ui(s);
        }
        function voice(n, from) {
            if (!ctx || live.size >= MAX_SCHEDULED) throw Error("scheduled voice cap");
            const at = origin + Math.max(n.start, from);
            const length = Math.min(n.end - Math.max(n.start, from), n.ch === 9 ? 0.12 : Infinity);
            if (length <= 0) return;
            if (at < ctx.currentTime) throw Error("missed audio deadline");
            const osc = ctx.createOscillator(), gain = ctx.createGain();
            const freq = 440 * Math.pow(2, (n.key-69)/12);
            const family = n.ch===9?"drums":n.program<8?"piano":n.program>=24&&n.program<32?"guitar":n.program>=32&&n.program<40?"bass":n.program>=40&&n.program<56?"strings":"other";
            const coefficients={piano:[0,.7,.2,.1],guitar:[0,.65,.23,0,.12],bass:[0,.85,.15],strings:[0,.65,.2,.15],other:[0,1]};
            if (n.ch===9) osc.type="triangle";
            else {
                const cutoff=Math.min(coefficients[family].length-1,Math.ceil(ctx.sampleRate/(2*freq))-1);
                if(cutoff<1)throw Error("nyquist");
                const key=family+":"+cutoff;
                if(!waves.has(key)) {
                    const harmonics=Float32Array.from(coefficients[family].slice(0,cutoff+1));
                    waves.set(key,ctx.createPeriodicWave(new Float32Array(harmonics.length),harmonics,{disableNormalization:true}));
                }
                osc.setPeriodicWave(waves.get(key));
            }
            osc.frequency.value = n.ch === 9 ? Math.max(50, Math.min(800, freq)) : freq;
            const peak = 0.035 * n.vel/127;
            const attack = Math.min(family==="strings"?.09:.012, length/3);
            gain.gain.setValueAtTime(0, at);
            gain.gain.linearRampToValueAtTime(peak, at+attack);
            gain.gain.linearRampToValueAtTime(0, at+length);
            osc.connect(gain); gain.connect(buses.get(n.ch)?.gain || master);
            const v = {osc,gain}; live.add(v);
            osc.onended = () => { live.delete(v); osc.disconnect(); gain.disconnect(); };
            osc.start(at); osc.stop(at+length);
        }
        function tick() {
            if (state !== "playing" || !ctx) return;
            try {
                pos = Math.min(piece.duration, Math.max(0, ctx.currentTime-origin));
                while (next < piece.notes.length && piece.notes[next].start <= pos+LOOKAHEAD) {
                    const n = piece.notes[next];
                    if (n.end <= resumeFrom) { next++; continue; }
                    // Defer future voices when the bounded queue is full.
                    // Never defer past the actual audio-clock deadline.
                    if (origin + Math.max(n.start, resumeFrom) < ctx.currentTime)
                        throw Error("missed audio deadline");
                    if (live.size >= MAX_SCHEDULED) break;
                    voice(n,resumeFrom); next++;
                }
                if (pos >= piece.duration) {
                    if (next !== piece.notes.length) throw Error("incomplete schedule");
                    reset("ready"); return;
                }
                progress.value = pos; time.textContent = fmt(pos)+" / "+fmt(piece.duration);
            } catch (_) { reset("error"); }
        }
        async function begin() {
            if (state === "loading" || state === "playing") return;
            const id = ++generation; ui("loading");
            try {
                ctx = new Audio(); master = ctx.createGain();
                master.gain.value = Math.min(1, Math.max(0, Number(volume.value)/100));
                const compressor = ctx.createDynamicsCompressor(); master.connect(compressor); compressor.connect(ctx.destination);
                const activeCtx = ctx;
                await activeCtx.resume(); if (id !== generation) return;
                if (activeCtx.state !== "running") throw Error("audio unavailable");
                activeCtx.addEventListener("statechange", () => {
                    if (ctx === activeCtx && state === "playing" && activeCtx.state !== "running") reset("error");
                });
                if (!piece) {
                    const request = new AbortController(); controller = request;
                    const timeout = setTimeout(() => request.abort(), FETCH_TIMEOUT_MS);
                    try {
                        const response = await fetch(root.dataset.src, {credentials:"same-origin", cache:"no-store", redirect:"error", signal:request.signal});
                        const data = await readBoundedMidi(response);
                        if (id !== generation) return;
                        piece = parseMidi(data);
                    } finally {
                        clearTimeout(timeout);
                        if (controller === request) controller = null;
                    }
                }
                if (ctx.state !== "running") throw Error("audio interrupted");
                prepareMixer();
                resumeFrom = pos;
                origin = ctx.currentTime+START_LEAD-resumeFrom; next = 0;
                ui("playing"); tick();
                if (state === "playing") timer = setInterval(tick, 25);
            } catch (_) { if (id === generation) reset("error"); }
        }
        play.addEventListener("click", begin);
        pause.addEventListener("click", () => {
            if (state !== "playing" || !ctx) return;
            pos = Math.min(piece.duration,Math.max(0,ctx.currentTime-origin));
            generation++; silence(); ui("paused");
        });
        stop.addEventListener("click", () => reset("ready"));
        volume.addEventListener("input", () => { if (master && ctx) master.gain.setTargetAtTime(Math.min(1, Math.max(0, Number(volume.value)/100)), ctx.currentTime, .02); });
        window.addEventListener("pagehide", () => reset("ready"));
        document.addEventListener("visibilitychange", () => { if (document.hidden) reset("ready"); });
        ui("ready");
    }
    if (typeof module !== "undefined" && module.exports) module.exports = {parseMidi, readBoundedMidi};
    if (typeof document !== "undefined") document.querySelectorAll("[data-ms-player]").forEach(mount);
})();
