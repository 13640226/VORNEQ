"""Extensible registries: genre, groove, mode, section kind, track role, style,
voice family, instrument, voice, license, usage policy, sound source, device.

Everything here is data with a stable URN id (see ids.py). Adding a genre,
style, voice or device is adding a record, never changing code. A Registry is
immutable once built and validates every cross-reference, namespace rule and
the genre DAG (acyclic, bounded depth) at construction.
"""
import re
from .immutable import ContractMeta, sealed_dataclass
from types import MappingProxyType
from threading import Lock

from .errors import CoreError, boolean, integer, require, tuple_of
from .ids import ascii_label, display_names, display_text, id_parts, optional_id, record_id, slug
from .limits import (MAX_BPM_MILLI, MAX_DISPLAY_NAMES, MAX_GENRE_DEPTH, MAX_LIST_FIELD,
                     MAX_PARENTS, MAX_REGISTRY_RECORDS, MAX_SOUNDING_CENTICENTS, MIN_BPM_MILLI)
from .ownership import OwnerRef
from .pitch import STEP_SEMITONES
from .sequencer import StepPattern
from .time import ALLOWED_METER_DENOMINATORS, MusicTime, ZERO, music_time

STATUSES = ("PROPOSED", "EXPERT_REVIEWED", "QUALIFIED", "DEPRECATED")
_EVIDENCE = re.compile(r"\A[A-Za-z0-9 :_./#()+,-]{1,160}\Z")


def _ids(value, kind, code, max_len=MAX_LIST_FIELD, min_len=0, sort=True):
    if type(value) is not tuple or not min_len <= len(value) <= max_len:
        raise CoreError(code)
    for v in value:
        record_id(v, kind, code)
    require(len(set(value)) == len(value), code)
    if sort:
        require(list(value) == sorted(value), code)
    return value


def _choice(value, options, code):
    require(type(value) is str and value in options, code)
    return value


@sealed_dataclass
class RecordMeta(metaclass=ContractMeta):
    """Names (any script), review status, evidence references and owner."""
    names: tuple
    owner: OwnerRef
    status: str = "PROPOSED"
    evidence: tuple = ()
    schema_version: int = 1

    def __post_init__(self):
        display_names(self.names, "RECORD_META_INVALID", MAX_DISPLAY_NAMES)
        require(type(self.owner) is OwnerRef, "RECORD_META_INVALID")
        _choice(self.status, STATUSES, "RECORD_META_INVALID")
        if type(self.evidence) is not tuple or len(self.evidence) > 32:
            raise CoreError("RECORD_META_INVALID")
        for e in self.evidence:
            if type(e) is not str or not _EVIDENCE.match(e):
                raise CoreError("RECORD_META_INVALID")
        integer(self.schema_version, 1, 1, "RECORD_META_INVALID")


def _meter_pairs(value, code):
    if type(value) is not tuple or len(value) > 32:
        raise CoreError(code)
    for m in value:
        if type(m) is not tuple or len(m) != 2:
            raise CoreError(code)
        integer(m[0], 1, 64, code)
        require(type(m[1]) is int and m[1] in ALLOWED_METER_DENOMINATORS, code)
    require(len(set(value)) == len(value), code)
    return value


def _bpm_range(value, code):
    if value is None:
        return value
    if type(value) is not tuple or len(value) != 2:
        raise CoreError(code)
    integer(value[0], MIN_BPM_MILLI, MAX_BPM_MILLI, code)
    integer(value[1], value[0], MAX_BPM_MILLI, code)
    return value


@sealed_dataclass
class GenreProfile(metaclass=ContractMeta):
    """A node in the genre DAG. Behaviour is composed from referenced records
    (grooves, modes); a genre may have several parents (e.g. Persian Psytrance)."""
    record_id: str
    meta: RecordMeta
    parents: tuple = ()
    tempo_bpm_milli: object = None
    meters: tuple = ()
    groove_ids: tuple = ()
    mode_ids: tuple = ()
    tags: tuple = ()

    def __post_init__(self):
        record_id(self.record_id, "genre", "GENRE_INVALID")
        require(type(self.meta) is RecordMeta, "GENRE_INVALID")
        _ids(self.parents, "genre", "GENRE_INVALID", MAX_PARENTS)
        require(self.record_id not in self.parents, "GENRE_SELF_PARENT")
        _bpm_range(self.tempo_bpm_milli, "GENRE_INVALID")
        _meter_pairs(self.meters, "GENRE_INVALID")
        _ids(self.groove_ids, "groove", "GENRE_INVALID", 32)
        _ids(self.mode_ids, "mode", "GENRE_INVALID", 64)
        if type(self.tags) is not tuple or len(self.tags) > 32:
            raise CoreError("GENRE_INVALID")
        for t in self.tags:
            slug(t, "GENRE_INVALID")
        require(list(self.tags) == sorted(set(self.tags)), "GENRE_INVALID")


