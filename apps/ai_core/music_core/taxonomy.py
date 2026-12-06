"""Seed registry: an extensible taxonomy skeleton, not musical behaviour.

Every record here is PROPOSED. Genres carry identity, names and parents only;
tempo ranges, grooves, modes and patterns are added per family in later stages
with expert/listening review. Instrument ranges are left full-range (unverified)
on purpose. Device records cite the documents they rely on and stay UNVERIFIED.
Persian dastgah/avaz mode data is intentionally absent: it requires the expert
qualification stage (MUSIC-C03B/C03D) and is not invented here.
"""
from .ids import record_id
from .limits import MAX_SOUNDING_CENTICENTS
from .ownership import OwnerRef
from .registry import (DeviceCapability, GenreProfile, Instrument, LicenseRecord, RecordMeta, Registry,
                       SectionKind, TrackRole, UsagePolicy, VoiceFamily)

SYSTEM = OwnerRef("system", "vorneq")


def _meta(en, fa=None, evidence=()):
    names = (("en", en),) if fa is None else (("en", en), ("fa", fa))
    return RecordMeta(names, SYSTEM, "PROPOSED", tuple(evidence))


def _title(slug_):
    return " ".join(p.capitalize() for p in slug_.replace("_", "-").split("-"))


# family -> (fa name, children). Children are flat slugs; extra parents below.
GENRE_FAMILIES = {
    "pop": ("پاپ", ["modern-pop", "dance-pop", "synth-pop", "cinematic-pop", "dream-pop", "indie-pop", "k-pop",
                    "persian-pop", "electro-pop", "ballad", "acoustic-pop"]),
    "rock-metal": ("راک و متال", ["classic-rock", "hard-rock", "progressive-rock", "alternative-rock",
                                  "psychedelic-rock", "blues-rock", "indie-rock", "heavy-metal", "symphonic-metal",
                                  "progressive-metal", "electronic-rock"]),
    "retro-oldies": ("رترو و قدیمی", ["rock-and-roll", "disco", "1960s", "1970s", "1980s", "1990s", "twist",
                                       "doo-wop", "new-wave", "synthwave", "retro-funk"]),
    "jazz-blues": ("جاز و بلوز", ["swing", "bebop", "smooth-jazz", "jazz-fusion", "latin-jazz", "free-jazz",
                                  "blues", "soul-jazz", "gypsy-jazz"]),
    "rnb-soul-hiphop": ("آراندبی، سول و هیپ‌هاپ", ["soul", "funk", "neo-soul", "rnb", "hip-hop", "rap", "trap",
                                                   "drill", "boom-bap", "lo-fi-hip-hop"]),
    "country": ("کانتری", ["country-rock", "bluegrass", "nashville", "folk-country", "acoustic-country"]),
    "latin": ("لاتین", ["salsa", "samba", "bossa-nova", "bachata", "merengue", "reggaeton", "cumbia", "latin-pop"]),
    "ballroom": ("رقص سالنی", ["waltz", "vienna-waltz", "tango", "foxtrot", "quickstep", "cha-cha", "rumba",
                               "paso-doble"]),
    "classical-cinematic": ("کلاسیک و سینمایی", ["baroque", "classical-era", "romantic", "contemporary-classical",
                                                 "chamber-music", "orchestral", "symphonic", "epic-cinematic",
                                                 "soundtrack", "musical", "wedding", "meditation",
                                                 "documentary-music"]),
    "entertainer": ("سرگرمی", []),
    "easy-listening": ("آرام", []),
    "movie-show": ("فیلم و نمایش", []),
    "traditional-folk": ("سنتی و محلی", ["european-folk", "asian-folk", "african-traditional",
                                         "american-folk", "arabic-traditional"]),
    "persian": ("موسیقی ایرانی", ["persian-classical", "persian-regional"]),
    "psychedelic": ("سایکدلیک", ["psytrance", "goa-trance", "psytrance-full-on", "psytrance-progressive",
                                 "psytrance-dark", "psytrance-forest", "psytrance-hi-tech", "psytrance-twilight",
                                 "psycore", "psybient", "psydub", "psychedelic-ambient", "psychedelic-techno"]),
    "trance": ("ترنس", ["uplifting-trance", "progressive-trance", "vocal-trance", "dream-trance", "tech-trance",
                        "acid-trance", "hard-trance"]),
    "techno": ("تکنو", ["melodic-techno", "minimal-techno", "acid-techno", "industrial-techno", "hard-techno",
                        "deep-techno", "hypnotic-techno", "detroit-techno"]),
    "house": ("هاوس", ["deep-house", "progressive-house", "tech-house", "acid-house", "afro-house", "organic-house",
                       "melodic-house", "tropical-house", "electro-house"]),
    "bass-music": ("بیس", ["drum-and-bass", "jungle", "liquid-dnb", "neurofunk", "dubstep", "breakbeat",
                           "uk-garage", "future-bass", "bass-house"]),
    "experimental-electronic": ("الکترونیک تجربی", ["idm", "glitch", "granular", "drone", "dark-ambient",
                                                    "space-ambient", "downtempo", "chillout", "experimental",
                                                    "industrial", "electro", "modular-synth-music"]),
    "fusion": ("تلفیقی", ["persian-psytrance", "persian-techno", "persian-house", "persian-electronic",
                          "oriental-psytrance", "oriental-techno", "ethnic-house", "persian-jazz", "persian-rock",
                          "persian-ambient", "persian-cinematic", "world-fusion"]),
}
# Second-level groupings.
SUBGENRE_PARENTS = {
    "persian-classical": ["persian"],
    "persian-regional": ["persian", "traditional-folk"],
}
PERSIAN_REGIONAL = {
    "kurdish": "کردی", "lori": "لری", "bakhtiari": "بختیاری", "azeri": "آذری", "gilaki": "گیلکی",
    "mazandarani": "مازندرانی", "khorasani": "خراسانی", "baluchi": "بلوچی", "bandari": "بندری",
}
# Genres with more than one parent (the DAG is the point of the design).
EXTRA_PARENTS = {
    "persian-pop": ["persian"],
    "psychedelic-rock": ["psychedelic"],
    "psytrance": ["trance"],
    "goa-trance": ["trance"],
    "psychedelic-techno": ["techno"],
    "psybient": ["experimental-electronic"],
    "psychedelic-ambient": ["experimental-electronic"],
    "latin-jazz": ["latin"],
    "electronic-rock": ["experimental-electronic"],
    "persian-psytrance": ["psytrance", "persian"],
    "persian-techno": ["techno", "persian"],
    "persian-house": ["house", "persian"],
    "persian-electronic": ["persian", "experimental-electronic"],
    "oriental-psytrance": ["psytrance"],
    "oriental-techno": ["techno"],
    "ethnic-house": ["house", "traditional-folk"],
    "persian-jazz": ["jazz-blues", "persian"],
    "persian-rock": ["rock-metal", "persian"],
    "persian-ambient": ["experimental-electronic", "persian"],
    "persian-cinematic": ["classical-cinematic", "persian"],
    "world-fusion": ["traditional-folk"],
    "acid-techno": ["acid-house"],
}
# Psytrance sub-styles hang under psytrance as well as the family.
for _g in ("psytrance-full-on", "psytrance-progressive", "psytrance-dark", "psytrance-forest", "psytrance-hi-tech",
           "psytrance-twilight", "psycore"):
    EXTRA_PARENTS.setdefault(_g, []).append("psytrance")

