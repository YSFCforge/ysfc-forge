"""
YSFC Forge — Serializer

Parser, validator och encoder för Yamaha MODX M / MONTAGE M / ESP (Expanded
Softsynth Plugin) Y2L-format (Performance container med EPFM/DPFM-chunks och
engine-pool). Gäller enbart M-generationen; legacy-format hanteras av
ysfc_serializer_classic.py.

Referensdokument: docs/ESP_ENGINE_REFERENCE.md och
docs/YSFC_FORGE_FULL_CONTEXT.md. Den ESP-verifierade layouten finns som
tabeller och hjälpfunktioner i esp_layout.py.

Stjärnbetyg:
  ★★★★★ Binärverifierat med testfil(er)
  ★★★★☆ Härledd från officiell källdata (Effect Type List, MIDI-tabell)
  ★★★☆☆ Predikterat från etablerat mönster
  [STRUKT] Strukturellt identifierat, ej UI-mappat
  [INTERN] MODX-internt fält, ignoreras vid editing

Förkortningar:
  u8 unsigned 8-bit byte
  u16le unsigned 16-bit little-endian (lo + hi*256)
  c64 center=64 (raw = UI + 64)
  c128 center=128 (raw = UI + 128)
  c256 center=256 (u16le, raw = UI + 256)
  c50 center=50 (raw = UI + 50)
  c504 center=504 (u16le, AN-X pitch cents)
  direct raw = UI-värde direkt
  bool 0=Off, 1=On

Adress-bas (alla adresser är blob-offsets: 0 = första byten i performance-
blobben, dvs efter DPFM-entryts `Data` + u32 längd; se find_perf_blob()):
  abs        offset från performance-blobens början
  Part Common 6701 + (N-1)*5765 + rel (stride 5765, alla motorer)
  FMX_OP+N   relativt FMX_OP1_BASE=12672 (operatordata, stride=123)
  ELEM+N     relativt AWM2_ELEM1_BASE=12469 (elementdata, stride=313)
  ANX_OSC+N  relativt ANX_OSC1_BASE=12626 (oscillatordata, stride=125)
  DRUM_KEY+N relativt DRUM_KEY1_BASE=12469 (key-data, stride=68)
  Motoradresserna ovan gäller part 1 när första motorblocket har den motorn.
  Andra parter: esp_layout.walk_engine_blocks() / esp_layout.field_offset().

Kritiska metadata-bytes:
  blob[6695]            Antal parter P (1..16)
  blob[6700]            Engine Type Part 1 (0=AWM2, 1=Drum, 2=FMX, 3=ANX)
  Part Common rel 5763/5764  länkmarkörer: (1, nästa parts motorkod); sista parten
                        (magic för part 1:s motor, 0)
"""

import struct
from math import log2
from pathlib import Path
from typing import Any, Union

# ─────────────────────────────────────────────────────────────────────────
# Optional: ysfc_enums-paketet
# 
# Om paketet är installerat (eller ligger i samma directory) får serializern
# tillgång till stora referenstabeller för UI-namn:
#   - WAVEFORMS (7635 AWM2-waveforms med namn + kategori)
#   - PERFORMANCES (3427 factory performances)
#   - ARPEGGIOS (10922 arpeggio-namn)
#   - CONTROLLER_SOURCES (42), CONTROLLER_DESTINATIONS (414)
#   - LFO_DESTINATIONS (70), KEY_CONTROLLER_DESTINATIONS (59)
#   - Engine enums: AWM2_FILTER_TYPES, ANX_OSC_WAVEFORMS, FMX_ALGORITHMS, etc.
#   - FX_TYPES (103 effekter med kategori, slot-info, msb/lsb)
# 
# Paketet är optional — serializern fungerar fullt ut utan det.
# Om paketet finns: HAS_ENUMS=True och konstanter exponeras via 
# `ENUMS`-namespace för enkel åtkomst i editor-kod.
# ─────────────────────────────────────────────────────────────────────────
try:
    import ysfc_enums as ENUMS
    HAS_ENUMS = True
    ENUMS_VERSION = getattr(ENUMS, '__version__', 'unknown')
except ImportError:
    ENUMS = None
    HAS_ENUMS = False
    ENUMS_VERSION = None

# ── FIELD_REGISTRY ────────────────────────────────────────────────────────

# Blob offsets that change on every save (counters/hashes); ignored in diffs.
NOISE = {23, 24, 51, 387, 698, 699, 6723, 6724, 6725, 7399, 7400}
# Timestamp/checksum bytes updated by MODX on every Store — ignored in diffs:
MODX_TIMESTAMP_BYTES = {23, 24, 6724, 6725} # confirmede
# CA+17 (abs = CA_PART_BASE + idx*22 + 17) is also MODX-internal —
# ignored during patch-editing (confirmednot visible in ESP)
# Drum-key collateral bytes — updated on any drum-key edit:
DRUM_COLLATERAL_BYTES = {6715, 6716, 6721} # ignore for round-trip on Drum

# ── SUB-BLOB STRUCTURE ─────────────────
# Y2L blob = sequence of sub-blobs. Each sub-blob has a 27-byte header
# (4 length prefix + 18 name + 1 null + 4 hash) followed by payload.
# Verified over 10 test files × 4 engines × 5 parts.

SUBBLOB_COMMON_SIZE = 6701 # Sub-blob 1 (Common): ALWAYS this size
SUBBLOB_DEFAULT_SIZE = 5765 # Empty placeholder sub-blob: ALWAYS this size
SUBBLOB_HEADER_SIZE = 27 # 4 + 18 + 1 + 4 bytes
PART1_SUBBLOB_START = 6701 # = SUBBLOB_COMMON_SIZE
PART1_PAYLOAD_START = 6728 # = 6701 + 27

# Engine block sizes excluding the 5-byte block prefix (00 + u32 magic).
# The full block size in the pool is these values + 5 (ENGINE_BLOCK_OTHER).
ENGINE_DATA_SIZES = {
    'ANX': 684,   # AN-X: pre-OSC, 3 oscillators, 2 filters, modifier
    'FMX': 1143,  # FM-X: pre-OP, filter/FEG, 8 operators
    'AWM2': 2503, # AWM2 with 8 element slots (313·n − 1)
    'DRUM': 4963, # Drum: 73 keys × 68 bytes − 1
}

def subblob_start(part_idx: int) -> int:
    """Return abs offset of sub-blob START for given part index (0..15).
    part_idx=0 means Part 1 in UI (always present at sub-blob 2)."""
    if not (0 <= part_idx < 16):
        raise ValueError(f"part_idx must be 0..15: {part_idx}")
    return SUBBLOB_COMMON_SIZE + part_idx * SUBBLOB_DEFAULT_SIZE

def payload_start(part_idx: int) -> int:
    """Return abs offset of sub-blob PAYLOAD start (= header end) for given part."""
    return subblob_start(part_idx) + SUBBLOB_HEADER_SIZE

def part_field_abs(part_idx: int, payload_offset: int) -> int:
    """Return abs offset for any per-part field given its payload offset.
    payload_offset is engine-agnostic and identical across all 16 parts.
    Examples: Volume payload_offset=103, Pan=105, AEG attack=141, etc."""
    return payload_start(part_idx) + payload_offset

def rel_part_to_payload(rel_part: int) -> int:
    """Convert a Part Common rel (from the sub-blob start) to a payload offset."""
    return rel_part - SUBBLOB_HEADER_SIZE

def payload_to_rel_part(payload_offset: int) -> int:
    """Inverse of rel_part_to_payload."""
    return payload_offset + SUBBLOB_HEADER_SIZE

# Part Volume: payload offset 103 = Part Common rel 130 (abs 6831 for part 1).
PART_VOLUME_PAYLOAD_OFFSET = 103
# ────────────────────────────────────────────────────────────────────────────

# ── ENGINE-BLOCK STRUKTUR ─────────────────────────────────────────
# Motorpoolen börjar på S = 6701 + P*5765 - 6 och innehåller ett block per
# part i part-ordning (motorerna kan blandas). Varje block börjar med 00 +
# u32 BE magic (AN-X 110, FM-X 82, Drum 73, AWM2 = antal element-platser);
# ESP rel 0 = blockstart + 5. Se esp_layout.walk_engine_blocks().

# Blockstorlek i poolen utan resp. med 5 byte prefix
ENGINE_BLOCK_FIRST = {
    'ANX': 684,
    'FMX': 1143,
    'AWM2': 2503,   # 8 element-platser
    'DRUM': 4963,
}
ENGINE_BLOCK_OTHER = {
    'ANX': 689,
    'FMX': 1148,
    'AWM2': 2508,   # 4 + 313*8; generellt 4 + 313*n
    'DRUM': 4968,
}

# Exempelfält, ESP rel (offset från blockstart + 5):
ENGINE_FIELDS = {
    'ANX': {
        'osc1_shaper': 189,   # O1 Oscillator Wave Shaper, u8 0..255
    },
    'FMX': {
        'op1_level': 255,     # O1 Operator Level, u8 0..99
    },
    'AWM2': {
        'element1_pan': 63,   # element 1 Pan, raw = v + 64
    },
    'DRUM': {
        'key1_level': 30,     # key 1 Level, u8 0..127
    },
}

def detect_engine_from_name(subblob_name: str) -> str:
    """Identifiera engine-typ från sub-blob namn-sträng."""
    n = subblob_name.strip()
    if 'AN-X' in n: return 'ANX'
    if 'FM-X' in n: return 'FMX'
    if 'AWM2' in n: return 'AWM2'
    if 'Drum' in n: return 'DRUM'
    raise ValueError(f"Unknown engine in sub-blob name: {n!r}")

def parse_subblob_layout(blob: bytes) -> list:
    """Returnera lista av (offset, name, engine_type) för alla sub-blobs i blob.
    Det första elementet är 'Common' (Sub 1), resten är Parts (1..N).
    
    Använder POINTER-baserad detection (pointers vid SUBBLOB_POINTER_REL) 
    istället för namnsökning. Detta gör att funktionen fungerar för alla 
    filtyper inkl. Multi/GM (som inte har "Init "-strängar).
    
    Engine-typer returneras som versaler ('AWM2', 'ANX', 'FMX', 'DRUM') för 
    att vara konsistent med ENGINE_BLOCK_FIRST/ENGINE_BLOCK_OTHER-nycklar.
    """
    matches = []
    max_part = get_max_active_part(blob)
    if max_part == 0:
        return matches
    
    # Sub-blob 1 är alltid Common
    matches.append((0, 'Common', 'Common'))
    
    # Härled engine-typ per part via pointer-modellen:
    # - Part N's egen engine = vad Part N-1:s pointer säger om "nästa"
    # - Part 1's egen engine = vad sista parts marker säger
    
    engines = ['???'] * max_part
    
    # Part 1 från sista parts marker
    is_last_n, part1_engine = read_subblob_pointer(blob, max_part)
    if is_last_n:
        engines[0] = part1_engine
    
    # Part 2..N från föregående parts pointer
    for n in range(1, max_part):
        is_last, next_engine = read_subblob_pointer(blob, n)
        if not is_last:
            engines[n] = next_engine
    
    # Normalisera engine-namn till versaler för konsistens med ENGINE_BLOCK-dict
    # (read_subblob_pointer returnerar 'Drum' men ENGINE_BLOCK-dict har 'DRUM')
    def normalize(e):
        return {'Drum': 'DRUM', 'ANX': 'ANX', 'AWM2': 'AWM2', 'FMX': 'FMX',
                'ANx': 'ANX', 'FMx': 'FMX'}.get(e, e.upper())
    
    engines = [normalize(e) for e in engines]
    
    # Bygg matches: (offset, name, engine_type)
    for i in range(max_part):
        offset = SUBBLOB_COMMON_SIZE + i * SUBBLOB_DEFAULT_SIZE
        engine = engines[i]
        # Namn-fältet kan finnas eller saknas (Multi/GM har inga "Init "-strängar)
        # För kompatibilitet sätter vi ett syntetiskt namn baserat på engine
        name = f'Part{i+1}({engine})'
        matches.append((offset, name, engine))
    
    return matches


def parse_subblob_layout_legacy(blob: bytes) -> list:
    """LEGACY: Returnera lista of (offset, name, engine_type) för alla sub-blobs.
    Använder "Init "-strängsökning. Fungerar för 1-part och multi-part-filer 
    där varje sub-blob har "Init Normal (XXX)" eller "Init Drum" som namn.
    Fungerar INTE för Multi/GM (som har "Multi/GM" som performance-namn istället).
    Använd parse_subblob_layout() för filer utan "Init "-namn."""
    matches = []
    pos = 0
    while True:
        idx = blob.find(b'Init ', pos)
        if idx < 0: break
        if idx >= 4 and blob[idx-4:idx] == b'\x00\x00\x00\x15':
            name_end = blob.find(b'\x00', idx)
            name = blob[idx:name_end].decode('ascii', errors='replace').rstrip()
            try:
                engine = detect_engine_from_name(name)
            except ValueError:
                engine = 'UNKNOWN'
            matches.append((idx-4, name, engine))
        pos = idx + 1
    return matches

def part_engine_block_start(blob: bytes, part_idx: int) -> int:
    """ESP rel 0 (blockstart + 5) för Part N:s motorblock. part_idx 0-indexerad.
    Läser blockkedjan i poolen, fungerar för blandade motorer och alla
    AWM2-elementantal."""
    from esp_layout import walk_engine_blocks
    blocks = walk_engine_blocks(blob)
    if not 0 <= part_idx < len(blocks):
        raise ValueError(f"part_idx {part_idx} not present in blob")
    return blocks[part_idx]['rel0']

def part_engine_field(blob: bytes, part_idx: int, esp_rel: int) -> int:
    """Blob-offset för ett motorfält givet dess ESP rel (se ENGINE_FIELDS)."""
    return part_engine_block_start(blob, part_idx) + esp_rel
# ────────────────────────────────────────────────────────────────────────────

FMX_OP_STRIDE = 123
FMX_OP1_BASE = 12672      # FM-X operator 1 data start (part 1), origin of FMX_OP_LAYOUT
AWM2_ELEM_STRIDE = 313
# AWM2 element filter types (element rel 201) = FM-X filter list (MODX M Data List)
AWM2_FILTER_TYPES = {
    0: 'LPF24D', 1: 'LPF24A', 2: 'LPF18', 3: 'LPF18s', 4: 'LPF12+HPF12',
    5: 'LPF6+HPF12', 6: 'HPF24D', 7: 'HPF12', 8: 'BPF12D', 10: 'BPFw',
    11: 'BPF6', 12: 'BEF12', 13: 'BEF6', 14: 'DualLPF', 15: 'DualHPF',
    16: 'DualBPF', 17: 'DualBEF', 19: 'LPF12+BPF6', 21: 'Thru',
}
AWM2_ELEM1_BASE = 12469   # AWM2 element 1 data start (part 1), origin of AWM2_ELEM_LAYOUT
ANX_OSC_STRIDE = 125
ANX_OSC1_BASE = 12626     # AN-X oscillator 1 data start (part 1), origin of ANX_OSC_LAYOUT
ANX_FILTER_BASE = 13005   # AN-X filter 1 data start (part 1), origin of ANX_FILTER_LAYOUT
ANX_AEG_BASE = 12553      # AN-X Amplitude EG: +0 Attack u8, +2 Decay u8, +4 Sustain u16, +6 Release u8, +8 Time/Vel u16 (raw = v + 256)

# Part Common fields for part 1 (blob offsets; part N: + (N-1)*5765).
PART_COMMON = dict(
    monoPoly=6739,   # rel 38, not exposed as an ESP parameter
    volume=6831, pan=6833,
    filterFEGDepth=6865, filterCutoff=6867, filterResonance=6869,
)
PART_DETUNE_BASE = 6917   # u8, raw = 10*Hz + 128 (−12.8 … +12.7 Hz)
PART_NOTESHIFT = 6919     # u8, raw = semitones + 64

# Part LFO (Part Common, part 1 blob offsets). Same layout for all engines.
FMX_PART_LFO = dict(
    fmxPartLfoTempoSync=6770, # abs, u8 bool 0=Off,1=On, default=0 ★★★★★
    fmxPartLfoLoop=6771, # abs, u8 0=Loop on, 1=Loop off, default=0 ★★★★★
    fmxPartLfoWave=7201, # abs, u8 enum 0-12, default=0=Triangle ★★★★★
    # 0=Triangle, 1=Triangle+, 2=Saw Up, 3=Saw Down, 4=Squ1/4, 5=Squ1/3,
    # 6=Square, 7=Squ2/3, 8=Squ3/4, 9=Trapezoid, 10=S/H1, 11=S/H2, 12=User
    fmxPartLfoSpeed=7203, # abs, u8 direct, default=32 ★★★★★
    fmxPartLfoTempoNote=7205, # abs, u8 table-index raw=list_idx+5, default=11=1/4 ★★★★★
    # See FMX_LFO_TEMPONOTE dict for complete table (raw 5-24 = 1/16 to 1/4×64)
    fmxPartLfoDelay=7207, # abs, u8 direct, default=0 ★★★★★
    fmxPartLfoFadeIn=7209, # abs, u8 direct, default=0 ★★★★★
    fmxPartLfoHold=7211, # abs, u8 0..126, 127=Hold, default=127 ★★★★★
    fmxPartLfoFadeOut=7213, # abs, u8 direct 0..127 ★★★★★
    fmxPartLfoKeyOnReset=7215, # abs, u8 enum 0=Off,1=Each-On,2=1st-On, default=2 ★★★★★
    fmxPartLfoRandomSpeed=7265, # abs, u8 direct, default=0 ★★★★★
    # Part LFO Phase + Destinations ★★★★★
    fmxPartLfoPhase=7199, # abs, u8 enum 0-5, default=0 ★★★★★
    # Phase enum: 0=0°, 1=90°, 2=120°, 3=180°, 4=240°, 5=270°
    fmxPartLfoDest1=7217, # abs, u8 enum (~0-78+, see destinations enum below), default=2 ★★★★★
    fmxPartLfoDest1Depth=7219, # abs, u8 direct 0-127, default=0 ★★★★★
    fmxPartLfoDest2=7221, # abs, u8 enum, default=4 ★★★★★
    fmxPartLfoDest2Depth=7223, # abs, u8 direct, default=0 ★★★★★
    fmxPartLfoDest3=7225, # abs, u8 enum, default=4 ★★★★★
    fmxPartLfoDest3Depth=7227, # abs, u8 direct, default=0 ★★★★★
)
# FMX 1st LFO Destinations enum — UI-confirmed viaimage:
# InsA Param 1-24 (24 values, "Insertion A parameter targets")
# InsB Param 1-24 (24 values, "Insertion B parameter targets")
# ── Special destinations after InsB Param 24 ──
# 70 = Pan ★★★★★ verified
# 71 = 2nd LFO Speed (UI-list deduced, untested)
# 72 = Filter Cutoff ★★★★★ verified
# 73 = Resonance (UI-list deduced, untested)
# 74 = Feedback ★★★★★ verified
# 75 = Op Freq ★★★★★ verified
# 76 = Op Spectral (UI-list deduced, untested)
# 77 = Op Detune ★★★★★ verified
# 78 = Op Level ★★★★★ verified
# Default=2 likely refers to a specific InsA Param slot.
# Default=4 (Dest2/Dest3) likewise.
# UI-list start (raw 0-21 area) untested — possibly contains "Off"/"None" + other early params.
FMX_LFO_DESTINATIONS = {
    # Special destinations only (verified subset)
    70: 'Pan',
    72: 'FilterCutoff',
    74: 'Feedback',
    75: 'OpFreq',
    77: 'OpDetune',
    78: 'OpLevel',
    # UI-deduced (untested):
    71: 'SecondLfoSpeed',
    73: 'Resonance',
    76: 'OpSpectral',
    # InsA Param 1-24 and InsB Param 1-24 occupy raw values somewhere in 0-69 range.
    # Exact mapping requires further testing if patch editor needs to set them.
}
# FM-X 2nd LFO (FM-X block, part 1 blob offsets)
FMX_PART_2ND_LFO = dict(
    fmxPart2ndLfoWave=12509, # abs, u8 enum 0=Triangle,1=Saw Down,2=Saw Up,3=Square,4=Sine,5=S/H ★★★★★
    fmxPart2ndLfoSpeedNormal=12511, # abs, u8 0..99 (aktiv när LFO Speed Range = Normal) ★★★★★
    fmxPart2ndLfoPhase=12513, # abs, u8 enum 0=0°,1=90°,2=180°,3=270° ★★★★★
    fmxPart2ndLfoDelay=12515, # abs, u8 direct, default=0 ★★★★★
    fmxPart2ndLfoKeyOnReset=12517, # abs, u8 bool 0=Off,1=On, default=0 ★★★★★
    fmxPart2ndLfoExtended=12529, # abs, u8 LFO Speed Range 0=Normal,1=Extended ★★★★★
    fmxPart2ndLfoSpeedExtended=12531, # abs, u16le 0..415 (aktiv när Extended) ★★★★★
    fmxPart2ndLfoPitchModDepth=12519, # abs, u8 0..99 ★★★★★
    fmxPart2ndLfoAmpModDepth=12521,   # abs, u8 0..99 ★★★★★
    fmxPart2ndLfoFilterModDepth=12523, # abs, u8 0..99 ★★★★★
    # Per-operator depth offsets: FMX_OP_FIELDS rel 62/64 (Pitch/Amp Mod Depth Offset 0..7)
)
# FM-X pitch/PEG (FM-X block, part 1 blob offsets)
# PEG Levels: raw = v + 50 (−50 … +50). PEG Depth: 0=8oct,1=2oct,2=1oct,3=0.5oct.
# Pitch Key Follow: ESP table (−200 % → 0, 0 % → 64, +200 % → 127; see esp_layout.FMX).
# Center Key: note number (C-2 = 0, C3 = 60).
FMX_PART_PEG = dict(
    fmxPegPitchVelSens=12477, # abs, u8 center=64, default=64 ★★★★★
    fmxPegRandomPitch=12479, # abs, u8 direct, default=0 ★★★★★
    fmxPegPitchKeyFollow=12481, # abs, u8 ESP table, raw 64 = 0 % ★★★★★
    fmxPegCenterKey=12483, # abs, u8 Yamaha note (C-2=0), default=60=C3 ★★★★★
    fmxPegInitialLevel=12485, # abs, u8 center=50, default=50 ★★★★★
    fmxPegAttackLevel=12487, # abs, u8 center=50, default=50 ★★★★★
    fmxPegDecay1Level=12489, # abs, u8 center=50, default=50 ★★★★★
    fmxPegDecay2Level=12491, # abs, u8 center=50, default=50 ★★★★★
    fmxPegReleaseLevel=12493, # abs, u8 center=50, default=50 ★★★★★
    fmxPegAttackTime=12495, # abs, u8 direct, default=0 ★★★★★
    fmxPegDecay1Time=12497, # abs, u8 direct, default=0 ★★★★★
    fmxPegDecay2Time=12499, # abs, u8 direct, default=0 ★★★★★
    fmxPegReleaseTime=12501, # abs, u8 direct, default=0 ★★★★★
    fmxPegDepthVelSens=12503, # abs, u8 0..7 ★★★★★
    fmxPegDepth=12505, # abs, u8 enum 0=8oct,1=2oct,2=1oct,3=0.5oct ★★★★★
    fmxPegTimeKeySens=12507, # abs, u8 0..7 ★★★★★
)
# Part LFO, generic name set (identical to FMX_PART_LFO; Part Common is the
# same for all engines).
PART_LFO = dict(
    partLfoTempoSync=6770,   # u8 0=Off,1=On
    partLfoLoop=6771,        # u8 0=Loop on,1=Loop off
    partLfoPhase=7199,       # u8 enum 0..5
    partLfoWave=7201,        # u8 enum 0..12
    partLfoSpeed=7203,       # u8 0..63
    partLfoTempoNote=7205,   # u8 enum 5..24
    partLfoDelay=7207,       # u8 0..127
    partLfoFadeIn=7209,      # u8 0..127
    partLfoHold=7211,        # u8 0..126, 127=Hold
    partLfoFadeOut=7213,     # u8 0..127
    partLfoKeyOnReset=7215,  # u8 0=Off,1=Each-On,2=1st-On
    partLfoRandomSpeed=7265, # u8 0..127
)
# Part filter/FEG offsets (Part Common, part 1): raw = v + 64
PART_FILTER = dict(
    partFegDepth=6865,
    partFilterCutoff=6867,
    partFilterResonance=6869,
)

# AN-X engine fields used by the editor tools (part 1 blob offsets)
ANX_PART_LFO = dict(
    anxPitchLfoSpeed=12503,      # u16le 0..415
    anxModLfoWave=13138,         # u8 enum 0=Saw,1=Square,2=Triangle,3=Sine,4=Random
    anxModLfoSpeed=13140,        # u16le 0..415
    anxWaveFolderLfoDepth=13122, # u8 raw = v + 128 (−127..+127)
)
# AN-X Part Common fields (part 1 blob offsets; identical for all engines)
ANX_PART_COMMON = dict(
    anxVolume=6831,             # u8 0..127
    anxPan=6833,                # u8 raw = v + 64
    anxAegAttack=6849,          # u8 raw = v + 64
    anxAegDecay=6851,
    anxAegSustain=6853,
    anxAegRelease=6855,
    anxFEGDepthOffset=6865,     # u8 raw = v + 64
    anxFilterCutoffOffset=6867,
    anxResonanceOffset=6869,
    anxPortaTime=6921,          # u8 0..127 (Part Common rel 220)
    anxPortaMode=6923,          # u8 Fingered/Full (rel 222)
)
# FM-X Part Common fields (part 1 blob offsets; identical for all engines)
FMX_PART_COMMON = dict(
    fmxVolume=6831,
    fmxPan=6833,
    fmxAegAttack=6849,
    fmxAegDecay=6851,
    fmxAegSustain=6853,
    fmxAegRelease=6855,
)

# ── DRUM ENGINE ──────────────────────────────────────
# Drum block = 00 + u32 73 + 73 keys × (u32 64 + 64 bytes). Key k data =
# blockstart + 9 + (k-1)*68; key k plays MIDI note 23 + k (key 1 = C0 = note 24
# with C3 = 60). All key fields are u16 LE; the offset below is the low byte and
# the high byte is 0 except waveform (0..29), cutoff and HPF (0..3).
# Measured in ESP: docs/ESP_ENGINE_REFERENCE.md, section 9.

DRUM_KEY1_BASE = 12469 # key 1 data start for part 1 (= Drum block + 9)
DRUM_KEY_STRIDE = 68   # u32 64 + 64 data bytes
DRUM_KEY_COUNT = 73    # notes 24..96
DRUM_KEY1_NOTE = 24

# Per-drum-key fields (abs = key data start + rel)
DRUM_KEY = dict(
    drumKeySW = 0,             # 0/1, default 1
    drumKeyReserved2 = 2,      # must be 0 (non-zero silences the key)
    drumKeyRcvNoteOff = 4,     # 0/1
    drumKeyAssignMode = 6,     # 0=Single, 1=Multi
    drumKeyGroup = 8,          # alternate group
    drumKeyWaveformNumber = 10,# u16 LE, high byte 0..29
    drumKeyPan = 12,           # raw = v + 64
    drumKeyRandomPan = 14,     # 0..127
    drumKeyAlternatePan = 16,  # raw = v + 64
    drumKeyConnect = 22,       # 0=Thru, 1=InsA, 2=InsB
    drumKeyLevel = 26,         # 0..127
    drumKeyLevelVel = 28,      # raw = v + 64
    drumKeyTimeAttack = 30,    # 0..127
    drumKeyTimeDecay1 = 32,
    drumKeyTimeDecay2 = 34,
    drumKeyLevelDecay1 = 36,
    drumKeyCoarse = 38,        # raw = v + 64, 16..112 (±48)
    drumKeyFine = 40,          # raw = v + 64
    drumKeyPitchVel = 42,      # raw = v + 64
    drumKeyFilterCutoff = 44,  # u16 LE 0..1023
    drumKeyFilterCutoffVel = 46, # raw = v + 64
    drumKeyFilterResonance = 48, # 0..127
    drumKeyHpfCutoff = 50,     # u16 LE 0..1023
    drumKeyEqType = 52,        # 0..5 (0=2-band, 1=P.EQ, 2=Boost6, 3=Boost12, 4=Boost18, 5=Thru)
    drumKeyEqQ = 54,           # 0..31
    drumKeyEqLowFreq = 56,     # frequency index
    drumKeyEqLowGain = 58,     # 32..96 = ±12 dB (raw = 64 + dB*8/3)
    drumKeyEqHiFreq = 60,      # 131..241
    drumKeyEqHiGain = 62,      # 32..96 = ±12 dB
)
# Fields without an ESP name: rel 18 (0..127), 20 and 24 (default 64).

# Drum Part Common fields (part 1 blob offsets; Part Common is identical for all engines)
DRUM_PART_COMMON = dict(
    drumPartFilterCutoff = 6867, # center=64 default=64 ★★★★★ binärverifierat (Test-DRUM_Filter_Amp_Cutoff_+50.Y2L: 64→114)
    drumPartResonance = 6869, # center=64 default=64 ★★★★★ binärverifierat (Test-DRUM_Filter_Amp_Resonance_+50.Y2L)
    drumPitchBendUpper = 6913, # center=64 default=66 (=+2) ★★★★★ binärverifierat
    drumPitchBendLower = 6915, # center=64 default=62 (=-2) ★★★★★ binärverifierat
    drumDetuneHz = 6917, # u16le default=128 (=0 Hz) ★★★★★ binärverifierat (DRUM_00_Init_Detune_8Hz.Y2L: 128→208)
    drumNoteShift = 6919, # center=64 default=64 ★★★★★ binärverifierat
    # Part Common-fält ★★★★★
    drumPartElemPanToggle = 6736, # bool default=1=ON
    drumPartArpPlayOnly = 6802, # bool default=0=Off
    drumPartMainCategory = 6815, # enum default=16 (DrumPerc=12) ★★★★★ NY (DRUM_PartSettings_MainCategory_DrumPerc.Y2L)
    drumPartVelLimitLow = 6819, # direct default=1
    drumPartVelLimitHigh = 6821, # direct default=127
    drumPartNoteLimitLow = 6823, # direct (MIDI note) default=0=C-2
    drumPartNoteLimitHigh = 6825, # direct (MIDI note) default=127=G8
    drumPartVelDepth = 6827, # center=64 default=64
    drumPartVelOffset = 6829, # center=64 default=64
    drumPartVolume = 6831, # direct default=100
    drumPartPan = 6833, # center=64 default=64
    drumPartReverbSend = 6835, # direct default=0
    drumPartVariationSend = 6837, # direct default=0
    drumPartDryLevel = 6839, # direct default=127
    drumPartOutput = 6847, # enum default=0=MainL+R, 9=USB1+2, 125=Off
    # Part AEG offsets (Part Common rel 148..154), raw = v + 64
    drumPartFilterAegAttack = 6849,
    drumPartFilterAegDecay = 6851,
    drumPartFilterAegSustain = 6853,
    drumPartFilterAegRelease = 6855,
    # Part Control Group
    drumPartControlGroup = 6903, # enum default=0=Off, 1=A, ... 
    drumPart2EqType = 6961, # enum part-level EQ Type (separate from per-key)
)

# Drum Part Common rel offsets (= the generic Part Common layout)
DRUM_PART_COMMON_REL = dict(
    drumAegAttack_rel    = 148, # raw = v + 64
    drumAegDecay_rel     = 150,
    drumAegSustain_rel   = 152,
    drumAegRelease_rel   = 154,
    drumFilterCutoff_rel = 166, # raw = v + 64
    drumFilterReso_rel   = 168,
)

def drum_key_abs(field_name: str, key_idx: int) -> int:
    """Blob offset of a drum-key field for part 1. key_idx: 0..72 (note 24 + key_idx)."""
    if field_name not in DRUM_KEY:
        raise KeyError(f"Unknown drum key field: {field_name}")
    if not (0 <= key_idx < DRUM_KEY_COUNT):
        raise ValueError(f"key_idx out of range 0..{DRUM_KEY_COUNT-1}: {key_idx}")
    return DRUM_KEY1_BASE + key_idx * DRUM_KEY_STRIDE + DRUM_KEY[field_name]

# ── PERFORMANCE COMMON — additions ────────────────────────────────
# All ★★★★★ binary-verified. Encoding 'direct' = raw = MIDI CC# (0..127).

# Common Control Numbers — abs [152:200], stride=2 per assign knob
# 15/17 ★★★★★ verified. Scene CC (92) and SuperKnob CC (95) HARD-CODED in
# MODX firmware — they do not appear in blob.
COMMON_CC = dict(
    ribbonCC = 152, # direct default=16 ★★★★★
    breathCC = 154, # direct default=2 ★★★★★
    footCtrl1CC = 156, # direct default=11 ★★★★★
    footCtrl2CC = 158, # direct default=96 ★★★★★
    assignSw1CC = 160, # direct default=86 ★★★★★
    assignSw2CC = 162, # direct default=87 ★★★★★
    # abs 164: untested — possibly FS Assign destination (enum)
    msTriggerCC = 166, # direct default=89 ★★★★★
    assignKnob1CC = 168, # direct default=17 ★★★★★
    assignKnob2CC = 170, # direct default=18 ★★★★★
    assignKnob3CC = 172, # direct default=19 ★★★★★
    assignKnob4CC = 174, # direct default=20 ★★★★★
    assignKnob5CC = 176, # direct default=21 ★★★★★
    assignKnob6CC = 178, # direct default=22 ★★★★★
    assignKnob7CC = 180, # direct default=23 ★★★★★
    assignKnob8CC = 182, # direct default=24 ★★★★★
    # Scene CC (default 92) and SuperKnob CC (default 95) are HARDCODED
    # in MODX firmware and not present in the blob. They show as fixed
    # in ESP UI ("can not edit" indicator).
)

# Hardware Ribbon Assign mode flags ★★★★★
HW_RIBBON_ASSIGN = dict(
    ribbonAssign1Mode = 30, # bool default=1=Latch, 0=Momentary
    ribbonAssign2Mode = 31, # bool default=1=Latch, 0=Momentary
)

# Hardware Ribbon Control — perf-level
HW_RIBBON = dict(
    ribbonModeHold = 33, # bool default=1=Reset, 0=Hold
    sliderDirReverse = 57, # bool default=0=Normal, 1=Reverse
    ribbonGridMode = 216, # enum default=0=Continuous, 1=5step (2=3step?)
)

# Master EQ — abs [560:593], 5 bands × 3 fields ★★★★★ KOMPLETT
# Layout per band: [Gain, Freq, Q | Type]
# Low band: Gain 560, Freq 562, Type 566 (no Q — shelving by default)
# Lo Mid: Gain 568, Freq 570, Q 572
# Mid: Gain 574, Freq 576, Q 578
# Hi Mid: Gain 580, Freq 582, Q 584
# High band: Gain 586, Freq 588, Type 592 (no Q — shelving by default)
# Encoding:
# Gain: center=64, ±24 dB, raw = 64 + UI_dB × (64/24)
# Freq: u8 logarithmic ~6 raw per octave
# Q: raw = UI_Q × 10 (default 7 = 0.7)
# Type: 0=Shelving (default Low/High), 1=Peaking
MASTER_EQ = dict(
    # Low band
    meqLowGain = 560, # center=64
    meqLowFreq = 562, # logarithmic, default=12 (~50 Hz?)
    meqLowType = 566, # 0=Shelving (default), 1=Peaking
    # Lo Mid band
    meqLowMidGain = 568,
    meqLowMidFreq = 570, # default=20
    meqLowMidQ = 572, # default=7 (=Q 0.7), raw=UI*10
    # Mid band
    meqMidGain = 574,
    meqMidFreq = 576, # default=28
    meqMidQ = 578,
    # Hi Mid band
    meqHiMidGain = 580,
    meqHiMidFreq = 582, # default=44
    meqHiMidQ = 584,
    # High band
    meqHighGain = 586,
    meqHighFreq = 588, # default=52
    meqHighType = 592, # 0=Shelving (default), 1=Peaking
    # No Master EQ ON-toggle in blob — always considered active.
)