@sealed_dataclass
class GrooveProfile(metaclass=ContractMeta):
    """Timing feel: step grid, swing, per-step accent and bounded humanization."""
    record_id: str
    meta: RecordMeta
    steps_per_bar: int
    accent_velocities: tuple
    swing_permille: int = 0
    humanize_timing_max: MusicTime = ZERO
    humanize_velocity_max: int = 0
    pattern_ids: tuple = ()

    def __post_init__(self):
        record_id(self.record_id, "groove", "GROOVE_INVALID")
        require(type(self.meta) is RecordMeta, "GROOVE_INVALID")
        integer(self.steps_per_bar, 1, 64, "GROOVE_INVALID")
        tuple_of(self.accent_velocities, int, 64, "GROOVE_INVALID", 1)
        require(len(self.accent_velocities) == self.steps_per_bar, "GROOVE_INVALID")
        for v in self.accent_velocities:
            integer(v, 1, 127, "GROOVE_INVALID")
        integer(self.swing_permille, 0, 500, "GROOVE_INVALID")
        music_time(self.humanize_timing_max, "GROOVE_INVALID")
        require(self.humanize_timing_max <= MusicTime(1, 8), "GROOVE_HUMANIZE_RANGE")
        integer(self.humanize_velocity_max, 0, 64, "GROOVE_INVALID")
        _ids(self.pattern_ids, "pattern", "GROOVE_INVALID", 64)


@sealed_dataclass
class ModeProfile(metaclass=ContractMeta):
    """A mode or modal system (Western mode, maqam, Persian dastgah or avaz).
    Degrees are written pitches; their sounding size comes from `tuning_id`.
    `shahed` and `ist` are degree indices (Persian witness/stopping notes)."""
    record_id: str
    meta: RecordMeta
    degrees: tuple
    tuning_id: object = None
    parents: tuple = ()
    shahed: object = None
    ist: object = None

    def __post_init__(self):
        record_id(self.record_id, "mode", "MODE_INVALID")
        require(type(self.meta) is RecordMeta, "MODE_INVALID")
        if type(self.degrees) is not tuple or not 1 <= len(self.degrees) <= 24:
            raise CoreError("MODE_INVALID")
        for d in self.degrees:
            if type(d) is not tuple or len(d) != 2 or type(d[0]) is not str or d[0] not in STEP_SEMITONES:
                raise CoreError("MODE_INVALID")
            record_id(d[1], "accidental", "MODE_INVALID")
        optional_id(self.tuning_id, "tuning", "MODE_INVALID")
        _ids(self.parents, "mode", "MODE_INVALID", MAX_PARENTS)
        for idx in (self.shahed, self.ist):
            if idx is not None:
                integer(idx, 0, len(self.degrees) - 1, "MODE_INVALID")


SECTION_CATEGORIES = ("ARRANGER", "ELECTRONIC", "FORM", "PERSIAN")


@sealed_dataclass
class SectionKind(metaclass=ContractMeta):
    record_id: str
    meta: RecordMeta
    category: str

    def __post_init__(self):
        record_id(self.record_id, "section", "SECTION_KIND_INVALID")
        require(type(self.meta) is RecordMeta, "SECTION_KIND_INVALID")
        _choice(self.category, SECTION_CATEGORIES, "SECTION_KIND_INVALID")


CHORD_RULES = ("FIXED", "ROOT", "CHORD_TONES", "MELODIC_TRANSPOSE", "SCALE_DEGREES")


@sealed_dataclass
class TrackRole(metaclass=ContractMeta):
    record_id: str
    meta: RecordMeta
    chord_rule: str = "FIXED"
    default_family_id: object = None

    def __post_init__(self):
        record_id(self.record_id, "role", "ROLE_INVALID")
        require(type(self.meta) is RecordMeta, "ROLE_INVALID")
        _choice(self.chord_rule, CHORD_RULES, "ROLE_INVALID")
        optional_id(self.default_family_id, "family", "ROLE_INVALID")


@sealed_dataclass
class StyleRole(metaclass=ContractMeta):
    role_id: str
    chord_rule: str
    low_centicents: int
    high_centicents: int
    voice_family_id: object = None

    def __post_init__(self):
        record_id(self.role_id, "role", "STYLE_ROLE_INVALID")
        _choice(self.chord_rule, CHORD_RULES, "STYLE_ROLE_INVALID")
        integer(self.low_centicents, 0, MAX_SOUNDING_CENTICENTS, "STYLE_ROLE_INVALID")
        integer(self.high_centicents, self.low_centicents, MAX_SOUNDING_CENTICENTS, "STYLE_ROLE_INVALID")
        optional_id(self.voice_family_id, "family", "STYLE_ROLE_INVALID")