SECTION_KINDS = {
    "ARRANGER": ["intro", "main", "variation", "fill-in", "break", "ending", "transition"],
    "ELECTRONIC": ["build-up", "drop", "breakdown", "riser", "outro"],
    "FORM": ["part", "verse", "pre-chorus", "chorus", "bridge", "coda", "solo"],
    "PERSIAN": ["daramad", "gusheh", "forud", "owj", "tasnif", "chaharmezrab", "reng", "pishdaramad", "avaz"],
}
ROLES = {
    "rhythm-1": "FIXED", "rhythm-2": "FIXED", "drums": "FIXED", "percussion": "FIXED", "bass": "ROOT",
    "chord-1": "CHORD_TONES", "chord-2": "CHORD_TONES", "pad": "CHORD_TONES", "phrase-1": "MELODIC_TRANSPOSE",
    "phrase-2": "MELODIC_TRANSPOSE", "lead": "MELODIC_TRANSPOSE", "arp": "CHORD_TONES", "fx": "FIXED",
    "melody": "SCALE_DEGREES", "harmony": "CHORD_TONES", "generic": "FIXED",
}
FAMILIES = {
    "piano": "پیانو", "electric-piano": "پیانوی الکتریک", "organ": "ارگ", "accordion": "آکاردئون",
    "strings": "زهی", "brass": "بادی برنجی", "woodwind": "بادی چوبی", "choir": "کُر",
    "acoustic-guitar": "گیتار آکوستیک", "electric-guitar": "گیتار الکتریک", "bass": "باس",
    "percussion": "کوبه‌ای", "pad": "پد", "synth": "سینتی‌سایزر", "drum-kit": "درام", "ensemble": "گروه",
    "plucked": "زخمه‌ای", "bowed": "آرشه‌ای", "wind": "بادی", "vocal": "آواز", "sound-fx": "افکت صوتی",
}
INSTRUMENTS = {
    # Persian
    "tar": ("تار", "plucked", "persian"), "setar": ("سه‌تار", "plucked", "persian"),
    "santur": ("سنتور", "percussion", "persian"), "kamancheh": ("کمانچه", "bowed", "persian"),
    "ney": ("نی", "wind", "persian"), "oud": ("عود", "plucked", "persian"),
    "qanun": ("قانون", "plucked", "persian"), "rubab": ("رباب", "plucked", "persian"),
    "tombak": ("تنبک", "percussion", "persian"), "daf": ("دف", "percussion", "persian"),
    "dayereh": ("دایره", "percussion", "persian"), "dohol": ("دهل", "percussion", "persian"),
    "sorna": ("سرنا", "wind", "persian"), "dotar": ("دوتار", "plucked", "persian"),
    "tanbur": ("تنبور", "plucked", "persian"), "gheychak": ("قیچک", "bowed", "persian"),
    # Orchestral
    "violin": (None, "strings", "orchestral"), "viola": (None, "strings", "orchestral"),
    "cello": (None, "strings", "orchestral"), "double-bass": (None, "strings", "orchestral"),
    "flute": (None, "woodwind", "orchestral"), "clarinet": (None, "woodwind", "orchestral"),
    "oboe": (None, "woodwind", "orchestral"), "bassoon": (None, "woodwind", "orchestral"),
    "trumpet": (None, "brass", "orchestral"), "trombone": (None, "brass", "orchestral"),
    "french-horn": (None, "brass", "orchestral"), "tuba": (None, "brass", "orchestral"),
    "harp": (None, "plucked", "orchestral"), "timpani": (None, "percussion", "orchestral"),
    # World
    "sitar": (None, "plucked", "world"), "tabla": (None, "percussion", "world"),
    "bansuri": (None, "wind", "world"), "duduk": (None, "wind", "world"), "baglama": (None, "plucked", "world"),
    "erhu": (None, "bowed", "world"), "koto": (None, "plucked", "world"), "shakuhachi": (None, "wind", "world"),
    "bandoneon": (None, "accordion", "world"), "accordion": (None, "accordion", "world"),
}