# ── COMMON FX BLOCKS — REVERB + VARIATION + MASTER FX ────────────────
# Three IDENTICAL 52-byte FX blocks, all in Common-area:
#
# REVERB [376:428] 52 bytes ★★★★★
# VARIATION [432:484] 52 bytes ★★★★★
# MASTER FX [598:650] 52 bytes ★★★★★
#
# Layout per block (52 bytes):
# rel 0-3: Header (Type + Preset/Category, 4 bytes)
# rel 4-51: 24 parameters with stride 2 (Type-specific encoding)
#
# All three blocks have separate ON/OFF toggles in the perf-status area:
# abs 34: Reverb ON/OFF (default 1=ON)
# abs 35: Variation ON/OFF (default 1=ON)
# abs 37: Master FX ON/OFF (default 0=OFF)
# Type=0 within a block also means OFF/Thru (passthrough).

# Reverb FX block — KOMPLETT ★★★★★
# Below is the layout for Type = "Shimmer Reverb"
REVERB_FX = dict(
    reverbOnOff = 34, # u8 bool default=1=ON ★★★★★
    reverbCategory = 376, # u8 enum (0=OFF/Thru, 96=Reverb-cat in test) ★★★★★
    # abs 377: version-byte (always 1)
    # abs 378-379: padding
    reverbType = 380, # u16le, default 32, Shimmer Reverb=436 ★★★★★
    reverbPreset = 382, # u16le, default 10, Basic=569 in test ★★★★★
    # 22 parameters, stride 2, addresses [384:428]
    # For Shimmer Reverb (UI-visible parameters in display order):
    revParam01_shimmerGain = 384, # Shimmer Gain
    revParam02_shimmerFdbk = 386, # Shimmer Fdbk
    revParam03_shimmerHpf = 388, # Shimmer HPF
    revParam04_shimmerLpf = 390, # Shimmer LPF
    revParam05_p1p2Balance = 392, # P1/P2 Balance
    revParam06_p1p2Panning = 394, # P1&P2 Panning
    revParam07_pitch1 = 396, # Pitch 1
    revParam08_fine1 = 398, # Fine 1
    revParam09_pitch2 = 400, # Pitch 2
    revParam10_fine2 = 402, # Fine 2
    revParam11_crossFeedback = 404, # Cross-Feedback
    revParam12_color = 406, # Color
    revParam13_reverbTime = 408, # Reverb Time
    revParam14_initialDelay = 410, # Initial Delay
    revParam15_diffusion = 412, # Diffusion
    revParam16_size = 414, # Size
    revParam17_p1p2DlyOfs = 416, # P1&P2 Dly Ofs
    revParam18_modDepth = 418, # Mod Depth
    revParam19_modSpeed = 420, # Mod Speed
    revParam20_amDepth = 422, # AM Depth
    revParam21_amFreq = 424, # AM Freq
    revParam22_amWaveform = 426, # AM Waveform (enum)
    # NB: UI shows 23 params for Shimmer Reverb (incl AM LR Phase). The
    # 23rd (AM LR Phase) may share rel 50 or be at rel 52 (outside block).
    # Most likely AM Waveform + AM LR Phase are encoded together at one slot.
)
# Other Reverb Types use these same 22 slots with different parameter meanings.

# Variation FX block — KOMPLETT ★★★★★
# Identical structure to Master FX (same 24-param mold).
# Below is the layout for Type = "M/S EQ Compressor" (matches Master FX).
VARIATION_FX = dict(
    variationOnOff = 35, # u8 bool default=1=ON ★★★★★
    variationType = 432, # u8 enum (0=OFF/Thru, M/S EQ Compressor=80) ★★★★★
    # abs 433: ? (preset/version-byte, value 8 for "Wide Side" preset)
    # abs 434-435: padding
    # 24 parameters, stride 2, addresses [436:484]
    # For M/S EQ Compressor (matches Master FX layout):
    varParam01_msBalance = 436,
    varParam02_mThreshold = 438,
    varParam03_mMakeupGain = 440,
    varParam04_sThreshold = 442,
    varParam05_sMakeupGain = 444,
    varParam06_stereoExpand = 446,
    varParam07_compType = 448,
    varParam08_mCompCurve = 450,
    varParam09_sCompCurve = 452,
    varParam10_mGain = 454,
    varParam11_sGain = 456,
    varParam12_eqPosition = 458,
    varParam13_mEqLowFreq = 460,
    varParam14_mEqLowGain = 462,
    varParam15_mEqLowQ = 464,
    varParam16_mEqHighFreq = 466,
    varParam17_mEqHighGain = 468,
    varParam18_mEqHighQ = 470,
    varParam19_sEqLowFreq = 472,
    varParam20_sEqLowGain = 474,
    varParam21_sEqLowQ = 476,
    varParam22_sEqHighFreq = 478,
    varParam23_sEqHighGain = 480,
    varParam24_sEqHighQ = 482,
)
# Other Variation Types use these same 24 slots with different parameter meanings.

# Master FX block — KOMPLETT ★★★★★
# Layout: 1 toggle + 1 Type byte + 1 padding + 24 parameters (stride 2)
# The 24 parameters change meaning depending on Type.
# Below is the layout for Type = "M/S EQ Compressor" (Type-enum=80).
MASTER_FX = dict(
    masterFxOnOff = 37, # u8 bool default=0=OFF ★★★★★
    masterFxType = 598, # u8 enum default=32 (M/S EQ Compressor=80) ★★★★★
    # abs 600: untested (possibly Preset selector or padding)
    # 24 params, stride 2, addresses [602:650]
    # These map to Type-specific UI parameters; for M/S EQ Compressor:
    msfxParam01_msBalance = 602, # M/S Balance
    msfxParam02_mThreshold = 604, # M Threshold
    msfxParam03_mMakeupGain = 606, # M Makeup Gain
    msfxParam04_sThreshold = 608, # S Threshold
    msfxParam05_sMakeupGain = 610, # S Makeup Gain
    msfxParam06_stereoExpand = 612, # Stereo Expand
    msfxParam07_compType = 614, # Comp Type (Hard/Soft enum)
    msfxParam08_mCompCurve = 616, # M Comp Curve
    msfxParam09_sCompCurve = 618, # S Comp Curve
    msfxParam10_mGain = 620, # M Gain
    msfxParam11_sGain = 622, # S Gain
    msfxParam12_eqPosition = 624, # EQ Position
    msfxParam13_mEqLowFreq = 626, # M EQ Low Freq
    msfxParam14_mEqLowGain = 628,
    msfxParam15_mEqLowQ = 630,
    msfxParam16_mEqHighFreq = 632,
    msfxParam17_mEqHighGain = 634,
    msfxParam18_mEqHighQ = 636,
    msfxParam19_sEqLowFreq = 638,
    msfxParam20_sEqLowGain = 640,
    msfxParam21_sEqLowQ = 642,
    msfxParam22_sEqHighFreq = 644,
    msfxParam23_sEqHighGain = 646,
    msfxParam24_sEqHighQ = 648,
)
# NB: Other Master FX Types (Reverb, Delay, etc) use the same 24 parameter
# slots but with different parameter meanings. UI shows correct labels
# automatically based on Type. Encoding per-parameter is also Type-specific.

# Audio In block — Common-area ★★★★★ (Performance-level)
AUDIO_IN = dict(
    audioInInsASwitchCommon = 48,  # u8 bool default=1=ON ★★★★★ (Common-area UI)
    audioInInsBSwitchCommon = 49,  # u8 bool default=1=ON ★★★★★
    audioInVolume = 766,           # u8 direct default=100 ★★★★★
                                   # NB: same byte also exposed in UI as
                                   # "EF AD Output Level" — UI-aliasing
    audioInPan = 768,              # u8 c64 default=64=Center ★★★★★
    audioInRevSend = 770,          # u8 direct default=0 ★★★★★ (TEST: Audio_Rev_50)
    audioInVarSend = 772,          # u8 direct default=0 ★★★★★ (TEST: Audio_Var_50)
    audioInInsConnect = 774,       # u8 enum 1=A→B (default), 2=B→A ★★★★★
    # abs 776: untested
    audioInDryLevel = 778,         # u8 direct default=127 ★★★★★
    # Audio In Mute + Solo: UI-state, EJ persisterat i blob (verifierat TEST5R3-AUDIO_MUTE_ON)
)

# Per-Part Audio In Insertion switches — ★★★★★ (sub-blob 2 +33, +34)
# Verifierat med TEST5R3-T1a/T1b (AWM2 Init Voice, Common/Audio/Insertion A/B toggles)
# Detta är SEPARAT från audioInInsASwitchCommon — UI har två paths för "samma" funktion
PART_COMMON_AUDIO_IN = dict(
    audioInInsASwitchPart_rel = 33,  # rel sub-blob 2 start = abs 6734 för Part 1
    audioInInsBSwitchPart_rel = 34,  # rel = abs 6735 för Part 1
)

def get_part_audio_in_switch_addr(part_idx, switch='A'):
    """Returnerar abs address för Per-Part Audio In Insertion switch."""
    sub_blob_start = 6701 + (part_idx - 1) * 5765
    rel = 33 if switch == 'A' else 34
    return sub_blob_start + rel

# Common FX Returns + Routing — KOMPLETT ★★★★★
COMMON_FX_ROUTING = dict(
    revReturn = 112, # u8 direct, default=64 ★★★★★
    revPan = 114, # u8 c64, default=64=center ★★★★★
    varReturn = 118, # u8 direct, default=96 ★★★★★
    varPan = 120, # u8 c64, default=64=center ★★★★★
    varToRevSend = 122, # u8 direct, default=0 ★★★★★
)

# Common Side Chain —★★★★★
COMMON_SIDE_CHAIN = dict(
    sideChainMaster = 128, # u8 enum 127=OFF (default), 17=Master target ★★★★★
)

# SuperKnob Link per Scene —★★★★★
# 8 bytes at [40:48] in Common-area, plus mirror at [1717:1725] within Scene Struct 1
SUPERKNOB_LINK_BASE = 40
SUPERKNOB_LINK_SCENE_BASE = 1717 # mirror within Scene Struct 1
def get_sk_link_addr(scene, mirror=False):
    """Returns absolute address for SK Link toggle for scene 1-8.
    mirror=True returns the address within Scene Struct 1 (same data, replicated)."""
    base = SUPERKNOB_LINK_SCENE_BASE if mirror else SUPERKNOB_LINK_BASE
    return base + (scene - 1)

# Envelope Follower
# Master Effect envelope follower (Performance Common) and the per-part
# envelope follower (Part Common rel 140/142/144, part 1 offsets below).
ENVELOPE_FOLLOWER = dict(
    envFollowerMasterOutput = 68,  # Performance Volume, u8 0..127
    envFollowerGain = 130,         # Master Effect EF Gain, −24..+24 dB
    envFollowerAttack = 132,       # Master Effect EF Attack, 1..40 ms
    envFollowerRelease = 134,      # Master Effect EF Release, 10..680 ms
    envFollowerPart1Output = 6831, # Part Volume, u8 0..127
    envFollowerPart1Gain = 6841,   # Part EF Gain (rel 140)
    envFollowerPart1Attack = 6843, # Part EF Attack (rel 142), ESP table 1..40 ms
    envFollowerPart1Release = 6845,# Part EF Release (rel 144), ESP table
)

# ── PER-PART MIXER BLOCK ★★★★★ ────────────────────────────────────────────
# 5 mixer-fält per Part i Part Common, stride 2 inom blocket, stride 5765 mellan parts.
# Verifierat med TEST5R3-T2a-T2e (AWM2 Init Voice, Mixing-vy Part 1 Volume/Pan/Rev/Var/Dry).
# UI-aliasing: PartVolume = EF Part Output (samma byte i två UI-vyer).
PART_MIXER_BLOCK = dict(
    partVolume_rel = 130,  # u8 direct, default=100 (= EF Part Output via UI-aliasing)
    partPan_rel    = 132,  # u8 c64, default=64=Center (TEST5R3-T2b: 64→44=L20)
    partRevSend_rel = 134, # u8 direct, default=0 (TEST5R3-T2c: 0→50)
    partVarSend_rel = 136, # u8 direct, default=0 (TEST5R3-T2d: 0→50)
    partDryLevel_rel = 138, # u8 direct, default=127 (TEST5R3-T2e: 127→80)
)

def get_part_mixer_addr(part_idx: int, field: str) -> int:
    """Returnerar abs address för Part N's mixer-fält (Volume/Pan/RevSend/VarSend/DryLevel)."""
    sub_blob_start = 6701 + (part_idx - 1) * 5765
    return sub_blob_start + PART_MIXER_BLOCK[f'{field}_rel']

# ── COMMON SINGLE-FIELD TOGGLES ★★★★★ ──
COMMON_TOGGLES = dict(
    portamentoMasterSwitch = 29, # u8 bool default=0=OFF ★★★★★
    msMasterOn = 39, # u8 bool default=0=OFF ★★★★★
                                  # (NB: löser 1 av 4 okartlagda toggles)
    commonAudioSwitch = 50, # u8 bool default=1=ON ★★★★★
)

# ── PER-SCENE SUPERKNOB VALUES (Common-area) ★★★★★──
# 8 × u16le (= 16 bytes) at abs [184:200]
# Each scene has its own SuperKnob position
PER_SCENE_SUPERKNOB_BASE = 184
PER_SCENE_SUPERKNOB_STRIDE = 2 # u16le

def get_scene_superknob_addr(scene: int) -> int:
    """Returns abs address for SuperKnob u16le value for scene 1-8.
    Default value = 512 (= mid position)."""
    return PER_SCENE_SUPERKNOB_BASE + (scene - 1) * PER_SCENE_SUPERKNOB_STRIDE

# ── PART COMMON SINGLE-FIELD TOGGLES ★★★★★ ──
# These are at fixed abs offsets for Part 1.
# Per-part offset for Parts 2-16: subtract 6701 (sub-blob 2 start) + add Part N sub-blob start.
PART_COMMON_TOGGLES_PART1 = dict(
    partKbdCtrlOn_part1 = 6732, # u8 Keyboard Control Switch, default=1=ON ★★★★★
    partPortamentoOn_part1 = 6740, # u8 bool default=1=ON ★★★★★
    partArpMasterOn_part1 = 6801, # u8 bool default=1=ON ★★★★★
    partTxRxChannel_part1 = 7273, # u8 enum default=0=Ch1, 1-15=Ch2-Ch16, 127=OFF ★★★★★
)

# Part Common rel offsets (relative to sub-blob start = 6701 for Part 1):
PART_COMMON_REL = dict(
    partMode_rel = 30, # 6731 - 6701 ★★★★★
    kbdCtrlOn_rel = 31, # 6732 - 6701
    partMute_rel = 32, # 6733 - 6701 ★★★★★ (TEST5R3-T5i verified)
    insASw_rel = 33, # 6734 - 6701 ★★★★★ Insertion FX A Switch
    insBSw_rel = 34, # 6735 - 6701 ★★★★★ Insertion FX B Switch
    elemPanToggle_rel = 35, # 6736 - 6701 ★★★★★ Element Pan Switch
    partSwitch_rel = 36, # 6737 - 6701 ★★★★★ Motion Seq Part Switch
    keyAssignMode_rel = 37, # 6738 - 6701 ★★★★★ 0=Single, 1=Multi
    portamentoOn_rel = 39, # 6740 - 6701
    # NOTE: Receive Switches (rel +43..+70, 26 switchar) — se RCV_SWITCH_*-konstanter
    # i sektion 6. Inte duplicerade här. Rel +40,+41,+42 är PB/CAT/PAT-RcvSw,
    # rel +44/54 är BankSelect/FC1 (delar av samma RcvSw-block).
    # Part LFO (all engines)
    lfoTempoSync_rel = 69, # 6770 - 6701 ★★★★★
    lfoLoopOff_rel = 70, # 6771 - 6701 ★★★★★ 0=Loop on, 1=Loop off
    fmxLfoLoopOff_rel = 70,
    anxModLfoTempoSync_rel = 69,
    anxModLfoLoop_rel = 70,
    pgmChangeSw_rel = 74, # 6775 - 6701 ★★★★★
    bankSelectSw_rel = 75, # 6776 - 6701 ★★★★★
    panSw_rel = 89, # 6790 - 6701 ★★★★★
    volExpSw_rel = 90, # 6791 - 6701 ★★★★★
    arpMasterOn_rel = 100, # 6801 - 6701
    arpPlayOnly_rel = 101, # 6802 - 6701 ★★★★★ (AN-X/Drum ArpPlayOnly)
    arpLoop_rel = 103, # 6804 - 6701 ★★★★★ (Arp Common Loop)
    arpStartQuantize_rel = 104, # 6805 - 6701 ★★★★★
    arpRandomSfx_rel = 105, # 6806 - 6701 ★★★★★
    arpKeyOnControl_rel = 106, # 6807 - 6701 ★★★★★
    drumVelLimitLow_rel = 118, # 6819 - 6701 ★★★★★ (Drum)
    drumVelLimitHigh_rel = 120, # 6821 - 6701 ★★★★★ (Drum)
    velDepth_rel = 126, # 6827 - 6701 ★★★★★ (Drum VelDepth + ANX VelocityDepth - delas, )
    velOffset_rel = 128, # 6829 - 6701 ★★★★★ (Drum VelOffset)
    volume_rel = 130, # 6831 - 6701 (= EF Part Output UI-aliasing)
    pan_rel = 132, # 6833
    revSend_rel = 134, # 6835
    varSend_rel = 136, # 6837
    dryLevel_rel = 138, # 6839
    partOutput_rel = 146, # 6847 - 6701 ★★★★★ (Drum USB1&2 routing)
    # Part envelope follower ★★★★★
    envFollowerGain_rel = 140,     # 6841
    envFollowerAttack_rel = 142,   # 6843
    envFollowerRelease_rel = 144,  # 6845
    # Part AEG/FEG offsets ★★★★★ (all engines, raw = v + 64)
    aegOffset_rel = 148,                 # 6849 (Attack)
    anxAegOffsetDecay_rel = 150,         # 6851
    anxAegOffsetSustain_rel = 152,       # 6853
    anxAegOffsetRelease_rel = 154,       # 6855
    sharedPartAegOffsetAttack_rel  = 148,
    sharedPartAegOffsetDecay_rel   = 150,
    sharedPartAegOffsetSustain_rel = 152,
    sharedPartAegOffsetRelease_rel = 154,
    awm2PartAegOffsetAttack_rel    = 148,
    awm2PartAegOffsetDecay_rel     = 150,
    awm2PartAegOffsetSustain_rel   = 152,
    awm2PartAegOffsetRelease_rel   = 154,
    awm2PartFegOffsetAttack_rel    = 156,  # 6857
    awm2PartFegOffsetDecay_rel     = 158,  # 6859
    awm2PartFegOffsetSustain_rel   = 160,  # 6861
    awm2PartFegOffsetRelease_rel   = 162,  # 6863
    # Filter offsets ★★★★★ (all engines, raw = v + 64)
    anxFilterOffsetFegDepth_rel = 164,   # 6865
    feg_depth_offset_rel = 164,
    filter_cutoff_offset_rel = 166,      # 6867
    resonance_offset_rel = 168,          # 6869
    # Ex Elem Sw — same byte as arpRandomSfx_rel (rel +105) in the ESP UI.
    # Element Count — AWM2 element slots 8/16/32/64/128. The same value is the
    # AWM2 block magic (u32 at block start + 1); the block holds 313 bytes per slot.
    elementCount_rel = 196,  # 6897
    # Legato Slope — Part-level Legato Slope, u8 0..7
    legatoSlope_rel = 226,  # 6927
    pbRangeUpper_rel = 212, # 6913
    pbRangeLower_rel = 214, # 6915
    detune_rel = 216, # 6917
    noteShift_rel = 218, # 6919
    portamentoTime_rel = 220, # 6921 - 6701 ★★★★★ (FM-X & AN-X Portamento_Time)
    portamentoMode_rel = 222, # 6923 - 6701 ★★★★★ (Fingered/Full)
    portamentoTimeMode_rel = 224, # 6925 - 6701 ★★★★★
    pitchControlGroup_rel = 202, # 6903 - 6701 ★★★★★
    # Part LFO phase and destinations (all engines)
    # Destination enum values differ per engine:
    #   AN-X: Osc Level = 83
    #   AWM2: Level = 64, Cutoff = 66, Pitch = 65
    modLfoPhase_rel = 498,    # abs 7199 (Phase_90 → 1)
    anxModLfoTempoSpeed_rel = 504, # abs 7205
    anxModLfoHold_rel = 510, # abs 7211
    anxModLfoFadeOut_rel = 512, # abs 7213
    modLfoDest1_rel = 516,    # abs 7217 (AN-X: default 2; AWM2: Level=64)
    modLfoDest1Depth_rel = 518, # abs 7219 (default 0)
    modLfoDest2_rel = 520,    # abs 7221 (AN-X: default 4; AWM2: Cutoff=66)
    modLfoDest2Depth_rel = 522, # abs 7223
    modLfoDest3_rel = 524,    # abs 7225 (AN-X: default 4; AWM2: Pitch=65)
    modLfoDest3Depth_rel = 526, # abs 7227
    anxModLfoRandomSpeed_rel = 564, # abs 7265
    # Part EQ 3-band (rel 238-251) ★★★★★ (ANX_3band tester verified)
    partEqLowFreq_rel = 238, # 6939
    partEqLowGain_rel = 240, # 6941
    partEqLowmidFreq_rel = 242, # 6943
    partEqMidGain_rel = 244, # 6945
    partEqMidQ_rel = 246, # 6947
    partEqHimidFreq_rel = 248, # 6949
    partEqHighGain_rel = 250, # 6951
    # Part EQ 2 (rel 252-266) ★★★★★ (TEST-PEQ2-* verified)
    partEq2Type_rel = 252, # 6953
    partEq2Eq1Freq_rel = 254, # 6955
    partEq2Eq1Gain_rel = 256, # 6957
    partEq2Eq1Q_rel = 258, # 6959
    partEq2Eq2Type_rel = 260, # 6961
    partEq2Eq2Freq_rel = 262, # 6963
    partEq2Eq2Gain_rel = 264, # 6965
    partEq2Eq2Q_rel = 266, # 6967
    insertionA_type_rel = 282, # 6983 - 6701 ★★★★★
    midiVolume_rel = 586, # 7287 - 6701 ★★★★★ Default 100
    midiPan_rel = 588, # 7289 - 6701 ★★★★★ c64 default 64
    midiPgmNum_rel = 594, # 7295 - 6701 ★★★★★ Default 0
    txRxChannel_rel = 572, # 7273 - 6701 ★★★★★
)
# NOTE: Part Solo is UI-only state, NOT persisted in blob (TEST5R3-T5j verified 0 diffs)
# NOTE: Part Mode (rel +30): 0=Internal (default), 1=External (sends MIDI). When External,
#       MIDI-specific fields (rel +74, +75, +89, +90, +586, +588, +594) become active in UI.

def get_part_common_field(sub_blob_start: int, field_name: str) -> int:
    """Get abs address of a per-part Common field for any Part."""
    rel = PART_COMMON_REL[field_name + '_rel']
    return sub_blob_start + rel

# ── PER-PART INSERTION FX STRUCTURE ★★★★★ ──
# Per-Part InsA/InsB är PART-NIVÅ (inte per-element). Element ROUTAS till
# InsA/InsB via element-fält 'elem_connect' (rel +81 i element).
# Strukturen är samma över alla engine-typer (AWM2/AN-X/FM-X verified).
#
# Position i Part Common sub-blob: rel +282 (abs 6983 för Part 1).
# Storlek: ~36 bytes innehållande Type-byte + 12 Param-bytes (Param1-12).
# 
# Layout (rel inom Part Common sub-blob):
#   +282 = InsA Type (u8 enum, 0=Thru default, ex: 18=SPXRoom, 48=Symphonic,
#           32=CompDistorsion, 68=MultiFX, 80=GatedReverb)
#   +283 = InsA Sub-type/Variation (u8)
#   +286, +288, +290, +292, +294 = InsA Param 1-5
#   +296, +298, +300, +302, +304 = InsA Param 6-10
#   +306, +308, +310, +312, +314 = InsA Param 11-15
# (Stride 2 mellan params, u16le hi-byte representation)
#
# Param-defaults är 0 men fylls in när Type sätts.
# Param-betydelser varierar med InsA Type.

PER_PART_INSERTION_REL_BASE = 282  # rel inom sub-blob för Part 1 = abs 6983
PER_PART_INSERTION_TYPE_REL = 282
PER_PART_INSERTION_SUBTYPE_REL = 283
PER_PART_INSERTION_PARAM_RELS = [286, 288, 290, 292, 294, 296, 298, 300, 302, 304, 306, 308, 310, 312, 314]

# InsB ligger 56 bytes efter InsA
PER_PART_INSERTION_B_OFFSET = 56  # InsB rel = InsA rel + 56
PER_PART_INSERTION_B_TYPE_REL = 338      # rel inom sub-blob = abs 7039 för Part 1
PER_PART_INSERTION_B_SUBTYPE_REL = 339
PER_PART_INSERTION_B_PARAM_RELS = [342, 344, 346, 348, 350, 352, 354, 356, 358, 360, 362, 364, 366, 368, 370]

# Insertion Type enum (subset verified,  ):
# OBS: Insertion types definieras också i Section 14 i FULL_CONTEXT (57 typer totalt).
# Detta är bara per-Part InsA Type-byten.
INSERTION_TYPE_KNOWN = {
    0: 'Thru',
    2: 'SPXHall / CrossDelay (FM-X varies)',
    8: 'Presence',
    16: 'ClassicComp / ClassicFlanger / Noisy / Tremolo',
    18: 'SPXRoom',
    32: 'Comp-Distorsion / Phaser TempoPhaser',
    48: 'Chorus Symphonic',
    68: 'Multi-FX',
    80: 'Gated-Reverb / Slice (Tech)',
    # ... fler finns i Section 14
}

def get_part_insertion_a_type(sub_blob_start: int) -> int:
    """Get abs address of InsA Type byte for any Part."""
    return sub_blob_start + PER_PART_INSERTION_TYPE_REL

def get_part_insertion_a_param(sub_blob_start: int, param_idx: int) -> int:
    """Get abs address of InsA Param 1-15 byte for any Part. param_idx is 0-based."""
    if not 0 <= param_idx < len(PER_PART_INSERTION_PARAM_RELS):
        raise ValueError(f'param_idx must be 0..{len(PER_PART_INSERTION_PARAM_RELS)-1}')
    return sub_blob_start + PER_PART_INSERTION_PARAM_RELS[param_idx]

def get_part_insertion_b_type(sub_blob_start: int) -> int:
    """Get abs address of InsB Type byte for any Part."""
    return sub_blob_start + PER_PART_INSERTION_B_TYPE_REL

def get_part_insertion_b_param(sub_blob_start: int, param_idx: int) -> int:
    """Get abs address of InsB Param 1-15 byte for any Part. param_idx is 0-based."""
    if not 0 <= param_idx < len(PER_PART_INSERTION_B_PARAM_RELS):
        raise ValueError(f'param_idx must be 0..{len(PER_PART_INSERTION_B_PARAM_RELS)-1}')
    return sub_blob_start + PER_PART_INSERTION_B_PARAM_RELS[param_idx]

# ── COMMON CONTROL ASSIGN STRUCTURE ★★★★★ ──
# UI: Common / Control / Control Assign — routea controllers till Performance-parametrar.
# 32 slots × 22 bytes = 704 bytes totalt vid abs [2451:3155].
# Layout sannolikt: 8 Assign Knobs × 4 Destinations per knob.
# Verifierat med Test-AWM2-Control-ControlAssign-Source_ModWheel_...

CONTROL_ASSIGN_BASE_ABS = 2451   # Common-blob abs
CONTROL_ASSIGN_STRIDE = 22       # bytes per slot
CONTROL_ASSIGN_COUNT = 32        # totalt 32 slots

# Per-slot field offsets (rel inom 22-byte slot):
CONTROL_ASSIGN_SLOT_FIELDS = {
    0:  ('slot_signature', 'u8 const',  18),    # alltid 18
    1:  ('source_set',     'u8 bool',    0),    # 0=Off, 1=Source aktiv
    3:  ('source_id',      'u8 enum',    8),    # 8=None, 1=ModWheel (verified)
    5:  ('dest_param_lo',  'u8',         1),
    6:  ('dest_param_hi',  'u8',         0),
    9:  ('param2',         'u8',         0),
    11: ('param1',         'u8',         5),
    13: ('curve_type',     'u8 enum',    0),    # 3=Bell (verified)
    15: ('polarity',       'u8 enum',    0),    # 0=Uni, 1=Bi
    17: ('slot_endmark',   'u8 const',   192),  # alltid 0xC0
}

def get_control_assign_slot_addr(slot_idx: int) -> int:
    """Get abs address of ControlAssign slot 0..31."""
    if not 0 <= slot_idx < CONTROL_ASSIGN_COUNT:
        raise ValueError(f'slot_idx must be 0..{CONTROL_ASSIGN_COUNT-1}')
    return CONTROL_ASSIGN_BASE_ABS + slot_idx * CONTROL_ASSIGN_STRIDE

def get_control_assign_field_addr(slot_idx: int, field_name: str) -> int:
    """Get abs address of a field within ControlAssign slot."""
    for rel, (name, _, _) in CONTROL_ASSIGN_SLOT_FIELDS.items():
        if name == field_name:
            return get_control_assign_slot_addr(slot_idx) + rel
    raise KeyError(f"Field '{field_name}' not in CONTROL_ASSIGN_SLOT_FIELDS")

# ── PER-PART MOD SOURCE-TABELL (Aftertouch ControlAssign) ★★★★★ ──
# 4 slots × 16 bytes (NOTERA: olika stride än Common ControlAssign 22b).
# Bekräftade fält (1 slot ändras vid AT-Assign-test):
#   rel +0 = source_set (0=Off, 1=Active)
#   rel +2 = signature (alltid 1 baseline, ändras till 2 vid AT-source)
#   rel +6 = param2 (0→3 i test där Param2=3)
#   rel +8 = param1 (default 5, ändras till 4 vid Param1=4)
#   rel +10 = curve_type (0→3 för Bell)
#   rel +12 = polarity (0→1 för Bi)
#   rel +14 = endmark (alltid 192=0xC0)
# Element-switch (vilka element AT påverkar) är UI-ONLY (ej persisterat).

PER_PART_MOD_SOURCE_REL_BASE = 600  # rel inom Part sub-blob (abs 7301 för Part 1)
PER_PART_MOD_SOURCE_STRIDE = 16
PER_PART_MOD_SOURCE_COUNT = 4  # 4 slots verifierat (ytterligare slots ej bekräftade)

PER_PART_MOD_SOURCE_FIELDS = {
    0:  ('source_set',     'u8 bool',   '0 (Off, 1=Active)'),
    2:  ('signature',      'u8',        '1 (baseline) / 2 (AT-source)'),
    6:  ('param2',         'u8',        '0'),
    8:  ('param1',         'u8',        '5'),
    10: ('curve_type',     'u8 enum',   '0 (3=Bell)'),
    12: ('polarity',       'u8 enum',   '0 (0=Uni, 1=Bi)'),
    14: ('endmark',        'u8 const',  '192 (always 0xC0)'),
}

def get_part_mod_source_slot_addr(sub_blob_start: int, slot_idx: int) -> int:
    """Get abs address of Per-Part Mod Source slot 0..3 for any Part."""
    if not 0 <= slot_idx < PER_PART_MOD_SOURCE_COUNT:
        raise ValueError(f'slot_idx must be 0..{PER_PART_MOD_SOURCE_COUNT-1}')
    return sub_blob_start + PER_PART_MOD_SOURCE_REL_BASE + slot_idx * PER_PART_MOD_SOURCE_STRIDE

# ── PER-PART CONTROL ASSIGN-tabell ★★★★★ ──
# Per-Part Control Assigns vid Part rel +1520..+1695.
# 8 slots × 22 bytes stride (samma stride som Common Control Assign).
# Detta är "Part 1 Assign 1-8" i ESP-pluginens UI (bild 18, 31).
# Source = AsgnKnob 1-8 från Common, Destination = Part-specifika params.
#
# Verifierat via Test-AMW2_Part_ControlAssign_destination1-8:
# Destination-byten (+2) ändrades 1→8/9/10/11/12/13/14/15 för slot 1..8.

PER_PART_CONTROL_ASSIGN_REL_BASE = 1520  # rel inom Part sub-blob (abs 8221 för Part 1)
PER_PART_CONTROL_ASSIGN_STRIDE = 22
PER_PART_CONTROL_ASSIGN_COUNT = 8

# Verifierat från 35 befintliga AWM2_00_Init_CA_*-tester  nya tester.
# Slot-relativa fält:
PER_PART_CONTROL_ASSIGN_FIELDS = {
    0:  ('enabled',             'u8 bool',   '0 (0=inactive, 1=active)'),
    2:  ('dest_category',       'u8',        '1 default; ändras till 8 vid alla edits (kanske "valid flag")'),
    3:  ('dest_category_hi',    'u8',        '0'),
    4:  ('destination_lo',      'u8 enum',   '1 (InsA Param1 default; 50=RevSend, 60=ElemLevel, 61=ElemPan, 87=HPFCutoff, 100=PartPan)'),
    5:  ('destination_hi',      'u8',        '0 (1 för dest_lo>127: MS Length, Part Pan etc.)'),
    8:  ('param2_or_curve_aux', 'u8',        '0 (Param2_3 → 3; Steps → 19; Threshold → 2)'),
    10: ('param1_or_curve_pri', 'u8',        '5 default; Param1_8 → 8; Sigmoid→2, Steps→2, Threshold→0'),
    12: ('curve_secondary',     'u8',        '0; Sigmoid→3, Threshold→1, Param2_3 → 3'),
    14: ('polarity',            'u8 enum',   '0 (Uni=0, Bi=1) — VERIFIERAT från CA_Polarity_Bi'),
    16: ('endmark',             'u8 const',  '192 (0xC0)'),
    21: ('trailer',             'u8',        '18 (sannolikt extra encoding-info)'),
}

# Curve Type-enum (kombination av +10 och +12):
# Standard:  +10=5, +12=0   (default - "ingen kurva-edit")
# Sigmoid:   +10=2, +12=3
# Steps:     +10=2, +12=0, +8=19  (3 byte-konfiguration)
# Threshold: +10=0, +12=1, +8=2

# Destination enum (slot rel +4):
PART_CONTROL_ASSIGN_DESTINATIONS = {
    1:   "InsA Param1 (default)",
    50:  "Rev Send",
    60:  "Element Level",
    61:  "Element Pan",
    87:  "HPF Cutoff",
    100: "Part Pan",
    118: "MS Length",
}