@sealed_dataclass
class StyleSection(metaclass=ContractMeta):
    """One arranger/EDM section variant (INTRO 1, MAIN A, FILL B, DROP ...)."""
    kind_id: str
    variant: str
    length: MusicTime
    role_patterns: tuple

    def __post_init__(self):
        record_id(self.kind_id, "section", "STYLE_SECTION_INVALID")
        slug(self.variant, "STYLE_SECTION_INVALID")
        music_time(self.length, "STYLE_SECTION_INVALID")
        require(self.length != ZERO, "STYLE_SECTION_INVALID")
        if type(self.role_patterns) is not tuple or len(self.role_patterns) > 64:
            raise CoreError("STYLE_SECTION_INVALID")
        roles = []
        for rp in self.role_patterns:
            if type(rp) is not tuple or len(rp) != 2:
                raise CoreError("STYLE_SECTION_INVALID")
            record_id(rp[0], "role", "STYLE_SECTION_INVALID")
            record_id(rp[1], "pattern", "STYLE_SECTION_INVALID")
            roles.append(rp[0])
        require(roles == sorted(set(roles)), "STYLE_SECTION_INVALID")


@sealed_dataclass
class StyleProfile(metaclass=ContractMeta):
    """Universal style contract, independent of any manufacturer format.

    Patterns are written against `reference_root_pc` (e.g. C for CM7); a chord
    engine transposes each role by its chord_rule. Section and track counts are
    free (bounded); a device adapter enforces device limits on export."""
    record_id: str
    meta: RecordMeta
    genre_ids: tuple
    roles: tuple
    sections: tuple
    meter: tuple = (4, 4)
    tempo_bpm_milli: int = 120_000
    reference_root_pc: int = 0
    groove_id: object = None
    adapter_targets: tuple = ()

    def __post_init__(self):
        record_id(self.record_id, "style", "STYLE_INVALID")
        require(type(self.meta) is RecordMeta, "STYLE_INVALID")
        _ids(self.genre_ids, "genre", "STYLE_INVALID", 8, 1)
        tuple_of(self.roles, StyleRole, 32, "STYLE_INVALID", 1)
        role_ids = [r.role_id for r in self.roles]
        require(role_ids == sorted(set(role_ids)), "STYLE_ROLES_ORDER")
        tuple_of(self.sections, StyleSection, 64, "STYLE_INVALID", 1)
        keys = [(s.kind_id, s.variant) for s in self.sections]
        require(len(set(keys)) == len(keys), "STYLE_SECTION_DUPLICATE")
        for s in self.sections:
            for role, _ in s.role_patterns:
                require(role in role_ids, "STYLE_SECTION_UNKNOWN_ROLE")
        _meter_pairs((self.meter,), "STYLE_INVALID")
        integer(self.tempo_bpm_milli, MIN_BPM_MILLI, MAX_BPM_MILLI, "STYLE_INVALID")
        integer(self.reference_root_pc, 0, 11, "STYLE_INVALID")
        optional_id(self.groove_id, "groove", "STYLE_INVALID")
        _ids(self.adapter_targets, "device", "STYLE_INVALID", 32)


@sealed_dataclass
class VoiceFamily(metaclass=ContractMeta):
    record_id: str
    meta: RecordMeta
    parent_id: object = None

    def __post_init__(self):
        record_id(self.record_id, "family", "FAMILY_INVALID")
        require(type(self.meta) is RecordMeta, "FAMILY_INVALID")
        optional_id(self.parent_id, "family", "FAMILY_INVALID")
        require(self.parent_id != self.record_id, "FAMILY_INVALID")


@sealed_dataclass
class Instrument(metaclass=ContractMeta):
    record_id: str
    meta: RecordMeta
    family_id: str
    low_centicents: int
    high_centicents: int
    traditions: tuple = ()

    def __post_init__(self):
        record_id(self.record_id, "instrument", "INSTRUMENT_INVALID")
        require(type(self.meta) is RecordMeta, "INSTRUMENT_INVALID")
        record_id(self.family_id, "family", "INSTRUMENT_INVALID")
        integer(self.low_centicents, 0, MAX_SOUNDING_CENTICENTS, "INSTRUMENT_INVALID")
        integer(self.high_centicents, self.low_centicents, MAX_SOUNDING_CENTICENTS, "INSTRUMENT_INVALID")
        if type(self.traditions) is not tuple or len(self.traditions) > 16:
            raise CoreError("INSTRUMENT_INVALID")
        for t in self.traditions:
            slug(t, "INSTRUMENT_INVALID")
        require(list(self.traditions) == sorted(set(self.traditions)), "INSTRUMENT_INVALID")


ARTICULATION_TRIGGERS = ("NONE", "VELOCITY", "KEYSWITCH", "CC", "LEGATO")


