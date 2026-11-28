"""
YSFC Forge — Engine-Specific Enum Definitions

Engine-specifika dropdown-värden från MODX M / ESP Plugin UI.

Gäller M-generationen (ESP, MODX M, MONTAGE M).

Källa: ESP-gränssnittet. Element-filtertyperna följer Yamahas MODX M Data List 
(samma lista som FM-X-filtret). Ingen Yamaha-tillgång distribueras.
"""

# ──────────────────────────────────────────────────────────────────────
# AN-X ENGINE
# ──────────────────────────────────────────────────────────────────────

# AN-X OSC Waveform (oscillator data rel 0) ★★★★★
ANX_OSC_WAVEFORMS = {
    0: 'Saw1',
    1: 'Saw2',
    2: 'Square',
    3: 'Triangle',
    4: 'Sine',
}

# AN-X OSC Octave (oscillator data rel 2) ★★★★★
ANX_OSC_OCTAVES = {0: "64'", 1: "32'", 2: "16'", 3: "8'", 4: "4'", 5: "2'", 6: "1'"}

# AN-X Filter Types — samma lista för Filter 1 och 2 ★★★★★
ANX_FILTER_TYPES = {
    0:  'Thru',
    1:  'LPF24',
    2:  'LPF18',
    3:  'LPF12',
    4:  'LPF6',
    5:  'HPF24',
    6:  'HPF18',
    7:  'HPF12',
    8:  'HPF6',
    9:  'BPF12',
    10: 'BPF6',
}

# Alias för båda typer (samma lista)
ANX_FILTER_TYPE1 = ANX_FILTER_TYPES
ANX_FILTER_TYPE2 = ANX_FILTER_TYPES

# AN-X Filter Cutoff Key Follow ★★★★★
ANX_FILTER_CUTOFF_KEY_FOLLOW = {0: 'Off', 1: '1/3oct', 2: '1/2oct', 3: '2/3oct', 4: '1oct', 5: '2oct'}

# AN-X engine LFOs (Pitch, Filter, Amplitude, Oscillator och Modifier LFO) ★★★★★
ANX_ENGINE_LFO_WAVES = {0: 'Saw', 1: 'Square', 2: 'Triangle', 3: 'Sine', 4: 'Random'}

# AN-X OSC Reset, Unison, Noise/Oscillator Out Select ★★★★★
ANX_OSC_RESET = {0: 'Off', 1: 'Phase', 2: 'Tune', 3: 'Full'}
ANX_UNISON = {0: 'Off', 1: '2', 2: '4'}
ANX_OUT_SELECT = {0: 'Filter', 1: 'Amp'}

# Part LFO (Part Common, alla motorer) — 13 vågformer ★★★★★
PART_LFO_WAVES = {
    0:  'Triangle',
    1:  'Triangle+',
    2:  'Saw Up',
    3:  'Saw Down',
    4:  'Squ1/4',
    5:  'Squ1/3',
    6:  'Square',
    7:  'Squ2/3',
    8:  'Squ3/4',
    9:  'Trapezoid',
    10: 'S/H1',
    11: 'S/H2',
    12: 'User',
}
ANX_LFO_SHAPES = PART_LFO_WAVES   # Part LFO för en AN-X-part


# ──────────────────────────────────────────────────────────────────────
# AWM2 ENGINE
# ──────────────────────────────────────────────────────────────────────

# Filtertyp (AWM2 element rel 201 och FM-X filter) — Yamaha MODX M Data List;
# FM-X-värdena är uppmätta i ESP. 9, 18 och 20 används inte.
FILTER_TYPES_M = {
    0:  'LPF24D',
    1:  'LPF24A',
    2:  'LPF18',
    3:  'LPF18s',
    4:  'LPF12+HPF12',
    5:  'LPF6+HPF12',
    6:  'HPF24D',
    7:  'HPF12',
    8:  'BPF12D',
    10: 'BPFw',
    11: 'BPF6',
    12: 'BEF12',
    13: 'BEF6',
    14: 'DualLPF',
    15: 'DualHPF',
    16: 'DualBPF',
    17: 'DualBEF',
    19: 'LPF12+BPF6',
    21: 'Thru',
}
AWM2_FILTER_TYPES = FILTER_TYPES_M

# AWM2 Element LFO Wave (element rel 283) ★★★★★
AWM2_ELEMENT_LFO_WAVES = {
    0: 'Saw',
    1: 'Triangle',
    2: 'Square',
}

# AWM2 Part LFO Wave = Part LFO (Part Common)
AWM2_PART_LFO_WAVES = PART_LFO_WAVES

