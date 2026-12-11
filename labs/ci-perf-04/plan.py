"""Predictive scheduling of intact, original Django test modules."""
import math,statistics,hashlib,json
SLOTS=tuple(range(1,9))
CORE="apps.ai_core.tests."
LEDGER="apps.ai_ledger.tests."
UNITS={
 "ai-selection":("AI",CORE+"test_ai_10_02_mock_selection"),
 "ai-recovery":("AI",CORE+"test_ai_request_recovery"),
 "ai-input":("AI",CORE+"test_chat_input_budget"),
 "ai-models":("AI",CORE+"test_ai_10_04_model_selection"),
 "voice":("VOICE_MEDIA",CORE+"test_voice_core_v1"),
 "media-units":("VOICE_MEDIA",CORE+"test_media_contracts_units"),
 "media-v2":("VOICE_MEDIA",CORE+"test_media_contracts_v2"),
 "multimodal":("VOICE_MEDIA",CORE+"test_multimodal_lab"),
 "music-core":("MUSIC",CORE+"test_music_core_v2"),
 "music-core-immutability":("MUSIC",CORE+"test_music_core_v2_fix07"),
 "music-studio":("MUSIC","apps.music_studio.tests.test_music_studio_01"),
 "musicxml":("MUSIC",CORE+"test_music_studio_01_musicxml"),
 "image-generation":("IMAGE",CORE+"test_image_generation_v1"),
 "image-settlement":("IMAGE",CORE+"test_image_settlement_v1"),
 "image-paid-worker":("IMAGE",CORE+"test_image_paid_worker_v1"),
 "image-recovery":("IMAGE",CORE+"test_ops02_image_job_recovery"),
 "ledger-unit":("LEDGER",LEDGER+"test_ledger_unit"),
 "ledger-postgres":("LEDGER",LEDGER+"test_ledger_postgres"),
 "ledger-image-control":("LEDGER",LEDGER+"test_ledger_image_control"),
 "ledger-prepaid":("LEDGER",LEDGER+"test_chat_prepaid_only"),
}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")
def digest(x):return hashlib.sha256(canon(x)).hexdigest()
def static():
    return {str(s):[u for i,u in enumerate(UNITS) if i%8+1==s] for s in SLOTS}
def validate(a):
    need(set(a)=={str(s) for s in SLOTS},"slot inventory")
    flat=[u for s in SLOTS for u in a[str(s)]]
    need(len(flat)==len(UNITS) and set(flat)==set(UNITS),"unit omitted or duplicated")
    need(all(1<=len(a[str(s)])<=5 for s in SLOTS),"unit bounds")
def positive(x):return type(x) in (float,int) and math.isfinite(x) and x>0
def predict(cal,observations):
    need(set(cal)==set(SLOTS) and set(observations)==set(UNITS),"predictor roster")
    need(all(positive(v) for v in cal.values()),"calibration cost")
    center=statistics.median(cal.values())
    c={s:max(.5*center,min(2*center,cal[s])) for s in SLOTS}
    weights={}
    for u,r in observations.items():
        s=r["slot"];need(s in SLOTS and u in static()[str(s)],"static observation origin")
        need(all(positive(r[k]) for k in ("native_s","copy_s","check_s","prepare_s")),"invalid task timing")
        # Use the actual suite cost, not AST method counts. Prep is separately shared.
        weights[u]=max(1,round((r["native_s"]+r["copy_s"]+r["check_s"])/c[s]*1000000))
    def duration(u,s):return max(1,round(weights[u]*c[s]))
    fixed=static()
    a={str(s):[] for s in SLOTS};load={s:0 for s in SLOTS}
    for idx,u in enumerate(sorted(UNITS,key=lambda u:(-weights[u],u))):
        available=[s for s in SLOTS if len(a[str(s)])<5 and (idx>=8 or not a[str(s)])]
        s=min(available,key=lambda s:(load[s]+duration(u,s),s))
        a[str(s)].append(u);load[s]+=duration(u,s)
    validate(a);validate(fixed)
    old=max(sum(duration(u,s) for u in fixed[str(s)]) for s in SLOTS)
    new=max(load.values())
    if new>old:a=fixed;new=old
    return dict(policy="native-lpt-v1",static=fixed,adaptive=a,calibration_costs={str(s):c[s] for s in SLOTS},
        unit_weights=weights,modeled_static_us=old,modeled_adaptive_us=new,modeled_ratio=old/new,
        observation_sha256=digest(observations))