@sealed_dataclass
class ArticulationSpec(metaclass=ContractMeta):
    articulation_id: str
    trigger: str
    value: object = None

    def __post_init__(self):
        record_id(self.articulation_id, "articulation", "ARTICULATION_INVALID")
        _choice(self.trigger, ARTICULATION_TRIGGERS, "ARTICULATION_INVALID")
        if self.trigger in ("NONE", "LEGATO"):
            require(self.value is None, "ARTICULATION_INVALID")
        else:
            integer(self.value, 0, 127, "ARTICULATION_INVALID")


TUNING_CAPABILITIES = ("EQUAL_ONLY", "SCALE_TABLE_12", "PER_NOTE")


@sealed_dataclass
class VoiceProfile(metaclass=ContractMeta):
    """Universal voice contract, brand-neutral. Rendering picks one of
    `source_ids` that is available AND licensed for the requester."""
    record_id: str
    meta: RecordMeta
    family_id: str
    polyphony: str = "POLY"
    instrument_id: object = None
    articulations: tuple = ()
    pitch_bend_range_cents: int = 200
    tuning_capability: str = "EQUAL_ONLY"
    source_ids: tuple = ()

    def __post_init__(self):
        record_id(self.record_id, "voice", "VOICE_INVALID")
        require(type(self.meta) is RecordMeta, "VOICE_INVALID")
        record_id(self.family_id, "family", "VOICE_INVALID")
        _choice(self.polyphony, ("MONO", "POLY"), "VOICE_INVALID")
        optional_id(self.instrument_id, "instrument", "VOICE_INVALID")
        tuple_of(self.articulations, ArticulationSpec, 64, "VOICE_INVALID")
        arts = [a.articulation_id for a in self.articulations]
        require(arts == sorted(set(arts)), "VOICE_INVALID")
        integer(self.pitch_bend_range_cents, 0, 9_600, "VOICE_INVALID")
        _choice(self.tuning_capability, TUNING_CAPABILITIES, "VOICE_INVALID")
        _ids(self.source_ids, "sound", "VOICE_INVALID", 32)


LICENSE_KINDS = ("SPDX", "EULA", "USER_OWNED", "UNKNOWN")
VERIFICATION = ("VERIFIED", "PENDING", "REJECTED")
_SPDX = re.compile(r"\A[A-Za-z0-9.+-]{1,64}\Z")
_HEX64 = re.compile(r"\A[0-9a-f]{64}\Z")


@sealed_dataclass
class LicenseRecord(metaclass=ContractMeta):
    record_id: str
    meta: RecordMeta
    license_kind: str
    holder: str
    verification: str = "PENDING"
    spdx_id: object = None
    text_sha256: object = None

    def __post_init__(self):
        record_id(self.record_id, "license", "LICENSE_INVALID")
        require(type(self.meta) is RecordMeta, "LICENSE_INVALID")
        _choice(self.license_kind, LICENSE_KINDS, "LICENSE_INVALID")
        display_text(self.holder, "LICENSE_INVALID")
        _choice(self.verification, VERIFICATION, "LICENSE_INVALID")
        if self.license_kind == "SPDX":
            require(type(self.spdx_id) is str and _SPDX.match(self.spdx_id) is not None, "LICENSE_INVALID")
        else:
            require(self.spdx_id is None, "LICENSE_INVALID")
        if self.license_kind == "EULA":
            require(type(self.text_sha256) is str and _HEX64.match(self.text_sha256) is not None, "LICENSE_EULA_TEXT")
        elif self.text_sha256 is not None:
            require(type(self.text_sha256) is str and _HEX64.match(self.text_sha256) is not None, "LICENSE_INVALID")
        if self.license_kind == "UNKNOWN":
            require(self.verification != "VERIFIED", "LICENSE_UNKNOWN_CANNOT_VERIFY")


SCOPES = ("OWNER_ONLY", "COLLABORATORS", "PUBLIC")


@sealed_dataclass
class UsagePolicy(metaclass=ContractMeta):
    record_id: str
    meta: RecordMeta
    allow_render: bool
    allow_audio_export: bool
    allow_redistribute_source: bool
    allow_multisample_capture: bool
    allow_model_training: bool
    scope: str
    requires_device_owner: bool = False

    def __post_init__(self):
        record_id(self.record_id, "policy", "POLICY_INVALID")
        require(type(self.meta) is RecordMeta, "POLICY_INVALID")
        for b in (self.allow_render, self.allow_audio_export, self.allow_redistribute_source,
                  self.allow_multisample_capture, self.allow_model_training, self.requires_device_owner):
            boolean(b, "POLICY_INVALID")
        _choice(self.scope, SCOPES, "POLICY_INVALID")
        require(self.allow_render or not self.allow_audio_export, "POLICY_EXPORT_WITHOUT_RENDER")


SOURCE_IDENTITY_KINDS = ("HARDWARE_VOICE", "LICENSED_SOUNDFONT", "LICENSED_SAMPLE_LIBRARY", "VIRTUAL_SYNTH",
                         "USER_CREATED_SOUND", "AI_GENERATED_SOUND", "PHYSICAL_MODELING")