# AWM2 Element EQ Type (element rel 271) ★★★★★
AWM2_ELEMENT_EQ_TYPES = {0: '2-band', 1: 'P.EQ', 2: 'Boost6', 3: 'Boost12', 4: 'Boost18', 5: 'Thru'}

# AWM2 Element switch
AWM2_ELEMENT_SWITCH = {0: 'Off', 1: 'On'}


# ──────────────────────────────────────────────────────────────────────
# FM-X ENGINE
# ──────────────────────────────────────────────────────────────────────

# Antal FM-X algoritmer
FMX_ALGORITHM_COUNT = 88

# FM-X Algorithm-numrering (1-88)
FMX_ALGORITHMS = {i: f'Algorithm {i}' for i in range(1, 89)}

# FM-X filter (FM-X block rel 86) ★★★★★
FMX_FILTER_TYPES = FILTER_TYPES_M

# FM-X 2nd LFO Wave (FM-X block rel 44) ★★★★★
FMX_2ND_LFO_WAVES = {0: 'Triangle', 1: 'Saw Down', 2: 'Saw Up', 3: 'Square', 4: 'Sine', 5: 'S/H'}

# FM-X PEG Depth (FM-X block rel 40) ★★★★★
FMX_PEG_DEPTH = {0: '8 oct', 1: '2 oct', 2: '1 oct', 3: '0.5 oct'}

# FM-X OP Level Scaling Curve (operator rel 56/58) ★★★★★
FMX_LEVEL_SCALING_CURVES = {0: '-Linear', 1: '-Exp', 2: '+Exp', 3: '+Linear'}

# FM-X OP Spectral Form (operator rel 14) ★★★★★
FMX_SPECTRAL_FORM = {
    0: 'Sine',
    1: 'All 1',
    2: 'All 2',
    3: 'Odd 1',
    4: 'Odd 2',
    5: 'Res 1',
    6: 'Res 2',
}

# OP On/Off
FMX_OP_SWITCH = {0: 'Off', 1: 'On'}


# ──────────────────────────────────────────────────────────────────────
# DRUM ENGINE
# ──────────────────────────────────────────────────────────────────────

# Notera: Drum-engine har INTE "elements" som AWM2 (8 elements) eller
# AN-X (3 OSC). Istället har Drum 73 KEYS, en per MIDI-not (typiskt C0-C6).
# Varje key är en självständig "ljud-enhet" med sin egen wave + parametrar.
#
# Per-key parametrar inkluderar:
# - Wave (val från Waveform List)
# - Pitch, Pan, Volume
# - AEG (Attack/Decay/Sustain/Release)
# - Filter (Cutoff/Resonance)
# - Receive Note On/Off
# - Reverse On/Off
# - Velocity Limit
# - Drum Group (för "choke groups")
# 
# Drum-engine har därför INGA "element types" som behöver en enum-lista.

# Drum Key Receive Note On/Off
DRUM_KEY_RECEIVE_NOTE = {0: 'Off', 1: 'On'}

# Drum Key Reverse Playback
DRUM_KEY_REVERSE = {0: 'Off', 1: 'On'}

# Drum Key Switch (key on/off)
DRUM_KEY_SWITCH = {0: 'Off', 1: 'On'}


# ──────────────────────────────────────────────────────────────────────
# CONTROL ASSIGN (CA) ENUMS
# ──────────────────────────────────────────────────────────────────────

# CA Curve Type-mod (Preset eller User)
CA_CURVE_TYPE_MODE = {0: 'Preset', 1: 'User'}

# CA Curve Types — Preset: 20 alternativ ★★★★★
# Default: Standard
# Källa: ESP UI screenshot
CA_CURVE_PRESETS = {
    0:  'Standard',
    1:  'Sigmoid',
    2:  'Threshold',
    3:  'Bell',
    4:  'Dogleg',
    5:  'FM',
    6:  'AM',
    7:  'M',
    8:  'Discrete Saw',
    9:  'Smooth Saw',
    10: 'Triangle',
    11: 'Square',
    12: 'Trapezoid',
    13: 'Tilt Sine',
    14: 'Bounce',
    15: 'Resonance',
    16: 'Sequence',
    17: 'Hold',
    18: 'Harmonic',
    19: 'Steps',
}

# CA Curve Types — User: 32 alternativ ★★★★★
# Default-namn: "Init Curve N"
# Källa: ESP UI screenshot
CA_CURVE_USERS = {i: f'Init Curve {i+1}' for i in range(32)}

# CA Polarity
CA_POLARITY = {0: 'Uni', 1: 'Bi'}

