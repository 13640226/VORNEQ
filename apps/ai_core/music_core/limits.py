"""All MUSIC-CORE-V2 resource bounds in one place.

These are LAB contract bounds for synthetic validation. They are explicit so a
later, separately authorized stage can raise them with evidence; they are not
permanent production ceilings.
"""
from types import MappingProxyType

# Time: default rational base 2^6 * 3^2 * 5 * 7. Divisible by PPQ 480 and 960,
# and exact for triplets, quintuplets and septuplets.
DEFAULT_TIME_BASE = 20160
MAX_TIME_BASE = 2_882_880          # 20160 * 11 * 13
MAX_LENGTH_QUARTERS = 65_536       # longest score, in quarter notes
MAX_TEMPO_POINTS = 4_096
MAX_METER_POINTS = 4_096
MAX_KEY_POINTS = 4_096
MIN_BPM_MILLI = 1_000              # 1 BPM
MAX_BPM_MILLI = 1_000_000          # 1000 BPM
MAX_SAMPLE_RATE = 768_000

# Pitch: centi-cents (1/100 cent) relative to MIDI note 0.
CENTICENTS_PER_SEMITONE = 10_000
MAX_SOUNDING_CENTICENTS = 127 * CENTICENTS_PER_SEMITONE + 9_999
MAX_ALTER_CENTICENTS = 30_000      # +/- 3 semitones of notated alteration
MAX_TUNING_ENTRIES = 1_024
MAX_PITCH_DENOMINATOR = 10_000

# Score content.
MAX_TRACKS = 64
MAX_NOTES = 100_000
MAX_EVENTS = 400_000
MAX_SECTIONS = 1_024
MAX_HARMONY = 65_536
MAX_AUTOMATION_LANES = 256
MAX_AUTOMATION_POINTS = 200_000
MAX_METADATA = 64
MAX_TEXT = 120                     # display text (NFC, any script)
MAX_ASCII_LABEL = 40
MAX_VOICES_PER_TRACK = 16

# Step sequencer.
MAX_STEPS = 256
MAX_LOCKS_PER_STEP = 16
MAX_PATTERN_REPEATS = 4_096

# Registry.
MAX_ID_LENGTH = 160
MAX_REGISTRY_RECORDS = 100_000
MAX_PARENTS = 8
MAX_GENRE_DEPTH = 8
MAX_LIST_FIELD = 256
MAX_DISPLAY_NAMES = 16

# Serialization.
MAX_SERIALIZED_BYTES = 64 * 1024 * 1024
MAX_JSON_DEPTH = 32
# Decoder aggregate allocation/work accounting. Units are conservative
# logical charges, NOT a platform-independent measurement of RSS.
MAX_DECODE_CHARGE = 160 * 1024 * 1024
DECODE_VALUE_CHARGE = 96
DECODE_PLAIN_NOTE_CHARGE = 768
DECODE_STRING_CHAR_CHARGE = 12

LIMITS = MappingProxyType({k: v for k, v in dict(globals()).items() if k.isupper() and type(v) is int})