_PATCH_REF = re.compile(r"\A[A-Za-z0-9:_./+-]{1,128}\Z")


@sealed_dataclass
class SoundSourceIdentity(metaclass=ContractMeta):
    """Where a sound physically comes from, under which license and policy.
    A HARDWARE_VOICE only stores the selection mapping (bank/program) — never
    sample data — and its policy must forbid source redistribution, multisample
    capture and model training."""
    record_id: str
    meta: RecordMeta
    source_kind: str
    policy_id: str
    license_id: object = None
    device_id: object = None
    bank_msb: object = None
    bank_lsb: object = None
    program: object = None
    patch_ref: object = None

    def __post_init__(self):
        record_id(self.record_id, "sound", "SOUND_INVALID")
        require(type(self.meta) is RecordMeta, "SOUND_INVALID")
        _choice(self.source_kind, SOURCE_IDENTITY_KINDS, "SOUND_INVALID")
        record_id(self.policy_id, "policy", "SOUND_INVALID")
        optional_id(self.license_id, "license", "SOUND_INVALID")
        optional_id(self.device_id, "device", "SOUND_INVALID")
        for b in (self.bank_msb, self.bank_lsb, self.program):
            if b is not None:
                integer(b, 0, 127, "SOUND_INVALID")
        if self.patch_ref is not None:
            require(type(self.patch_ref) is str and _PATCH_REF.match(self.patch_ref) is not None, "SOUND_INVALID")
        if self.source_kind == "HARDWARE_VOICE":
            require(self.device_id is not None and self.program is not None, "SOUND_HARDWARE_MAPPING")
            require(self.patch_ref is None, "SOUND_HARDWARE_MAPPING")
        else:
            require(self.device_id is None and self.bank_msb is None and self.bank_lsb is None
                    and self.program is None, "SOUND_NOT_HARDWARE")
        if self.source_kind != "USER_CREATED_SOUND":
            require(self.license_id is not None, "SOUND_LICENSE_REQUIRED")


TRANSPORTS = ("USB_MIDI", "MIDI_DIN", "BLE_MIDI", "RTP_MIDI", "NETWORK_MIDI", "VIRTUAL_MIDI",
              "USB_AUDIO", "EXTERNAL_AUDIO_INTERFACE", "LINE_OUT", "DIGITAL_OUT", "INTERNAL_WAV_RECORDER")
MIDI_VERSIONS = ("1.0", "2.0")
MESSAGE_CLASSES = ("NOTE", "CC", "PROGRAM", "BANK_SELECT", "PITCH_BEND", "CHANNEL_PRESSURE",
                   "POLY_PRESSURE", "CLOCK", "TRANSPORT")
QUALIFICATION_STATES = ("UNVERIFIED", "GENERIC_COMPATIBLE", "MOCK_QUALIFIED", "HARDWARE_QUALIFIED",
                        "RESTRICTED", "UNSUPPORTED")
REQUIRED_DENY = ("DEVICE_CONFIGURATION_WRITE", "FACTORY_RESET", "FIRMWARE_UPDATE", "INTERNAL_MEMORY_WRITE",
                 "PATCH_OVERWRITE", "STYLE_OVERWRITE", "UNRESTRICTED_SYSEX")
_SYSEX = re.compile(r"\Af0(?:[0-7][0-9a-f]|\?\?){1,62}f7\Z")
_FIRMWARE = re.compile(r"\A[A-Za-z0-9 .<>=*_-]{1,40}\Z")


@sealed_dataclass
class SysexTemplate(metaclass=ContractMeta):
    """An exact SysEx byte template; '??' marks one variable data byte (0..127).
    Templates are inert data: an adapter may only send a message matching one,
    and only under a separate owner authorization recorded outside the core."""
    template_id: str
    pattern: str
    purpose: str
    max_per_second: int = 1

    def __post_init__(self):
        slug(self.template_id, "SYSEX_TEMPLATE_INVALID")
        require(type(self.pattern) is str and _SYSEX.match(self.pattern) is not None, "SYSEX_TEMPLATE_INVALID")
        slug(self.purpose, "SYSEX_TEMPLATE_INVALID")
        integer(self.max_per_second, 1, 10, "SYSEX_TEMPLATE_INVALID")


def _closed_set(value, options, code, min_len=0):
    if type(value) is not tuple or not min_len <= len(value) <= len(options):
        raise CoreError(code)
    for v in value:
        _choice(v, options, code)
    require(list(value) == sorted(set(value)), code)
    return value