# Backward-compat alias
CURVE_TYPES = CA_CURVE_PRESETS
POLARITY = CA_POLARITY


# ──────────────────────────────────────────────────────────────────────
# COMMON ENUMS (samma över alla engines)
# ──────────────────────────────────────────────────────────────────────

# On/Off (universal)
ON_OFF = {0: 'Off', 1: 'On'}

# MIDI Channel (för Tx Rx Ch)
MIDI_CHANNELS = {
    **{i: f'Ch {i+1}' for i in range(16)},
    127: 'Off',
}

# Receive Switch (alla per-part)
RECEIVE_SWITCH = {0: 'Off', 1: 'On'}

# Scene number
SCENE_NUMBERS = {i: f'Scene {i+1}' for i in range(8)}

# Pan (c64 encoding: 0=L64, 64=Center, 127=R63)
def encode_pan(ui_value):
    """UI -64 to +63 → byte 0-127."""
    return max(0, min(127, ui_value + 64))

def decode_pan(byte_value):
    """Byte 0-127 → UI -64 to +63."""
    return byte_value - 64

def pan_label(byte_value):
    """Returns UI label like 'L64', 'C', 'R63'."""
    ui = decode_pan(byte_value)
    if ui < 0: return f'L{-ui}'
    if ui > 0: return f'R{ui}'
    return 'C'


# EQ Type (Master EQ Low/High)
EQ_TYPE = {0: 'Shelf', 1: 'Peak'}

# Reverb/Variation/Master FX ON/OFF (default 1)
FX_ON_OFF = {0: 'Off', 1: 'On'}

# Side Chain
SIDE_CHAIN = {0: 'Off', 1: 'On'}

# Ribbon Controller Mode (Performance Common 33) ★★★★★
RIBBON_MODE = {0: 'Hold', 1: 'Reset'}

# Hardware Ribbon Slider Direction (abs 57)
SLIDER_DIRECTION = {0: 'Normal', 1: 'Reverse'}

# Ribbon Grid Mode (abs 216)
RIBBON_GRID_MODE = {
    0: 'Continuous',
    1: '5-step',
    2: '3-step',
}

# Ribbon Assign Mode (abs 30, 31)
RIBBON_ASSIGN_MODE = {0: 'Momentary', 1: 'Latch'}


# ──────────────────────────────────────────────────────────────────────
# AN-X MODIFIER (Wave Folder + Modifier Wave)
# ──────────────────────────────────────────────────────────────────────

# AN-X Wave Folder Type (modifier) ★★★★★
ANX_FOLDER_TYPES = {
    0: 'Soft',
    1: 'Hard',
}

# AN-X Modifier LFO Wave ★★★★★
ANX_MODIFIER_WAVES = {
    0: 'Saw',
    1: 'Square',
    2: 'Triangle',
    3: 'Sine',
    4: 'Random',
}


# Alias
AWM2_LFO_WAVES = AWM2_ELEMENT_LFO_WAVES


if __name__ == '__main__':
    print("Engine-specific enums:")
    print(f"  AN-X OSC Waveforms:        {len(ANX_OSC_WAVEFORMS)} ★★★★★")
    print(f"  AN-X Filter Types:         {len(ANX_FILTER_TYPES)} ★★★★★ (Type1=Type2)")
    print(f"  AN-X engine LFO Waves:     {len(ANX_ENGINE_LFO_WAVES)} ★★★★★")
    print(f"  Part LFO Waves:            {len(PART_LFO_WAVES)} ★★★★★")
    print(f"  AN-X Wave Folder Types:    {len(ANX_FOLDER_TYPES)} ★★★★★")
    print(f"  AN-X Modifier Waves:       {len(ANX_MODIFIER_WAVES)} ★★★★★")
    print(f"  AWM2/FM-X Filter Types:    {len(FILTER_TYPES_M)} ★★★★★")
    print(f"  AWM2 Element LFO Waves:    {len(AWM2_ELEMENT_LFO_WAVES)} ★★★★★")
    print(f"  AWM2 Part LFO Waves:       {len(AWM2_PART_LFO_WAVES)} ★★★★★")
    print(f"  FM-X Algorithms:           {len(FMX_ALGORITHMS)} ★★★★★")
    print(f"  FM-X Spectral Form:        {len(FMX_SPECTRAL_FORM)} ★★★★★")
    print(f"  CA Curve Presets:          {len(CA_CURVE_PRESETS)} ★★★★★")
    print(f"  CA Curve User:             {len(CA_CURVE_USERS)} ★★★★★")
    print(f"  Common: ON_OFF, MIDI_CHANNELS, EQ_TYPE, etc.")