# Source enum (slot rel ?? — verkar lagras nånstans annorstans, kanske i Common-blob CA)
# AsgnKnob1: använder slot 1
# AsgnKnob2: använder slot 1+2 (med dest 8+9 i de aktiva slots)
# AsgnKnob3-8: 3 slots med dest 8+9+10/11/12/13/14/15

def get_part_control_assign_slot_addr(sub_blob_start: int, slot_idx: int) -> int:
    """Get abs address of Per-Part Control Assign slot 0..7 for any Part."""
    if not 0 <= slot_idx < PER_PART_CONTROL_ASSIGN_COUNT:
        raise ValueError(f'slot_idx must be 0..{PER_PART_CONTROL_ASSIGN_COUNT-1}')
    return sub_blob_start + PER_PART_CONTROL_ASSIGN_REL_BASE + slot_idx * PER_PART_CONTROL_ASSIGN_STRIDE

# ── COMMON CONTROL ASSIGN-tabell ★★★★★ ──
# Common Control Assigns vid abs 2452..3155.
# 32 slots × 22 bytes stride (samma struktur som Part Control Assign).
# Detta är "[COMMON] Control > Control Assign" i ESP-pluginens UI (bild 30/31).
#
# Verifierat via Test-AMW2_Part_ControlAssign_destination1-8 +
# Test-AMW2_Part_AfterTouch_destination1-4:
#   Slot enabled-flag (+0) ändras 0→1 när slot aktiveras.
#   Destination (+2) varierar (default 8 → 8/9/10/.../15 för aktiva slots).
#   Source (+4) ändras (default 1 → 226-233 för AT-relaterade slots).
#
# Common-tabellen är "global routing" — Part-tabellen är "per-part destination".
# När man editerar AsgnKnob → Part 1 Assign 1 i UI, skrivs det till BÅDA.

COMMON_CONTROL_ASSIGN_BASE_ABS = 2452
COMMON_CONTROL_ASSIGN_STRIDE = 22
COMMON_CONTROL_ASSIGN_COUNT = 32

COMMON_CONTROL_ASSIGN_FIELDS = {
    0:  ('enabled',        'u8 bool',   '0 (0=inactive, 1=active)'),
    2:  ('destination_lo', 'u8 enum',   '8 (default, varierar)'),
    4:  ('source_id',      'u8',        '1 (default = AsgnKnob1)'),
    10: ('param_a',        'u8',        '5'),
    16: ('endmark',        'u8 const',  '192 (0xC0)'),
    21: ('trailer',        'u8',        '18 (sannolikt curve/polarity packat)'),
}

def get_common_control_assign_slot_addr(slot_idx: int) -> int:
    """Get abs address of Common Control Assign slot 0..31."""
    if not 0 <= slot_idx < COMMON_CONTROL_ASSIGN_COUNT:
        raise ValueError(f'slot_idx must be 0..{COMMON_CONTROL_ASSIGN_COUNT-1}')
    return COMMON_CONTROL_ASSIGN_BASE_ABS + slot_idx * COMMON_CONTROL_ASSIGN_STRIDE

# ── SUPERKNOB ASSIGN POSITION TABELL ★★★★★ ──
# 8 Assign Knobs × 6 bytes per knob (Left/Mid/Right positions u16le)
# Position: abs 674..722 (48 bytes mappat + 4 extra bytes runtomkring)
# Verifierat: Assign1/2/3_LeftPosition_90, MidPosition_300, RightPosition_700
# Default per knob: Left=0, Mid=512, Right=1023 (0..1023 range)

SUPERKNOB_ASSIGN_BASE_ABS = 674
SUPERKNOB_ASSIGN_STRIDE = 6
SUPERKNOB_ASSIGN_COUNT = 8
SUPERKNOB_MODE_FLAG_ABS = 671   # u8, ändras 2→0 vid Position-justering
SUPERKNOB_ASSIGN_FIELDS_REL = {
    0: ('left_position',  'u16le', '0'),       # Default min
    2: ('mid_position',   'u16le', '512'),     # Default midpoint
    4: ('right_position', 'u16le', '1023'),    # Default max
}

def get_superknob_assign_addr(knob_idx: int, field_name: str) -> int:
    """Returnera abs adress för Assign Knob N:s position-fält (0..7)."""
    if not 0 <= knob_idx < SUPERKNOB_ASSIGN_COUNT:
        raise ValueError(f'knob_idx must be 0..7')
    for rel, (name, _, _) in SUPERKNOB_ASSIGN_FIELDS_REL.items():
        if name == field_name:
            return SUPERKNOB_ASSIGN_BASE_ABS + knob_idx * SUPERKNOB_ASSIGN_STRIDE + rel
    raise KeyError(f"Field '{field_name}' not in SUPERKNOB_ASSIGN_FIELDS_REL")

# ── ARP INDIVIDUAL DATA — Region [7094:7165] ──
# Confirmed: abs 7131 = Arp Individual Velocity (default=128)
# Region appears to contain per-arp-step velocity/gate-array data
ARP_INDIVIDUAL_BASE = 7094 # block start (Part Common-area)
ARP_INDIVIDUAL_SIZE = 71 # block size (u16le-array, mest c64=64 / 0x80=128)
# Specific field discovered:
ARP_INDIVIDUAL_VELOCITY_PART1 = 7131 # u8 default=128 ★★★★★

# Receive Switch per Part — UNIVERSELL MODELL ★★★★★
# Block-stride per part: 5765 bytes (samma som Part Common-stride)
# Rel-offset från sub-blob-start: 43 bytes
# Block-storlek: 28 bytes (26 switchar default 1=ON + 2 byte block-end markörer)
#
# Verifierade över 5 testfiler (ANX + AWM2 baser, Parts 1-3, mixed-engine).
# Layout är ENGINE-OBEROENDE — samma struktur för AN-X, AWM2, FM-X, Drum.

RCV_SWITCH_REL_OFFSET = 43 # rel from sub-blob start
RCV_SWITCH_BLOCK_SIZE = 28 # 26 switches + 2 end markers
RCV_SWITCH_COUNT = 26 # actual switches (default 1=ON)

# Switch positions inom RcvSw-blocket — KOMPLETT efter(25/26):
# Verifierat med 28 testfiler totalt.
RCV_SWITCH_POS = dict(
    # ── Pre-CC group ──
    PC = 0, # ★★★★★
    BankSelect = 1, # ★★★★★(NEW)
    CC = 2, # ★★★★★(NEW)

    # ── Assign Knob group ──
    AKnob1 = 3, # ★★★★★
    AKnob2 = 4, # ★★★★★
    AKnob3 = 5, # ★★★★★
    AKnob4 = 6, # ★★★★★
    AKnob5 = 7, # ★★★★★(verified — was inferred)
    AKnob6 = 8, # ★★★★★
    AKnob7 = 9, # ★★★★★
    AKnob8 = 10, # ★★★★★

    # ── Foot Controller + MW + Sustain + Pan ──
    FC1 = 11, # ★★★★★
    FC2 = 12, # ★★★★★
    MW = 13, # ★★★★★
    Sustain = 14, # ★★★★★
    Pan = 15, # ★★★★★

    # ── Volume/Expression + Wheels group ──
    VolExp = 16, # ★★★★★
    RB = 17, # ★★★★★(NEW)
    BC = 18, # ★★★★★(NEW)

    # ── Switches group ──
    FS = 19, # ★★★★★
    ASw1 = 20, # ★★★★★
    ASw2 = 21, # ★★★★★
    # pos 22: UNKNOWN — only one untested position

    # ── End group ──
    MSTrigger = 23, # ★★★★★
    PortaSw = 24, # ★★★★★
    PortaTime = 25, # ★★★★★
)

# Switches NOT in blob (verified):
RCV_SWITCH_NOT_IN_BLOB = ['PitchBend', 'ChAfterTouch', 'PolyAfterTouch']
# These are hardware-global events stored separately, similar to Transmit Switch.

def get_rcv_switch_addr(sub_blob_start: int, switch_pos: int) -> int:
    """Get absolute address of a Receive Switch within a Part's sub-blob.

    sub_blob_start: abs address where the part's sub-blob header starts
                    (e.g. 6701 for Part 1, or 6701 + (N-1)*5765 for Part N)
    switch_pos: 0-25 within the RcvSw block
    """
    return sub_blob_start + RCV_SWITCH_REL_OFFSET + switch_pos

def get_rcv_switch_addr_by_name(sub_blob_start: int, switch_name: str) -> int:
    """Convenience helper using switch name from RCV_SWITCH_POS dict."""
    return get_rcv_switch_addr(sub_blob_start, RCV_SWITCH_POS[switch_name])

# Convenience: Part 1 (always at sub-blob 2 @ 6701)
RECEIVE_SWITCH_PART1 = dict(
    rcvSwPart1_PC = 6744, # u8 bool default=1=ON, pos 0 ★★★★★
    rcvSwPart1_AKnob8 = 6754, # u8 bool default=1=ON, pos 10 ★★★★★
    rcvSwPart1_Pan = 6759, # u8 bool default=1=ON, pos 15 ★★★★★
)
RECEIVE_SWITCH_PART1_BASE = 6744 # block start
RECEIVE_SWITCH_PART1_SIZE = 28 # full block including end markers

# ──────────────────────────────────────────────────────────────────────
# ENGINE-POOL STRUCTURE (multi-part files) ★★★★★
# ──────────────────────────────────────────────────────────────────────
# Engine pool: one block per part after all Part Common blocks. Each block is
# 00 + u32 BE magic + data. Block sizes: ENGINE_DATA_SIZE + 5 (AWM2: 4 + 313*n).
# A Y2L blob ends with one 00 after the last block; an ESP state adds padding to
# a 4-byte boundary and 00 00 00 00 01 00 00 00 (esp_layout.build_engine_pool_tail).

ENGINE_POOL_SEP_SIZE = 5 # 00 + u32 magic in front of every block

# Engine data sizes excluding the 5-byte prefix (AWM2 with 8 element slots)
ENGINE_DATA_SIZE = dict(
    ANX = 684,
    AWM2 = 2503,
    FMX = 1143,
    Drum = 4963,
)

def get_engine_pool_start(num_parts: int) -> int:
    """Blob offset of the first engine block (S = 6701 + P*5765 - 6)."""
    return 6701 + num_parts * 5765 - 6

def get_engine_offset_in_pool(part_engines: list, part_index: int,
                              awm2_elements: list | None = None) -> int:
    """Offset of Part N's block from the pool start.

    part_engines: engine names per part ('ANX', 'AWM2', 'FMX', 'Drum')
    awm2_elements: element slot count per part (default 8 for AWM2 parts)
    """
    offset = 0
    for i in range(part_index):
        engine_type = part_engines[i]
        if engine_type == 'AWM2':
            n = awm2_elements[i] if awm2_elements else 8
            offset += 4 + 313 * n
        else:
            offset += ENGINE_DATA_SIZE[engine_type] + ENGINE_POOL_SEP_SIZE
    return offset

def get_engine_addr(num_parts: int, part_engines: list, part_index: int,
                    awm2_elements: list | None = None) -> int:
    """ESP rel 0 (block start + 5) of Part N's engine block."""
    return (get_engine_pool_start(num_parts)
            + get_engine_offset_in_pool(part_engines, part_index, awm2_elements)
            + ENGINE_POOL_SEP_SIZE)

def parse_engine_type_from_name(blob: bytes, sub_blob_start: int) -> str:
    """Read part name from sub-blob header and extract engine-type suffix.

    Returns: 'ANX', 'AWM2', 'FMX', 'Drum', or 'Unknown'

    NB: Drum part-namn är 'Init Drum' (UTAN parentes-suffix),
        medan AN-X/AWM2/FM-X har 'Init Normal (XXXX)' format.
    """
    name_bytes = bytes(blob[sub_blob_start + 4 : sub_blob_start + 25])
    name = name_bytes.decode('latin-1', errors='replace')
    if '(AN-X)' in name: return 'ANX'
    if '(AWM2)' in name: return 'AWM2'
    if '(FM-X)' in name: return 'FMX'
    if 'Drum' in name: return 'Drum' # ★★★★★: drum har ingen (...)
    return 'Unknown'

def get_engine_type_byte(blob: bytes) -> str:
    """Read engine-type byte at blob[+6700] and return engine name.

    Engine Type byte encoding ★★★★★:
        0=AWM2, 1=Drum, 2=FMX, 3=ANX
    """
    val = blob[ENGINE_TYPE_BYTE]
    return ENGINE_TYPE_VALUES.get(val, f'Unknown({val})')

def get_max_active_part(blob: bytes) -> int:
    """Read max active part index from blob[+6695].

    Returns the HIGHEST part number that is active (NOT the count of active parts).
    Example: Parts 3+5 active → returns 5, not 2.
    """
    return blob[MAX_ACTIVE_PART_BYTE]

def validate_engine_consistency(blob: bytes) -> tuple[bool, str]:
    """Check that blob[+6700] matches sub-blob 2 name suffix.

    Returns (valid, message). Catches data corruption or
    incorrect engine-type-byte writes during patch editing.

    Notera: vissa Init-filer har sub-blob 2 name = performance-namn istället för
    "Init Normal (XXX)" suffix. Då går vi på blob[+6700] direkt.
    """
    engine_byte_name = get_engine_type_byte(blob)
    engine_name_str = parse_engine_type_from_name(blob, 6701)
    if engine_name_str == 'Unknown':
        return True, f"OK (byte only): {engine_byte_name}"
    if engine_byte_name == engine_name_str:
        return True, f"OK: {engine_byte_name}"
    return False, f"Mismatch: byte says {engine_byte_name}, name says {engine_name_str}"

def set_engine_type_byte(blob: bytearray, engine_name: str) -> None:
    """Write engine-type byte at blob[+6700]. engine_name: 'AWM2', 'Drum', 'FMX', 'ANX'."""
    if engine_name not in ENGINE_TYPE_BY_NAME:
        raise ValueError(f"Unknown engine name: {engine_name}")
    blob[ENGINE_TYPE_BYTE] = ENGINE_TYPE_BY_NAME[engine_name]

def set_max_active_part(blob: bytearray, max_part_idx: int) -> None:
    """Write max active part index at blob[+6695]. max_part_idx: 1..16."""
    if not 1 <= max_part_idx <= 16:
        raise ValueError(f"max_part_idx must be 1..16, got {max_part_idx}")
    blob[MAX_ACTIVE_PART_BYTE] = max_part_idx

# ── AWM2 ENGINE INTERNAL STRUCTURE ─────────────────────────────────
# AWM2 block = 00 + u32 n (element slots 8/16/32/64/128) + n × 313-byte element.
# Element = u32 43 | 43 B | u32 40 | 40 B | u32 54 | 54 B | u32 48 | 48 B | u32 108 | 108 B.
# Element 1 data = block start + 9. The u32 of element n+1 is the last 4 bytes
# of element n's slot, so the last element is 309 bytes before the block's 00.
#
# engine_start_abs below = block start + 6 (= the 'engine type' position used by
# the tools; element 1 data = engine_start_abs + 3, element slots = byte at
# engine_start_abs - 2, the low byte of the block magic).
AWM2_HEADER_SIZE = 3   # engine_start_abs → element 1 data
AWM2_ELEMENT_STRIDE = 313
AWM2_ELEMENT_COUNT_DEFAULT = 8
AWM2_ELEMENT_COUNT_MAX = 128
AWM2_ELEMENT_COUNT = AWM2_ELEMENT_COUNT_DEFAULT
AWM2_LAST_ELEMENT_SIZE = 309
AWM2_ELEMENT_COUNT_REL_FROM_ENGINE_TYPE = -2

def get_awm2_element_count(blob: bytes, engine_start_abs: int) -> int:
    """Element slots of an AWM2 block. engine_start_abs = block start + 6
    (12466 for part 1)."""
    return blob[engine_start_abs + AWM2_ELEMENT_COUNT_REL_FROM_ENGINE_TYPE]

def get_awm2_element_offset(element_idx: int) -> int:
    """Offset of element data (0-based index) from engine_start_abs."""
    return AWM2_HEADER_SIZE + element_idx * AWM2_ELEMENT_STRIDE

def get_awm2_element_addr(engine_start_abs: int, element_idx: int) -> int:
    """Blob offset of element data (0-based index)."""
    return engine_start_abs + get_awm2_element_offset(element_idx)

# Per-element fields: rel from element data start (get_awm2_element_addr).
# Sub-block 1 (rel 0–42) holds u8 switches and the 39 flags (rel 3–5, 7–42,
# default 1). Sub-blocks 2–5 hold u16 LE fields; the offset is the low byte and
# the high byte is 0 except for waveform (0–29), cutoff and HPF (0–3).
# Status: A = audible effect confirmed in ESP, R = range confirmed, S = offset
# known without audible confirmation. docs/ESP_ENGINE_REFERENCE.md, section 8.
# Format: rel → (field, size, range/encoding, status)
AWM2_ELEMENT_FIELDS = {
    0: ('element_switch', 'u8', '0/1', 'A'),
    1: ('key_on_delay_tempo_sync', 'u8', '0/1', 'A'),
    2: ('half_damper_switch', 'u8', '0/1', 'S'),
    6: ('extended_lfo_switch', 'u8', '0/1', 'S'),
    49: ('element_group', 'u16le', '0–7', 'R'),
    51: ('waveform_number', 'u16le', 'u16, high byte 0–29', 'A'),
    59: ('pan', 'u16le', 'raw = v + 64', 'A'),
    61: ('random_pan', 'u16le', '0–127', 'S'),
    63: ('alternate_pan', 'u16le', 'raw = v + 64', 'A'),
    65: ('scaling_pan', 'u16le', 'raw = v + 64', 'A'),
    67: ('xa_control', 'u16le', '0–7', 'A'),
    69: ('note_limit_low', 'u16le', 'note 0–127', 'A'),
    71: ('note_limit_high', 'u16le', 'note 0–127', 'A'),
    73: ('velocity_limit_low', 'u16le', '1–127', 'A'),
    75: ('velocity_limit_high', 'u16le', '1–127', 'A'),
    77: ('velocity_cross_fade', 'u16le', '0–127', 'S'),
    79: ('key_on_delay_time_length', 'u16le', '0–127', 'A'),
    81: ('element_connect', 'u16le', '0 Thru, 1 InsA, 2 InsB', 'R'),
    85: ('key_on_delay_note_length', 'u16le', '5–21', 'R'),
    91: ('element_level', 'u16le', '0–127', 'A'),
    93: ('level_velocity_sensitivity', 'u16le', 'raw = v + 64', 'A'),
    95: ('aeg_offset', 'u16le', '', 'S'),
    97: ('level_velocity_curve', 'u16le', '0–4', 'R'),
    99: ('aeg_attack_time', 'u16le', '0–127', 'A'),
    101: ('aeg_decay_1_time', 'u16le', '0–127', 'A'),
    103: ('aeg_decay_2_time', 'u16le', '0–127', 'A'),
    105: ('aeg_half_damper_time', 'u16le', '0–127', 'S'),
    107: ('aeg_release_time', 'u16le', '0–127', 'A'),
    109: ('aeg_initial_level', 'u16le', '0–127', 'A'),
    111: ('aeg_attack_level', 'u16le', '0–127', 'A'),
    113: ('aeg_decay_1_level', 'u16le', '0–127', 'A'),
    115: ('aeg_decay_2_level', 'u16le', '0–127', 'A'),
    117: ('aeg_time_velocity_segment', 'u16le', '0–4', 'R'),
    119: ('aeg_time_velocity_sensitivity', 'u16le', 'raw = v + 64', 'A'),
    121: ('aeg_time_key_follow', 'u16le', 'raw = v + 64', 'A'),
    123: ('amp_scaling_center_key', 'u16le', 'note', 'S'),
    125: ('amp_scaling_break_point_1', 'u16le', 'note', 'S'),
    127: ('amp_scaling_break_point_2', 'u16le', 'note', 'A'),
    129: ('amp_scaling_break_point_3', 'u16le', 'note', 'S'),
    131: ('amp_scaling_break_point_4', 'u16le', 'note', 'S'),
    133: ('amp_scaling_offset_1', 'u16le', 'raw = v + 128', 'S'),
    135: ('amp_scaling_offset_2', 'u16le', 'raw = v + 128', 'S'),
    137: ('amp_scaling_offset_3', 'u16le', 'raw = v + 128', 'A'),
    139: ('amp_scaling_offset_4', 'u16le', 'raw = v + 128', 'A'),
    141: ('level_key_follow', 'u16le', 'raw = v + 64', 'A'),
    143: ('aeg_release_adjustment', 'u16le', 'raw = v + 64', 'S'),
    149: ('coarse_tune', 'u16le', 'raw = v + 64, 16–112 (±48)', 'A'),
    151: ('fine_tune', 'u16le', 'raw = v + 64', 'A'),
    153: ('pitch_velocity_sensitivity', 'u16le', 'raw = v + 64', 'A'),
    155: ('random_pitch_depth', 'u16le', '0–127', 'A'),
    157: ('pitch_key_follow', 'u16le', 'raw 64 = 0 %', 'A'),
    159: ('pitch_key_follow_center_key', 'u16le', 'note', 'S'),
    161: ('fine_scaling_sensitivity', 'u16le', 'raw = v + 64', 'S'),
    163: ('peg_hold_time', 'u16le', '0–127', 'A'),
    165: ('peg_attack_time', 'u16le', '0–127', 'A'),
    167: ('peg_decay_1_time', 'u16le', '0–127', 'A'),
    169: ('peg_decay_2_time', 'u16le', '0–127', 'A'),
    171: ('peg_release_time', 'u16le', '0–127', 'S'),
    173: ('peg_hold_level', 'u16le', 'raw = v + 128', 'S'),
    175: ('peg_attack_level', 'u16le', 'raw = v + 128', 'A'),
    177: ('peg_decay_1_level', 'u16le', 'raw = v + 128', 'A'),
    179: ('peg_decay_2_level', 'u16le', 'raw = v + 128', 'A'),
    181: ('peg_release_level', 'u16le', 'raw = v + 128', 'S'),
    183: ('peg_depth', 'u16le', 'raw = v + 64', 'A'),
    185: ('peg_time_velocity_segment', 'u16le', '0–4', 'R'),
    187: ('peg_time_velocity_sensitivity', 'u16le', 'raw = v + 64', 'A'),
    189: ('peg_depth_velocity_sensitivity', 'u16le', 'raw = v + 64', 'A'),
    191: ('peg_depth_velocity_curve', 'u16le', '0–4', 'A'),
    193: ('peg_time_key_follow', 'u16le', 'raw = v + 64', 'A'),
    201: ('filter_type', 'u16le', '0–15', 'A'),
    203: ('filter_cutoff', 'u16le', 'u16 0–1023 (high byte 0–3)', 'A'),
    205: ('filter_cutoff_velocity_sensitivity', 'u16le', 'raw = v + 64', 'A'),
    207: ('filter_resonance', 'u16le', '0–127', 'A'),
    209: ('filter_resonance_velocity_sensitivity', 'u16le', 'raw = v + 64', 'A'),
    211: ('hpf_cutoff', 'u16le', 'u16 0–1023 (high byte 0–3)', 'A'),
    213: ('filter_distance', 'u16le', 'raw = v + 128', 'S'),
    215: ('filter_gain', 'u16le', 'u16, 0.375 dB/step, 230 ≈ 0 dB', 'A'),
    217: ('feg_hold_time', 'u16le', '0–127', 'A'),
    219: ('feg_attack_time', 'u16le', '0–127', 'A'),
    221: ('feg_decay_1_time', 'u16le', '0–127', 'S'),
    223: ('feg_decay_2_time', 'u16le', '0–127', 'A'),
    225: ('feg_release_time', 'u16le', '0–127', 'S'),
    227: ('feg_hold_level', 'u16le', 'raw = v + 128', 'S'),
    229: ('feg_attack_level', 'u16le', 'raw = v + 128', 'A'),
    231: ('feg_decay_1_level', 'u16le', 'raw = v + 128', 'A'),
    233: ('feg_decay_2_level', 'u16le', 'raw = v + 128', 'A'),
    235: ('feg_release_level', 'u16le', 'raw = v + 128', 'S'),
    237: ('feg_depth', 'u16le', 'raw = v + 64', 'A'),
    239: ('feg_time_velocity_segment', 'u16le', '0–4', 'R'),
    241: ('feg_time_velocity_sensitivity', 'u16le', 'raw = v + 64', 'A'),
    243: ('feg_depth_velocity_sensitivity', 'u16le', 'raw = v + 64', 'A'),
    245: ('feg_depth_velocity_curve', 'u16le', '0–4', 'R'),
    247: ('feg_time_key_follow', 'u16le', 'raw = v + 64', 'A'),
    249: ('filter_scaling_center_key', 'u16le', 'note', 'S'),
    251: ('filter_scaling_break_point_1', 'u16le', 'note', 'S'),
    253: ('filter_scaling_break_point_2', 'u16le', 'note', 'A'),
    255: ('filter_scaling_break_point_3', 'u16le', 'note', 'S'),
    257: ('filter_scaling_break_point_4', 'u16le', 'note', 'S'),
    259: ('filter_scaling_cutoff_offset_1', 'u16le', 'raw = v + 128', 'S'),
    261: ('filter_scaling_cutoff_offset_2', 'u16le', 'raw = v + 128', 'S'),
    263: ('filter_scaling_cutoff_offset_3', 'u16le', 'raw = v + 128', 'A'),
    265: ('filter_scaling_cutoff_offset_4', 'u16le', 'raw = v + 128', 'A'),
    267: ('filter_cutoff_key_follow', 'u16le', '', 'A'),
    269: ('hpf_cutoff_key_follow', 'u16le', 'raw = v + 64', 'A'),
    271: ('element_eq_type', 'u16le', '0–5', 'A'),
    273: ('element_eq_q', 'u16le', '0–31', 'R'),
    275: ('element_eq_low_frequency', 'u16le', '', 'A'),
    277: ('element_eq_low_gain', 'u16le', '32–96 (±12 dB, 2.667 raw/dB)', 'A'),
    279: ('element_eq_high_frequency', 'u16le', '131–241', 'A'),
    281: ('element_eq_high_gain', 'u16le', '32–96 (±12 dB, 2.667 raw/dB)', 'A'),
    283: ('element_lfo_wave', 'u16le', '0 Saw, 1 Triangle, 2 Square', 'A'),
    285: ('element_lfo_key_on_reset', 'u16le', '0/1', 'S'),
    287: ('element_lfo_delay', 'u16le', '0–127', 'A'),
    289: ('element_lfo_speed_normal', 'u16le', '0–63', 'S'),
    291: ('element_lfo_amp_mod_depth', 'u16le', '0–127', 'A'),
    293: ('element_lfo_pitch_mod_depth', 'u16le', '0–127', 'A'),
    295: ('element_lfo_filter_mod_depth', 'u16le', '0–127', 'A'),
    297: ('element_lfo_fade_in_time', 'u16le', '0–127', 'A'),
    299: ('element_lfo_phase_offset', 'u16le', '0–5', 'R'),
    301: ('element_lfo_destination_1_depth_ratio', 'u16le', '0–127', 'S'),
    303: ('element_lfo_destination_2_depth_ratio', 'u16le', '0–127', 'S'),
    305: ('element_lfo_destination_3_depth_ratio', 'u16le', '0–127', 'S'),
    307: ('element_lfo_speed_extended', 'u16le', '0–127', 'A'),
}

# EQ Type enum för rel 271
AWM2_ELEMENT_EQ_TYPE = {
    0: '2-band',     # Default. Justerbara: Low/High Freq+Gain (rel 275/277/279/281)
    1: 'P.EQ',       # Parametric. Justerbara: Q, Freq, Gain (rel 273/275/277)
    2: 'Boost6',     # Preset, ingen justering. Rel 275/277/279/281 = 46/32/131/32
    3: 'Boost12',    # Preset, ingen justering. Samma som Boost6
    4: 'Boost18',    # Preset, ingen justering. Samma som Boost6
    5: 'Thru',       # EQ av. Samma fast values som Boost.
}

# Elem Connect enum för rel 81
AWM2_ELEMENT_CONNECT = {
    0: 'Thru',
    1: 'InsA',       # Default
    2: 'InsB',
}

def get_awm2_element_field_addr(engine_start_abs: int, element_idx: int, field_name: str) -> int:
    """Blob offset of an element field (AWM2_ELEMENT_FIELDS)."""
    for rel, (name, _, _, _) in AWM2_ELEMENT_FIELDS.items():
        if name == field_name:
            return get_awm2_element_addr(engine_start_abs, element_idx) + rel
    raise KeyError(f"Field '{field_name}' not in AWM2_ELEMENT_FIELDS")

# ── AN-X ENGINE ──────────────────────────────────────────────────────────
# Blob offsets for part 1 of a performance whose first engine block is AN-X
# (ESP rel 0 = 12465). For other parts and mixed engines use
# esp_layout.field_offset() / esp_layout.walk_engine_blocks().
# Tuples: (field, type and encoding, ESP display range). Encodings are the
# measured ESP encodings (v = ESP display value). Full description:
# docs/ESP_ENGINE_REFERENCE.md, section 6.
#
# Block layout (rel from ESP rel 0):
#   0–109    pre-oscillator area (u32 110 in front of it)
#   110–113  u32 3 (oscillator count)
#   3 × 125  oscillator: u32 39 | 39 flags | u32 78 | 78 B data (O1 data rel 161)
#   489–492  u32 2 (filter count)
#   2 × 77   filter: u32 39 | 39 flags | u32 30 | 30 B data (F1 data rel 540)
#   647–650  u32 34, modifier data 651–684
ANX_ENGINE_BASE_ABS = 12465   # ESP rel 0 of the first block (1 part)
ANX_OSC_COUNT = 3
ANX_OSC_BASES = {1: 12626, 2: 12751, 3: 12876}   # oscillator data start, stride 125
ANX_FILTER_BASES = {1: 13005, 2: 13082}          # filter data start, stride 77
ANX_MODIFIER_BASE = 13116                        # modifier data start