@sealed_dataclass
class DeviceCapability(metaclass=ContractMeta):
    """What a device model is documented (and later qualified) to do.

    Defaults are closed: UNVERIFIED, no SysEx, every REQUIRED_DENY operation
    present. HARDWARE_QUALIFIED requires evidence references. A non-empty SysEx
    allowlist requires an authorization reference (the authorization itself
    lives outside the core)."""
    record_id: str
    meta: RecordMeta
    vendor: str
    model: str
    firmware: str = "*"
    transports: tuple = ()
    midi_versions: tuple = ("1.0",)
    input_messages: tuple = ()
    output_messages: tuple = ()
    audio_over_usb: bool = False
    tuning_capability: str = "EQUAL_ONLY"
    sysex_allowlist: tuple = ()
    authorization_ref: object = None
    qualification_state: str = "UNVERIFIED"
    forbidden_operations: tuple = REQUIRED_DENY
    midi_channels: int = 16

    def __post_init__(self):
        record_id(self.record_id, "device", "DEVICE_INVALID")
        require(type(self.meta) is RecordMeta, "DEVICE_INVALID")
        slug(self.vendor, "DEVICE_INVALID")
        slug(self.model, "DEVICE_INVALID")
        require(type(self.firmware) is str and _FIRMWARE.match(self.firmware) is not None, "DEVICE_INVALID")
        _closed_set(self.transports, TRANSPORTS, "DEVICE_INVALID")
        _closed_set(self.midi_versions, MIDI_VERSIONS, "DEVICE_INVALID", 1)
        _closed_set(self.input_messages, MESSAGE_CLASSES, "DEVICE_INVALID")
        _closed_set(self.output_messages, MESSAGE_CLASSES, "DEVICE_INVALID")
        boolean(self.audio_over_usb, "DEVICE_INVALID")
        require(self.audio_over_usb == ("USB_AUDIO" in self.transports), "DEVICE_AUDIO_TRANSPORT")
        _choice(self.tuning_capability, TUNING_CAPABILITIES, "DEVICE_INVALID")
        tuple_of(self.sysex_allowlist, SysexTemplate, 64, "DEVICE_INVALID")
        tids = [t.template_id for t in self.sysex_allowlist]
        require(tids == sorted(set(tids)), "DEVICE_INVALID")
        if self.authorization_ref is not None:
            ascii_label(self.authorization_ref, "DEVICE_INVALID", 64)
        if self.sysex_allowlist:
            require(self.authorization_ref is not None, "DEVICE_SYSEX_REQUIRES_AUTHORIZATION")
            require(self.qualification_state not in ("UNVERIFIED", "GENERIC_COMPATIBLE"), "DEVICE_SYSEX_UNQUALIFIED")
        _choice(self.qualification_state, QUALIFICATION_STATES, "DEVICE_INVALID")
        if self.qualification_state == "HARDWARE_QUALIFIED":
            require(len(self.meta.evidence) > 0, "DEVICE_QUALIFIED_WITHOUT_EVIDENCE")
        require(type(self.forbidden_operations) is tuple, "DEVICE_INVALID")
        require(set(REQUIRED_DENY) <= set(self.forbidden_operations), "DEVICE_DENY_LIST_WEAKENED")
        require(list(self.forbidden_operations) == sorted(set(self.forbidden_operations)), "DEVICE_INVALID")
        for op in self.forbidden_operations:
            ascii_label(op, "DEVICE_INVALID", 40)
        integer(self.midi_channels, 1, 256, "DEVICE_INVALID")

    def declares_output_support(self, message_class):
        """Documentation-only capability; NEVER an operational authorization."""
        return (type(message_class) is str and message_class in self.output_messages
                and self.qualification_state != "UNSUPPORTED")

    def may_send(self, message_class):
        """Fail closed: this pure contract cannot mint any send authorization."""
        return False


RECORD_TYPES = MappingProxyType({
    "genre": GenreProfile, "groove": GrooveProfile, "mode": ModeProfile, "section": SectionKind,
    "role": TrackRole, "style": StyleProfile, "family": VoiceFamily, "instrument": Instrument,
    "voice": VoiceProfile, "license": LicenseRecord, "policy": UsagePolicy, "sound": SoundSourceIdentity,
    "device": DeviceCapability, "pattern": StepPattern,
})
DEVICE_NAMESPACE_KINDS = frozenset(("sound", "voice", "style", "pattern", "device"))


def _rid(rec):
    return rec.pattern_id if type(rec) is StepPattern else rec.record_id


# Serialize only the one-shot reservation, not the expensive graph checks.
# A reserved object remains unreadable until its single immutable snapshot is
# published. This also handles concurrent explicit init on a fresh raw object.
_REGISTRY_INIT_LOCK = Lock()