GENOS_EVIDENCE = (
    "Yamaha Genos Reference Manual PO-H0 v2.10 p.142-147 MIDI settings",
    "Yamaha Genos Reference Manual PO-H0 v2.10 p.162 USB does not carry audio",
    "Yamaha Genos Reference Manual PO-H0 v2.10 p.43-45 Scale Tune",
    "Yamaha Genos Specs au.yamaha.com connectivity",
)


def core_records():
    recs = []
    genre_parents = {}
    genre_fa = {}
    for fam, (fa, children) in GENRE_FAMILIES.items():
        genre_parents.setdefault(fam, [])
        genre_fa[fam] = fa
        for c in children:
            genre_parents.setdefault(c, []).extend(SUBGENRE_PARENTS.get(c, [fam]))
    for reg, fa in PERSIAN_REGIONAL.items():
        genre_parents.setdefault(reg, []).append("persian-regional")
        genre_fa[reg] = fa
    for g, extra in EXTRA_PARENTS.items():
        genre_parents.setdefault(g, []).extend(extra)
    for g, parents in genre_parents.items():
        rid = "vorneq:genre:" + g
        recs.append(GenreProfile(rid, _meta(_title(g), genre_fa.get(g)),
                                 tuple(sorted({"vorneq:genre:" + p for p in parents}))))
    for cat, kinds in SECTION_KINDS.items():
        for k in kinds:
            recs.append(SectionKind("vorneq:section:" + k, _meta(_title(k)), cat))
    for fam, fa in FAMILIES.items():
        recs.append(VoiceFamily("vorneq:family:" + fam, _meta(_title(fam), fa)))
    for role, rule in ROLES.items():
        recs.append(TrackRole("vorneq:role:" + role, _meta(_title(role)), rule))
    for inst, (fa, fam, tradition) in INSTRUMENTS.items():
        recs.append(Instrument("vorneq:instrument:" + inst, _meta(_title(inst), fa), "vorneq:family:" + fam,
                               0, MAX_SOUNDING_CENTICENTS, (tradition,)))
    recs.append(UsagePolicy("vorneq:policy:hardware-voice-owner-only",
                            _meta("Hardware voice, device owner only"), True, True, False, False, False,
                            "OWNER_ONLY", True))
    recs.append(UsagePolicy("vorneq:policy:user-created", _meta("User created sound"), True, True, False, False,
                            False, "OWNER_ONLY", False))
    recs.append(LicenseRecord("vorneq:license:unknown", _meta("Unknown license"), "UNKNOWN", "Unknown", "PENDING"))
    recs.append(DeviceCapability("vorneq:device:generic-midi", _meta("Generic MIDI 1.0 device"), "generic", "midi"))
    recs.append(DeviceCapability(
        "device.yamaha.genos:device:genos", _meta("Yamaha Genos (first generation)", None, GENOS_EVIDENCE),
        "yamaha", "genos", "*",
        transports=("DIGITAL_OUT", "INTERNAL_WAV_RECORDER", "LINE_OUT", "MIDI_DIN", "USB_MIDI"),
        input_messages=("CC", "CLOCK", "NOTE", "PITCH_BEND", "PROGRAM"),
        output_messages=("CC", "CLOCK", "NOTE", "PITCH_BEND", "PROGRAM"),
        audio_over_usb=False, tuning_capability="SCALE_TABLE_12", midi_channels=32))
    for vendor, model, title in (("korg", "pa5x", "KORG Pa5X"), ("roland", "e-a7", "Roland E-A7"),
                                 ("ketron", "event", "Ketron EVENT"), ("casio", "ct-x", "Casio CT-X")):
        recs.append(DeviceCapability("device.%s.%s:device:%s" % (vendor, model, model),
                                     _meta(title + " (profile placeholder, documents not yet reviewed)"),
                                     vendor, model))
    return tuple(recs)


def core_registry(extra=()):
    return Registry(core_records() + tuple(extra))


assert record_id("vorneq:genre:persian-psytrance", "genre")