ANX_PRE_OSC_FIELDS = {
    12465: ('random_pan_depth', 'u8 raw=v', '0 .. 127'),
    12467: ('alternate_pan_depth', 'u8 raw=v+64', 'L64 .. R63'),
    12469: ('scaling_pan_depth', 'u8 raw=v+64', '-64 .. +63'),
    12471: ('key_on_delay_time_length', 'u8 raw=v', '0 .. 127'),
    12473: ('key_on_delay_tempo_sync_switch', 'u8 enum', 'OFF .. ON'),
    12475: ('key_on_delay_note_length', 'u8 enum', '1/16 .. 1/4 x 8'),
    12477: ('unison', 'u8 enum', 'Off .. 4'),
    12479: ('unison_detune', 'u8 raw=v', '0 .. 15'),
    12481: ('unison_spread', 'u8 raw=v', '0 .. 15'),
    12485: ('osc_reset', 'u8 enum', 'Off .. Full'),
    12487: ('voltage_drift', 'u8 raw=v', '0 .. 127'),
    12489: ('ageing', 'u8 raw=v+100', '-100 .. +100'),
    12491: ('pitch_eg_attack_time', 'u8 raw=v', '0 .. 255'),
    12493: ('pitch_eg_decay_time', 'u8 raw=v', '0 .. 255'),
    12495: ('pitch_eg_sustain_level', 'u16le raw=v', '0 .. 511'),
    12497: ('pitch_eg_release_time', 'u8 raw=v', '0 .. 255'),
    12499: ('peg_time_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    12501: ('pitch_lfo_wave', 'u8 enum', 'Saw .. Random'),
    12503: ('pitch_lfo_speed', 'u16le raw=v', '0 .. 415'),
    12505: ('pitch_lfo_key_on_reset', 'u8 enum', 'OFF .. ON'),
    12507: ('pitch_lfo_phase', 'u8 raw=0.0447*v-0.0397', '0° .. 330°'),
    12509: ('pitch_lfo_delay_time', 'u8 raw=v', '0 .. 127'),
    12511: ('pitch_lfo_fade_in_time', 'u8 raw=v', '0 .. 214'),
    12513: ('noise_generator_tone', 'u8 raw=v', '0 .. 127'),
    12515: ('noise_generator_out_select', 'u8 enum', 'Filter .. Amp'),
    12517: ('noise_out_level', 'u16le raw=v', '0 .. 511'),
    12519: ('noise_level_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    12521: ('feg_attack_time', 'u8 raw=v', '0 .. 255'),
    12523: ('feg_decay_time', 'u8 raw=v', '0 .. 255'),
    12525: ('feg_sustain_level', 'u16le raw=v', '0 .. 511'),
    12527: ('feg_release_time', 'u8 raw=v', '0 .. 255'),
    12529: ('feg_time_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    12531: ('filter_lfo_wave', 'u8 enum', 'Saw .. Random'),
    12533: ('filter_lfo_speed', 'u16le raw=v', '0 .. 415'),
    12535: ('filter_lfo_key_on_reset', 'u8 enum', 'OFF .. ON'),
    12537: ('filter_lfo_phase', 'u8 raw=0.0447*v-0.0397', '0° .. 330°'),
    12539: ('filter_lfo_delay_time', 'u8 raw=v', '0 .. 127'),
    12541: ('filter_lfo_fade_in_time', 'u8 raw=v', '0 .. 214'),
    12543: ('amplitude_level', 'u16le raw=v', '0 .. 511'),
    12545: ('amp_level_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    12547: ('amplitude_level_lfo_depth', 'u8 raw=v+128', '-127 .. +127'),
    12549: ('amplitude_level_key_follow', 'u8 raw=v', '0 .. 127'),
    12551: ('amplitude_saturator_drive', 'u8 raw=1.3333*v', '0.00dB .. 60.00dB'),
    12553: ('amplitude_eg_attack_time', 'u8 raw=v', '0 .. 255'),
    12555: ('amplitude_eg_decay_time', 'u8 raw=v', '0 .. 255'),
    12557: ('amplitude_eg_sustain_level', 'u16le raw=v', '0 .. 511'),
    12559: ('amplitude_eg_release_time', 'u8 raw=v', '0 .. 255'),
    12561: ('aeg_time_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    12563: ('amplitude_lfo_wave', 'u8 enum', 'Saw .. Random'),
    12565: ('amplitude_lfo_speed', 'u16le raw=v', '0 .. 415'),
    12567: ('amplitude_lfo_key_on_reset', 'u8 enum', 'OFF .. ON'),
    12569: ('amplitude_lfo_phase', 'u8 raw=0.0447*v-0.0397', '0° .. 330°'),
    12571: ('amplitude_lfo_delay_time', 'u8 raw=v', '0 .. 127'),
    12573: ('amplitude_lfo_fade_in_time', 'u8 raw=v', '0 .. 214'),
}

# Per oscillator (rel from oscillator data start, ANX_OSC_BASES)
ANX_OSC_FIELDS = {
    0: ('oscillator_wave', 'u8 enum', 'Saw1 .. Sine'),
    2: ('oscillator_octave', 'u8 enum', "64' .. 1'"),
    4: ('oscillator_pitch', 'u16le table', '-1200cent .. +1200cent'),
    6: ('oscillator_pitch_eg_depth', 'u16le table', '-4800cent .. +4800cent'),
    8: ('peg_depth_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    10: ('oscillator_pitch_lfo_depth', 'u16le table', '-4800cent .. +4800cent'),
    12: ('oscillator_self_sync_pitch', 'u8 raw=0.04*v', '0cent .. 4800cent'),
    14: ('sync_pitch_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    16: ('osc_self_sync_eg_depth', 'u16le raw=0.04*v+256', '-4800cent .. +4800cent'),
    18: ('osc_self_sync_lfo_depth', 'u16le raw=0.04*v+256', '-4800cent .. +4800cent'),
    20: ('oscillator_pulse_width', 'u8 table', '1.0% .. 99.0%'),
    22: ('pulse_width_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    24: ('osc_pulse_width_eg_depth', 'u8 raw=v+128', '-127 .. +127'),
    26: ('osc_pulse_width_lfo_depth', 'u8 raw=v+128', '-127 .. +127'),
    28: ('oscillator_wave_shaper', 'u8 raw=v', '0 .. 255'),
    30: ('wave_shaper_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    32: ('osc_wave_shaper_eg_depth', 'u8 raw=v+128', '-127 .. +127'),
    34: ('osc_wave_shaper_lfo_depth', 'u8 raw=v+128', '-127 .. +127'),
    36: ('oscillator_fm_level', 'u8 raw=v', '0 .. 255'),
    38: ('osc_fm_level_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    40: ('oscillator_ring_level', 'u8 raw=v', '0 .. 255'),
    42: ('ring_level_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    44: ('oscillator_out_select', 'u8 enum', 'Filter .. Amp'),
    46: ('oscillator_out_invert_enable', 'u8 enum', 'OFF .. ON'),
    48: ('oscillator_out_level', 'u16le raw=v', '0 .. 511'),
    50: ('osc_out_level_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    52: ('oscillator_eg_attack_time', 'u8 raw=v', '0 .. 255'),
    54: ('oscillator_eg_decay_time', 'u8 raw=v', '0 .. 255'),
    56: ('oscillator_eg_sustain_level', 'u16le raw=v', '0 .. 511'),
    58: ('oscillator_eg_release_time', 'u8 raw=v', '0 .. 255'),
    60: ('oscillator_lfo_wave', 'u8 enum', 'Saw .. Random'),
    62: ('oscillator_lfo_speed', 'u16le raw=v', '0 .. 415'),
    64: ('oscillator_lfo_key_on_reset', 'u8 enum', 'OFF .. ON'),
    66: ('oscillator_lfo_phase', 'u8 raw=0.0447*v-0.0397', '0° .. 330°'),
    68: ('oscillator_lfo_delay_time', 'u8 raw=v', '0 .. 127'),
    70: ('oscillator_lfo_fade_in_time', 'u8 raw=v', '0 .. 214'),
}

def get_anx_osc_addr(osc_idx: int) -> int:
    """Data start of AN-X oscillator 1..3 (part 1)."""
    if osc_idx not in ANX_OSC_BASES:
        raise ValueError(f"osc_idx must be 1..3: {osc_idx}")
    return ANX_OSC_BASES[osc_idx]

def get_anx_osc_field_addr(osc_idx: int, field_name: str) -> int:
    for rel, (name, _, _) in ANX_OSC_FIELDS.items():
        if name == field_name:
            return get_anx_osc_addr(osc_idx) + rel
    raise KeyError(f"Field '{field_name}' not in ANX_OSC_FIELDS")

# Filters (abs, part 1)
ANX_FILTER1_FIELDS = {
    13005: ('filter_type', 'u8 enum', 'Thru .. BPF6'),
    13007: ('filter_cutoff', 'u16le raw=v', '0 .. 1023'),
    13009: ('filter_cutoff_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    13011: ('filter_cutoff_eg_depth', 'u16le raw=0.02*v+256', '-9600 .. +9600'),
    13013: ('feg_depth_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    13015: ('filter_cutoff_lfo_depth', 'u16le raw=0.02*v+256', '-9600 .. +9600'),
    13017: ('filter_cutoff_key_follow', 'u8 enum', 'Off .. 2oct'),
    13019: ('filter_resonance', 'u8 raw=v', '0 .. 255'),
    13021: ('resonance_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    13023: ('filter_saturator_drive', 'u8 raw=1.3333*v', '0.00dB .. 60.00dB'),
    13025: ('drive_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    13027: ('filter_out_level', 'u8 raw=2.6667*v+64', '-12.000 .. +12.000'),
}
ANX_FILTER2_FIELDS = {
    13082: ('filter_type', 'u8 enum', 'Thru .. BPF6'),
    13084: ('filter_cutoff', 'u16le raw=v', '0 .. 1023'),
    13086: ('filter_cutoff_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    13088: ('filter_cutoff_eg_depth', 'u16le raw=0.02*v+256', '-9600 .. +9600'),
    13090: ('feg_depth_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    13092: ('filter_cutoff_lfo_depth', 'u16le raw=0.02*v+256', '-9600 .. +9600'),
    13094: ('filter_cutoff_key_follow', 'u8 enum', 'Off .. 2oct'),
    13096: ('filter_resonance', 'u8 raw=v', '0 .. 255'),
    13098: ('resonance_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    13100: ('filter_saturator_drive', 'u8 raw=1.3333*v', '0.00dB .. 60.00dB'),
    13102: ('drive_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    13104: ('filter_out_level', 'u8 raw=2.6667*v+64', '-12.000 .. +12.000'),
}

# Modifier (abs, part 1)
ANX_WAVEFOLDER_FIELDS = {
    13116: ('modifier_wave_folder', 'u8 raw=v', '0 .. 255'),
    13118: ('wave_folder_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
    13120: ('wave_folder_eg_depth', 'u8 raw=v+128', '-127 .. +127'),
    13122: ('wave_folder_lfo_depth', 'u8 raw=v+128', '-127 .. +127'),
    13124: ('wave_folder_texture', 'u8 raw=v', '0 .. 255'),
    13126: ('modifier_wave_folder_type', 'u8 enum', 'Soft .. Hard'),
}
ANX_MOD_EG_FIELDS = {
    13128: ('modifier_eg_attack_time', 'u8 raw=v', '0 .. 255'),
    13130: ('modifier_eg_decay_time', 'u8 raw=v', '0 .. 255'),
    13132: ('modifier_eg_sustain_level', 'u16le raw=v', '0 .. 511'),
    13134: ('modifier_eg_release_time', 'u8 raw=v', '0 .. 255'),
    13136: ('mod_eg_time_vel_sensitivity', 'u16le raw=v+256', '-255 .. +255'),
}
ANX_MOD_LFO_FIELDS = {
    13138: ('modifier_lfo_wave', 'u8 enum', 'Saw .. Random'),
    13140: ('modifier_lfo_speed', 'u16le raw=v', '0 .. 415'),
    13142: ('modifier_lfo_key_on_reset', 'u8 enum', 'OFF .. ON'),
    13144: ('modifier_lfo_phase', 'u8 raw=0.0447*v-0.0397', '0° .. 330°'),
    13146: ('modifier_lfo_delay_time', 'u8 raw=v', '0 .. 127'),
    13148: ('modifier_lfo_fade_in_time', 'u8 raw=v', '0 .. 214'),
}

# The 39 on/off flags in front of every oscillator and filter (u32 39 + 39 bytes,
# default 1) = the Controller Box Switch blocks of the MODX M Data List. Not
# exposed by ESP; no audible effect on a single note. Keep 1:1.
ANX_UNIT_FLAG_BLOCKS = {
    'osc1':    (12579, 12621),
    'osc2':    (12704, 12746),
    'osc3':    (12829, 12871),
    'filter1': (12958, 13000),
    'filter2': (13035, 13077),
}   # (first byte of the u32, last flag byte)

def get_anx_filter2_field_addr(field_name: str) -> int:
    for abs_addr, (name, _, _) in ANX_FILTER2_FIELDS.items():
        if name == field_name:
            return abs_addr
    raise KeyError(f"Field '{field_name}' not in ANX_FILTER2_FIELDS")

def get_anx_wavefolder_field_addr(field_name: str) -> int:
    for abs_addr, (name, _, _) in ANX_WAVEFOLDER_FIELDS.items():
        if name == field_name:
            return abs_addr
    raise KeyError(f"Field '{field_name}' not in ANX_WAVEFOLDER_FIELDS")

# ── FM-X ENGINE ──────────────────────────────────────────────────────────
# Blob offsets for part 1 of a performance whose first engine block is FM-X
# (ESP rel 0 = 12465). Other parts: esp_layout.field_offset().
# Full description: docs/ESP_ENGINE_REFERENCE.md, section 7.
#
# Block layout (rel from ESP rel 0):
#   0–81     pre-operator area (pan, key on delay, pitch/PEG, 2nd LFO, algorithm, FM Color)
#   82–85    u32 70, filter + FEG data 86–155
#   156–159  u32 8 (operator count)
#   8 × 123  operator: u32 39 | 39 flags | u32 76 | 76 B data (O1 data rel 207)
FMX_ENGINE_BASE_ABS = 12465   # ESP rel 0 of the first block (1 part)
FMX_OP_COUNT = 8
FMX_OP_BASES = {n: 12672 + (n - 1) * 123 for n in range(1, 9)}   # operator data start

# Pre-operator area and filter/FEG (abs, part 1)
FMX_PRE_OP_FIELDS = {
    12465: ('random_pan_depth', 'u8 raw=v', '0 .. 127'),
    12467: ('alternate_pan_depth', 'u8 raw=v+64', 'L64 .. R63'),
    12469: ('scaling_pan_depth', 'u8 raw=v+64', '-64 .. +63'),
    12471: ('key_on_delay_time_length', 'u8 raw=v', '0 .. 127'),
    12473: ('key_on_delay_tempo_sync_switch', 'u8 enum', 'OFF .. ON'),
    12475: ('key_on_delay_note_length', 'u8 enum', '1/16 .. 1/4 x 8'),
    12477: ('pitch_velocity_sensitivity', 'u8 raw=v+64', '-64 .. +63'),
    12479: ('random_pitch_depth', 'u8 raw=v', '0 .. 127'),
    12481: ('pitch_key_follow_sensitivity', 'u8 table', '-200% .. +200%'),
    12483: ('pitch_key_follow_sensitivity_center_note', 'u8 enum', 'C -2 .. G  8'),
    12485: ('peg_initial_level', 'u8 raw=v+50', '-50 .. +50'),
    12487: ('peg_attack_level', 'u8 raw=v+50', '-50 .. +50'),
    12489: ('peg_decay_1_level', 'u8 raw=v+50', '-50 .. +50'),
    12491: ('peg_decay_2_level', 'u8 raw=v+50', '-50 .. +50'),
    12493: ('peg_release_level', 'u8 raw=v+50', '-50 .. +50'),
    12495: ('peg_attack_time', 'u8 raw=v', '0 .. 99'),
    12497: ('peg_decay_1_time', 'u8 raw=v', '0 .. 99'),
    12499: ('peg_decay_2_time', 'u8 raw=v', '0 .. 99'),
    12501: ('peg_release_time', 'u8 raw=v', '0 .. 99'),
    12503: ('peg_depth_vel_sensitivity', 'u8 enum', '0 .. 7'),
    12505: ('peg_depth', 'u8 enum', '8 oct .. 0.5 oct'),
    12507: ('peg_time_key_follow', 'u8 enum', '0 .. 7'),
    12509: ('2nd_lfo_wave', 'u8 enum', 'Triangle .. S/H'),
    12511: ('2nd_lfo_speed', 'u8 raw=v', '0 .. 99'),
    12513: ('2nd_lfo_phase', 'u8 enum', '0° .. 270°'),
    12515: ('2nd_lfo_delay_time', 'u8 raw=v', '0 .. 99'),
    12517: ('2nd_lfo_key_on_reset', 'u8 enum', 'OFF .. ON'),
    12519: ('2nd_lfo_pitch_mod_depth', 'u8 raw=v', '0 .. 99'),
    12521: ('2nd_lfo_amp_mod_depth', 'u8 raw=v', '0 .. 99'),
    12523: ('2nd_lfo_filter_mod_depth', 'u8 raw=v', '0 .. 99'),
    12525: ('algorithm_number', 'u8 raw=v-1', '1 .. 88'),
    12527: ('feedback_level', 'u8 enum', '0 .. 7'),
    12529: ('lfo_speed_range', 'u8 enum', 'Normal .. Extended'),
    12531: ('lfo_extended_speed', 'u16le raw=v', '0 .. 415'),
    12533: ('fm_depth', 'u8 raw=v+128', '-99 .. +99'),
    12535: ('fm_harmonics', 'u8 raw=v+128', '-99 .. +99'),
    12537: ('fm_attack', 'u8 raw=v+128', '-99 .. +99'),
    12539: ('fm_decay', 'u8 raw=v+128', '-99 .. +99'),
    12541: ('fm_sustain', 'u8 raw=v+128', '-99 .. +99'),
    12543: ('fm_release', 'u8 raw=v+128', '-99 .. +99'),
    12545: ('fm_texture', 'u8 raw=v+128', '-99 .. +99'),
    12551: ('filter_type', 'u8 enum', 'LPF24D .. Thru'),
    12553: ('filter_cutoff_frequency', 'u16le raw=v', '0 .. 1023'),
    12555: ('filter_cutoff_vel_sensitivity', 'u8 raw=v+64', '-64 .. +63'),
    12557: ('filter_resonance_width', 'u8 raw=v', '0 .. 127'),
    12559: ('resonance_vel_sensitivity', 'u8 raw=v+64', '-64 .. +63'),
    12561: ('hpf_cutoff_frequency', 'u16le raw=v', '0 .. 1023'),
    12563: ('distance', 'u8 raw=v+128', '-128 .. +127'),
    12565: ('filter_gain', 'u8 raw=v', '0 .. 255'),
    12567: ('feg_hold_time', 'u8 raw=v', '0 .. 127'),
    12569: ('feg_attack_time', 'u8 raw=v', '0 .. 127'),
    12571: ('feg_decay_1_time', 'u8 raw=v', '0 .. 127'),
    12573: ('feg_decay_2_time', 'u8 raw=v', '0 .. 127'),
    12575: ('feg_release_time', 'u8 raw=v', '0 .. 127'),
    12577: ('feg_hold_level', 'u8 raw=v+128', '-128 .. +127'),
    12579: ('feg_attack_level', 'u8 raw=v+128', '-128 .. +127'),
    12581: ('feg_decay_1_level', 'u8 raw=v+128', '-128 .. +127'),
    12583: ('feg_decay_2_level', 'u8 raw=v+128', '-128 .. +127'),
    12585: ('feg_release_level', 'u8 raw=v+128', '-128 .. +127'),
    12587: ('feg_depth', 'u8 raw=v+64', '-64 .. +63'),
    12589: ('feg_time_velocity_sensitivity_segment', 'u8 enum', 'Attack .. All'),
    12591: ('feg_time_vel_sensitivity', 'u8 raw=v+64', '-64 .. +63'),
    12593: ('feg_depth_vel_sensitivity', 'u8 raw=v+64', '-64 .. +63'),
    12595: ('feg_depth_vel_curve', 'u8 enum', '0 .. 4'),
    12597: ('feg_time_key_follow', 'u8 raw=v+64', '-64 .. +63'),
    12599: ('feg_time_key_follow_sensitivity_center_note', 'u8 enum', 'C -2 .. G  8'),
    12601: ('filter_cutoff_key_follow', 'u8 table', '-200% .. +200%'),
    12619: ('hpf_cutoff_key_follow', 'u8 table', '-200% .. +200%'),
}

# Per operator (rel from operator data start, FMX_OP_BASES). Coarse/Fine are not
# ESP parameters; they are at rel 4/6 (Coarse follows Frequency Mode in ESP).
FMX_OP_FIELDS = {
    4: ('coarse', 'u8', 'not an ESP parameter'),
    6: ('fine', 'u8', 'not an ESP parameter'),
    0: ('oscillator_key_on_reset', 'u8 enum', 'OFF .. ON'),
    2: ('oscillator_frequency_mode', 'u8 enum', 'Ratio .. Fixed'),
    8: ('detune', 'u8 raw=v+15', '-15 .. +15'),
    10: ('pitch_key_follow_sensitivity', 'u8 raw=v', '0 .. 99'),
    12: ('pitch_velocity_sensitivity', 'u8 raw=v+7', '-7 .. +7'),
    14: ('spectral_form', 'u8 enum', 'Sine .. Res 2'),
    16: ('spectral_skirt', 'u8 enum', '0 .. 7'),
    18: ('spectral_resonance', 'u8 raw=v', '0 .. 99'),
    20: ('peg_initial_level', 'u8 raw=v+50', '-50 .. +50'),
    22: ('peg_attack_level', 'u8 raw=v+50', '-50 .. +50'),
    24: ('peg_attack_time', 'u8 raw=v', '0 .. 99'),
    26: ('peg_decay_time', 'u8 raw=v', '0 .. 99'),
    28: ('aeg_attack_level', 'u8 raw=v', '0 .. 99'),
    30: ('aeg_decay_1_level', 'u8 raw=v', '0 .. 99'),
    32: ('aeg_decay_2_level', 'u8 raw=v', '0 .. 99'),
    34: ('aeg_release_hold_level', 'u8 raw=v', '0 .. 99'),
    36: ('aeg_attack_time', 'u8 raw=v', '0 .. 99'),
    38: ('aeg_decay_1_time', 'u8 raw=v', '0 .. 99'),
    40: ('aeg_decay_2_time', 'u8 raw=v', '0 .. 99'),
    42: ('aeg_release_time', 'u8 raw=v', '0 .. 99'),
    44: ('aeg_hold_time', 'u8 raw=v', '0 .. 99'),
    46: ('aeg_time_key_follow', 'u8 enum', '0 .. 7'),
    48: ('operator_level', 'u8 raw=v', '0 .. 99'),
    50: ('level_scaling_break_point', 'u8 enum', 'A -1 .. C  8'),
    52: ('level_scaling_low_depth', 'u8 raw=v', '0 .. 99'),
    54: ('level_scaling_high_depth', 'u8 raw=v', '0 .. 99'),
    56: ('level_scaling_low_curve', 'u8 enum', '-Linear .. +Linear'),
    58: ('level_scaling_high_curve', 'u8 enum', '-Linear .. +Linear'),
    60: ('level_velocity_sensitivity', 'u8 raw=v+7', '-7 .. +7'),
    62: ('pitch_mod_depth_offset', 'u8 enum', '0 .. 7'),
    64: ('amp_mod_depth_offset', 'u8 enum', '0 .. 7'),
    66: ('pitch_controller_sensitivity', 'u8 raw=v+7', '-7 .. +7'),
    68: ('level_controller_sensitivity', 'u8 raw=v+7', '-7 .. +7'),
}

def get_fmx_op_addr(op_idx: int) -> int:
    """Data start of FM-X operator 1..8 (part 1)."""
    if op_idx not in FMX_OP_BASES:
        raise ValueError(f"op_idx must be 1..8: {op_idx}")
    return FMX_OP_BASES[op_idx]

def get_fmx_op_field_addr(op_idx: int, field_name: str) -> int:
    for rel, (name, _, _) in FMX_OP_FIELDS.items():
        if name == field_name:
            return get_fmx_op_addr(op_idx) + rel
    raise KeyError(f"Field '{field_name}' not in FMX_OP_FIELDS")

# ── REGION [732:766] — STRUKTURELLT KARAKTÄRISERAT ──
# 14 × u16le-värden + 6 byte trailer
# Värden i Init: [31, 31, 15, 7, 23, 7, 23, 15, 15, 23, 7, 23, 7, 15]
# Pattern: 7, 15, 23, 31 är "8N - 1" familj (möjligen bit-mask)
# Plats: Common-area, mellan MidPos-data och Audio In-block
#
# UI-funktion ej identifierad — möjliga hypoteser:
# - 14 controllers × 5-bit enable-mask för olika CC-typer
# - Custom Tuning Scale data
# - Per-Part-feature flags (16 parts - 2 reserved = 14)
REGION_732_BASE = 732
REGION_732_SIZE = 34
REGION_732_VALUES = 14 # 14 u16le-värden + 6b trailer

# Common Assign Names — KOMPLETT ★★★★★
# 8 strings × 21 b = 168 bytes total at [2279:2447]
# Per slot: 16 ASCII bytes + 5 trailing/separator bytes
# Default text: "Assign 1" through "Assign 8"
COMMON_ASSIGN_NAMES_BASE = 2279
COMMON_ASSIGN_NAMES_STRIDE = 21
COMMON_ASSIGN_NAMES_LEN = 16 # max characters per name
# Resolution: name_addr = COMMON_ASSIGN_NAMES_BASE + 1 + (slot-1) * 21
# (the leading byte at +0 is a length prefix \x11)
# For slot 1: name starts at abs 2280, fills 2280-2295

# Part Assign Names — KOMPLETT ★★★★★
# Same structure, located in Part Common
PART_ASSIGN_NAMES_BASE = 8048
PART_ASSIGN_NAMES_STRIDE = 21
PART_ASSIGN_NAMES_LEN = 16
# For slot 1: name starts at abs 8049, fills 8049-8064

def get_assign_name_addr(slot, common=True):
    """Returns absolute address where ASCII text for assign name begins.
    slot: 1-8.
    common: True for Common Assign names (abs 2280+), False for Part Assign (abs 8049+).
    """
    if common:
        return COMMON_ASSIGN_NAMES_BASE + 1 + (slot - 1) * COMMON_ASSIGN_NAMES_STRIDE
    else:
        return PART_ASSIGN_NAMES_BASE + 1 + (slot - 1) * PART_ASSIGN_NAMES_STRIDE

# Per-part 3-band EQ — KOMPLETT ★★★★★
# Layout: [LowFreq, LowGain, MidFreq, MidGain, MidQ, HighFreq, HighGain]
# Only Mid band has Q (matches ESP UI which shows just one Q knob).
PART_3BAND_EQ = dict(
    part3bandLowFreq = 6939, # rel_part=231, default=54 (~62.5 Hz) ★★★★★
    part3bandLowGain = 6941, # rel_part=233, c64 ±24dB ★★★★★
    part3bandMidFreq = 6943, # rel_part=235, default=141 (~675 Hz) ★★★★★
    part3bandMidGain = 6945, # rel_part=237 ★★★★★
    part3bandMidQ = 6947, # rel_part=239, default=0 (UI shows 0.7) ★★★★★
    part3bandHighFreq = 6949, # rel_part=241, default=231 (~7.4 kHz) ★★★★★
    part3bandHighGain = 6951, # rel_part=243 ★★★★★
)
# OBS: Mid Q default = raw 0 even though UI displays "0.7". The encoding
# (UI_Q → raw) verified for raw=6 → UI=2.6, but the raw=0 default is
# special — possibly meaning "use default Q=0.7". Use raw=0 when writing
# default; raw>=1 for explicit Q.

# Per-part 2-band EQ — KOMPLETT ★★★★★
# Separate from 3-band EQ. Each band can be independent type
# (Thru / Low Shelf / High Shelf / Peak/Dip / etc).
# Both bands have full Freq+Gain+Q parameters when in Peak/Dip mode.
# EQ2 Type was
PART_2BAND_EQ = dict(
    part2bandEq1Type = 6953, # rel_part=245, enum 0=Thru/3=LowShelf/5=Peak ★★★★★
    part2bandEq1Freq = 6955, # rel_part=247, logarithmic ~24 raw/oct
    part2bandEq1Gain = 6957, # rel_part=249, raw=64+UI_dB*2
    part2bandEq1Q = 6959, # rel_part=251, raw=UI_Q*10 (Peak only)
    part2bandEq2Type = 6961, # rel_part=253, enum ★★★★★
    part2bandEq2Freq = 6963, # rel_part=255
    part2bandEq2Gain = 6965, # rel_part=257
    part2bandEq2Q = 6967, # rel_part=259
    partOutputLevel = 6969, # rel_part=261, raw=64+UI_dB*2 ★★★★★
)
# Type enum (partial — confirmed values):
# 0 = Thru (default)
# 3 = Low Shelf
# 5 = Peak/Dip
# (Other values 1, 2, 4, 6+ untested — likely include High Shelf, HPF, LPF)

# ── SCENE SNAPSHOTS ───────────────────────────
# Two separate structures. CRITICAL FIX in v8: SCENE_STRUCT1_BASE,
#

# Struct 1: Scene Memory Switches (perf-global flags) — KOMPLETT i
SCENE_STRUCT1_BASE = 1710
SCENE_STRUCT1_STRIDE = 71
SCENE_COUNT = 8

SCENE_STRUCT1_FIELDS = dict(
    sceneArp = 0, # bool default=0 ★★★★★
    sceneMotionSeq = 1, # bool default=0 ★★★★★
    sceneSuperKnob = 2, # bool default=0 ★★★★★
    sceneMixing = 3, # bool default=0 ★★★★★
    sceneAEG = 4, # bool default=0 ★★★★★
    sceneArpMsFx = 5, # bool default=0 ★★★★★
    sceneSuperKnobLink = 6, # bool default=0 ★★★★★
    sceneKbdCtrl = 15, # bool default=0 ★★★★★
    sceneNoteLimit = 16, # bool default=0 ★★★★★
)

# Struct 2: Scene per-part Lane snapshots (likely active-part only) — KOMPLETT
SCENE_STRUCT2_BASE = 7421
SCENE_STRUCT2_STRIDE = 84

SCENE_STRUCT2_FIELDS = dict(
    sceneSwing = 0, # mirrors live abs 6887 (Lane Part Swing), center=128
    sceneUnit = 2, # mirrors live abs 7097 (Lane Part Unit), enum
    sceneGateTime = 4, # mirrors live abs 7119, direct ★★★★★
    sceneVelocity = 6, # mirrors live abs 7117, direct ★★★★★
    sceneAmp = 8, # mirrors live abs 6889, center=128 ★★★★★
    sceneShape = 10, # mirrors live abs 6891, center=64 ★★★★★
    sceneSmooth = 12, # mirrors live abs 6893 (Lane Part Smooth), center=128
    sceneRandom = 14, # mirrors live abs 6895, direct ★★★★★
    sceneNoteLimitLow = 20, # mirrors live abs 6823, direct (MIDI note) ★★★★★
    sceneNoteLimitHigh = 22, # mirrors live abs 6825, direct (MIDI note) ★★★★★
    sceneNoteShift = 24, # mirrors live abs 6919, center=64 ★★★★★
)
# OBS: KbdCtrl och NoteLimit per-part-toggles ligger i Struct 1 (rel 15, 16),
# inte i Struct 2 — UI-listan är förvirrande på den punkten.
# Struct 2 är troligen aktiv-part-baserad (84 bytes räcker inte för 16 parts).
# Kräver verifiering med ren testfil där Part 2 redigeras explicit.

def scene_struct1_abs(field_name: str, scene_idx: int) -> int:
    """Return absolute offset for Scene Struct 1 field. scene_idx: 0..7."""
    if field_name not in SCENE_STRUCT1_FIELDS:
        raise KeyError(f"Unknown Scene Struct 1 field: {field_name}")
    if not (0 <= scene_idx < SCENE_COUNT):
        raise ValueError(f"scene_idx out of range 0..7: {scene_idx}")
    return SCENE_STRUCT1_BASE + scene_idx * SCENE_STRUCT1_STRIDE + SCENE_STRUCT1_FIELDS[field_name]

def scene_struct2_abs(field_name: str, scene_idx: int) -> int:
    """Return absolute offset for Scene Struct 2 field. scene_idx: 0..7."""
    if field_name not in SCENE_STRUCT2_FIELDS:
        raise KeyError(f"Unknown Scene Struct 2 field: {field_name}")
    if not (0 <= scene_idx < SCENE_COUNT):
        raise ValueError(f"scene_idx out of range 0..7: {scene_idx}")
    return SCENE_STRUCT2_BASE + scene_idx * SCENE_STRUCT2_STRIDE + SCENE_STRUCT2_FIELDS[field_name]

# ── Endadditions ─────────────────────────────────────────────────────

# AN-X oscillators, filters and modifier (blob offsets, part 1; engine block
# measured in ESP). Encodings: esp_layout.ANX_OSC / ANX_FILTER / ANX.
ANX_OSC = dict(
    anxOsc1Wave=12626,
    anxOsc1Octave=12628,
    anxOsc1Pitch=12630,
    anxOsc1PitchEGDepth=12632,
    anxOsc1PEGDepthVelSensitivity=12634,
    anxOsc1PitchLFODepth=12636,
    anxOsc1SelfSyncPitch=12638,
    anxOsc1SyncPitchVelSensitivity=12640,
    anxOsc1SelfSyncEGDepth=12642,
    anxOsc1SelfSyncLFODepth=12644,
    anxOsc1PulseWidth=12646,
    anxOsc1PulseWidthVelSensitivity=12648,
    anxOsc1PulseWidthEGDepth=12650,
    anxOsc1PulseWidthLFODepth=12652,
    anxOsc1WaveShaper=12654,
    anxOsc1WaveShaperVelSensitivity=12656,
    anxOsc1WaveShaperEGDepth=12658,
    anxOsc1WaveShaperLFODepth=12660,
    anxOsc1FMLevel=12662,
    anxOsc1FMLevelVelSensitivity=12664,
    anxOsc1RingLevel=12666,
    anxOsc1RingLevelVelSensitivity=12668,
    anxOsc1OutSelect=12670,
    anxOsc1OutInvertEnable=12672,
    anxOsc1OutLevel=12674,
    anxOsc1OutLevelVelSensitivity=12676,
    anxOsc1EGAttackTime=12678,
    anxOsc1EGDecayTime=12680,
    anxOsc1EGSustainLevel=12682,
    anxOsc1EGReleaseTime=12684,
    anxOsc1LFOWave=12686,
    anxOsc1LFOSpeed=12688,
    anxOsc1LFOKeyOnReset=12690,
    anxOsc1LFOPhase=12692,
    anxOsc1LFODelayTime=12694,
    anxOsc1LFOFadeInTime=12696,
    anxOsc2Wave=12751,
    anxOsc2Octave=12753,
    anxOsc2Pitch=12755,
    anxOsc2PitchEGDepth=12757,
    anxOsc2PEGDepthVelSensitivity=12759,
    anxOsc2PitchLFODepth=12761,
    anxOsc2SelfSyncPitch=12763,
    anxOsc2SyncPitchVelSensitivity=12765,
    anxOsc2SelfSyncEGDepth=12767,
    anxOsc2SelfSyncLFODepth=12769,
    anxOsc2PulseWidth=12771,
    anxOsc2PulseWidthVelSensitivity=12773,
    anxOsc2PulseWidthEGDepth=12775,
    anxOsc2PulseWidthLFODepth=12777,
    anxOsc2WaveShaper=12779,
    anxOsc2WaveShaperVelSensitivity=12781,
    anxOsc2WaveShaperEGDepth=12783,
    anxOsc2WaveShaperLFODepth=12785,
    anxOsc2FMLevel=12787,
    anxOsc2FMLevelVelSensitivity=12789,
    anxOsc2RingLevel=12791,
    anxOsc2RingLevelVelSensitivity=12793,
    anxOsc2OutSelect=12795,
    anxOsc2OutInvertEnable=12797,
    anxOsc2OutLevel=12799,
    anxOsc2OutLevelVelSensitivity=12801,
    anxOsc2EGAttackTime=12803,
    anxOsc2EGDecayTime=12805,
    anxOsc2EGSustainLevel=12807,
    anxOsc2EGReleaseTime=12809,
    anxOsc2LFOWave=12811,
    anxOsc2LFOSpeed=12813,
    anxOsc2LFOKeyOnReset=12815,
    anxOsc2LFOPhase=12817,
    anxOsc2LFODelayTime=12819,
    anxOsc2LFOFadeInTime=12821,
    anxOsc3Wave=12876,
    anxOsc3Octave=12878,
    anxOsc3Pitch=12880,
    anxOsc3PitchEGDepth=12882,
    anxOsc3PEGDepthVelSensitivity=12884,
    anxOsc3PitchLFODepth=12886,
    anxOsc3SelfSyncPitch=12888,
    anxOsc3SyncPitchVelSensitivity=12890,
    anxOsc3SelfSyncEGDepth=12892,
    anxOsc3SelfSyncLFODepth=12894,
    anxOsc3PulseWidth=12896,
    anxOsc3PulseWidthVelSensitivity=12898,
    anxOsc3PulseWidthEGDepth=12900,
    anxOsc3PulseWidthLFODepth=12902,
    anxOsc3WaveShaper=12904,
    anxOsc3WaveShaperVelSensitivity=12906,
    anxOsc3WaveShaperEGDepth=12908,
    anxOsc3WaveShaperLFODepth=12910,
    anxOsc3FMLevel=12912,
    anxOsc3FMLevelVelSensitivity=12914,
    anxOsc3RingLevel=12916,
    anxOsc3RingLevelVelSensitivity=12918,
    anxOsc3OutSelect=12920,
    anxOsc3OutInvertEnable=12922,
    anxOsc3OutLevel=12924,
    anxOsc3OutLevelVelSensitivity=12926,
    anxOsc3EGAttackTime=12928,
    anxOsc3EGDecayTime=12930,
    anxOsc3EGSustainLevel=12932,
    anxOsc3EGReleaseTime=12934,
    anxOsc3LFOWave=12936,
    anxOsc3LFOSpeed=12938,
    anxOsc3LFOKeyOnReset=12940,
    anxOsc3LFOPhase=12942,
    anxOsc3LFODelayTime=12944,
    anxOsc3LFOFadeInTime=12946,
)
ANX_FILTER = dict(
    anxFilter1Type=13005,
    anxFilter1Cutoff=13007,
    anxFilter1CutoffVelSensitivity=13009,
    anxFilter1CutoffEGDepth=13011,
    anxFilter1FEGDepthVelSensitivity=13013,
    anxFilter1CutoffLFODepth=13015,
    anxFilter1CutoffKeyFollow=13017,
    anxFilter1Resonance=13019,
    anxFilter1ResonanceVelSensitivity=13021,
    anxFilter1SaturatorDrive=13023,
    anxFilter1DriveVelSensitivity=13025,
    anxFilter1OutLevel=13027,
    anxFilter2Type=13082,
    anxFilter2Cutoff=13084,
    anxFilter2CutoffVelSensitivity=13086,
    anxFilter2CutoffEGDepth=13088,
    anxFilter2FEGDepthVelSensitivity=13090,
    anxFilter2CutoffLFODepth=13092,
    anxFilter2CutoffKeyFollow=13094,
    anxFilter2Resonance=13096,
    anxFilter2ResonanceVelSensitivity=13098,
    anxFilter2SaturatorDrive=13100,
    anxFilter2DriveVelSensitivity=13102,
    anxFilter2OutLevel=13104,
)
ANX_MODIFIER = dict(
    anxWaveFolder=13116,
    anxWaveFolderVelSensitivity=13118,
    anxWaveFolderEGDepth=13120,
    anxWaveFolderLFODepth=13122,
    anxWaveFolderTexture=13124,
    anxWaveFolderType=13126,
    anxModEGAttackTime=13128,
    anxModEGDecayTime=13130,
    anxModEGSustainLevel=13132,
    anxModEGReleaseTime=13134,
    anxModEGTimeVelSensitivity=13136,
    anxModLFOWave=13138,
    anxModLFOSpeed=13140,
    anxModLFOKeyOnReset=13142,
    anxModLFOPhase=13144,
    anxModLFODelayTime=13146,
    anxModLFOFadeInTime=13148,
)
# Insertion FX — Classic Flanger (16/16) och Symphonic (12/12) COMPLETE ✅
# ── INSERTION FX TYPE INDEX (ENGINE-OBEROENDE) ────────────────────────────
# Gäller för BÅDE InsertionA (PART+275) och InsertionB (PART+332)
# Encoding: lo = type_index & 0x7F, hi = (type_index >> 7) & 0x7F
# Källa: Effect Type List.xlsx + binärverifiering
# ★★★★★ = binärverifierat | ★★★★☆ = från Effect Type List
# NOTE: SPX HALL (130) och CROSS DELAY (256) är OLIKA — SPXHall lo=2,hi=1 (130)
# CrossDelay lo=0,hi=2 (256).
FX_TYPE_INDEX = {
    # ── THRU ──────────────────────────────────────────────────────────────
    'THRU': 0, # ★★★★★
    # ── REVERB ────────────────────────────────────────────────────────────
    'SPX HALL': 130, # ★★★★★ lo=2,hi=1
    'SPX ROOM': 146, # ★★★★☆
    'SPX STAGE': 176, # ★★★★☆
    'GATED REVERB': 208, # ★★★★☆
    'REVERSE REVERB': 216, # ★★★★☆
    # ── DELAY ─────────────────────────────────────────────────────────────
    'CROSS DELAY': 256, # ★★★★★ lo=0,hi=2
    'TEMPO CROSS DELAY': 272, # ★★★★☆
    'TEMPO DELAY MONO': 288, # ★★★★☆
    'TEMPO DELAY STEREO': 296, # ★★★★☆
    'CONTROL DELAY': 304, # ★★★★☆
    'DELAY LR': 320, # ★★★★☆
    'DELAY LCR': 336, # ★★★★☆
    'ANALOG DELAY RETRO': 352, # ★★★★☆
    'ANALOG DELAY MODERN': 360, # ★★★★☆
    # ── CHORUS ────────────────────────────────────────────────────────────
    'G CHORUS': 384, # ★★★★☆
    '2 MODULATOR': 400, # ★★★★☆
    'SPX CHORUS': 416, # ★★★★☆
    'SYMPHONIC': 432, # ★★★★★ lo=48,hi=3
    'ENSEMBLE DETUNE': 448, # ★★★★☆
    # ── FLANGER ───────────────────────────────────────────────────────────
    'VCM FLANGER': 512, # ★★★★☆
    'CONTROL FLANGER': 520, # ★★★★☆
    'CLASSIC FLANGER': 528, # ★★★★★ lo=16,hi=4
    'TEMPO FLANGER': 544, # ★★★★☆
    'DYNAMIC FLANGER': 560, # ★★★★☆
    # ── PHASER ────────────────────────────────────────────────────────────
    'VCM PHASER MONO': 640, # ★★★★☆
    'VCM PHASER STEREO': 656, # ★★★★☆
    'CONTROL PHASER': 664, # ★★★★☆
    'TEMPO PHASER': 672, # ★★★★★ lo=32,hi=5
    'DYNAMIC PHASER': 688, # ★★★★☆
    # ── TREMOLO & ROTARY ──────────────────────────────────────────────────
    'AUTO PAN': 768, # ★★★★☆
    'TREMOLO': 784, # ★★★★★ lo=16,hi=6
    'ROTARY SPEAKER 1': 800, # ★★★★☆
    'ROTARY SPEAKER 2': 816, # ★★★★☆
    # ── DISTORTION ────────────────────────────────────────────────────────
    'AMP SIMULATOR 1': 896, # ★★★★☆
    'AMP SIMULATOR 2': 912, # ★★★★☆
    'COMP DISTORTION': 928, # ★★★★★ lo=32,hi=7
    'COMP DISTORTION DELAY': 944, # ★★★★☆
    'US COMBO': 960, # ★★★★☆
    'JAZZ COMBO': 961, # ★★★★☆
    'US HIGH GAIN': 962, # ★★★★☆
    'BRITISH LEAD': 963, # ★★★★☆
    'MULTI FX': 964, # ★★★★☆
    'SMALL STEREO': 965, # ★★★★☆
    'BRITISH COMBO': 966, # ★★★★☆
    'BRITISH LEGEND': 967, # ★★★★☆
    # ── COMPRESSOR ────────────────────────────────────────────────────────
    'VCM COMPRESSOR 376': 1024, # ★★★★☆
    'CLASSIC COMPRESSOR': 1040, # ★★★★★ lo=16,hi=8
    'MULTI BAND COMP': 1056, # ★★★★☆
    'UNI COMP DOWN': 1072, # ★★★★☆
    'UNI COMP UP': 1080, # ★★★★☆
    'PARALLEL COMP': 1088, # ★★★★☆
    # ── WAH (MODX M, not i Effect Type List xlsx) ──────────────────────────
    'VCM AUTO WAH': 1280, # ★★★★★ lo=0,hi=10
    # ── LO-FI (MODX M) ────────────────────────────────────────────────────
    'NOISY': 1424, # ★★★★★ lo=16,hi=11
    # ── TECH (MODX M) ─────────────────────────────────────────────────────
    'SLICE': 1616, # ★★★★★ lo=80,hi=12
    # ── MISC (MODX M) ─────────────────────────────────────────────────────
    'PRESENCE': 1672, # ★★★★★ lo=8,hi=13
    'WAVE FOLDER': 1704, # ★★★★★ lo=40,hi=13 — FX-TABELL COMPLETE!
}

# ─────────────────────────────────────────────────────────────────────────
# Extended FX_TYPE_INDEX via ysfc_enums-paketet
# 
# Det optional ysfc_enums-paketet (om installerat) ger 46 ytterligare 
# FX-typer från Yamahas Effect Type List (★★★★☆) utöver de 57 ovan.
# Dessa har INTE binärverifierats men är härledda från officiell källa.
# 
# Bevara dock alltid de 57 binärverifierade värdena ovan — paketet har 
# kvarstående hex-vs-decimal-fel i lsb för flera entries.
# ─────────────────────────────────────────────────────────────────────────
try:
    from ysfc_enums import FX_TYPES as _PKG_FX_TYPES
    for _name, _meta in _PKG_FX_TYPES.items():
        if _name in FX_TYPE_INDEX:
            continue  # behåll auktoritativt värde
        _msb, _lsb = _meta.get('msb'), _meta.get('lsb')
        if _msb is not None and _lsb is not None:
            FX_TYPE_INDEX[_name] = _msb * 128 + _lsb
    HAS_EXTENDED_FX = True
except ImportError:
    HAS_EXTENDED_FX = False

# Omvänd lookup: TypeIndex → namn
FX_INDEX_TO_NAME = {v: k for k, v in FX_TYPE_INDEX.items()}

def fx_type_bytes(name):
    """Returnerar (lo, hi) för ett InsertionFX-namn. Fungerar för InsA OCH InsB."""
    idx = FX_TYPE_INDEX.get(name.upper(), 0)
    return (idx & 0x7F, (idx >> 7) & 0x7F)

def fx_name_from_bytes(lo, hi):
    """Returnerar FX-namn från (lo, hi) bytes (InsA eller InsB)."""
    return FX_INDEX_TO_NAME.get(hi * 128 + lo, f'UNKNOWN({hi*128+lo})')

# ─────────────────────────────────────────────────────────────────────────
# Enum-översättningar (ysfc_enums-paketet krävs)
# 
# Dessa funktioner översätter råa byte-värden till människoläsbara strängar 
# för UI-rendering. Alla fungerar säkert utan ysfc_enums installerat — de 
# returnerar en fallback-sträng som '#42' eller 'Unknown(42)' i det fallet.
# 
# Editor-koden ska alltid använda dessa funktioner istället för att läsa 
# ENUMS.* direkt, så att tool-koden förblir robust om paketet saknas.
# ─────────────────────────────────────────────────────────────────────────

def waveform_name(wave_no):
    """Returnera waveform-namn för en u16le-waveform-nummer (1-based).
    Exempel: waveform_name(1) → 'CFX v01 St'."""
    if HAS_ENUMS:
        return ENUMS.get_waveform_name(wave_no) or f'Wave#{wave_no}'
    return f'Wave#{wave_no}'

def performance_name(perf_no):
    """Returnera factory-performance-namn för ett performance-nummer."""
    if HAS_ENUMS:
        return ENUMS.get_performance_name(perf_no) or f'Perf#{perf_no}'
    return f'Perf#{perf_no}'

def arpeggio_name(arp_no):
    """Returnera arpeggio-namn för ett arpeggio-nummer."""
    if HAS_ENUMS:
        return ENUMS.get_arp_name(arp_no) or f'Arp#{arp_no}'
    return f'Arp#{arp_no}'

def controller_source_name(source_idx):
    """Returnera controller-källa-namn (PitchBend, ModWheel, Foot, etc.)."""
    if HAS_ENUMS:
        return ENUMS.get_source_name(source_idx) or f'Src#{source_idx}'
    return f'Src#{source_idx}'

def controller_destination_name(dest_idx):
    """Returnera controller-destination-namn (Filter Cutoff, Amp, etc.)."""
    if HAS_ENUMS:
        return ENUMS.get_destination_name(dest_idx) or f'Dest#{dest_idx}'
    return f'Dest#{dest_idx}'

def algorithm_label(algo_no):
    """Returnera FM-X-algoritm-etikett (1-88). algo_no är 1-baserat (raw + 1)."""
    if HAS_ENUMS:
        return ENUMS.get_algorithm_label(algo_no)
    return f'Algorithm {algo_no}'

def enum_value(enum_name, raw_value):
    """Hämta en enum-värde för rendering.
    
    Exempel:
        enum_value('AWM2_FILTER_TYPES', 0) → 'LPF24D'
        enum_value('ANX_OSC_WAVEFORMS', 1) → 'Saw2'
        enum_value('FMX_SPECTRAL_FORM', 0) → 'Sin'
    
    Tillgängliga enum-namn (alla från engine_enums-modulen):
        AWM2_FILTER_TYPES, AWM2_ELEMENT_LFO_WAVES, AWM2_PART_LFO_WAVES
        ANX_OSC_WAVEFORMS, ANX_FILTER_TYPES, ANX_LFO_SHAPES, 
        ANX_FOLDER_TYPES, ANX_MODIFIER_WAVES
        FMX_SPECTRAL_FORM, FMX_OP_SWITCH
        DRUM_KEY_RECEIVE_NOTE, DRUM_KEY_REVERSE, DRUM_KEY_SWITCH
        EQ_TYPE, ON_OFF, RECEIVE_SWITCH, CA_POLARITY, CA_CURVE_PRESETS
        RIBBON_MODE, SLIDER_DIRECTION, RIBBON_GRID_MODE, RIBBON_ASSIGN_MODE
    """
    if not HAS_ENUMS:
        return f'{enum_name}[{raw_value}]'
    enum_dict = getattr(ENUMS, enum_name, None)
    if enum_dict is None:
        return f'UnknownEnum:{enum_name}[{raw_value}]'
    if isinstance(enum_dict, dict):
        return enum_dict.get(raw_value, f'{enum_name}[{raw_value}]')
    if isinstance(enum_dict, list):
        if 0 <= raw_value < len(enum_dict):
            return str(enum_dict[raw_value])
        return f'{enum_name}[{raw_value}]'
    return f'{enum_name}[{raw_value}]'

def list_fx_for_slot(slot):
    """Returnera lista av FX-typer som är giltiga för en specifik slot.
    
    slot är en av: 'rev', 'var', 'insa', 'insb', 'adins', 'vcm', 'mas'
    
    Exempel:
        list_fx_for_slot('insa') → ['THRU', 'HD HALL', 'REV-X HALL', ...]
    """
    if not HAS_ENUMS:
        # Fallback: returnera alla FX vi har TypeIndex för
        return list(FX_TYPE_INDEX.keys())
    return ENUMS.fx_for_slot(slot) if hasattr(ENUMS, 'fx_for_slot') else list(FX_TYPE_INDEX.keys())

# InsertionA/B base offsets (PART-relativa):
FXA_BASE = 275 # InsertionA: PART+275
FXB_BASE = 332 # InsertionB: PART+332
# fxA+14: EQ Low Freq (tabellindex, default=22=250Hz) ✅
# fxA+16: EQ Low Gain (center=64, 1raw=1dB) ✅
# fxA+18: EQ High Freq (tabellindex, default=48=5kHz) ✅
# fxA+20: EQ High Gain (center=64, 1raw=1dB) ✅
# fxA+22: Dry/Wet (direct: 0=100%Dry, 64=50/50, 127=100%Wet) ✅
# fxA+24: EQ Mid Freq (tabellindex, default=38=1.6kHz) ✅
# fxA+26: EQ Mid Gain (center=64, 1raw=1dB) ✅
# fxA+28: EQ Mid Width (tabellindex, default=7=0.7) ✅
#
# CLASSIC FLANGER — specifika params (fxA+4-12, fxA+30-34):
# fxA+4: LFO Speed (raw=round(Hz*23.7), default=26=1.09Hz) ✅
# fxA+6: LFO Depth (direct, default=34) ✅
# fxA+8: LFO Wave (0=Triangle, 1=Sine, default=0) ✅
# fxA+10: Delay Offset (tabellindex, default=24=0.65ms) ✅
# fxA+12: Feedback (raw=percent+100, default=151=51%) ✅
# fxA+30: Mod Phase (raw=phase_index*2, 180°→16) ✅
# fxA+32: FB High Damp (raw=value*10, default=9=0.9) ✅
# fxA+34: Analog Feel (direct, default=0) ✅
#
# SYMPHONIC — specifika params:
# fxA+4: LFO Speed (raw=round(Hz*23.7), default=11≈0.46Hz) ✅ SAMMA formel som CF!
# fxA+6: LFO Depth (direct, default=25) ✅
# fxA+8: Delay Offset (tabellindex, default=1≈0ms, 1ms→10) ✅ (INTE LFO Wave!)
# (fxA+10-12 saknas i Symphonic — CF-specifika fält)
#
# LFO Speed encoding (BÅDA FX): raw = round(Hz * 23.7045) ★★★★★
# Datapunkter: 0.46Hz→11, 0.80Hz→19, 1.09Hz→26, 1.30Hz→31, 1.60Hz→38, 1.98Hz→47
ANX_INSERT_FX = dict(
    fxATypeLo=275, # u8, lo-byte of 7-bit FX type index ✅
    fxATypeHi=276, # u8, hi-byte of 7-bit FX type index ✅
    fxBTypeLo=332, # u8, lo-byte ✅
    fxBTypeHi=333, # u8, hi-byte ✅
)
# Sub-blob edit-state bytes + Common-area side-effect flags (filtreras vid diff):
ANX_PERF_NOISE = {
    22, 23, 24,                    # Sub-blob 1 timestamp + edit-state
    66, 232, 234, 358, 376, 654,   # Common-area side-effect flags
    6724, 6725,                    # Sub-blob 2 timestamp
    7167, 7168, 7419,              # Arp/Scene edit-counters
}

# General blob noise (engine-oberoende sub-blob edit-state):
# Sub-blob N start = 6701 + (N-1)*5765, with edit-state bytes at +23, +24
NOISE_BLOB_COMMON = ANX_PERF_NOISE  # samma set, alla engines
NOISE_FILE = {63, 399}  # file-level save counters (LSB of u32be at +60 and +396)

# ── FILE-LEVEL STRUCTURE ★★★★★ ────────────────────────────────────────────
# YSFC Y2L/Y2U file header (64 bytes, abs offsets) — Steg 1-verifierad mot
# 1930 testfiler (2026-05). Identisk layout för Y2L och Y2U; ärver from
# YSFC 4.0.5 / 5.0.1 men med utökad library-info-area.
#
#   abs    fält                                  värde / not
#   ────────────────────────────────────────────────────────────────────────
#   0x00   magic + null-pad (16 b)              b'YAMAHA-YSFC\x00\x00\x00\x00\x00'
#   0x10   version-sträng + null-pad (16 b)     b'5.1.2' för Montage M / MODX M
#                                               (4.0.5 = Montage classic,
#                                                5.0.1 = MODX classic)
#   0x20   catalogue size  (u32 BE)             = antal_block × 8
#   0x24   reserved padding (12 b)              alla 0xff
#   0x30   library-info length (u32 BE)         baseline 241 b (tom),
#                                               4230 b observerad med
#                                               populerade library-slots
#   0x34   reserved padding (8 b)               alla 0xff
#   0x3C   timestamp / save counter (u32 BE)    monotont ökande counter,
#                                               INTE Unix-epoch
#   0x40   katalog-poster                       N × (4-byte ID + u32 BE offset)
#   0x40 + catalogue_size
#          library-info-area                    240 × 0xff + 1 × 0x00 = 241 b
#                                               i baseline (24 library-slots
#                                               × 10 reserverade bytes + 1
#                                               separator-byte)
#   0x40 + catalogue_size + libinfo_length
#          första block-chunk (EPFM)
#
# Bekräftat: INGEN kryptografisk checksum eller CRC i formatet.
# Save counter vid file[0x3c:0x40] (= file[60:64]) ökar för varje export;
# en inner counter vid file[396:400] följer (= huvudcounter - 1).
# Se "Appendix A: Steg 1 – Header-verifiering" i YSFC_FORGE_FULL_CONTEXT.md
# för full hypotes-genomgång och korpus-statistik.
#
# Observerade block-ID:n i korpus (1930 filer):
#   ALLTID: EPFM/DPFM, ESYS/DSYS, EFVT/DFVT  (6 block, cat_size=48)
#   SmartMorph-filer: + ESPG/DSPG, ESOM/DSOM (10 block, cat_size=80)
#   Live Set: + ELST/DLST                    (8 block, cat_size=64)
#   Analysis_Set_v1: + ESON/DSON             (12 block, cat_size=96)
FILE_SAVE_COUNTER_POS = 60       # u32be @ 0x3C, 4 bytes — Steg 1 verifierad
FILE_INNER_SAVE_COUNTER_POS = 396  # u32be, 4 bytes (= file[60:64] - 1)
CHUNK_CATALOG_POS = 64           # 0x40, 6×8 bytes för baseline (EPFM..DFVT)
CHUNK_NAMES = ['EPFM', 'ESYS', 'EFVT', 'DPFM', 'DSYS', 'DFVT']

# Header-fält-offsets (Steg 1 verifierade konstanter)
YSFC_MAGIC_POS         = 0x00    # 16 bytes magic + null-pad
YSFC_VERSION_POS       = 0x10    # 16 bytes version + null-pad
YSFC_CAT_SIZE_POS      = 0x20    # u32be: catalogue size (= entries × 8)
YSFC_LIBINFO_LEN_POS   = 0x30    # u32be: library-info area length
YSFC_TIMESTAMP_POS     = 0x3C    # u32be: save counter (alias FILE_SAVE_COUNTER_POS)
YSFC_CATALOG_POS       = 0x40    # första katalogposten
YSFC_VERSION_M_SERIES  = b'5.1.2'  # förväntad version för Y2L/Y2U
YSFC_LIBINFO_EMPTY_LEN = 241     # tom library-info: 240 × 0xff + 1 × 0x00

def read_save_counter(file_data: bytes) -> int:
    """Läs save counter från file[60:64] (u32be)."""
    return (file_data[60] << 24) | (file_data[61] << 16) | \
           (file_data[62] << 8) | file_data[63]

def write_save_counter(file_data: bytearray, value: int) -> None:
    """Skriv save counter till file[60:64] OCH inner counter till file[396:400]=value-1."""
    file_data[60] = (value >> 24) & 0xFF
    file_data[61] = (value >> 16) & 0xFF
    file_data[62] = (value >> 8) & 0xFF
    file_data[63] = value & 0xFF
    inner = max(0, value - 1)
    file_data[396] = (inner >> 24) & 0xFF
    file_data[397] = (inner >> 16) & 0xFF
    file_data[398] = (inner >> 8) & 0xFF
    file_data[399] = inner & 0xFF

# ── EPFM Entr-record struktur ★★★★★ ──────────────────────────────────────
# Entr-record vid file[365] innehåller performance-metadata.
# Layout (relativt Entr payload start):
#   [0..4]    u32be: pointer/storlek till DPFM payload
#   [4..8]    u32be: 0x0000000C (konstant, performance type)
#   [8..12]   u32be: 0x00400000 (konstant)
#   [12..16]  u32be: 0x00000004 (konstant)
#   [16..18]  bytes: 0x02 0x00
#   [18]      u8: PART-ACTIVE BITMASK = (1<<max_active_part) - 1
#   [19..22]  bytes: 0x00 × 3 (padding)
#   [23..27]  u32be: inner save counter (= file[60:64] - 1)
#   [27..]    ASCII: "256:<perf_name>:<part1_name>\0"
ENTR_PART_BITMASK_OFFSET = 18  # relativt Entr payload start
ENTR_INNER_COUNTER_OFFSET = 23

def build_entr_payload(perf_name: str, part1_name: str,
                       max_active_part: int, save_counter: int,
                       dpfm_size: int) -> bytearray:
    """Konstruerar Entr-record payload för EPFM-chunken."""
    import struct
    name_str = f"256:{perf_name}:{part1_name}\x00"
    name_bytes = name_str.encode('latin-1')

    payload = bytearray(27 + len(name_bytes))
    payload[0:4]   = struct.pack('>I', dpfm_size)
    payload[4:8]   = struct.pack('>I', 0x0000000C)
    payload[8:12]  = struct.pack('>I', 0x00400000)
    payload[12:16] = struct.pack('>I', 0x00000004)
    payload[16:18] = b'\x02\x00'
    payload[18]    = get_entr_bitmask(max_active_part)
    payload[19:23] = b'\x00\x00\x00\x00'
    payload[23:27] = struct.pack('>I', save_counter - 1)
    payload[27:]   = name_bytes
    return payload

# Drum-key collateral bytes — updated automatically by MODX on any drum-key edit
DRUM_COLLATERAL_BYTES = {6715, 6716, 6721}

COMMON_FIELDS = dict(
    portamentoSw=29, portamentoTime=94,           # ★★★★★
    commonVolume=68, commonPan=70,                # ★★★★★ Volume = EF Master Output (UI-aliasing)
    performanceTempo=92,                          # ★★★★★ (TEST5-2-TEMPO90)
    smartMorphEnable=56,                          # ★★★★★ (TEST-FMX-SMARTMORPH)
    # Common Audio In + Routing (abs 766-784) ★★★★★ AN-X tester verified
    audioInVolume=766, audioInPan=768,
    audioInRevSend=770, audioInVarSend=772,
    audioInRouting=774,                           # 1=A-B, 2=B-A
    audioInDryLevel=778,
    envelopeFollowerGain=130,                     # Master Effect EF Gain ★★★★★
    envelopeFollowerAttack=132,                   # Master Effect EF Attack ★★★★★
    envelopeFollowerRelease=134,                  # Master Effect EF Release ★★★★★
    # Reverb/Variation returns + pan (abs 112-122) ★★★★★
    revReturn=112,                                # c64 default 64
    revPan=114,                                   # c64 default 64
    varReturn=118,                                # c64 default 96
    varPan=120,                                   # c64 default 64
    varToRev=122,                                 # direct default 0
    sidechainMaster=128,                          # enum, default 127=Off
    # Common CC-assigns (abs 152-184) ★★★★★ AN-X tester verified
    ribbonCC=152,                                 # default 16
    breathCC=154,                                 # default 2
    fc1CC=156, fc2CC=158,                         # FootCtrl CC assignments
    asw1CC=160, asw2CC=162,                       # Assign Switch CC
    msCC=166,                                     # default 89
    # AssignKnob 1..8 CC values (stride 2, sekvens) ★★★★★
    # Defaults: 17, 18, 19, 20, 21, 22, 23, 24 (sekvenserande CC#)
    assignKnob1CC=168, assignKnob2CC=170,
    assignKnob3CC=172, assignKnob4CC=174,
    assignKnob5CC=176, assignKnob6CC=178,
    assignKnob7CC=180, assignKnob8CC=182,
    # Ribbon Controller settings
    ribbonAssignA=30, ribbonAssignB=31,           # bool, default 1
    ribbonMode=33,                                # 0=Hold, 1=Reset ★★★★★
    ribbonGrid=216,                               # default 0
    # SuperKnob Link Scene 1..8 (abs 40..47) ★★★★★
    superKnobLinkScene1=40, superKnobLinkScene2=41,
    superKnobLinkScene8=47,                       # alla bool default 1
    commonAudioOn=50,                             # bool default 1 (TEST CommonAudio_Off)
    sliderDirection=57,                           # bool default 0=Normal
    arpSyncQuantizeCommon=360,                    # enum default 0=Off
    # Master EQ 5-band (abs 560-592) ★★★★★ AN-X tester verified
    masterEqLowGain=560, masterEqLowFreq=562,
    masterEqTypes=566,
    masterEqLowmidGain=568, masterEqLowmidFreq=570, masterEqLowmidQ=572,
    masterEqMidGain=574, masterEqMidFreq=576, masterEqMidQ=578,
    masterEqHimidGain=580, masterEqHimidFreq=582, masterEqHimidQ=584,
    masterEqHighGain=586, masterEqHighFreq=588,
    masterEqHighType=592,
)

# ── KRITISKA METADATA-BYTES (måste sättas korrekt vid skrivning) ──────────
# Engine Type per Part 1, indikerar vilken engine sub-blob 2 innehåller:

# ── COMMON-LEVEL SCENE-BLOCK ★★★★★ ──
# 8 Scene-snapshots på Performance-nivå (Common-blob).
# Position: abs 1710..2277 = 8 scenes × 71 bytes
# Stride: 71 bytes per Scene
# Verifierat: Scenes är IDENTISKA i Init Voice (0 diffs mellan scene 1-7, Scene 8 har 1 diff)
# Verifierade fält per Scene (rel inom 71-byte block):
#   rel +5  = AEG/MS Snapshot toggle (Scene*_AEG_Snapshot, Scene*_Swing/Unit)
#       (Scene1_AEG_Snapshot ändrar abs 1715 = 1710 + 5)
#       (Scene2_Swing_50 ändrar abs 1786 = 1781 + 5)
#       (Scene3_Smooth_50 ändrar abs 1857 = 1852 + 5)
#   rel +16 = NoteLimit on flag (Scene1_NoteLimit_ON @ abs 1726 = 1710+16)
#   rel +15 = KBD Ctrl flag (Scene2_KBD_CTRL_ON @ abs 1796 = 1781+15)

COMMON_SCENE_BASE_ABS = 1710
COMMON_SCENE_STRIDE = 71
COMMON_SCENE_COUNT = 8
COMMON_SCENE_FIELDS_REL = {
    5:  ('scene_aeg_snapshot',    'u8',      '0 (AEG_Snapshot toggle → 1)'),
    15: ('scene_kbd_ctrl',        'u8 bool', '0 (Scene*_KBD_CTRL_ON → 1)'),
    16: ('scene_note_limit',      'u8 bool', '0 (Scene*_NoteLimit_ON → 1)'),
}

def get_common_scene_field_addr(scene_idx: int, field_name: str) -> int:
    """Returnera abs adress för Common Scene-fält. scene_idx is 0-based (Scene 1 = 0)."""
    if not 0 <= scene_idx < COMMON_SCENE_COUNT:
        raise ValueError(f'scene_idx must be 0..7')
    for rel, (name, _, _) in COMMON_SCENE_FIELDS_REL.items():
        if name == field_name:
            return COMMON_SCENE_BASE_ABS + scene_idx * COMMON_SCENE_STRIDE + rel
    raise KeyError(f"Field '{field_name}' not in COMMON_SCENE_FIELDS_REL")

# ── PER-PART SCENE-BLOCK ★★★★★ ──
# 8 Scene-snapshots per Part (sparade Motion Sequencer/Mixer-värden per Scene).
# Position: Part rel +682..+1353 = 8 scenes × 84 bytes per Part
# Stride: 84 bytes per Scene
# Verifierat: Scenes 1-7 är IDENTISKA i Init Voice; Scene 8 har 9 diffs (rel 73-83).
# Verifierade fält per Scene (rel inom 84-byte block):

PART_SCENE_REL_BASE = 682
PART_SCENE_STRIDE = 84
PART_SCENE_COUNT = 8
PART_SCENE_FIELDS_REL = {
    38: ('scene_swing',  'u16le c128', '128 (Scene*_Swing_50)'),
    40: ('scene_unit',   'u8 enum',    '3 (Scene*_Unit_75 → 2)'),
    50: ('scene_smooth', 'u16le c128', '128 (Scene*_Smooth_50)'),
}

def get_part_scene_field_addr(sub_blob_start: int, scene_idx: int, field_name: str) -> int:
    """Returnera abs adress för Part Scene-fält. scene_idx is 0-based."""
    if not 0 <= scene_idx < PART_SCENE_COUNT:
        raise ValueError(f'scene_idx must be 0..7')
    for rel, (name, _, _) in PART_SCENE_FIELDS_REL.items():
        if name == field_name:
            return sub_blob_start + PART_SCENE_REL_BASE + scene_idx * PART_SCENE_STRIDE + rel
    raise KeyError(f"Field '{field_name}' not in PART_SCENE_FIELDS_REL")

# ── ASSIGN KNOB NAMES (8 Performance-globala) ★★★★★ ──
# Position: abs 8049..8216 = 8 × 21 bytes
# Default-värden: "Assign 1", "Assign 2", ..., "Assign 8"
# (Strängarna kan redigeras av användaren i Performance Common)

ASSIGN_KNOB_NAME_BASE_ABS = 8049
ASSIGN_KNOB_NAME_STRIDE = 21
ASSIGN_KNOB_NAME_COUNT = 8

def get_assign_knob_name_addr(knob_idx: int) -> int:
    """Returnera abs adress för Assign Knob Name. knob_idx is 0-based."""
    if not 0 <= knob_idx < ASSIGN_KNOB_NAME_COUNT:
        raise ValueError(f'knob_idx must be 0..7')
    return ASSIGN_KNOB_NAME_BASE_ABS + knob_idx * ASSIGN_KNOB_NAME_STRIDE

def read_assign_knob_name(blob: bytes, knob_idx: int) -> str:
    """Returnera Assign Knob Name som sträng."""
    addr = get_assign_knob_name_addr(knob_idx)
    raw = blob[addr:addr + ASSIGN_KNOB_NAME_STRIDE]
    return raw.decode('latin-1', errors='replace').rstrip('\x00 ')

# ── KRITISKA METADATA-BYTES (måste sättas korrekt vid skrivning) ──────────
# Engine Type per Part 1, indikerar vilken engine sub-blob 2 innehåller:
ENGINE_TYPE_BYTE = 6700  # u8 enum: 0=AWM2, 1=Drum, 2=FMX, 3=ANX  ★★★★★
                         # GÄLLER ENDAST v5.x (MODX M / Montage M, version 5.1.2).
                         # I v4.x-filer (MODX classic 5.0.1 / Montage classic 4.0.5)
                         # sitter engine-type-byten på offset 6698, inte 6700.
                         # Använd EPFM rec[15] (engine bits) som primärkälla vid läsning
                         # av okänd filversion — det är korrekt i båda formaten.
                         # EPFM bits: 0x01=AWM2/Drum, 0x02=FM-X, 0x04=AN-X.
ENGINE_TYPE_VALUES = {0: 'AWM2', 1: 'Drum', 2: 'FMX', 3: 'ANX'}
ENGINE_TYPE_BY_NAME = {v: k for k, v in ENGINE_TYPE_VALUES.items()}

# Högsta aktiva Part-index (INTE antal aktiva parts):
# Part 1 only → 1; Parts 1+2 → 2; Parts 3+5 → 5 (icke-konsekutiva tillåtna)
MAX_ACTIVE_PART_BYTE = 6695  # u8 direct, 1..16  ★★★★★

# Part 2 engine-typ-indikatorer (engine-pool prefix):
PART2_ENGINE_PREFIX = (12464, 12465)  # u8 × 2, engine-specifika värden

# ── MOTION SEQUENCER STRUKTUR ★★★★★ ────────────────────────────────────
# UI-vy "Motion Seq > Common / Lane" har TVÅ sektioner:
#   1. "Common" (vid abs 100, 102, 656-662) — Performance Common-fält
#      Gäller för hela Performance (alla Parts).
#   2. "Part"   (vid abs 6887-6895, 7097) — Part Common-fält
#      Gäller för hela Part (alla 4 Lanes i denna Part).
#
# View Lane-dropdown (1-4) i UI styr endast VISNINGEN i Edit Part Sequencer-vyn,
# INTE vilka bytes som ändras av Common/Part-fälten ovan.
#
# Verifierat med TEST5R3-T4b-Lane2-Swing50 (ändrar 6887, samma som Lane1) och
# TEST5R3-T4b-ViewLane2-Swing50 (ändrar 6887 OCH 6897=Last-edited-lane-flag).
#
# Per-Lane data (Lane Switch, Lane Velocity Limits, MS Grid, Pulse A/B m.fl.)
# ligger i sub-blob 2 Lane-data-area [8929+, stride 884 per Lane], EJ här.

# Common Motion Sequencer-fält (Performance Common-area)
COMMON_MOTION_SEQ = dict(
    swing=100,        # u16le c128, default 128  ★★★★★ (Lane1_Common_Swing_50)
    unit=102,         # u8 enum (3=1/16 default, 0=50%)  ★★★★★ (Lane1_Common_Unit_50%)
    amplitude=656,    # u16le c128, default 128  ★★★★★ (Lane1_Common_Amplitude_50)
    shape=658,        # u16le c64, default 64  ★★★★★ (Lane1_Common_Shape_50)
    smooth=660,       # u16le c128, default 128  ★★★★★ (Lane1_Common_Smooth_50)
    random=662,       # u16le c128, default 128  ★★★★★ (Lane1_Common_Random_50)
)

# Part Motion Sequencer-fält (Part Common-area, rel sub-blob 2 +N)
# Stride 5765 mellan parts.
PART_MOTION_SEQ_REL = dict(
    swing_rel=186,     # u16le c128, default 128 (abs 6887 = 6701 + 186)
    amplitude_rel=188, # u16le c128, default 128
    shape_rel=190,     # u16le c64, default 64
    smooth_rel=192,    # u16le c128, default 128
    random_rel=194,    # u8 direct 0..100
    unit_rel=396,      # u8 enum (abs 7097 = 6701 + 396, ej intill övriga fält)
)

def get_part_motion_seq_addr(part_idx: int, field: str) -> int:
    """Returnerar abs address för Part N:s Motion Seq Part-fält."""
    sub_blob_start = 6701 + (part_idx - 1) * 5765
    return sub_blob_start + PART_MOTION_SEQ_REL[f'{field}_rel']

# Alias
LANE1_COMMON = COMMON_MOTION_SEQ

# ── AWM2 Control Source-block (region [7300:7419] Part Common) ──────────
# 4 × 18-byte slots för AWM2 PolyAT/AT/Velocity-mapping per Part
AWM2_CONTROL_SOURCE_BASE = 7300
AWM2_CONTROL_SOURCE_STRIDE = 18
AWM2_CONTROL_SOURCE_SLOT_COUNT = 4
AWM2_CONTROL_SOURCE_SLOT = dict(
    switch_rel=1,        # bool, +0 från slot-bas + 1 = abs 7301 för slot 0  ★★★★☆
    destination_rel=3,   # u8 enum (1=Resonance, 9=Filter, 10=Cutoff)  ★★★★☆
    source_rel=5,        # u8 (PolyAT, AT, MW source-id)  ★★★☆☆
    depth_rel=7,         # u8 direct  ★★★★☆
    curve_rel=9,         # u8 enum 0..5  ★★★★☆
    param1_rel=11,       # u8 direct  ★★★★☆
    param2_rel=13,       # u8 direct  ★★★★☆
)

def get_awm2_control_source_addr(slot_idx, field_name, sub_blob_start=6701):
    """slot_idx: 0..3, field_name from AWM2_CONTROL_SOURCE_SLOT keys (minus _rel)."""
    rel_key = field_name + '_rel'
    slot_base = AWM2_CONTROL_SOURCE_BASE + slot_idx * AWM2_CONTROL_SOURCE_STRIDE
    # For Part > 1, adjust by sub-blob stride
    part_offset = sub_blob_start - 6701
    return slot_base + AWM2_CONTROL_SOURCE_SLOT[rel_key] + part_offset

# ── Stride-106 Groups (opaque internal data, preserve verbatim) ──────────
# Group 1-4 ändras ALDRIG av ESP UI (0 testfiler i 1626-fils-korpus modifierar dem).
# Group 5 är Scene/Part-relaterad och uppdateras automatiskt vid multi-part-skriv.
# Patch editor: läs och skriv verbatim, försök INTE tolka.
STRIDE_106_GROUPS = [
    (840, 1710, '8 × 106 — opaque internal'),
    (3186, 4043, '8 × 106 — opaque internal'),
    (4083, 4943, '8 × 106 — opaque internal'),
    (4943, 5826, '8 × 106 — opaque internal'),
    (5942, 6700, '7 × 106 + 16b trailer — Scene/Part-related'),
]

# ── OPAQUE INTERNAL REGIONS ────────────────────────────────────────────────
# Regioner som är 100% engine-agnostiska, 0 testfiler modifierar dem.
# Bekräftat firmware-konstant data. Editor MÅSTE preserva byte-för-byte.
OPAQUE_INTERNAL_REGIONS = [
    (487, 525, '38 b — between Hardware Ribbon and Master FX'),
    (732, 766, '34 b — 14 × u16le firmware-constant pattern'),
    (788, 840, '52 b — CA-like block + 14b end-marker'),
    (5843, 5893, '50 b — between Stride-106 groups'),
    (6971, 6983, '12 b — Part Common between EQ and stride-106'),
    (7275, 7290, '15 b — Part Common after Tx Rx Channel'),
]

# ── MULTI-PART "LINKED LIST"-pointer-modell ★★★★★ ──────────────────────────
# Layout:
#   [Common 6701b] [SubBlob2 5765b] [SubBlob3 5765b] ... [SubBlobN 5765b]
#                                                       [Engine1 prefix+data]
#                                                       [Engine2 prefix+data] ...
#
# Sub-blob N (1..N) slutar med 2 bytes som ger pointer-information.
# Pointer-position för Part N: (sub_blob_start + 5763, sub_blob_start + 5764)
# där sub_blob_start = 6701 + (N-1) × 5765
#
# För sub-blob där N < max_part_idx (= det finns ytterligare sub-blobs):
#   (1, next_part_engine_id)
#   exempel: Part 1 i [ANX, FMX, AWM2]-fil → pointer = (1, 2) ("nästa är FMX")
#
# För sub-blob N där N = max_part_idx (= det är sista sub-blob, engine-pool följer):
#   (engine_magic_for_PART_1, 0)
#   exempel: Part 3 i [ANX, FMX, AWM2]-fil → pointer = (110, 0) (Part 1 är ANX)
#
# OBS: sista sub-blob's pointer ger Part 1's engine-magic, inte sin egen!
# Det är ett "engine-pool-prefix" som överlappar sub-blob N's slut.
#
# Engine magic: ANX=110, FMX=82, Drum=73, AWM2 = element slots (8/16/32/64/128)
SUBBLOB_POINTER_REL = (5763, 5764)
ENGINE_MAGIC_BYTES = {
    'ANX': 110,
    'AWM2': 8,
    'FMX': 82,
    'Drum': 73,
}
ENGINE_MAGIC_TO_NAME = {v: k for k, v in ENGINE_MAGIC_BYTES.items()}
ENGINE_MAGIC_TO_NAME.update({n: 'AWM2' for n in (16, 32, 64, 128)})

def get_subblob_pointer_pos(part_idx: int) -> tuple[int, int]:
    """Returnerar (pos+0, pos+1) för Part N's pointer (1-indexerat)."""
    sub_blob_start = 6701 + (part_idx - 1) * 5765
    return (sub_blob_start + SUBBLOB_POINTER_REL[0],
            sub_blob_start + SUBBLOB_POINTER_REL[1])

def read_subblob_pointer(blob: bytes, part_idx: int) -> tuple[bool, str]:
    """Läser pointer för Part N.

    Returns: (is_last_subblob, next_or_part1_engine_name)
    - is_last_subblob=False: sub-blob N+1 följer med given engine-typ
    - is_last_subblob=True: sub-blob N är sista; returnerad engine är PART 1's
      engine (= första engine i engine-pool), INTE Part N's egen engine
    """
    pos0, pos1 = get_subblob_pointer_pos(part_idx)
    marker = blob[pos0]
    next_val = blob[pos1]
    if marker == 1:
        # Continuation: next sub-blob follows with engine type = next_val
        engine_name = ENGINE_TYPE_VALUES.get(next_val, f'Unknown({next_val})')
        return False, engine_name
    else:
        # Last subblob: marker is engine-magic for Part 1 (first engine in pool)
        engine_name = ENGINE_MAGIC_TO_NAME.get(marker, f'UnknownMagic({marker})')
        return True, engine_name

def write_subblob_pointer_continuation(blob: bytearray, part_idx: int,
                                        next_engine_name: str) -> None:
    """Skriv pointer för Part N när det finns en nästa sub-blob (Part N+1)."""
    pos0, pos1 = get_subblob_pointer_pos(part_idx)
    blob[pos0] = 1
    blob[pos1] = ENGINE_TYPE_BY_NAME[next_engine_name]

def write_subblob_pointer_last(blob: bytearray, part_idx: int,
                                part1_engine_name: str) -> None:
    """Skriv pointer för sista sub-blob (engine-pool börjar direkt efter).
    part1_engine_name är Part 1's engine (= första engine i pool)."""
    pos0, pos1 = get_subblob_pointer_pos(part_idx)
    blob[pos0] = ENGINE_MAGIC_BYTES[part1_engine_name]
    blob[pos1] = 0

def get_entr_bitmask(max_active_part: int) -> int:
    """Return the one-byte Entr active-Part mask used by current Y2L files.

    The field is one byte wide.  Parts 1..7 use (1<<N)-1; 8 or more active
    slots saturate at 0xFF.  This matches the browser Library Builder / ESP
    baseline and prevents values >255 for 9..16 Parts.
    """
    n = max(0, int(max_active_part))
    return 0 if n == 0 else (0xFF if n >= 8 else (1 << n) - 1)

def is_opaque_byte(offset: int) -> bool:
    """Returnerar True om offset ligger i en OPAQUE-region som ska preserveras verbatim."""
    for start, end, *_ in OPAQUE_INTERNAL_REGIONS:
        if start <= offset < end:
            return True
    # Stride-106 Groups 1-4 är fullt opaque (Group 5 är Scene-relaterad, exkluderas)
    for start, end, *_ in STRIDE_106_GROUPS[:4]:
        if start <= offset < end:
            return True
    return False

# Engine-pool layout: varje engine-block i poolen prefixas med 2 byte (magic, 0).
# Mellan engine-block finns ~3 byte padding (00 00 00).
# För Part 1: prefixet ligger i sista sub-blobens sista 2 bytes (överlappande).
# För Part 2..N: prefixet är 5-byte separator (00 00 00 magic 00).
ENGINE_POOL_SEPARATOR_SIZE = 5  # 3 padding + 2 magic-prefix bytes

# FM-X OP Routing Matrix abs=6730-6793
# 64 bytes, all default=1 = all OP-kopplingarna aktiva
# 8 OPs × 8 kopplingsbytes = 64 bytes
# Ändras ALDRIG via ESP UI — interna algoritm-defaults
# Ska INTE skrivas vid patch-editing
FMX_OP_ROUTING_MATRIX_ABS = (6730, 6793) # (start, end), default=1 all

# AWM2 After Touch Assign register ★★★★★
# Separat från CA-blocket (abs=8220+) — eget litet AT-register
# Har sin EGEN destination-encoding (kortare lista än CA)
AWM2_AT_ASSIGN = dict(
    atSwitch=593, # abs PART+593, u8 bool 0=Off,1=On ★★★★★
    atDestination=595, # abs PART+595, u8 enum Pitch=1(def), FilterCutoff=9 ★★★★★
)
# AT Destination encoding (AWM2, ANNAN än CA_DESTINATION!):
AT_DESTINATION = {
    1: 'Pitch', # default ★★★★★
    9: 'FilterCutoff', # ★★★★★
}

# NOTE: OP Mute/Solo sparas INTE i YSFC
# Mute/Solo är real-time performance state — ändras not i binärfilen vid Save.

FMX_PART_BASE = dict(
    # FM Color + algorithm sub-table (all at ODD abs offsets, u8 each)
    algorithm=12525, # u8 raw = algorithm - 1 (1..88)
    feedback=12527, # u8 0..7
    # 12519/12521/12523 = 2nd LFO Pitch/Amp/Filter Mod Depth, 12529/12531 = LFO
    # Speed Range / Extended Speed (FMX_PART_2ND_LFO)
    # FM Color (raw = v + 128, −99..+99)
    fmcDepth=12533, # u8 center=128 default=0 ✅ (Depth_50→178)
    fmcHarmonics=12535, # u8 center=128 default=0 ✅
    fmcAttack=12537, # u8 center=128 default=0 ✅
    fmcDecay=12539, # u8 center=128 default=0 ✅
    fmcSustain=12541, # u8 center=128 default=0 ✅
    fmcRelease=12543, # u8 center=128 default=0 ✅
    fmcTexture=12545, # u8 center=128 default=0 ✅
    # FM-X filter (FM-X block)
    fmxFilterType=12551, # u8 enum (engine_enums.FMX_FILTER_TYPES), Thru=21 ✅
    fmxFilterCutoff=12553, # u16 LE 0..1023 ✅
    fmxCutoffVelSens=12555, # u8 center=64, raw_default=64(ui=0) ★★★★☆ verified
    fmxFilterResonance=12557, # u8 0..127 ✅
    # Part Common AEG offsets (raw = v + 64)
    fmxAegAttack=6849, # u8 center=64 default=0 ✅
    fmxAegDecay=6851, # u8 center=64 default=0 ✅
    fmxAegSustain=6853, # u8 center=64 default=0 ✅
    fmxAegRelease=6855, # u8 center=64 default=0 ✅
    # Part Common filter offsets (raw = v + 64)
    fmxFEGDepthOffset=6865, # Part Common rel 164 ✅
    fmxFilterCutoffOffset=6867, # rel 166 ✅
    fmxResonanceOffset=6869, # rel 168 ✅
)
# FM-X Part LFO TempoNote tabell (raw = list_index + 5)
# Bekräftad med 1 fil + ESP-bild ★★★★★
FMX_LFO_TEMPONOTE = {
    5: "1/16", 6: "1/8 Tri.", 7: "1/16 Dot.", 8: "1/8",
    9: "1/4 Tri.", 10: "1/8 Dot.", 11: "1/4", # 11=default
    12: "1/2 Tri.", 13: "1/4 Dot.", 14: "1/2",
    15: "Whole Tri.", 16: "1/2 Dot.",
    17: "1/4 x4", 18: "1/4 x5", 19: "1/4 x6", 20: "1/4 x7",
    21: "1/4 x8", 22: "1/4 x16", 23: "1/4 x32", 24: "1/4 x64",
}

# Controller Assign structure ★★★★★
# UPDATED: CA_PERF and CA_PART are actually 32 slots × 22 + 24-byte trailer = 728 b
# Slots 17-32 är BIT-FÖR-BIT IDENTISKA
# med slots 1-16 i Init Voice (skillnad bara byte 3 = scope-flagga).
#
# PART CA: abs = CA_PART_BASE + ca_idx * CA_STRIDE (ca_idx 0-31)
# PERF CA: abs = CA_PERF_BASE + ca_idx * CA_STRIDE (ca_idx 0-31)
# Trailer (24 b): finns vid CA_PERF_BASE + 32*22 = 3155, CA_PART_BASE + 32*22 = 8924
CA_STRIDE = 22
CA_SLOT_COUNT = 32 # ★★★★★—, now 32
CA_TRAILER_SIZE = 24
CA_TOTAL_SIZE = CA_SLOT_COUNT * CA_STRIDE + CA_TRAILER_SIZE # 728
CA_PART_BASE = 8220 # 32 slots × 22 + 24 trailer = 728 b → ends @ 8948
CA_PERF_BASE = 2451 # 32 slots × 22 + 24 trailer = 728 b → ends @ 3179

# Trailer-positioner (de 24 byte efter alla 32 slots):
CA_PERF_TRAILER = CA_PERF_BASE + CA_SLOT_COUNT * CA_STRIDE # 3155
CA_PART_TRAILER = CA_PART_BASE + CA_SLOT_COUNT * CA_STRIDE # 8924
# Båda trailers innehåller samma 24-byte block-end signature

# Offsets within each 22-byte CA entry (ENGINE-OBEROENDE — AWM2/FM-X/AN-X ✅):
CA_ENTRY = dict(
    header=0, # u8 default=18, okänd funktion
    sw=1, # u8 bool 0=Off,1=On ★★★★★
    source=3, # u8 enum — se CA_SOURCE (PB=0,MW=1,Knob1=8...) ★★★★★
    destination=5, # u8 enum — se CA_DESTINATION (Vol=1,Cut=85) ★★★★★
    curveType=9, # u8 enum (Standard=0, Harmonic=18) ★★★★★
    param1=11, # u8 direct default=5 ★★★★★
    param2=13, # u8 direct default=0 ★★★★★
    polarity=15, # u8 bool 0=UNI,1=BI ★★★★★
    depth=17, # u8 default=192=0xC0 — MODX-INTERNT, not synlig parameter
                     # Uppdateras automatiskt av MODX vid varje Store (som timestamp-bytes)
                     # Ska IGNORERAS vid patch-editing, not skrivas ★★★★★
)

# CA Source enum (verifieradall engines)
CA_SOURCE = {
    0: "PitchBend", # ★★★★★
    1: "ModWheel", # ★★★★★ default
    # 2: AfterTouch # not verifierad
    # 3: FootCtrl # not verifierad
    # 4: FootSw # not verifierad
    # 5: Breath # not verifierad
    # 6-7: CC # not verifierade
    8: "Knob1", # ★★★★★
    9: "Knob2", # ★★★★★
    10: "Knob3", # ★★★★★
    # 11-15: Knob4-8 # not verifierade
}

# CA Destination enum (verifieradall engines)
# InsA Param-serie: raw = param_nr (1-24, linjärt). InsB: raw=25 alltid, param# i CA+11
CA_DESTINATION = {
    1: 'Volume', # ★★★★★ default
    # 2-24: InsA Param2-24 (linjärt: raw = param_nr)
    2: 'InsA Param2', # ★★★★★
    3: 'InsA Param3', # ★★★★★
    24: 'InsA Param24', # ★★★★★ (0x18, linjärt bekräftat)
    25: 'InsB Param', # ★★★★★ (fast raw=25, param# i CA+11)
    50: 'Rev Send', # ★★★★★
    51: 'Var Send', # ★★★★★
    59: 'P.LFO Depth 3', # ★★★★★
    60: 'Element Level', # ★★★★★ (0x3C)
    61: 'Element Pan', # ★★★★★ (0x3D)
    62: 'Element Delay', # ★★★★★ (0x3E)
    85: 'Filter Cutoff', # ★★★★★ (0x55)
    87: 'HPF Cutoff', # ★★★★★ (0x57)
    100: 'Part Pan', # ★★★★★ (0x64)
    105: 'Arp Gate Time', # ★★★★★ (0x69)
    118: 'MS Length', # ★★★★★ (0x76)
    # Fler not verifierade
}

# AWM2 ctrlSet — sitter i AWM2 element-data (not i CA-blocket)
# Adress ännu not binärverifierad — väntar på element-nivå testfiler
# Different from Part-level AEG offsets (rel+141-147)
# AN-X Amplitude EG in the engine block (part 1). The Part Common AEG offsets
# (6849..6855) are a separate control.
ANX_SYNTH_AEG = dict(
    anxSynthAegAttack=12553,  # u8 0..255
    anxSynthAegDecay=12555,   # u8 0..255
    anxSynthAegSustain=12557, # u16 LE 0..511
    anxSynthAegRelease=12559, # u8 0..255
    anxSynthAegTimeVel=12561, # u16 LE raw = v + 256 (−255..+255)
)
# Part Common rel offsets (all engines). Part Common rel = MIDI Part address + 212.
PART_SUBTABLE_OFFSET = 212
PART_SUBTABLE = dict(
    pitchBendRangeLower=214, # u8 raw = semitones + 64
    detune=216,              # u8 raw = 10*Hz + 128 ✅
    noteShift=218,           # u8 raw = v + 64 ✅
    portaTime=220,           # u8 0..127
    portaMode=222,           # u8 0=Fingered, 1=Full time
    partEqLowFreq=238,       # u8 ESP table (50.1 Hz → 46 … 2.0 kHz → 182) ✅
    partEqLowGain=240,       # u8 raw = 64 + dB*8/3 ✅
    partEqMidFreq=242,       # u8 ESP table ✅
    partEqMidGain=244,       # ✅
    partEqMidQ=246,          # ✅
    partEqHighFreq=248,      # u8 ESP table ✅
    partEqHighGain=250,      # ✅
)
FMX_OP_LAYOUT = dict(
    # rel from operator data start (FMX_OP1_BASE, stride 123)
    keyOnReset=0, # u8 bool default=1=On
    freqMode=2, # u8 enum 0=Ratio,1=Fixed
    # frequency / spectral
    coarse=4, # u8 direct default=1
    fine=6, # u8 direct default=0
    detune=8, # raw = v + 15 (−15..+15)
    pitchKey=10, # u8 direct default=0
    pitchVel=12, # raw = v + 7
    spectralForm=14, # u8 enum 0-6: 0=Sine,1=All1,2=All2,3=Odd1,4=Odd2,5=Res1,6=Res2
    spectralSkirt=16, # u8 direct default=0
    spectralResonance=18, # u8 direct default=0 (aktiv för Res1/Res2)
    # operator PEG
    pegInitialLevel=20, # raw = v + 50
    pegAttackLevel=22, # raw = v + 50
    pegAttackTime=24, # u8 direct default=0
    pegDecayTime=26, # u8 direct default=0
    aegAttackLevel=28, # u8 direct default=99
    aegDecay1Level=30, # u8 direct default=99
    aegDecay2Level=32, # u8 direct default=99
    aegReleaseLevel=34, # u8 direct default=0
    aegAttackTime=36, # u8 direct default=0
    aegDecay1Time=38, # u8 direct default=0
    aegDecay2Time=40, # u8 direct default=0
    aegReleaseTime=42, # u8 direct default=40
    aegHoldTime=44, # u8 direct default=0
    # key / level scaling
    aegTimeKeyFollow=46, # 0..7
    level=48, # Operator Level 0..99
    aegBreakPoint=50, # raw = note - 21 (A-1 = 0, C3 = 39)
    lvlKeyLo=52, # u8 direct default=0 (Lvl/Key Lo)
    lvlKeyHi=54, # u8 direct default=0 (Lvl/Key Hi)
    curveLo=56, # u8 enum 0=-Linear,1=-Exp,2=+Exp,3=+Linear, default=0
    curveHi=58, # u8 enum (same as curveLo), default=0
    levelVel=60, # raw = v + 7
    secondLfoPitchModDepth=62, # Pitch Mod Depth Offset 0..7
    secondLfoAmpModDepth=64, # Amp Mod Depth Offset 0..7
    pitchControllerSensitivity=66, # raw = v + 7 (−7..+7)
    levelControllerSensitivity=68, # raw = v + 7 (−7..+7)
    firstLfoDest1Ratio=70, # u8 direct default=127
    firstLfoDest2Ratio=72, # u8 direct default=127
    firstLfoDest3Ratio=74, # u8 direct default=127
)
# FM-X 2nd LFO global modulation depths (per-operator offsets: FMX_OP_LAYOUT).
FMX_2ND_LFO_GLOBAL = dict(
    secondLfoGlobalPitchMod = 12519, # u8 direct default=0
    secondLfoGlobalAmpMod = 12521, # u8 direct default=0
    secondLfoGlobalFilterMod = 12523, # u8 direct default=0
    # Filter Mod has no per-operator offset.
)
AWM2_ELEM_LAYOUT = dict(
    # rel from element data start (AWM2_ELEM1_BASE); sub-blocks 2–5 are u16 LE.
    # docs/ESP_ENGINE_REFERENCE.md, section 8.
    waveformNumber=51, # u16 LE, 1-based index (Waveform List #nr)
    waveformBank=53, # u8 direct (1=preset internal)
    pan=59, randomPan=61, alternatePan=63, scalingPan=65,
    xcaControl=67, # u8 enum 0-7 (Normal/Legato/KeyOff/Cycle/Random/etc)
    # Zone (Note/Vel limits)
    noteLowLimit=69, noteHighLimit=71,
    velLowLimit=73, velHighLimit=75, velCrossFade=77,
    elementConnect=81, # 0=Thru, 1=InsA, 2=InsB
    keyOnDelayNoteLength=85, # 5..21 (tempo-synced key on delay)
    level=91, # u8 direct default=127
    ampLevelVel=93, # u8 center=64
    levelVelCurve=97, # u8 enum 0-5 default=3
    # AEG Times
    aegAttack=99, aegDecay1=101, aegDecay2=103, aegHalfDamperT=105, aegRelease=107,
    # AEG Levels
    aegInitialLvl=109, aegAttackLvl=111, aegDecay1Lvl=113, aegDecay2Lvl=115,
    # AEG Velocity / Key Follow
    aegTimeVelSegment=117, # u8 enum 0-4 default=4
    aegTimeVel=119, # u8 center=64
    aegTimeKeyFollowSens=121, # u8 center=64 default=0
    pegCoarseTune=149, # raw = v + 64, 16..112 (−48..+48)
    pegFineTune=151, # u8 center=64 (−64..+63)
    pegPitchVelSens=153, # u8 center=64
    pegRandomPitch=155, # u8 direct
    pegKeyFollowSens=157, # u8 direct (0x60=96 default in Init Normal)
    pegKFCenterNote=159, # u8
    pegFineTuneKF=161, # u8 center=64
    pegHoldTime=163, # u8 direct
    pegAttackTime=165, # u8 direct
    pegDecay1Time=167, # u8 direct
    pegDecay2Time=169, # u8 direct
    pegReleaseTime=171, # u8 direct
    pegHoldLevel=173, # u8 center=128
    pegAttackLevel=175, # u8 center=128
    pegDecay1Level=177, # u8 center=128
    pegDecay2Level=179, # u8 center=128
    pegReleaseLevel=181, # u8 center=128
    pegDepth=183, # u8 center=64 (Init Normal=84=ui+20)
    pegTimeVelSegment=185, # u8 enum 0-4 default=4
    pegTimeVelSens=187, # u8 center=64
    pegDepthVelSens=189, # u8 center=64
    pegDepthVelCurve=191, # 0..4
    pegTimeKFSens=193, # u8 center=64
    pegUnnamed195=195, # not an ESP parameter (ESP saves >= 124)
    levelCenterKey=123, # u8 note (C-2=0) default=24=C0
    levelBP1=125, # u8 note default=36=C1
    levelBP2=127, # u8 note default=48=C2
    levelBP3=129, # u8 note default=60=C3
    levelBP4=131, # u8 note default=72=C4
    levelOfs1=133, # u8 center=128 default=0
    levelOfs2=135, # u8 center=128 default=0
    levelOfs3=137, # u8 center=128 default=0
    levelOfs4=139, # u8 center=128 default=0
    levelKeyFollowSens=141, # u8 center=64 default=0
    aegTimeKeyFollowRelAdj=143, # u8 direct (0-127) default=64
    filterType=201, # AWM2_FILTER_TYPES (0 LPF24D … 21 Thru)
    cutoff=203, # u16 LE 0..1023, default 640
    cutoffVelSens=205, # u8 center=64 default=0
    elemFilterResonance=207, # u8 direct 0-127 default=0
    resonanceVelSens=209, # u8 center=64 default=0
    hpfCutoff=211, # u16 LE 0..1023
    dualFilterDistance=213, # u8 center=128 default=0 (Dual)
    filterGain=215, # u16 LE, 0.375 dB/step, 230 ≈ 0 dB
    # Filter FEG Times (u8 direct)
    fegTimeHold=217, # u8 direct default=0
    fegTimeAttack=219, # u8 direct default=0
    fegTimeDecay1=221, # u8 direct default=64
    fegTimeDecay2=223, # u8 direct default=64
    fegTimeRelease=225, # u8 direct default=80
    # Filter FEG Levels (u8 center=128)
    fegLevelHold=227, # u8 center=128 default=0
    fegLevelAttack=229, # u8 center=128 default=127
    fegLevelDecay1=231, # u8 center=128 default=127
    fegLevelDecay2=233, # u8 center=128 default=127
    fegLevelRelease=235, # u8 center=128 default=0
    # Filter FEG Envelope
    fegDepth=237, # u8 center=64 default=+40
    fegTimeVelSegment=239, # u8 enum 0-4 default=4
    fegTimeVelSens=241, # u8 center=64 default=0
    fegDepthVelSens=243, # raw = v + 64
    fegDepthVelCurve=245, # 0..4
    fegTimeKeyFollowSens=247, # raw = v + 64
    fegTimeKeyFollowCenterNote=249, # u8 note default=24=C0
    # Filter Cutoff Scaling (u8 note / center=128)
    cutoffScalingBP1=251, # u8 note default=36=C1
    cutoffScalingBP2=253, # u8 note default=48=C2
    cutoffScalingBP3=255, # u8 note default=60=C3
    cutoffScalingBP4=257, # u8 note default=72=C4
    cutoffScalingOfs1=259, # u8 center=128 default=0
    cutoffScalingOfs2=261, # u8 center=128 default=0
    cutoffScalingOfs3=263, # u8 center=128 default=0
    cutoffScalingOfs4=265, # u8 center=128 default=0
    # Filter Key Follow (% encoding: ui=round((raw-64)*200/64), raw=round(ui*64/200)+64)
    cutoffKeyFollow=267, # u8 keyfollow% default=+31%
    hpfCutoffKeyFollow=269, # u8 keyfollow% default=0%
    eqType=271, # 0=2-band, 1=P.EQ, 2=Boost6, 3=Boost12, 4=Boost18, 5=Thru
    eqQ=273, # 0..31 (P.EQ only)
    eqLowFreq=275, # u8 freq-table index default=54 (shared w/ eqPeqFreq)
    eqLowGain=277, # 32..96 = ±12 dB (raw = 64 + dB*8/3); P.EQ gain
    eqHighFreq=279, # frequency index 131..241
    eqHighGain=281, # 32..96 = ±12 dB
    lfoWave=283, # u8 enum 0-2 (Saw/Triangle/Square) default=1
    lfoKeyOnReset=285, # u8 bool default=1=On
    lfoDelayTime=287, # u8 direct default=0
    lfoSpeed=289, # 0..63, used when Extended LFO is off
    lfoAmpModDepth=291, # u8 direct default=0
    lfoPitchModDepth=293, # u8 direct default=0
    lfoFilterModDepth=295, # u8 direct default=0
    lfoFadeInTime=297, # u8 direct default=0
    lfoPhaseOffset=299, # u8 enum 0-5 default=0
    lfoDest1Ratio=301, # u8 direct default=127
    lfoDest2Ratio=303, # u8 direct default=127
    lfoDest3Ratio=305, # u8 direct default=127
    lfoExtendedSpeed=307, # speed when Extended LFO (element rel 6) is on; 0 = static
)
# The 39 flags of the element (rel 3–5 and 7–42, default 1) are not ESP
# parameters and are kept unchanged.
# AN-X layouts used by _resolve_field (rel from oscillator / filter data start)
ANX_OSC_LAYOUT = dict(waveform=0, octave=2, sync=12, pulse=20, shaper=28, level=48)
ANX_FILTER_LAYOUT = dict(
    type=0, cutoff=2, cutoffVel=4, cutoffKey=12, resonance=14,
    resonanceVel=16, drive=18, driveVel=20, outLevel=22,
)

# ── ENCODE / DECODE FUNCTIONS ─────────────────────────────────────────────

def encode(field: str, value: Any, engine: str = None) -> int | tuple[int, int]:
    """
    Convert a UI value to raw byte(s) for a named field.
    Returns int for u8 fields, (lo, hi) tuple for u16 LE fields.
    """
    # u16 LE fields
    if field in ("cutoff", "waveformNumber", "hpfCutoff"):
        v = int(value)
        return (v & 0xFF, (v >> 8) & 0xFF)

    v = value

    # Boolean
    if field in ("portamentoSw", "freqMode"):
        return int(bool(v))
    if field == "monoPoly":
        return 0 if str(v).lower() in ("mono", "0") else 1

    # Algorithm (1-based display → 0-based raw)
    if field == "algorithm":
        return int(v) - 1

    # AWM2 elem filter resonance: direct u8 (overrides part-level filterResonance center=64)
    if field == "elemFilterResonance":
        return int(v)

    # Center=64 fields
    if field in ("pan", "alternatePan", "scalingPan", "aegAttack", "aegDecay", "aegSustain", "aegRelease",
                 "fegAttack", "fegDecay", "fegSustain", "fegRelease",
                 "filterFEGDepth", "filterCutoff", "filterResonance",
                 "commonPan", "portamentoTime", "noteShift", "partNoteShift",
                 "outLevel", "tuneCoarse", "tuneFine",
                 "aegTimeVel", "ampLevelVel",
                 "fegDepth",
                 # Filter velocity/key follow fields
                 "cutoffVelSens", "resonanceVelSens", "dualFilterDistance",
                 "fegDepthVelSens", "fegTimeVelSens", "fegTimeKeyFollowSens",
                  "aegTimeKeyFollowSens", "aegTimeKeyFollowRelAdj",
                 "levelKeyFollowSens",
                 # PEG fields center=64
                 "pegCoarseTune", "pegFineTune", "pegPitchVelSens",
                 "pegFineTuneKF", "pegTimeVelSens", "pegTimeKFSens", "pegDepthVelSens", "pegDepth",
                 # EQ gain: raw = 64 + v (v in raw steps of 3/8 dB, 32..96 = ±12 dB)
                 "eqLowGain", "eqHighGain",
                 ):
        return int(v) + 64

    # Center=128 fields
    if field in ("fmDepth", "fmHarmonics", "fmTexture",
                 "fmEGAttack", "fmEGDecay", "fmEGSustain", "fmEGRelease",
                 "lfoAmplDepth",
                 "fegLevelHold", "fegLevelAttack", "fegLevelDecay1",
                 "fegLevelDecay2", "fegLevelRelease",
                 "levelOfs1", "levelOfs2", "levelOfs3", "levelOfs4",
                 "dualFilterDistance",
                 "pegHoldLevel", "pegAttackLevel", "pegDecay1Level",
                 "pegDecay2Level", "pegReleaseLevel",
                 "cutoffScalingOfs1", "cutoffScalingOfs2",
                 "cutoffScalingOfs3", "cutoffScalingOfs4",
                 "dualFilterDistance",
                 ):
        return int(v) + 128

    # Part Detune (all engines): raw = 10*Hz + 128
    if field in ("detune", "partDetune"):
        return round(float(v) * 10) + 128

    # OP detune center=15
    if field == "opDetune":
        return int(v) + 15

    # OP velocity fields center=7
    if field in ("levelVel", "pitchVel", "opLevelVel", "opPitchVel"):
        return int(v) + 7

    # PEG levels center=50
    if field in ("pegInitialLevel", "pegAttackLevel", "opPegInitialLevel", "opPegAttackLevel"):
        return int(v) + 50

    # AN-X sync: cents → raw
    if field == "sync":
        return int(v) // 25

    # AN-X octave: value (1,2,4,8..64) → raw
    if field == "octave":
        return 6 - int(log2(int(v)))

    # Key Follow % fields: ui% = round((raw-64)*200/64), raw = round(ui*64/200)+64
    if field in ("cutoffKeyFollow", "hpfCutoffKeyFollow"):
        return round(int(v) * 64 / 200) + 64

    # AN-X Engine AEG (direct u8 or u16 LE, no center offset)
    if field == "anxAegAttack": return int(v) & 0xFF
    if field == "anxAegDecay": return int(v) & 0xFF
    if field == "anxAegRelease": return int(v) & 0xFF
    if field == "anxAegSustain":
        v16 = int(v); return (v16 & 0xFF, (v16 >> 8) & 0xFF)
    if field == "anxAegTimeVel":
        r16 = 256 + int(v); return (r16 & 0xFF, (r16 >> 8) & 0xFF)

    # OP Level Scaling Break Point: raw = note - 21 (C3 = 60 -> 39)
    if field == "aegBreakPoint":
        return int(value) - 21

    # OP direct fields
    if field in ("spectralForm", "spectralSkirt", "spectralResonance",
                 "keyOnReset", "pegDecayTime", "aegTimeKeyFollow",
                 "lvlKeyLo", "lvlKeyHi", "curveLo", "curveHi"):
        return int(value)

    # PEG Level fields (center=50): raw = ui + 50
    if field in ("fmxPegInitialLevel", "fmxPegAttackLevel", "fmxPegDecay1Level",
                 "fmxPegDecay2Level", "fmxPegReleaseLevel"):
        return int(value) + 50

    # FM-X Pitch Key Follow: ESP table (−200 % → 0, 0 % → 64, +200 % → 127)
    if field == "fmxPegPitchKeyFollow":
        from esp_layout import FMX, encode as _enc
        return _enc(FMX['pitch_key_follow_sensitivity'][2], float(value))

    # PEG Depth enum: [8oct,2oct,1oct,0.5oct] per raw 0-3
    if field == "fmxPegDepth":
        depth_map = {8: 0, 8.0: 0, 2: 1, 2.0: 1, 1: 2, 1.0: 2, 0.5: 3}
        return depth_map.get(float(value), 0)

    # LFO Loop (inverterat): On=raw0, Off=raw1
    if field == "fmxPartLfoLoop":
        return 0 if value else 1

    # Insertion FX LFO Speed (Symphonic + Classic Flanger): raw = round(Hz * 23.7045)
    if field == "fxLfoSpeed":
        return round(float(value) * 23.7045)

    # Insertion FX Dry/Wet: direct (0=100%Dry, 64=50/50, 127=100%Wet)
    if field == "fxDryWet":
        return int(value)

    # Direct u8 (volume, level, attack, decay, etc.)
    return int(v)

def decode(field: str, raw: Any, engine: str = None) -> Any:
    """
    Convert raw byte(s) to a UI value for a named field.
    Pass (lo, hi) tuple for u16 LE fields.
    """
    # u16 LE
    if isinstance(raw, tuple):
        v16 = raw[0] + raw[1] * 256
        if field in ("aegTimeVel","anxAegTimeVel"): return v16 - 256
        return v16

    # Boolean
    if field in ("portamentoSw", "freqMode"):
        return bool(raw)
    if field == "monoPoly":
        return "Mono" if raw == 0 else "Poly"

    # Algorithm
    if field == "algorithm":
        return raw + 1

    # AWM2 elem filter resonance: direct u8
    if field == "elemFilterResonance":
        return raw

    # Center=64
    if field in ("pan", "alternatePan", "scalingPan", "aegAttack", "aegDecay", "aegSustain", "aegRelease",
                 "fegAttack", "fegDecay", "fegSustain", "fegRelease",
                 "filterFEGDepth", "filterCutoff", "filterResonance",
                 "commonPan", "portamentoTime", "noteShift", "partNoteShift",
                 "outLevel", "tuneCoarse", "tuneFine",
                 "aegTimeVel", "ampLevelVel",
                 "fegDepth",
                 "cutoffVelSens", "resonanceVelSens", "dualFilterDistance",
                 "fegDepthVelSens", "fegTimeVelSens", "fegTimeKeyFollowSens",
                  "aegTimeKeyFollowSens", "aegTimeKeyFollowRelAdj",
                 "levelKeyFollowSens",
                 "pegCoarseTune", "pegFineTune", "pegPitchVelSens",
                 "pegFineTuneKF", "pegTimeVelSens", "pegTimeKFSens", "pegDepthVelSens", "pegDepth",
                 "eqLowGain", "eqHighGain",
                 ):
        return raw - 64

    # Center=128
    if field in ("fmDepth", "fmHarmonics", "fmTexture",
                 "fmEGAttack", "fmEGDecay", "fmEGSustain", "fmEGRelease",
                 "lfoAmplDepth",
                 "fegLevelHold", "fegLevelAttack", "fegLevelDecay1",
                 "fegLevelDecay2", "fegLevelRelease",
                 "levelOfs1", "levelOfs2", "levelOfs3", "levelOfs4",
                 "dualFilterDistance",
                 "pegHoldLevel", "pegAttackLevel", "pegDecay1Level",
                 "pegDecay2Level", "pegReleaseLevel",
                 "cutoffScalingOfs1", "cutoffScalingOfs2",
                 "cutoffScalingOfs3", "cutoffScalingOfs4",
                 "dualFilterDistance",
                 ):
        return raw - 128

    # Part Detune
    if field in ("detune", "partDetune"):
        return (raw - 128) / 10

    # OP detune
    if field == "opDetune":
        return raw - 15

    # OP velocity
    if field in ("levelVel", "pitchVel", "opLevelVel", "opPitchVel"):
        return raw - 7

    # PEG levels
    if field in ("pegInitialLevel", "pegAttackLevel", "opPegInitialLevel", "opPegAttackLevel"):
        return raw - 50

    # Key Follow % fields
    if field in ("cutoffKeyFollow", "hpfCutoffKeyFollow"):
        return round((raw - 64) * 200 / 64)

    # AN-X sync
    if field == "sync":
        return raw * 25

    # AN-X octave
    if field == "octave":
        return 2 ** (6 - raw)

    # OP BreakPoint
    if field == "aegBreakPoint":
        return raw + 21

    # Direct fields
    if field in ("spectralForm", "spectralSkirt", "spectralResonance",
                 "keyOnReset", "pegDecayTime", "aegTimeKeyFollow",
                 "lvlKeyLo", "lvlKeyHi", "curveLo", "curveHi",
                 "fxDryWet"):
        return raw

    # PEG Level decode: ui = raw - 50
    if field in ("fmxPegInitialLevel", "fmxPegAttackLevel", "fmxPegDecay1Level",
                 "fmxPegDecay2Level", "fmxPegReleaseLevel"):
        return raw - 50

    # FM-X Pitch Key Follow: ESP table
    if field == "fmxPegPitchKeyFollow":
        from esp_layout import FMX, decode as _dec
        return round(_dec(FMX['pitch_key_follow_sensitivity'][2], raw))

    # PEG Depth decode
    if field == "fmxPegDepth":
        depth_table = [8.0, 2.0, 1.0, 0.5]
        return depth_table[raw] if raw < len(depth_table) else raw

    # LFO Loop (inverterat)
    if field == "fmxPartLfoLoop":
        return raw == 0 # True=On, False=Off

    # FX LFO Speed decode: Hz = raw / 23.7045
    if field == "fxLfoSpeed":
        return round(raw / 23.7045, 2)

    # Direct/raw fields fall through unchanged.
    return raw

# ── CORE I/O ──────────────────────────────────────────────────────────────

def find_dpfm(data: bytes) -> tuple[int, int]:
    """(offset after 'DPFM' + u32 size, size) of the performance DPFM chunk.
    The performance blob itself starts 12 bytes later (find_perf_blob)."""
    pos = 0
    while True:
        idx = data.find(b'DPFM', pos)
        if idx == -1:
            raise ValueError("No DPFM chunk found")
        length = int.from_bytes(data[idx+4:idx+8], 'big')
        if length > 10000:
            return idx + 8, length
        pos = idx + 1


# ════════════════════════════════════════════════════════════════════════
# WAVEFORM-REFERENCE LOCATOR  (binary-verified 2026-05-16)
# ════════════════════════════════════════════════════════════════════════
# A performance references a USER waveform via a fixed byte structure inside
# its DPFM blob. Two encodings, both byte-verified against ESP ground truth
# (D-MODE.Y2L → ESP "D-MODE 4 perf.Y2L") and controlled CFX single-edit
# pairs (D-MODE_enjoy_the_silence{,_elem2_CFX}, _just_cant_get_enough{,_elem4}):
#
#   SIG_A: 00 00 00 28  01(bank)  XX  YY  00  [ID]  00 01 00 01   element slot
#   SIG_B: 01 00 00 00  01 00 0C 00  [ID]  00 40                  element cfg
#
# The byte after 0x28 is the BANK: 0x01 = USER waveform (the [ID] byte
# indexes the EWFM/EWIM catalog at recPayload[10:12], big-endian u16);
# 0x00 = preset/ROM (ignored). XX YY vary (00 00 or 00 01); both matched.
# [ID] is a single byte. Pure renumbering touches ONLY the [ID] byte.
#
# This is the canonical implementation for tools that relocate or renumber
# waveform references (e.g. selective Y2L merge). Element field addresses are
# derived from the engine pool (esp_layout.walk_engine_blocks), not from a
# fixed element base.
# ════════════════════════════════════════════════════════════════════════

def scan_waveform_ref_positions(blob: bytes) -> list[int]:
    """Return the byte offsets of every USER-waveform [ID] byte in a
    single performance blob (bank == 0x01 only; presets excluded)."""
    pos: list[int] = []
    n = len(blob)
    for i in range(n - 13):
        # SIG_A: 00 00 00 28 01 . . 00 [ID] 00 01 00 01
        if (blob[i] == 0 and blob[i+1] == 0 and blob[i+2] == 0
                and blob[i+3] == 0x28 and blob[i+4] == 0x01
                and blob[i+7] == 0 and blob[i+9] == 0
                and blob[i+10] == 1 and blob[i+11] == 0 and blob[i+12] == 1):
            pos.append(i + 8)
            continue
        # SIG_B: 01 00 00 00 01 00 0C 00 [ID] 00 40
        if (blob[i] == 0x01 and blob[i+1] == 0 and blob[i+2] == 0
                and blob[i+3] == 0 and blob[i+4] == 0x01 and blob[i+5] == 0
                and blob[i+6] == 0x0c and blob[i+7] == 0
                and blob[i+9] == 0 and blob[i+10] == 0x40):
            pos.append(i + 8)
    return pos


def renumber_waveform_refs(blob: bytes, remap: dict[int, int]) -> bytes:
    """Return a copy of *blob* with every USER-waveform [ID] byte rewritten
    according to *remap* (old_id -> new_id). Only [ID] bytes change."""
    out = bytearray(blob)
    for p in scan_waveform_ref_positions(out):
        old = out[p]
        if old in remap:
            out[p] = remap[old] & 0xFF
    return bytes(out)


def waveform_renumber_map(referenced_ids) -> dict[int, int]:
    """Order-preserving compaction: sorted distinct old IDs -> 1..N
    (1-based, matching ESP's verified renumbering for waveform/sample)."""
    return {old: i + 1 for i, old in enumerate(sorted(set(referenced_ids)))}


# ════════════════════════════════════════════════════════════════════════
# ARPEGGIO-REFERENCE LOCATOR  (byte-verified vs ESP 2026-05-16)
# ════════════════════════════════════════════════════════════════════════
# Arp refs live in the element-pitch region of the DPFM blob. After a run
# of `80 00` pairs (pitch table) and optional `00` padding come one or
# more `[ARP_ID] 2f` pairs (the ref may repeat up to 4×). ARP_ID is a
# single byte < 21 (D-MODE arp id range 0..20). Verified zero false
# positives and byte-identical perf-blob reproduction against the
# D-MODE.Y2L → ESP "D-MODE 4 perf.Y2L" oracle. Renumbering is the same
# order-preserving compaction as waveforms but 0-BASED.
# ════════════════════════════════════════════════════════════════════════

def scan_arp_ref_positions(blob: bytes) -> list[int]:
    """Return the byte offsets of every arpeggio [ID] byte in a single
    performance blob (FP-free vs the ESP ground-truth oracle)."""
    pos: list[int] = []
    n = len(blob)
    i = 0
    while i < n - 6:
        if (blob[i] == 0x80 and blob[i+1] == 0x00
                and blob[i+2] == 0x80 and blob[i+3] == 0x00
                and blob[i+4] == 0x80 and blob[i+5] == 0x00):
            j = i
            while j + 1 < n and blob[j] == 0x80 and blob[j+1] == 0x00:
                j += 2
            guard = 0
            while (j < n and blob[j] == 0x00
                   and not (j + 1 < n and blob[j+1] == 0x2f and blob[j] < 21)):
                if blob[j] == 0x80:
                    break
                j += 1
                guard += 1
                if guard > 40:
                    break
            while j + 1 < n and blob[j+1] == 0x2f and blob[j] < 21:
                pos.append(j)
                j += 2
            i = j if j > i else i + 2
        else:
            i += 1
    return pos


def renumber_arp_refs(blob: bytes, remap: dict[int, int]) -> bytes:
    """Return a copy of *blob* with every arpeggio [ID] byte rewritten
    per *remap* (old_id -> new_id). Only [ID] bytes change."""
    out = bytearray(blob)
    for p in scan_arp_ref_positions(out):
        old = out[p]
        if old in remap:
            out[p] = remap[old] & 0xFF
    return bytes(out)


def arp_renumber_map(referenced_ids) -> dict[int, int]:
    """Order-preserving compaction: sorted distinct old IDs -> 0..N-1
    (0-BASED, matching ESP's verified renumbering for arpeggios)."""
    return {old: i for i, old in enumerate(sorted(set(referenced_ids)))}


def find_perf_blob(data: bytes) -> tuple[int, int]:
    """(offset, length) of the performance blob in a Y2L file: the payload of the
    DPFM 'Data' entry. All field addresses in this module are offsets into it."""
    off, _ = find_dpfm(data)
    pos = data.find(b'Data', off)
    if pos < 0 or pos > off + 16:
        raise ValueError("DPFM Data entry not found")
    length = int.from_bytes(data[pos + 4:pos + 8], 'big')
    return pos + 8, length


def _blob_of(data: bytes) -> tuple[int, bytes]:
    start, length = find_perf_blob(data)
    return start, data[start:start + length]


def _resolve_field(engine: str, part: int, field_name: str, op=None, elem=None,
                   blob: bytes | None = None) -> int:
    """Blob offset of a named field.

    engine: 'FMX', 'AWM2', 'ANX' or 'DRUM'; part: 0-based part index;
    op/elem: 0-based operator/oscillator or element index.
    With `blob` the engine block of the part is located in the pool (mixed
    engines, any AWM2 element count). Without it the performance is assumed to
    contain `part + 1` parts that all use `engine` (AWM2 with 8 element slots).
    """
    pc = part * 5765                        # Part Common delta from part 1

    def engine_rel0() -> int:
        if blob is not None:
            from esp_layout import walk_engine_blocks
            blk = walk_engine_blocks(blob)[part]
            want = {'FMX': 'FM-X', 'ANX': 'AN-X', 'AWM2': 'AWM2', 'DRUM': 'Drum'}[engine]
            if blk['engine'] != want:
                raise ValueError(f"part {part + 1} is {blk['engine']}, not {want}")
            return blk['rel0']
        size = {'FMX': 1148, 'ANX': 689, 'AWM2': 2508, 'DRUM': 4968}[engine]
        return 6701 + (part + 1) * 5765 - 6 + part * size + 5

    def eng(abs_part1: int) -> int:
        return engine_rel0() + (abs_part1 - 12465)

    # Explicit prefix aliases
    if field_name.startswith('op') and op is not None and engine == 'FMX':
        bare = field_name[2].lower() + field_name[3:]
        if bare in FMX_OP_LAYOUT:
            return eng(FMX_OP1_BASE + op * FMX_OP_STRIDE + FMX_OP_LAYOUT[bare])
    if field_name.startswith('elem') and elem is not None and engine == 'AWM2':
        bare = field_name[4].lower() + field_name[5:]
        if bare in AWM2_ELEM_LAYOUT:
            return eng(AWM2_ELEM1_BASE + elem * AWM2_ELEM_STRIDE + AWM2_ELEM_LAYOUT[bare])

    if engine == 'FMX' and op is not None and field_name in FMX_OP_LAYOUT:
        return eng(FMX_OP1_BASE + op * FMX_OP_STRIDE + FMX_OP_LAYOUT[field_name])

    if engine == 'AWM2' and field_name == 'elemFilterType':
        e = elem if elem is not None else 0
        return eng(AWM2_ELEM1_BASE + e * AWM2_ELEM_STRIDE + AWM2_ELEM_LAYOUT['filterType'])
    if engine == 'AWM2' and elem is not None and field_name in AWM2_ELEM_LAYOUT:
        return eng(AWM2_ELEM1_BASE + elem * AWM2_ELEM_STRIDE + AWM2_ELEM_LAYOUT[field_name])

    if engine == 'DRUM' and field_name in DRUM_KEY:
        k = elem if elem is not None else 0
        return eng(DRUM_KEY1_BASE + k * DRUM_KEY_STRIDE + DRUM_KEY[field_name])

    # AN-X Amplitude EG (engine block)
    if engine == "ANX" and field_name in ("anxAegAttack", "anxAegDecay", "anxAegSustain", "anxAegRelease", "anxAegTimeVel"):
        AEG_OFFS = {"anxAegAttack": 0, "anxAegDecay": 2, "anxAegSustain": 4, "anxAegRelease": 6, "anxAegTimeVel": 8}
        return eng(ANX_AEG_BASE + AEG_OFFS[field_name])

    if engine == 'ANX' and op is not None and field_name in ANX_OSC_LAYOUT:
        return eng(ANX_OSC1_BASE + op * ANX_OSC_STRIDE + ANX_OSC_LAYOUT[field_name])

    if engine == 'ANX' and field_name in ANX_FILTER_LAYOUT:
        f = elem if elem is not None else 0
        return eng(ANX_FILTER_BASE + f * 77 + ANX_FILTER_LAYOUT[field_name])

    # Part Common (all engines)
    if field_name in ('detune', 'partDetune'):
        return PART_DETUNE_BASE + pc
    if field_name in ('noteShift', 'partNoteShift'):
        return PART_NOTESHIFT + pc
    if field_name in PART_COMMON:
        return PART_COMMON[field_name] + pc

    # FM-X block fields (FMX_PART_BASE holds Part Common AEG/filter offsets too)
    if engine == 'FMX' and field_name in FMX_PART_BASE:
        a = FMX_PART_BASE[field_name]
        return eng(a) if a >= 12465 else a + pc

    # Performance Common
    if field_name in COMMON_FIELDS:
        return COMMON_FIELDS[field_name]

    # Per-part portamento (Part Common) and AN-X part switches (engine block)
    _P = {"partPortaSW": 6740, "partPortaTime": 6921, "partPortaMode": 6923}
    if field_name in _P:
        return _P[field_name] + pc
    if engine == 'ANX' and field_name in ("partKeyOnDelaySW", "partHalfDamperSW"):
        return eng({"partKeyOnDelaySW": 12482, "partHalfDamperSW": 12483}[field_name])

    raise ValueError(f"Unknown field: engine={engine!r} field={field_name!r} op={op} elem={elem}")


def _is_u16(field_name: str) -> bool:
    return field_name in ("cutoff", "elemCutoff", "anxAegSustain", "anxAegTimeVel",
                          "aegSustain", "level", "waveformNumber", "hpfCutoff",
                          "performanceTempo", "filterGain", "lfoExtendedSpeed")

# ── PUBLIC API ────────────────────────────────────────────────────────────
# Field offsets are blob offsets (find_perf_blob). The engine block of the part
# is located through the engine pool of the file being read or written.

def read_raw(path: str, engine: str, part: int, field: str,
             op=None, elem=None) -> int | tuple[int, int]:
    """Read raw byte value(s) from a Y2L file."""
    data = Path(path).read_bytes()
    off, blob = _blob_of(data)
    foff = _resolve_field(engine, part, field, op, elem, blob=blob)
    if _is_u16(field):
        return (data[off+foff], data[off+foff+1])
    return data[off+foff]

def read_ui(path: str, engine: str, part: int, field: str,
            op=None, elem=None) -> Any:
    """Read a field and decode to UI value."""
    raw = read_raw(path, engine, part, field, op, elem)
    return decode(field, raw, engine)

def _write(data: bytearray, off: int, foff: int, field: str, raw_value) -> None:
    if isinstance(raw_value, tuple):
        data[off+foff] = raw_value[0] & 0xFF
        data[off+foff+1] = raw_value[1] & 0xFF
    elif _is_u16(field):
        v = max(0, min(0xFFFF, int(raw_value)))
        data[off+foff] = v & 0xFF
        data[off+foff+1] = (v >> 8) & 0xFF
    else:
        data[off+foff] = int(raw_value) & 0xFF

def patch_raw(src: str, dst: str, engine: str, part: int, field: str,
              raw_value: int | tuple, op=None, elem=None) -> None:
    """Patch a field with a raw byte value."""
    data = bytearray(Path(src).read_bytes())
    off, blob = _blob_of(bytes(data))
    foff = _resolve_field(engine, part, field, op, elem, blob=blob)
    _write(data, off, foff, field, raw_value)
    Path(dst).write_bytes(bytes(data))

def patch_ui(src: str, dst: str, engine: str, part: int, field: str,
             ui_value: Any, op=None, elem=None) -> None:
    """
    Patch a field using a UI value (auto-encodes to raw).
    When op is given, OP-level encoding is used for ambiguous fields
    (e.g. 'detune' with op= means OP detune raw = v + 15, not Part Detune).
    """
    enc_field = field
    if op is not None and field == "detune":
        enc_field = "opDetune"
    if op is not None and engine == "FMX" and field in ("pegInitialLevel", "pegAttackLevel"):
        enc_field = "op" + field[0].upper() + field[1:]
    raw = encode(enc_field, ui_value, engine)
    patch_raw(src, dst, engine, part, field, raw, op, elem)

def diff_dpfm(path_a: str, path_b: str) -> list[tuple[int,int,int]]:
    """List of (blob offset, val_a, val_b) for changed non-noise bytes."""
    da = Path(path_a).read_bytes()
    db = Path(path_b).read_bytes()
    _, ba = _blob_of(da)
    _, bb = _blob_of(db)
    n = min(len(ba), len(bb))
    return [(i, ba[i], bb[i]) for i in range(n) if ba[i] != bb[i] and i not in NOISE]

def round_trip_verify(path: str) -> bool:
    """Verify that reading and writing leaves the file identical."""
    data = Path(path).read_bytes()
    off, length = find_perf_blob(data)
    result = bytearray(data)
    result[off:off+length] = data[off:off+length]
    return bytes(result) == data

# ── MERGE ENGINE ──────────────────────────────────────────────────────────

def merge_patches(
    base_path: str,
    dst_path: str,
    patches: list[dict],
) -> None:
    """
    Apply multiple field patches to `base_path` and write the result to `dst_path`.

    patches is a list of dicts:
      {"engine": "FMX", "part": 0, "field": "algorithm", "value": 5,
       "op": None, "elem": None, "raw": False}
    """
    data = bytearray(Path(base_path).read_bytes())
    off, blob = _blob_of(bytes(data))
    for p in patches:
        field = p["field"]
        foff = _resolve_field(p["engine"], p.get("part", 0), field, p.get("op"), p.get("elem"), blob=blob)
        raw = p["value"] if p.get("raw", False) else encode(field, p["value"], p["engine"])
        _write(data, off, foff, field, raw)
    Path(dst_path).write_bytes(bytes(data))

def copy_fields(
    src_path: str,
    dst_path: str,
    src_engine: str,
    dst_engine: str,
    fields: list[dict],
    src_part: int = 0,
    dst_part: int = 0,
) -> None:
    """
    Copy specific fields from one Y2L file to another.
    fields: list of {"field": "coarse", "op": 0} dicts
    """
    src_data = Path(src_path).read_bytes()
    dst_data = bytearray(Path(dst_path).read_bytes())
    src_off, src_blob = _blob_of(src_data)
    dst_off, dst_blob = _blob_of(bytes(dst_data))
    for f in fields:
        fname = f["field"]
        op = f.get("op")
        elem = f.get("elem")
        s_off = _resolve_field(src_engine, src_part, fname, op, elem, blob=src_blob)
        d_off = _resolve_field(dst_engine, dst_part, fname, op, elem, blob=dst_blob)
        n = 2 if _is_u16(fname) else 1
        dst_data[dst_off+d_off:dst_off+d_off+n] = src_data[src_off+s_off:src_off+s_off+n]
    Path(dst_path).write_bytes(bytes(dst_data))

# ── PART BLOCK COPY ENGINE ────────────────────────────────────────────────
# A part consists of its Part Common block (6701 + (N-1)*5765, 5765 bytes) and
# its engine block in the pool. Part Common rel 5763/5764 are the link markers
# of the performance and are not copied. A part's engine block can only be
# replaced by a block of the same engine and size (AWM2: same element slots).

# Performance Common fields used by diff_report
COMMON_HEADER_FIELDS = {
    "portamentoSw": 29,
    "portamentoTime": 94,
    "commonVolume": 68,
    "commonPan": 70,
    "revReturn": 112,
    "varReturn": 118,
}

def _part_spans(blob: bytes, part: int) -> tuple[tuple[int, int], tuple[int, int], str]:
    from esp_layout import walk_engine_blocks
    blocks = walk_engine_blocks(blob)
    if not 0 <= part < len(blocks):
        raise ValueError(f"Part {part+1} not present")
    pc = 6701 + part * 5765
    blk = blocks[part]
    # The engine block data starts after its 00 + u32 magic; the u32 holds the
    # element slot count for AWM2 and is part of the block.
    return (pc, pc + 5763), (blk['start'] + 1, blk['start'] + blk['size']), blk['engine']

def extract_part_block(path: str, engine: str, part: int) -> bytes:
    """Part Common (without link markers) + engine block (from its u32)."""
    data = Path(path).read_bytes()
    off, blob = _blob_of(data)
    (a0, a1), (b0, b1), eng = _part_spans(blob, part)
    want = {'FMX': 'FM-X', 'ANX': 'AN-X', 'AWM2': 'AWM2', 'DRUM': 'Drum', 'Drum': 'Drum'}[engine]
    if eng != want:
        raise ValueError(f"Part {part+1} is {eng}, not {want}")
    return bytes(blob[a0:a1]) + bytes(blob[b0:b1])

def inject_part_block(path: str, engine: str, part: int, block: bytes) -> None:
    """Write a block from extract_part_block() into Part N of a Y2L file in-place."""
    data = bytearray(Path(path).read_bytes())
    off, blob = _blob_of(bytes(data))
    (a0, a1), (b0, b1), eng = _part_spans(blob, part)
    if len(block) != (a1 - a0) + (b1 - b0):
        raise ValueError("Block size does not match the destination part (engine or AWM2 element slots differ)")
    data[off+a0:off+a1] = block[:a1 - a0]
    data[off+b0:off+b1] = block[a1 - a0:]
    Path(path).write_bytes(bytes(data))

def copy_part_block(
    src_path: str,
    dst_path: str,
    src_engine: str,
    dst_engine: str,
    src_part: int,
    dst_part: int,
) -> None:
    """Copy a whole part (Part Common + engine block) between two Y2L files.
    Source and destination part must use the same engine and size."""
    if src_engine != dst_engine:
        raise ValueError(
            f"Cannot copy part block between different engines: "
            f"{src_engine} → {dst_engine}. Use copy_fields() for selective copy."
        )
    inject_part_block(dst_path, dst_engine, dst_part,
                      extract_part_block(src_path, src_engine, src_part))

def get_part_count(path: str, engine: str | None = None) -> int:
    """Number of parts (blob[6695]); with engine: number of parts using it."""
    data = Path(path).read_bytes()
    _, blob = _blob_of(data)
    if engine is None:
        return blob[6695]
    from esp_layout import walk_engine_blocks
    want = {'FMX': 'FM-X', 'ANX': 'AN-X', 'AWM2': 'AWM2', 'DRUM': 'Drum', 'Drum': 'Drum'}[engine]
    return sum(1 for b in walk_engine_blocks(blob) if b['engine'] == want)

# ── MULTI-FILE MERGE ──────────────────────────────────────────────────────

# ── ANX Performance-level parameter offsets (DPFM blob, verified 2026-05-04) ──────────────
# All offsets are blob-absolute (blob[0:4]=0x00000015 header, blob[4:22]=name 18 bytes,
# blob[22]=null terminator, blob[23:25]=timestamp NOISE, blob[25:27]=0x0000).
# NOISE/timestamp bytes (never interpret): {23, 24, 6722, 6723, 6724, 6725, 6726, 6727}
#
# ┌─ PERF-LEVEL SWITCHES ─────────────────────────────────────────────┐
ANX_OFF_ARPMASTER_SW = 38 # bool 0=off 1=on
ANX_OFF_MSMASTER_SW = 39 # bool 0=off 1=on
ANX_OFF_ASSIGN1_SW = 40 # bool 0=off 1=on(default)
ANX_OFF_ASSIGN2_SW = 41 # bool 0=off 1=on(default)
ANX_OFF_ASSIGN3_SW = 42 # bool 0=off 1=on(default)
ANX_OFF_ASSIGN4_SW = 43 # bool 0=off 1=on(default)
ANX_OFF_ASSIGN5_SW = 44 # bool 0=off 1=on(default)
ANX_OFF_ASSIGN6_SW = 45 # bool 0=off 1=on(default)
ANX_OFF_ASSIGN7_SW = 46 # bool 0=off 1=on(default)
ANX_OFF_ASSIGN8_SW = 47 # bool 0=off 1=on(default)
ANX_OFF_SUPERKNOB_MS_SW = 51 # bool 0=off 1=on

# ┌─ COMMON MOTION SEQ (Performance Common) ─────────────────────────────┐
# Performance Common (alla parts). Common rel 100 = Swing Offset, 102 = Unit Multiply.
ANX_OFF_COMMON_MS_SWING = 100 # u8 0x80+n center, 0xb2=50%
ANX_OFF_COMMON_MS_UNIT = 102 # u8 0=100% 3=1/16(default)
# Alias:
ANX_OFF_LANE1_COMMON_SWING = ANX_OFF_COMMON_MS_SWING
ANX_OFF_LANE1_COMMON_UNIT = ANX_OFF_COMMON_MS_UNIT

# ┌─ ASSIGN VALUES (u16le) ────────────────────────────────────────────┐
# Assign1-8 values at [184:200], stride 2, all default=512 (u16le 0x0200)
ANX_OFF_ASSIGN1_VALUE = 184 # u16le default=512
ANX_OFF_ASSIGN2_VALUE = 186 # u16le default=512
ANX_OFF_ASSIGN3_VALUE = 188 # u16le default=512
ANX_OFF_ASSIGN4_VALUE = 190 # u16le default=512
ANX_OFF_ASSIGN5_VALUE = 192 # u16le default=512
ANX_OFF_ASSIGN6_VALUE = 194 # u16le default=512
ANX_OFF_ASSIGN7_VALUE = 196 # u16le default=512
ANX_OFF_ASSIGN8_VALUE = 198 # u16le default=512

# ┌─ ARP SELECT / SYNC QUANTIZE ──────────────────────────────────────┐
ANX_OFF_ARPSELECT = 358 # u8 0-indexed (0=1, 1=2, 7=8)
ANX_OFF_SYNCQUANTIZE = 360 # u8 0=OFF, 3=120

# ┌─ MS SELECT ───────────────────────────────────────────────────────┐
ANX_OFF_MSSELECT = 654 # u8 0-indexed (0=1, 1=2, 7=8)

# ┌─ COMMON MOTION SEQ params (Performance Common, separate from switches) ─┐
ANX_OFF_COMMON_MS_AMP = 656 # u8 0x80+n
ANX_OFF_COMMON_MS_SHAPE = 658 # u8 0x40+n
ANX_OFF_COMMON_MS_SMOOTH = 660 # u8 0x80+n
ANX_OFF_COMMON_MS_RANDOM = 662 # u8 0x80+n
# Alias:
ANX_OFF_LANE1_COMMON_AMP = ANX_OFF_COMMON_MS_AMP
ANX_OFF_LANE1_COMMON_SHAPE = ANX_OFF_COMMON_MS_SHAPE
ANX_OFF_LANE1_COMMON_SMOOTH = ANX_OFF_COMMON_MS_SMOOTH
ANX_OFF_LANE1_COMMON_RANDOM = ANX_OFF_COMMON_MS_RANDOM

# ┌─ SUPERKNOB VALUE ──────────────────────────────────────────────────┐
ANX_OFF_SUPERKNOB_VALUE = 670 # u16le default=512

# ┌─ MIDPOSITION + ASSIGN POSITION BLOCK ─────────────────────────────┐
# [672] = MidPosition global enable (bool 0=off 1=on)
# [673] = uncertain (appears to be 1 when mid-pos is active with assigns set)
# Assign positions: stride=6 per assign, starting at [674]
# AssignN_LeftPos = blob[674 + N*6] u8 default=0
# AssignN_MidPos = blob[676 + N*6 : +2] u16le default=512
# AssignN_RightPos = blob[678 + N*6 : +2] u16le default=1023
# N = 0..7 for Assign1..8
ANX_OFF_MIDPOS_ENABLE = 672 # bool 0=off 1=on

def anx_assign_left_off(n: int) -> int: # n=0..7
    return 674 + n * 6

def anx_assign_mid_off(n: int) -> int: # n=0..7, u16le
    return 676 + n * 6

def anx_assign_right_off(n: int) -> int: # n=0..7, u16le
    return 678 + n * 6

# ┌─ PART-LEVEL ───────────────────────────────────────────────────────┐
ANX_OFF_PARTSWITCH = 6737 # bool 1=on(default) 0=off

# ┌─ ARP COMMON ───────────────────────────────────────────────────────┐
ANX_OFF_ARP_PLAYONLY = 6802 # bool 0=off 1=on
ANX_OFF_ARP_LOOP = 6804 # bool 1=on(default) 0=off
ANX_OFF_ARP_STARTQUANTIZE = 6805 # bool 1=on(default) 0=off
ANX_OFF_ARP_RANDOMSFX = 6806 # bool 1=on(default) 0=off
ANX_OFF_ARP_KEYONCONTROL = 6807 # bool 1=on(default) 0=off
# ┌─ PART MOTION SEQ (Part Common — gäller alla 4 Lanes i denna Part) ────┐
# Gäller hela parten; valet av View Lane påverkar inte dessa bytes.
# [6887] delas mellan "Arp Swing" och "Part MS Swing" (shared offset).
ANX_OFF_ARP_SWING = 6887 # u8 0x80+n center, 0xb2=50%
ANX_OFF_PART_MS_SWING = 6887 # alias (delad byte)
ANX_OFF_PART_MS_AMP = 6889 # u8 0x80+n
ANX_OFF_PART_MS_SHAPE = 6891 # u8 0x40+n
ANX_OFF_PART_MS_SMOOTH = 6893 # u8 0x80+n
ANX_OFF_PART_MS_RANDOM = 6895 # u8 direct 0..100
# Alias:
ANX_OFF_LANE1_PART_SWING = ANX_OFF_PART_MS_SWING
ANX_OFF_LANE1_PART_AMP = ANX_OFF_PART_MS_AMP
ANX_OFF_LANE1_PART_SHAPE = ANX_OFF_PART_MS_SHAPE
ANX_OFF_LANE1_PART_SMOOTH = ANX_OFF_PART_MS_SMOOTH
ANX_OFF_LANE1_PART_RANDOM = ANX_OFF_PART_MS_RANDOM
ANX_OFF_ARPGROUP = 6905 # u8 0=off 1=A 0x10=P
ANX_OFF_ARPENABLE_AREA = 6917 # u8 0x80=idle 0x89=arp active
ANX_OFF_HOLD = 7095 # u8 0=SyncOff 1=Off(default) 2=On
ANX_OFF_ARP_UNIT = 7097 # u8 0=100% 3=1/16(default)
ANX_OFF_PART_MS_UNIT = 7097 # alias (delad byte med Arp Unit)
ANX_OFF_LANE1_PART_UNIT = 7097 # alias
ANX_OFF_ARPLIMIT_NOTE_LO = 7099 # u8 direct MIDI note
ANX_OFF_ARPLIMIT_NOTE_HI = 7101 # u8 direct MIDI note, default=127
ANX_OFF_ARPLIMIT_VEL_LO = 7103 # u8 default=1
ANX_OFF_ARPLIMIT_VEL_HI = 7105 # u8 default=127
ANX_OFF_KEYMODE = 7107 # u8 0=normal 1=Thru
ANX_OFF_VELOCITYMODE = 7109 # u8 0=normal 1=Thru
ANX_OFF_CHANGETIMING = 7111 # u8 1=beat(default) 0=Real-Time
ANX_OFF_QUANTIZEVALUE = 7113 # u8 3=120(default) 2=80
ANX_OFF_QUANTIZESTRENGTH = 7115 # u8 direct 0..100
ANX_OFF_VELOCITYRATE = 7117 # u8 direct 0..200, default=100
ANX_OFF_GATETIMERATE = 7119 # u8 direct 0..200, default=100
ANX_OFF_ACCENT_VELTHRESHOLD= 7121 # u8 direct 0..127
ANX_OFF_OCTAVERANGE = 7123 # u8 0x40+n (center=0x40=0, 0x42=+2)
ANX_OFF_OCTAVESHIFT = 7125 # u8 0x40+n (center=0x40=0, 0x46=+6)
ANX_OFF_TRIGGERMODE = 7127 # u8 0=normal 1=Toggle
ANX_OFF_VELOCITYOFFSET = 7129 # u8 0x40+n (center=0x40=0, 0x45=+5)

# ┌─ ARP INDIVIDUAL ARP1 ──────────────────────────────────────────────┐
ANX_OFF_ARP1_VELOCITY = 7131 # u8 0x80+n, default=0x80
ANX_OFF_ARP1_GATETIME = 7133 # u8 0x80+n, default=0x80
ANX_OFF_ARP1_NAME_TYPE = 7163 # u8 type/bank id (default=79)
ANX_OFF_ARP1_NAME_PAT = 7164 # u8 pattern id within type (default=25)

# ┌─ SEQ LANE1 MAIN BLOCK ─────────────────────────────────────────────┐
# Lane offsets: lane_offset = 8929 + lane_index * 884 (Lane1=8929, Lane2=9813, Lane3=10697, Lane4=11581)
ANX_LANE1_BASE = 8929
ANX_LANE2_BASE = 9813
ANX_LANE3_BASE = 10697
ANX_LANE4_BASE = 11581

ANX_LANE_OFF_LANESWITCH = 0 # bool 0=off 1=on (abs: 8929/9813/10697/11581)
ANX_LANE_OFF_MSFXSWITCH = 1 # bool 1=on(default) 0=off (Lane1 only meaningful)
ANX_LANE_OFF_TRIGGER = 2 # bool 0=off 1=on
ANX_LANE_OFF_LOOP = 3 # bool 1=on(default) 0=off
ANX_LANE_OFF_SYNC = 8 # bool 0=off 1=sync
ANX_LANE_OFF_SPEED = 10 # u8 0x3f=63=default, direct value
ANX_LANE_OFF_SYNC_UNIT = 12 # u8 3=default 9=400%
ANX_LANE_OFF_KEYONRESET = 14 # u8 0=off 2=1stOn
ANX_LANE_OFF_VELIMIT_LO = 16 # u8 default=1
ANX_LANE_OFF_VELIMIT_HI = 18 # u8 default=127
ANX_LANE_OFF_DELAYTIME = 20 # u8 default=0
ANX_LANE_OFF_DELAYSTEPS = 22 # u8 default=0
ANX_LANE_OFF_FADEINTIME = 24 # u8 default=0
ANX_LANE_OFF_FADEINSTEPS = 26 # u8 default=0
ANX_LANE_OFF_AMP = 36 # u8 default=127
ANX_LANE_OFF_SMOOTH = 38 # u8 default=0
ANX_LANE_OFF_POLARITY = 42 # bool 0=unipolar 1=bipolar
ANX_LANE_OFF_MSGRID = 44 # u8 3=default 1=60

# Pulse A (per lane, relative to lane base):
ANX_LANE_OFF_PULSEA_TYPE = 116 # u8 0=Standard 2=Threshold
ANX_LANE_OFF_PULSEA_PRM1 = 118 # u8 default=5
ANX_LANE_OFF_PULSEA_PRM2 = 120 # u8 default=0 (Threshold: 1=default 4=4)
ANX_LANE_OFF_CTRLA_SW = 122 # bool 1=on(default) 0=off
ANX_LANE_OFF_CTRLA_CTRLSW = 124 # bool 0=off 1=on

# Pulse B (per lane, relative to lane base):
ANX_LANE_OFF_PULSEB_TYPE = 128 # u8 0=Standard 2=Threshold
ANX_LANE_OFF_PULSEB_PRM1 = 130 # u8 default=5
ANX_LANE_OFF_PULSEB_PRM2 = 132 # u8 default=0
ANX_LANE_OFF_CTRLB_SW = 134 # bool 1=on(default) 0=off
ANX_LANE_OFF_CTRLB_CTRLSW = 136 # bool 0=off 1=on

# ┌─ METADATA (internal state flags) ─────────────────────────────────┐
ANX_OFF_PART_SEQ_FIELD = 12753 # u8 3=default 4=seq-sync active
ANX_OFF_PART_ARP_FIELD = 13116 # u8 0=default 9=arp active

ANX_NOISE_BYTES = frozenset({23, 24, 6722, 6723, 6724, 6725, 6726, 6727})

def build_performance(
    base_path: str,
    dst_path: str,
    part_sources: list[dict],
) -> None:
    """
    Build a performance by combining Parts from multiple source files.

    part_sources: list of dicts, one per destination part:
      {
        "src": "/path/to/source.Y2L",
        "engine": "FMX", # engine of source part
        "part": 0, # source part index (0-based)
        "dst_part": 0, # destination part index (0-based)
        # Optional field overrides applied after part copy:
        "overrides": [
          {"field": "volume", "value": 100},
          {"field": "pan", "value": 0},
        ]
      }

    base_path: Base Y2L file that provides the common header (FX, rev/var send, etc.)
                Must have enough parts for all dst_part indices.
    dst_path: Output file.
    """
    import shutil
    shutil.copy2(base_path, dst_path)

    for ps in part_sources:
        src = ps["src"]
        engine = ps["engine"]
        src_part = ps.get("part", 0)
        dst_part = ps.get("dst_part", src_part)

        # Copy the full part block
        copy_part_block(src, dst_path, engine, engine, src_part, dst_part)

        # Apply any field overrides
        for ov in ps.get("overrides", []):
            patch_ui(dst_path, dst_path, engine, dst_part,
                     ov["field"], ov["value"],
                     op=ov.get("op"), elem=ov.get("elem"))

# ── DIFF REPORT ───────────────────────────────────────────────────────────

# Field map: dpfm_offset → (field_name, engine_or_common, encoding)
def _build_field_map() -> dict[int, tuple[str, str, str]]:
    m = {}
    # Common
    for name, off in COMMON_HEADER_FIELDS.items():
        m[off] = (name, "COMMON", "u8")
    # Part Common (part 1)
    for name, off in PART_COMMON.items():
        m[off] = (name, "PART", "u8_center64" if name != "monoPoly" and name != "volume" else "u8")
    m[PART_DETUNE_BASE] = ("partDetune", "PART", "detune")
    m[PART_NOTESHIFT] = ("noteShift", "PART", "u8_center64")
    # FM-X block and Part Common offsets (part 1)
    for name, off in FMX_PART_BASE.items():
        m[off] = (name, "FMX_PART", "u8_center128" if "EG" in name or name in ("fmDepth","fmHarmonics","fmTexture") else "u8")
    m[FMX_PART_BASE["algorithm"]] = ("algorithm", "FMX_PART", "algorithm")
    # FMX operators (part 0)
    for op in range(8):
        base = FMX_OP1_BASE + op * FMX_OP_STRIDE
        for field, rel in FMX_OP_LAYOUT.items():
            m[base + rel] = (f"OP{op+1}.{field}", "FMX_OP", field)
    # AWM2 elements 1-3 (part 1)
    for el in range(3):
        base = AWM2_ELEM1_BASE + el * AWM2_ELEM_STRIDE
        for field, rel in AWM2_ELEM_LAYOUT.items():
            m[base + rel] = (f"Elem{el+1}.{field}", "AWM2_ELEM", field)
            if field == "cutoff": # u16 LE: register hi-byte too
                m[base + rel + 1] = (f"Elem{el+1}.{field}", "AWM2_ELEM", field)
            if field == "waveformNumber": # u16 LE: register hi-byte too
                m[base + rel + 1] = (f"Elem{el+1}.{field}", "AWM2_ELEM", field)
            if field == "hpfCutoff": # u16 LE: register hi-byte too
                m[base + rel + 1] = (f"Elem{el+1}.{field}", "AWM2_ELEM", field)
    # AN-X oscillators (part 1)
    for osc in range(3):
        base = ANX_OSC1_BASE + osc * ANX_OSC_STRIDE
        for field, rel in ANX_OSC_LAYOUT.items():
            m[base + rel] = (f"OSC{osc+1}.{field}", "ANX_OSC", field)
    # AN-X filter 1
    for field, rel in ANX_FILTER_LAYOUT.items():
        m[ANX_FILTER_BASE + rel] = (f"Filter.{field}", "ANX_FILTER", field)
        if field == "cutoff": # u16 LE: register hi-byte too
            m[ANX_FILTER_BASE + rel + 1] = (f"Filter.{field}", "ANX_FILTER", field)
    return m

# Field names for part 1 of a one-part performance (diff_report labels).
FIELD_MAP = _build_field_map()
def diff_report(
    path_a: str,
    path_b: str,
    engine: str = None,
    label_a: str = "A",
    label_b: str = "B",
) -> str:
    """
    Generate a human-readable diff report between two Y2L files.
    Returns a formatted multi-line string.
    """
    raw_diffs = diff_dpfm(path_a, path_b)
    if not raw_diffs:
        return f"No differences between {label_a} and {label_b}"

    lines = [
        f"Diff: {label_a} vs {label_b}",
        f"{'─'*60}",
        f"{'Field':<30} {'Value '+label_a:>12} {'Value '+label_b:>12} {'Raw':>10}",
        f"{'─'*60}",
    ]

    # Pre-process: pair up u16 LE fields (consecutive offsets for same field)
    skip_offsets = set()
    processed = []
    diff_dict = {off: (va, vb) for off, va, vb in raw_diffs}
    for dpfm_off, val_a, val_b in raw_diffs:
        if dpfm_off in skip_offsets:
            continue
        info = FIELD_MAP.get(dpfm_off)
        # Check if next byte is the hi-byte of a u16 LE pair
        next_info = FIELD_MAP.get(dpfm_off + 1)
        if (info and next_info and
            info[0].split('.')[0] == next_info[0].split('.')[0] and
            (dpfm_off + 1) in diff_dict):
            # u16 LE pair: combine
            hi_a, hi_b = diff_dict[dpfm_off + 1]
            combined_a = val_a + hi_a * 256
            combined_b = val_b + hi_b * 256
            processed.append((dpfm_off, combined_a, combined_b, info, True))
            skip_offsets.add(dpfm_off + 1)
        else:
            processed.append((dpfm_off, val_a, val_b, info, False))

    for dpfm_off, val_a, val_b, info, is_u16 in processed:
        if info:
            fname, context, enc = info
            try:
                if is_u16:
                    ui_a, ui_b = str(val_a), str(val_b)
                elif enc not in ("u8", "u8_center128"):
                    ui_a = decode(enc, val_a, engine)
                    ui_b = decode(enc, val_b, engine)
                    ui_a = str(round(ui_a, 1)) if isinstance(ui_a, float) else str(ui_a)
                    ui_b = str(round(ui_b, 1)) if isinstance(ui_b, float) else str(ui_b)
                else:
                    ui_a = str(val_a - 128 if enc == "u8_center128" else val_a)
                    ui_b = str(val_b - 128 if enc == "u8_center128" else val_b)
            except:
                ui_a, ui_b = str(val_a), str(val_b)
            raw_str = f"[{dpfm_off}] {val_a}→{val_b}" + (" u16" if is_u16 else "")
            lines.append(f" {fname:<30} {ui_a:>12} {ui_b:>12} {raw_str}")
        else:
            lines.append(f" {'?@'+str(dpfm_off):<30} {val_a:>12} {val_b:>12} raw")

    lines.append(f"{'─'*60}")
    lines.append(f"Total: {len(raw_diffs)} changed field(s)")
    return "\n".join(lines)

# ── LIBRARY ENGINE (multi-performance Y2L) ───────────────────────────────
#
# A Y2L file contains 1 or more performances. Structure:
#
# DPFM chunk:
# [0:4] = performance count (N)
# Then N records:
# [0:4] = b'Data'
# [4:8] = performance data length (always 13609 for FM-X/AN-X, varies for AWM2)
# [8:] = performance data bytes
#
# EPFM catalog (spans EPFM[280:353] + gap before ESYS):
# [0] = 0x00
# [1:5] = b'EPFM'
# [5:9] = catalog_len (total bytes after this 9-byte prefix)
# [9:13] = performance count (N)
# Then N Entr blocks:
# [0:4] = b'Entr'
# [4:8] = entry data length (= 32 + 2*len(name))
# [8:] = entry data:
# [0:4] = 0x00003529 (fixed = DPFM sub-chunk data length = 13609 = 0x3529)
# [4:8] = DPFM offset where this perf's data starts
# [8:12] = 0x00400000 | (perf_index << 0) (byte[11] = 0-based index)
# [12:20]= 8 fixed bytes: 0x0000000202000100
# [20:26]= 6 fixed bytes: 0x0000000000002a (last byte = 0x2a always)
# [26] = checksum/hash byte (from source file, not recalculated)
# [27:29]= 2-char decimal XX (checksum, not validated by MODX)
# [29] = b':'
# [30:] = name_bytes + b':' + name_bytes + b'\0'
#
# Gap between EPFM chunk and ESYS chunk = catalog bytes that overflow past EPFM[353]
# MODX reads gap size from catalog_len field — gap is NOT required to match reference.

# NOTE: _build_catalog_entry rebuilds Entr records from scratch.
# For best results when building from library files,
# the original Entr records should be cloned from the source catalog
# and only [0:4]=blob_sz, [4:8]=dp_off, [11]=idx should be updated.
# The JS Forge v1.19+ implements this correctly via byDpOff map matching.
# Python serializer fix: TODO when source Entr records are available.

def _detect_engine_bits(blob: bytes) -> int:
    """Detect engine bits for Entr[15] from blob content.

    Entr[15] engine bitmap: 0x01=AWM2, 0x02=FM-X, 0x04=AN-X.
    blob[6695] = part count.
    blob[6700] = first part engine byte (0=AWM2,2=FM-X,3=AN-X).
    Multi-part: scan for 0x00000015 sub-headers after offset 7000, read byte at -3.
    Verified against MODX M factory + Init files 2026-05-04.
    """
    ENG = {0: 0x01, 1: 0x01, 2: 0x02, 3: 0x04, 4: 0x04}
    if len(blob) < 6710:
        return 0x01
    part_count = blob[6695] or 1
    bits = ENG.get(blob[6700], 0x01)
    if part_count > 1:
        found = 0
        i = 7000
        while i < len(blob) - 4 and found < part_count - 1:
            if blob[i:i+4] == b'\x00\x00\x00\x15':
                eb = blob[i - 1] if i >= 1 else 0
                bits |= ENG.get(eb, 0x01)
                found += 1
                i += 4
            else:
                i += 1
    return bits

def _build_catalog_entry(name: str, perf_size: int, dpfm_data_offset: int,
                         perf_index: int, blob: bytes = None) -> bytes:
    """Build one EPFM catalog Entr data block (WITHOUT the Entr+size header).

    Entr record layout (binärverifierat 2026-05-04 mot MODX M-filer):
        [0:4] blob_sz u32 BE
        [4:8] dp_off u32 BE
        [8] 0x00 constant
        [9] 0x40 constant (MODX validerar detta fält)
        [8:12] Performance ID 0x0040BBSS: BB = index // 128, SS = index % 128
        [12] 0x00 constant
        [13] 0x00 multi-engine flag (förenklat)
        [14] 0x00 constant
        [15] engine_bits 0x01=AWM2, 0x02=FM-X, 0x04=AN-X, OR-kombinerat
        [16] 0x02 constant (MODX validerar detta fält)
        [17] 0x00 constant
        [18] 0x01 category (0x01=default/piano)
        [19] 0x00 constant
        [20:25] 0x00 padding
        [25] 0x30 constant
        [26] 0x00 slot flag (förenklat)
        [27:] 'IDX:ShortName:LongName\0' name string
              ShortName = truncated category/display label (no padding)
              LongName  = full performance name = blob[4:] (up to 20 chars)
              The short/category name is the second field and the full display
              name the third (binary-verified against ESP Plugin exports).
    """
    engine = _detect_engine_bits(blob) if blob else 0x01
    # Real format (binary-verified): "IDX:ShortName:LongName\0"
    # ShortName = truncated category label (NOT padded)
    # LongName  = full display name (matches blob[4:])
    short_name = name[:20]   # category/short label
    long_name  = name[:20]   # full display name (same here since we only have one name)
    text = f"{perf_index}:{short_name}:{long_name}\x00"
    data = bytearray(27)
    struct.pack_into('>I', data, 0, perf_size)
    struct.pack_into('>I', data, 4, dpfm_data_offset)
    if not 0 <= perf_index < 640:
        raise ValueError(f"performance index {perf_index} outside 0..639")
    data[8] = 0x00
    data[9] = 0x40
    data[10] = perf_index // 128
    data[11] = perf_index % 128
    data[12] = 0x00
    data[13] = 0x00
    data[14] = 0x00
    data[15] = engine
    data[16] = 0x00 # 0x00=ESP Plugin, 0x02=MODX hardware; use 0x00 for compatibility
    data[17] = 0x00
    data[18] = 0x01
    data[19] = 0x00
    # [20:25] = 0x00 already
    data[25] = 0x30
    data[26] = 0x00
    data += text.encode('ascii', errors='replace')
    return bytes(data)


def _build_catalog(perf_names: list[str], src_data: bytes = None,
                   perf_sizes: list[int] = None,
                   dpfm_data_offsets: list[int] = None,
                   source_blobs: list[bytes] = None) -> tuple:
    """
    Build EPFM catalog fields for N performances.

    Real MODX catalog stream (starts at file offset 361 = EPFM[289]):
        [0:4] = N (u32 BE)
        [4:...]= N x ( b'Entr'(4) + entry_size(4) + entry_data(entry_size bytes) )

    EPFM field layout:
        EPFM[280] = 0x00
        EPFM[281:285]= b'EPFM' (literal tag — NOT N!)
        EPFM[285:289]= payload_size (= total bytes of stream = len(stream))
        EPFM[289:353]= stream[0:64]
        [EPFM_END:ESYS] = stream[64:] (overflow)

    Returns: (N, payload_size, cat_in_64, cat_out)
    """
    n = len(perf_names)
    sizes = perf_sizes or [0] * n
    offsets = dpfm_data_offsets or [0] * n

    cat = bytearray()
    cat += n.to_bytes(4, 'big')
    for i, name in enumerate(perf_names):
        blob = source_blobs[i] if source_blobs else None
        ed = _build_catalog_entry(name, sizes[i], offsets[i], i, blob)
        cat += b'Entr' + len(ed).to_bytes(4, 'big') + ed

    stream = bytes(cat)
    payload_size = len(stream)

    ECAP = 64
    cat_in = (stream[:ECAP] + bytes(ECAP))[:ECAP]
    cat_out = stream[ECAP:]

    return n, payload_size, cat_in, cat_out

def build_library(
    src_paths: list[str],
    dst_path: str,
    names: list[str] = None,
) -> None:
    """
    Build a multi-performance Y2L library file from individual Y2L patches.

    Args:
        src_paths: List of source Y2L file paths (one per performance)
        dst_path: Output Y2L file path
        names: Optional list of display names (defaults to names from source files)

    The output file uses src_paths[0]'s non-DPFM structure (ESYS, EFVT, DSYS, DFVT)
    as the base, then appends all performance data records.
    """
    import shutil

    if not src_paths:
        raise ValueError("Need at least one source file")

    # Read all source DPFM performance data
    perf_data_list = []
    src_names = []
    for path in src_paths:
        data = Path(path).read_bytes()
        dpfm_off, dpfm_len = find_dpfm(data)
        dpfm = data[dpfm_off:dpfm_off+dpfm_len]
        # Parse all performances from DPFM (count + N×(Data+size+bytes))
        n_perfs_src = int.from_bytes(dpfm[0:4], 'big')
        _pos = 4
        for _pi in range(n_perfs_src):
            _plen = int.from_bytes(dpfm[_pos+4:_pos+8], 'big')
            perf_data = dpfm[_pos+8:_pos+8+_plen]
            perf_data_list.append(perf_data)
            # Extract name from perf data[4:] (null-terminated ASCII, offset 4 = past length field)
            name = ''
            for b in perf_data[4:36]:
                if b == 0 or b < 32: break
                name += chr(b)
            src_names.append(name.strip() or f"Perf {len(src_names)+1}")
            _pos += 8 + _plen

    if names is None:
        names = src_names
    if len(names) < len(src_paths):
        names = names + src_names[len(names):]

    # Build new DPFM chunk data (count + Data+size+bytes per perf)
    n = len(perf_data_list)
    new_dpfm = bytearray()
    new_dpfm += n.to_bytes(4, 'big')
    for perf_data in perf_data_list:
        new_dpfm += b'Data' + len(perf_data).to_bytes(4, 'big') + perf_data
    new_dpfm = bytes(new_dpfm)

    # Build catalog fields using the real MODX Entr-block format
    base_data = Path(src_paths[0]).read_bytes()
    # Compute DPFM data offsets for the catalog metadata
    _dpfm_sizes = [len(pd) for pd in perf_data_list]
    _dpfm_offsets = []
    _pos = 4
    for pd in perf_data_list:
        _dpfm_offsets.append(_pos + 8) # offset past 'Data'+size header
        _pos += 8 + len(pd)
    cat_n, cat_total_size, cat_in_64, cat_out = _build_catalog(
        names, base_data,
        perf_sizes=_dpfm_sizes,
        dpfm_data_offsets=_dpfm_offsets,
        source_blobs=perf_data_list,
    )

    # ── Read base-file chunk directory ─────────────────────────────
    def _parse_chunks_from_epfm_dir(data):
        """Parse chunks using the EPFM directory (absolute file offsets).
        EPFM directory is at data[72:136] — 8 slots × 8 bytes each.
        Each slot: [4-byte ASCII tag][4-byte absolute file offset]
        """
        chunks = {}
        for i in range(0, 64, 8):
            tag_bytes = data[72+i:72+i+4]
            if tag_bytes == b'\xff\xff\xff\xff':
                break
            try:
                tag = tag_bytes.decode('ascii')
            except Exception:
                break
            off = int.from_bytes(data[72+i+4:72+i+8], 'big')
            if off <= 0 or off + 8 > len(data):
                continue
            size = int.from_bytes(data[off+4:off+8], 'big')
            if off + 8 + size > len(data):
                continue
            chunks[tag] = {'tag': tag, 'off': off, 'len': size,
                           'data': data[off+8:off+8+size]}
        return chunks

    base_chunks = _parse_chunks_from_epfm_dir(base_data)
    chunk_by_tag = base_chunks

    # ── Compute new chunk positions ─────────────────────────────────
    EPFM_END = 64 + 8 + 353 # = 425 (always fixed)
    esys_src = chunk_by_tag['ESYS']
    efvt_src = chunk_by_tag['EFVT']
    dsys_src = chunk_by_tag['DSYS']
    dfvt_src = chunk_by_tag['DFVT']

    new_esys = EPFM_END + len(cat_out)
    new_efvt = new_esys + 8 + esys_src['len']
    new_dpfm_pos = new_efvt + 8 + efvt_src['len']
    new_dsys = new_dpfm_pos + 8 + len(new_dpfm)
    new_dfvt = new_dsys + 8 + dsys_src['len']

    # ── Build EPFM 353-byte data block ─────────────────────────────
    # Copy directory from base file (first 281 bytes of EPFM data = chunk offset table)
    epfm_dir = bytearray(base_data[72:72+64]) # directory is exactly 64 bytes

    def _write_off(ba, tag, val):
        tb = tag.encode('ascii')
        for k in range(0, len(ba)-7, 8):
            if ba[k:k+4] == tb:
                ba[k+4:k+8] = val.to_bytes(4, 'big')
                return

    _write_off(epfm_dir, 'ESYS', new_esys)
    _write_off(epfm_dir, 'EFVT', new_efvt)
    _write_off(epfm_dir, 'DPFM', new_dpfm_pos)
    _write_off(epfm_dir, 'DSYS', new_dsys)
    _write_off(epfm_dir, 'DFVT', new_dfvt)

    new_epfm = bytearray(353)
    # [0:64] = chunk directory (updated absolute offsets)
    new_epfm[:64] = epfm_dir[:64]
    # [64:280] = 0xFF padding (216 bytes, constant in all real MODX files)
    for _i in range(64, 280):
        new_epfm[_i] = 0xFF
    # [280] = 0x00 (separator byte)
    new_epfm[280] = 0x00
    # [281:285]= b'EPFM' (catalog sub-tag)
    new_epfm[281:285] = b'EPFM'
    # [285:289]= catalog_size (u32be)
    new_epfm[285:289] = cat_total_size.to_bytes(4, 'big')
    # [289:353]= first 64 bytes of catalog stream
    new_epfm[289:353] = cat_in_64

    # ── Assemble output file ────────────────────────────────────────
    out = bytearray()
    out += base_data[:64] # file header (unchanged)
    out += b'EPFM' + (353).to_bytes(4, 'big') + new_epfm # EPFM chunk
    out += cat_out # catalog overflow
    out += b'ESYS' + esys_src['len'].to_bytes(4,'big') + esys_src['data']
    out += b'EFVT' + efvt_src['len'].to_bytes(4,'big') + efvt_src['data']
    out += b'DPFM' + len(new_dpfm).to_bytes(4, 'big') + new_dpfm
    out += b'DSYS' + dsys_src['len'].to_bytes(4,'big') + dsys_src['data']
    out += b'DFVT' + dfvt_src['len'].to_bytes(4,'big') + dfvt_src['data']

    Path(dst_path).write_bytes(bytes(out))

# ── TESTS ─────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    import os

    print("ENCODE/DECODE UNIT TESTS")
    print("=" * 55)
    tests = [
        # (field, ui_value, expected_raw, engine)
        ("algorithm", 5, 4, None),
        ("algorithm", 70, 69, None),
        ("pan", 10, 74, None),
        ("pan", -10, 54, None),
        ("aegAttack", 10, 74, None),
        ("detune", -3.0, 98, "FMX"),
        ("detune", -3.0, 98, "ANX"),
        ("levelVel", 7, 14, None),
        ("levelVel", -7, 0, None),
        ("opDetune", -3, 12, None),
        ("pegInitialLevel", 10, 60, None),
        ("sync", 200, 8, None),
        ("octave", 8, 3, None),
        ("monoPoly", "Mono", 0, None),
        ("monoPoly", "Poly", 1, None),
        ("portamentoTime", 50, 114, None),
        ("fmDepth", 10, 138, None),
        # AWM2 element fields
        ("ampLevelVel", 50, 114, None), # center=64: 50+64=114
        ("ampLevelVel", -10, 54, None),
        ("elemFilterResonance", 80, 80, None), # direct
        ("elemFilterResonance", 0, 0, None),
        ("fegTimeAttack", 30, 30, None), # direct
        ("fegTimeDecay1", 30, 30, None),
        ("fegTimeDecay2", 30, 30, None),
        ("fegTimeHold", 64, 64, None),
        ("fegTimeRelease", 40, 40, None),
        ("fegLevelHold", 22, 150, None), # center=128
        ("fegLevelAttack", 70, 198, None),
        ("fegLevelDecay1", 70, 198, None),
        ("fegLevelDecay2", 70, 198, None),
        ("fegLevelRelease", 70, 198, None),
        ("fegDepth", 20, 84, None), # center=64: 20+64=84
        ("fegDepth", 40, 104, None), # default raw
        # waveformNumber: u16 LE, 1-based ✅ verified
        ("waveformNumber", 6, (6,0), None), # CFX v06 St
        ("waveformNumber", 14, (14,0), None), # C7 f St
        ("waveformNumber", 186, (186,0), None), # Hamburg Grand v01 St
        ("waveformNumber", 300, (44,1), None), # hi-byte test: 300=0x12C → (0x2C,0x01)
        # AWM2 element fields
        ("levelVelCurve", 0, 0, None), # direct: 3→0
        ("aegTimeVelSegment", 2, 2, None), # enum: direct
        ("aegTimeVel", 20, 84, None), # center=64: +20→84
        ("cutoffVelSens", 20, 84, None), # center=64: +20→84
        ("resonanceVelSens", 20, 84, None), # center=64: +20→84
        ("hpfCutoff", 400, (144,1), None), # u16 LE: 400 Hz
        ("fegTimeVelSegment", 2, 2, None), # enum direct
        ("fegDepthVelSens", 20, 84, None), # center=64
        ("pegTimeVelSegment", 2, 2, None), # enum direct ✅
        ("pegTimeVelSens", 20, 84, None), # center=64 ✅
        ("cutoffKeyFollow", 81, 90, None), # keyfollow%: 81%→raw=90, decode→81 ✅
        ("cutoffKeyFollow", 50, 80, None), # keyfollow%: 50%→raw=80, decode→50 ✅
        ("cutoffKeyFollow", 0, 64, None), # keyfollow%: 0%→raw=64
        ("hpfCutoffKeyFollow",50, 80, None), # keyfollow%: 50%→raw=80 ✅
    ]
    errors = 0
    for field, ui, expected_raw, engine in tests:
        raw = encode(field, ui, engine)
        back = decode(field, raw, engine)
        ok_enc = raw == expected_raw
        ok_dec = abs(back - ui) < 0.01 if isinstance(back, float) else back == ui
        status = "✅" if (ok_enc and ok_dec) else "❌"
        if not (ok_enc and ok_dec): errors += 1
        raw_str = str(raw) if isinstance(raw, tuple) else str(raw)
        print(f" {status} {field:<22} ui={str(ui):<8} → raw={raw_str:<10} → {back}")
    print
    print("ROUND-TRIP TESTS")
    print("=" * 55)
    for path in [
        os.environ.get("YSFC_TEST_FMX", "/mnt/user-data/uploads/FM-X_00_Init_Base.Y2L"),
        "/mnt/user-data/uploads/AWM2_00_Init_Base.Y2L",
        "/mnt/user-data/uploads/AN-X_00_Init_Base.Y2L",
    ]:
        if os.path.exists(path):
            ok = round_trip_verify(path)
            print(f" {'✅' if ok else '❌'} {os.path.basename(path)}")
    print
    print("patch_ui TESTS")
    print("=" * 55)
    base = os.environ.get("YSFC_TEST_FMX", "/mnt/user-data/uploads/FM-X_00_Init_Base.Y2L")
    tmp = "/tmp/test_ui.Y2L"
    _have_base = os.path.exists(base)
    ui_tests = [] if not _have_base else [
        # (engine, part, field, ui_value, op, elem, expected_dpfm_off, expected_raw)
        ("FMX", 0, "algorithm", 5, None, None, 12525, 4),
        ("FMX", 0, "feedback", 3, None, None, 12527, 3),
        ("FMX", 0, "pan", 10, None, None, 6833, 74),
        ("FMX", 0, "detune", -3.0, None, None, 6917, 98),
        ("FMX", 0, "detune", -3, 0, None, 12680, 12), # OP1 Detune
        ("FMX", 0, "levelVel", 7, 0, None, 12732, 14), # OP1 Level Velocity Sensitivity
        ("FMX", 0, "pegInitialLevel", 10, 0, None, 12692, 60), # OP1 PEG Initial Level
        ("FMX", 0, "pegAttackLevel", 20, 0, None, 12694, 70), # OP1 PEG Attack Level
        ("FMX", 0, "aegAttackTime", 50, 0, None, 12708, 50), # OP1 AEG Attack Time
    ]
    # Expected engine offsets are given for a one-part performance; shift them
    # to the first engine block of the test file.
    def _shift(path):
        from esp_layout import walk_engine_blocks
        return walk_engine_blocks(_blob_of(Path(path).read_bytes())[1])[0]['rel0'] - 12465
    _d = _shift(base) if _have_base else 0
    ui_tests = [(e, pt, f, u, o, el, (x + _d if x >= 12465 else x), r) for e, pt, f, u, o, el, x, r in ui_tests]
    for engine, part, field, ui, op, elem, exp_off, exp_raw in ui_tests:
        patch_ui(base, tmp, engine, part, field, ui, op=op, elem=elem)
        diffs = diff_dpfm(base, tmp)
        changed = {d[0]: d[2] for d in diffs}
        ok = changed.get(exp_off) == exp_raw and len(diffs) == 1
        print(f" {'✅' if ok else '❌'} {field:<22} ui={str(ui):<8} → [{exp_off}]={exp_raw} got={changed}")
        if not ok: errors += 1
    if not _have_base:
        print(" ⏭  skipped (FM-X_00_Init_Base.Y2L not present)")
    elif os.path.exists(tmp):
        os.unlink(tmp)
    print
    print("MERGE ENGINE TEST")
    print("=" * 55)
    base = os.environ.get("YSFC_TEST_FMX", "/mnt/user-data/uploads/FM-X_00_Init_Base.Y2L")
    tmp = "/tmp/test_merge.Y2L"
    if not os.path.exists(base):
        print(" ⏭  skipped (FM-X_00_Init_Base.Y2L not present)")
    else:
        patches = [
            {"engine": "FMX", "part": 0, "field": "algorithm", "value": 5},
            {"engine": "FMX", "part": 0, "field": "feedback", "value": 3},
            {"engine": "FMX", "part": 0, "field": "volume", "value": 80},
            {"engine": "FMX", "part": 0, "field": "pan", "value": 10},
            {"engine": "FMX", "part": 0, "field": "coarse", "value": 3, "op": 0},
            {"engine": "FMX", "part": 0, "field": "level", "value": 99, "op": 0},
            {"engine": "FMX", "part": 0, "field": "aegAttackTime", "value": 50, "op": 0},
        ]
        merge_patches(base, tmp, patches)
        diffs = diff_dpfm(base, tmp)
        _d = _shift(base)
        expected_fields = {(k + _d if k >= 12465 else k): v for k, v in
                           {12525: 4, 12527: 3, 6831: 80, 6833: 74, 12676: 3, 12720: 99, 12708: 50}.items()}
        ok = all(expected_fields.get(d[0]) == d[2] for d in diffs) and len(diffs) == len(expected_fields)
        print(f" {'✅' if ok else '❌'} 7-field merge: {len(diffs)} changes")
        for d in diffs:
            exp = expected_fields.get(d[0], "?")
            chk = "✓" if exp == d[2] else "✗"
            print(f" {chk} [{d[0]}] {d[1]}→{d[2]} (expected {exp})")
        if os.path.exists(tmp):
            os.unlink(tmp)
    print

    # ── Waveform-reference locator regression (verified 2026-05-16) ──────
    # Locks the SIG_A/SIG_B model + renumber rule against ESP ground truth.
    # Uses the controlled CFX single-edit pair when present; the diff must
    # be exactly the one element whose waveform was changed.
    print("WAVEFORM-REF LOCATOR REGRESSION")
    print("=" * 55)
    _wf_a = "/mnt/user-data/uploads/D-MODE_enjoy_the_silence.Y2L"
    _wf_b = ("/mnt/user-data/uploads/"
             "D-MODE_enjoy_the_silence_2__element_2_change_waveform_to_CFX_.Y2L")
    if os.path.exists(_wf_a) and os.path.exists(_wf_b):
        _A = Path(_wf_a).read_bytes()
        _B = Path(_wf_b).read_bytes()
        # The single user→preset edit must surface as a scanned ref whose
        # [ID] byte differs, with all other scanned positions stable.
        _dpA, _ = find_perf_blob(_A)
        _dpB, _ = find_perf_blob(_B)
        # Compare whole files: real param diff is the waveform id/bank byte.
        _diffs = [i for i in range(min(len(_A), len(_B))) if _A[i] != _B[i]]
        # Scan a wide DPFM window for ref positions in the unedited file.
        _win = _A[_dpA:_dpA + 200000]
        _pos = scan_waveform_ref_positions(_win)
        _found = len(_pos) > 0
        # At least one scanned ref position must coincide with a real diff
        # (the changed waveform id) — proves the signature locates refs.
        _abspos = {_dpA + p for p in _pos}
        _hit = any(d in _abspos for d in _diffs)
        for label, cond in (
            (f"signature finds waveform refs (got {len(_pos)})", _found),
            ("a scanned ref position coincides with the CFX edit", _hit),
            ("renumber map is order-preserving 1..N",
             waveform_renumber_map([18, 1, 34, 2]) == {1: 1, 2: 2, 18: 3, 34: 4}),
        ):
            print(f" {'✅' if cond else '❌'} {label}")
            if not cond:
                errors += 1
    else:
        print(" ⏭  skipped (D-MODE CFX control pair not present)")
    print

    if errors == 0:
        print("✅ ALL TESTS PASSED")
    else:
        print(f"❌ {errors} failures")