class Registry:
    """Immutable, fully cross-validated collection of registry records."""
    __slots__ = ("_state",)

    def __init__(self, records):
        with _REGISTRY_INIT_LOCK:
            try:
                object.__getattribute__(self, "_state")
            except AttributeError:
                object.__setattr__(self, "_state", None)
            else:
                raise CoreError("REGISTRY_IMMUTABLE")
        # A failed first attempt stays sealed and unreadable. All checks use
        # local data, never a partially published records/depth mapping.
        tuple_of(records, tuple(RECORD_TYPES.values()), MAX_REGISTRY_RECORDS, "REGISTRY_INVALID")
        index = {}
        for rec in records:
            rid = _rid(rec)
            ns, kind, _ = id_parts(rid)
            require(RECORD_TYPES[kind] is type(rec), "REGISTRY_KIND_MISMATCH")
            require(rid not in index, "REGISTRY_DUPLICATE_ID")
            if type(rec) is not StepPattern:
                Registry._namespace_rule(ns, kind, rec)
            index[rid] = rec
        Registry._check_references(index)
        depth = Registry._genre_depths(index)
        snapshot = (MappingProxyType(index), MappingProxyType(depth))
        with _REGISTRY_INIT_LOCK:
            object.__setattr__(self, "_state", snapshot)

    def _snapshot(self):
        # The reference is read under the same lock used for publication.
        # No reader can observe records without their matching depth index.
        with _REGISTRY_INIT_LOCK:
            try:
                state = object.__getattribute__(self, "_state")
            except AttributeError:
                state = None
        if state is None:
            raise CoreError("REGISTRY_UNINITIALIZED")
        return state

    @property
    def _records(self):
        return self._snapshot()[0]

    @property
    def _depth(self):
        return self._snapshot()[1]

    def __setattr__(self, *_):
        raise CoreError("REGISTRY_IMMUTABLE")

    def __delattr__(self, *_):
        raise CoreError("REGISTRY_IMMUTABLE")

    def __eq__(self, other):
        return type(other) is Registry and dict(self._records) == dict(other._records)

    __hash__ = None

    def __copy__(self):
        self._snapshot()
        return self

    def __deepcopy__(self, memo):
        self._snapshot()
        memo[id(self)] = self
        return self

    def __reduce_ex__(self, protocol):
        return Registry, (tuple(self.get(rid) for rid in self.ids()),)

    def __reduce__(self):
        return self.__reduce_ex__(0)

    def __setstate__(self, state):
        raise CoreError("REGISTRY_IMMUTABLE")

    @staticmethod
    def _namespace_rule(ns, kind, rec):
        owner = rec.meta.owner
        if ns == "vorneq":
            require(owner.kind in ("system", "synthetic"), "REGISTRY_NAMESPACE_OWNER")
        elif ns.startswith("user."):
            require(owner.kind == "user" and owner.owner_id == ns[5:], "REGISTRY_NAMESPACE_OWNER")
        else:
            require(kind in DEVICE_NAMESPACE_KINDS, "REGISTRY_DEVICE_NAMESPACE_KIND")
            if type(rec) is DeviceCapability:
                require(ns == "device." + rec.vendor + "." + rec.model, "REGISTRY_DEVICE_NAMESPACE")
            if type(rec) is SoundSourceIdentity and rec.device_id is not None:
                require(id_parts(rec.device_id)[0] == ns, "REGISTRY_DEVICE_NAMESPACE")

    @staticmethod
    def _need(index, rid, kind):
        rec = index.get(rid)
        require(rec is not None and id_parts(rid)[1] == kind, "REGISTRY_DANGLING_REFERENCE")
        return rec

    @staticmethod
    def _check_references(index):
        for rid, rec in index.items():
            t = type(rec)
            if t is GenreProfile:
                for p in rec.parents:
                    Registry._need(index, p, "genre")
                for g in rec.groove_ids:
                    Registry._need(index, g, "groove")
                for m in rec.mode_ids:
                    Registry._need(index, m, "mode")
            elif t is GrooveProfile:
                for p in rec.pattern_ids:
                    Registry._need(index, p, "pattern")
            elif t is ModeProfile:
                for p in rec.parents:
                    Registry._need(index, p, "mode")
                require(rid not in rec.parents, "REGISTRY_CYCLE")
            elif t is TrackRole and rec.default_family_id is not None:
                Registry._need(index, rec.default_family_id, "family")
            elif t is StyleProfile:
                for g in rec.genre_ids:
                    Registry._need(index, g, "genre")
                for r in rec.roles:
                    Registry._need(index, r.role_id, "role")
                    if r.voice_family_id is not None:
                        Registry._need(index, r.voice_family_id, "family")
                for s in rec.sections:
                    Registry._need(index, s.kind_id, "section")
                    for _, pat in s.role_patterns:
                        Registry._need(index, pat, "pattern")
                if rec.groove_id is not None:
                    Registry._need(index, rec.groove_id, "groove")
                for d in rec.adapter_targets:
                    Registry._need(index, d, "device")
            elif t is VoiceFamily and rec.parent_id is not None:
                Registry._need(index, rec.parent_id, "family")
            elif t is Instrument:
                Registry._need(index, rec.family_id, "family")
            elif t is VoiceProfile:
                Registry._need(index, rec.family_id, "family")
                if rec.instrument_id is not None:
                    Registry._need(index, rec.instrument_id, "instrument")
                for s in rec.source_ids:
                    Registry._need(index, s, "sound")
            elif t is SoundSourceIdentity:
                pol = Registry._need(index, rec.policy_id, "policy")
                if rec.license_id is not None:
                    Registry._need(index, rec.license_id, "license")
                if rec.device_id is not None:
                    Registry._need(index, rec.device_id, "device")
                if rec.source_kind == "HARDWARE_VOICE":
                    require(not pol.allow_redistribute_source and not pol.allow_multisample_capture
                            and not pol.allow_model_training and pol.requires_device_owner,
                            "SOUND_HARDWARE_POLICY_TOO_OPEN")
        Registry._check_parent_cycles(index, VoiceFamily, lambda rec: () if rec.parent_id is None else (rec.parent_id,))
        Registry._check_parent_cycles(index, ModeProfile, lambda rec: rec.parents)

    @staticmethod
    def _check_parent_cycles(index, record_type, parents):
        """Iterative three-colour DFS, O(V+E); each vertex and edge once.
        All references have already been checked for kind and existence.
        No depth cap is imposed on mode or family chains.
        """
        state = {}
        for rid, rec in index.items():
            if type(rec) is not record_type or rid in state:
                continue
            state[rid] = 1
            stack = [(rid, iter(parents(rec)))]
            while stack:
                node, it = stack[-1]
                for parent in it:
                    mark = state.get(parent, 0)
                    if mark == 1:
                        raise CoreError("REGISTRY_CYCLE")
                    if mark == 0:
                        state[parent] = 1
                        stack.append((parent, iter(parents(index[parent]))))
                        break
                else:
                    stack.pop()
                    state[node] = 2

    @staticmethod
    def _genre_depths(index):
        """Longest path to a root for each genre; rejects cycles and excess depth.
        Iterative (no recursion) so adversarial chains cannot exhaust the stack."""
        genres = {rid: rec for rid, rec in index.items() if type(rec) is GenreProfile}
        depth = {}
        state = {}
        for start in sorted(genres):
            if start in depth:
                continue
            stack = [(start, iter(genres[start].parents))]
            state[start] = "VISITING"
            while stack:
                node, it = stack[-1]
                advanced = False
                for p in it:
                    if state.get(p) == "VISITING":
                        raise CoreError("GENRE_CYCLE")
                    if p not in depth:
                        state[p] = "VISITING"
                        stack.append((p, iter(genres[p].parents)))
                        advanced = True
                        break
                if advanced:
                    continue
                stack.pop()
                d = 1 + max((depth[p] for p in genres[node].parents), default=-1)
                require(d <= MAX_GENRE_DEPTH, "GENRE_DEPTH")
                depth[node] = d
                state[node] = "DONE"
        return depth

    def get(self, rid, kind=None):
        record_id(rid, kind, "REGISTRY_LOOKUP_INVALID")
        rec = self._records.get(rid)
        require(rec is not None, "REGISTRY_NOT_FOUND")
        return rec

    def ids(self, kind=None):
        return tuple(sorted(r for r in self._records if kind is None or id_parts(r)[1] == kind))

    def __len__(self):
        return len(self._records)

    def genre_depth(self, rid):
        self.get(rid, "genre")
        return self._depth[rid]

    def ancestors(self, rid):
        """All ancestors of a genre, nearest first, ties by id (deterministic)."""
        self.get(rid, "genre")
        out, frontier, seen = [], [rid], {rid}
        while frontier:
            nxt = []
            for g in sorted(frontier):
                for p in self._records[g].parents:
                    if p not in seen:
                        seen.add(p)
                        nxt.append(p)
            nxt.sort()
            out.extend(nxt)
            frontier = nxt
        return tuple(out)

    def renderable(self, sound_id, requester, device_owner=None):
        """True only if the license is VERIFIED and the usage policy allows a
        render for this requester. Descriptive check; not an authorization."""
        require(type(requester) is OwnerRef, "REGISTRY_LOOKUP_INVALID")
        require(device_owner is None or type(device_owner) is OwnerRef, "REGISTRY_LOOKUP_INVALID")
        src = self.get(sound_id, "sound")
        pol = self._records[src.policy_id]
        if not pol.allow_render:
            return False
        if src.license_id is not None and self._records[src.license_id].verification != "VERIFIED":
            return False
        if src.license_id is None and src.source_kind != "USER_CREATED_SOUND":
            return False
        if pol.requires_device_owner and (device_owner is None or device_owner != requester):
            return False
        if pol.scope == "OWNER_ONLY" and src.meta.owner != requester and not pol.requires_device_owner:
            return False
        return True
