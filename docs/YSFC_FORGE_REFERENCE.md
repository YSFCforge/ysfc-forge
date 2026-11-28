# YSFC Forge — Compact Reference

Patch editor and reverse engineering project for the Yamaha MODX M / Montage M binary format (Y2L/Y2U).

**Hardware:** MODX M8 firmware 3.0, ESP Plugin v3.0<br>
**Source:** ESP binary-verified single-edit test files against Init Voice baselines (AWM2, AN-X, FM-X, Drum)<br>
**Data attribution:** Reference tables are derived from Yamaha's publicly published MODX M Data List (© Yamaha Corporation) for interoperability; the document itself is not redistributed. See the main [README](../README.md#data-attribution).

---

## Status

| Area | Fields verified in ESP | Notes |
|---|---:|---|
| Performance Common | 112 | encodings of 80 fields rest on two points |
| Part Common (all engines) | 226 | identical for AWM2, FM-X, AN-X and Drum |
| AN-X engine | 203 | pre-OSC, 3 oscillators, 2 filters, modifier |
| FM-X engine | 332 | pre-OP, filter/FEG, 8 operators |
| AWM2 element (× 8…128) | 123 | 39 flags per element; status A/R/S per field |
| Drum key (× 73) | 28 | key k = MIDI note 23 + k |
| Engine pool | structure | block sizes, magic values, link markers, blob end |

Measured with Yamaha's Expanded Softsynth Plugin (ESP) in DawDreamer; full tables in [`ESP_ENGINE_REFERENCE.md`](ESP_ENGINE_REFERENCE.md). Multi/GM 16-part files use the same multi-part architecture (Performance Common + 16 × Part Common stride 5765 + engine pool with 15 AWM2 + 1 Drum on Part 10).

---

## Current format support model

YSFC Forge currently treats the supported Yamaha file families as separate but related layouts:

| Family | Typical versions | File extensions | Current role in YSFC Forge |
|---|---|---|---|
| MODX M / MONTAGE M long layout | `5.1.x` / modern `.Y2L`/`.Y2U` exports | `.Y2L`, `.Y2U` | Primary native export target |
| MONTAGE M short layout | `4.1.x` / `.X2L`-style library layout | often seen as `.Y2L` or `.X2L` depending on source | Experimental Performance import; converted to the long Y2L layout for export |
| Legacy MONTAGE | `4.0.x` | `.X7L`, `.X7U` | Experimental Performance import/conversion |
| Legacy MODX / MODX+ | `5.0.x` | `.X8L`, `.X8U` | Experimental Performance import/conversion |

The Library Builder's current goal is to export selected Performances and required dependencies. It does not attempt to clone full library state. Live Sets, Patterns, Favorites and some device-side library metadata are intentionally outside the current export scope.

### Current Library Builder conversion scope

| Source type | Engines | Dependencies | Notes |
|---|---|---|---|
| Native long `.Y2L`/`.Y2U` | AWM2, FM-X, AN-X, Drum | Selective waveforms, samples, arpeggios | Primary supported path |
| Legacy `.X7L`/`.X8L` | AWM2, FM-X, Drum | Selective waveforms, samples, arpeggios | Converted to modern Y2L DPFM layout; classic AN-X is not expected in normal X7L/X8L sources |
| MONTAGE M short-layout `.X2L`-style files | AWM2, FM-X, AN-X, Drum | Performance export; dependencies are handled when referenced through supported sections | Short common/part/engine regions are expanded to the long Y2L layout |

AN-X is fully supported in the Y2L/Y2U target format. AN-X is not expected to occur in original legacy MONTAGE/MODX `.X7L`/`.X8L` libraries; if a classic source exposes an unknown part type, it should be treated as an unknown classic engine rather than assumed to be a valid classic AN-X source.


## Performance ↔ Waveform linkage & selective export

A performance references a USER waveform via fixed DPFM-blob byte structures:
`SIG_A` = `00 00 00 28 01 XX YY 00 [ID] 00 01 00 01`, `SIG_B` =
`01 00 00 00 01 00 0C 00 [ID] 00 40`. The byte after `0x28` is the bank
(`01`=user → `[ID]` indexes the EWFM/EWIM catalog; `00`=preset, ignored).
Catalog ID = `recPayload[10:12]` (BE u16).

**Renumber rule:** sort distinct referenced old IDs → assign `1..N` (1-based).
Patch every `[ID]` byte old→new in kept blobs; write new IDs into rebuilt
EWFM/EWIM. Pure renumber touches only the `[ID]` byte. Arpeggio refs sit
after a `80 00` pitch run + optional `00` pad as `([ARP_ID] 2f)` pairs
(id<21, may repeat ≤4×); renumber is identical but **0-based**
(sort distinct referenced arp ids → `0..N-1`). EARP/DARP are rebuilt
selectively; blob arp `[ID]` bytes repointed old→new.

**Sizing.** Y2L dependency sections, the DPFM performance pool and the EPFM
performance index are all sized exactly to payload (MODX rejects any
size-field/data slack): uniform 8-byte-per-blob framing,
`exactSize = Σ(8 + payload) − 4 + 8`. Container uses ESP's exact 12-chunk
layout (`EPFM EWFM EARP ESYS EFVT EWIM DPFM DWFM DARP DSYS DFVT DWIM`);
`u32@0x20` = chunk-count·8. `u32@0x3c` is a per-file build stamp, also
embedded as u16 before every EPFM/EWFM/EARP name (synthetic header `0x3c`
= source `0x3c`); EPFM rec byte[11] = compact dest slot index. DWFM blob
offset `60 + 64·k` is a 4-byte LE sample index = `base + i` (base = first
blob sub-entry's orig 4B LE value, i per sub-entry over all blobs).
A valid library file has a fixed directory region: entries from `0x40`,
FF-pad, `0x00` separator @`0x190`, first chunk @`0x191`.

Helpers: `scanWaveformRefPositions`, `scanArpRefPositions`,
`renumberPerfBlob`, `setRecPayloadId`. The export path renumbers blobs +
catalogs; a conservative copy-all fallback is preserved for untrusted
resolution. Per-performance W/S/Arp UI chips are gated by the same scanners.


## File structure (Y2L container)

### File header (64 bytes, binary-verified — see Appendix A.3 in YSFC_FORGE_FULL_CONTEXT.md)

| Offset | Hex | Size | Field | Notes |
|---:|---:|---:|---|---|
| 0 | 0x00 | 16 | Magic + null-pad | `YAMAHA-YSFC\x00\x00\x00\x00\x00` |
| 16 | 0x10 | 16 | Version + null-pad | `5.1.2` (Montage M / MODX M); `5.0.1` (MODX); `4.0.5` (Montage) |
| 32 | 0x20 | 4 | Catalogue size | `u32 BE` = block_count × 8; catalogue starts at 0x40 |
| 36 | 0x24 | 12 | Reserved | all `0xFF` |
| 48 | 0x30 | 4 | Library-info length | `u32 BE`; 241 b (Montage M / MODX M), 81 b (classic) |
| 52 | 0x34 | 8 | Reserved | all `0xFF` |
| 60 | 0x3C | 4 | Save counter | `u32 BE`; monotonically increasing — **not** Unix timestamp |

### EPFM Entry record payload (binary-verified)

| Rel | Size | Field | Notes |
|---:|---:|---|---|
| 0 | 4 | Blob size | `u32 BE` — DPFM blob size |
| 4 | 4 | DPFM offset | `u32 BE` — offset within DPFM payload |
| 9 | 1 | Constant | `0x40` (MODX validates) |
| 11 | 1 | Dest slot | compact sequential index (0, 1, 2, …) |
| 15 | 1 | Engine bits | `0x01`=AWM2/Drum, `0x02`=FM-X, `0x04`=AN-X; OR-combined |
| 16 | 1 | Source flag | `0x00`=ESP Plugin, `0x02`=MODX hardware |
| 27 | var | Name string | `"{idx}:{short_name}:{display_name}\0"` NUL-terminated ASCII |

Name string format: `"{slot_index}:{short_name}:{display_name}\0"`. The **third field** is the actual display name shown in MODX/ESP Plugin (matches `blob[4:]`). The second field is a short/category label. Example: `"0:Italian XL:Italian Grand XL\0"`.


**Format note:** Native long-layout DPFM uses `blob[6700]` as the common engine byte. MONTAGE M short-layout DPFM uses the corresponding common engine byte at `blob[6688]` before conversion. Legacy X7L/X8L DPFM is parsed as classic DataBlock-framed performance data and then rebuilt as modern Y2L. When reading unknown files, prefer EPFM engine-bit metadata when available and validate it against the detected DPFM layout.

```
YAMAHA-YSFC header
├── EPFM  Performance index
├── DPFM  Performance data
├── ELST  Live Set index
├── DLST  Live Set data
├── ESYS  System index
├── DSYS  System data
├── EFVT  Favorite index
└── DFVT  Favorite data
```

**File offset → blob offset:** `blob = file_offset − start of the DPFM Data payload` (691 in a file with one performance).

---

## Part Common (5765 bytes per part, all engines)

Part N starts at blob `6701 + (N-1)*5765`; the layout is **identical for AWM2, FM-X, AN-X and Drum** (measured in ESP for all four engines). Selected fields below; the complete table (226 parameters with encodings) is in [`ESP_ENGINE_REFERENCE.md`](ESP_ENGINE_REFERENCE.md) §5.

| Abs (part 1) | Rel | B | Parameter | Display | Encoding |
|---:|---|---|---|---|---|
| 6732 | 31 | 1 | Keyboard Control Switch | OFF … ON | 0=OFF, 1=ON |
| 6733 | 32 | 1 | Mute Switch | OFF … ON | 0=OFF, 1=ON |
| 6734 | 33 | 1 | Insertion FX A Switch | OFF … ON | 0=OFF, 1=ON |
| 6735 | 34 | 1 | Insertion FX B Switch | OFF … ON | 0=OFF, 1=ON |
| 6736 | 35 | 1 | Element Pan Switch | OFF … ON | 0=OFF, 1=ON |
| 6737 | 36 | 1 | Motion Seq Part Switch | OFF … ON | 0=OFF, 1=ON |
| 6738 | 37 | 1 | Key Assign Mode | Single … Multi | 0=Single, 1=Multi |
| 6770 | 69 | 1 | LFO Tempo Sync | OFF … ON | 0=OFF, 1=ON |
| 6771 | 70 | 1 | LFO Loop Switch | Loop on … Loop off | 0=Loop on, 1=Loop off |
| 6831 | 130 | 1 | Volume | 0 … 127 | raw = v |
| 6833 | 132 | 1 | Pan | L63 … R63 | raw = v +64 |
| 6835 | 134 | 1 | Reverb Send | 0 … 127 | raw = v |
| 6837 | 136 | 1 | Variation Send | 0 … 127 | raw = v |
| 6839 | 138 | 1 | Dry Level | 0 … 127 | raw = v |
| 6841 | 140 | 1 | Envelope Follower Gain | -24.0dB … 24.0dB | raw = 2·v +64 |
| 6843 | 142 | 1 | Envelope Follower Attack | 1ms … 40ms | table |
| 6845 | 144 | 1 | Envelope Follower Release | 10ms … 680ms | table |
| 6849 | 148 | 1 | AEG Attack Time | -64 … +63 | raw = v +64 |
| 6851 | 150 | 1 | AEG Decay Time | -64 … +63 | raw = v +64 |
| 6853 | 152 | 1 | AEG Sustain Level | -64 … +63 | raw = v +64 |
| 6855 | 154 | 1 | AEG Release Time | -64 … +63 | raw = v +64 |
| 6857 | 156 | 1 | FEG Attack Time | -64 … +63 | raw = v +64 |
| 6859 | 158 | 1 | FEG Decay Time | -64 … +63 | raw = v +64 |
| 6861 | 160 | 1 | FEG Sustain Level | -64 … +63 | raw = v +64 |
| 6863 | 162 | 1 | FEG Release Time | -64 … +63 | raw = v +64 |
| 6865 | 164 | 1 | FEG Depth | -64 … +63 | raw = v +64 |
| 6867 | 166 | 1 | Filter Cutoff Frequency | -64 … +63 | raw = v +64 |
| 6869 | 168 | 1 | Filter Resonance/Width | -64 … +63 | raw = v +64 |
| 6917 | 216 | 1 | Detune | -12.8Hz … +12.7Hz | raw = 10·v +128 |
| 6919 | 218 | 1 | Note Shift | -48 … +48 | raw = v +64 |
| 6931 | 230 | 1 | Legato Slope | 0 … 7 | 0=0, 1=1, 2=2, 3=3, 4=4, 5=5, 6=6, 7=7 |
| 6953 | 252 | 1 | 2-band EQ 1 Type | Thru … Peak/Dip | 0=Thru, 1=LPF, 2=HPF, 3=Low Shelf, 4=Hi Shelf, 5=Peak/Dip |
| 6971 | 270 | 1 | Insertion-A Side Chain Part | Part 1 … Off | enum 0=Part 1 … 127=Off |
| 7199 | 498 | 1 | LFO Phase | 0° … 270° | 0=0°, 1=90°, 2=120°, 3=180°, 4=240°, 5=270° |
| 7201 | 500 | 1 | LFO Wave | Triangle … User | enum 0=Triangle … 12=User |
| 7203 | 502 | 1 | LFO Speed | 0 … 63 | raw = v |
| 7215 | 514 | 1 | LFO Key On Reset | Off … 1st-On | 0=Off, 1=Each-On, 2=1st-On |

Other Part Common fields used by the tools (not ESP parameters): mono/poly rel +38, part portamento switch rel +39, element count rel +200, pitch bend range rel +212/+214, portamento time/mode rel +220/+222, Part After Touch rel +600.

**Link markers** rel +5763/+5764: parts 1…P−1 hold `(1, engine code of the next part)`; the last part holds `(magic of part 1's engine, 0)`.

---

## Engine pool

```
6695                    P = number of parts (1–16)
S = 6701 + P*5765 - 6   first engine block
block N                 S + Σ size(block 1 … N-1)
ESP rel 0 of block N    block start + 5
```

| Engine | Code | Magic (u32 BE at block start + 1) | Block size |
|---|---:|---:|---:|
| AWM2 | 0 | Element Count 1–128 | 4 + 313·n (8 → 2508) |
| Drum | 1 | 73 | 4968 |
| FM-X | 2 | 82 | 1148 |
| AN-X | 3 | 110 | 689 |

A Y2L blob ends with one `00` after the last block (13150 bytes for one AN-X part). An ESP state adds padding to a 4-byte boundary and `00 00 00 00 01 00 00 00`. Every block is a chain of u32-length-prefixed sub-blocks; every oscillator, filter, operator and element starts with 39 on/off flags (default 1). Never change a length field; write the high byte of 2-byte element/key fields as 0 except waveform, cutoff and HPF. Details: [`ESP_ENGINE_REFERENCE.md`](ESP_ENGINE_REFERENCE.md) §2–3, §10.

Abs values below are for part 1 of a one-part performance (ESP rel 0 = 12465). For other parts use `esp_layout.field_offset()` in `serializer/esp_layout.py`.

---

## AWM2 Engine

Element n data = block start + 9 + (n−1)·313 (element 1 = **12469**). Sub-block 1 (rel 0–42) holds u8 switches and the 39 flags; sub-blocks 2–5 hold u16 LE fields. Status: **A** = audible effect confirmed in ESP, **R** = range confirmed, **S** = offset known without audible confirmation.

| Rel | B | Field | Encoding / range | Status |
|---:|---|---|---|---|
| 0 | 1 | Element Switch | 0/1 | A |
| 1 | 1 | Key On Delay Tempo Sync | 0/1 | A |
| 2 | 1 | Half Damper Switch | 0/1 | S |
| 6 | 1 | Extended LFO Switch | 0/1 | S |
| 49 | 2 | Element Group | 0–7 | R |
| 51 | 2 | Waveform Number | u16, high byte 0–29 | A |
| 59 | 2 | Pan | raw = v + 64 | A |
| 61 | 2 | Random Pan | 0–127 | S |
| 63 | 2 | Alternate Pan | raw = v + 64 | A |
| 65 | 2 | Scaling Pan | raw = v + 64 | A |
| 67 | 2 | XA Control | 0–7 | A |
| 69 | 2 | Note Limit Low | note 0–127 | A |
| 71 | 2 | Note Limit High | note 0–127 | A |
| 73 | 2 | Velocity Limit Low | 1–127 | A |
| 75 | 2 | Velocity Limit High | 1–127 | A |
| 77 | 2 | Velocity Cross Fade | 0–127 | S |
| 79 | 2 | Key On Delay Time Length | 0–127 | A |
| 81 | 2 | Element Connect | 0 Thru, 1 InsA, 2 InsB | R |
| 85 | 2 | Key On Delay Note Length | 5–21 | R |
| 91 | 2 | Element Level | 0–127 | A |
| 93 | 2 | Level Velocity Sensitivity | raw = v + 64 | A |
| 95 | 2 | AEG Offset |  | S |
| 97 | 2 | Level Velocity Curve | 0–4 | R |
| 99 | 2 | AEG Attack Time | 0–127 | A |
| 101 | 2 | AEG Decay 1 Time | 0–127 | A |
| 103 | 2 | AEG Decay 2 Time | 0–127 | A |
| 105 | 2 | AEG Half Damper Time | 0–127 | S |
| 107 | 2 | AEG Release Time | 0–127 | A |
| 109 | 2 | AEG Initial Level | 0–127 | A |
| 111 | 2 | AEG Attack Level | 0–127 | A |
| 113 | 2 | AEG Decay 1 Level | 0–127 | A |
| 115 | 2 | AEG Decay 2 Level | 0–127 | A |
| 117 | 2 | AEG Time Velocity Segment | 0–4 | R |
| 119 | 2 | AEG Time Velocity Sensitivity | raw = v + 64 | A |
| 121 | 2 | AEG Time Key Follow | raw = v + 64 | A |
| 123 | 2 | Amp Scaling Center Key | note | S |
| 125 | 2 | Amp Scaling Break Point 1 | note | S |
| 127 | 2 | Amp Scaling Break Point 2 | note | A |
| 129 | 2 | Amp Scaling Break Point 3 | note | S |
| 131 | 2 | Amp Scaling Break Point 4 | note | S |
| 133 | 2 | Amp Scaling Offset 1 | raw = v + 128 | S |
| 135 | 2 | Amp Scaling Offset 2 | raw = v + 128 | S |
| 137 | 2 | Amp Scaling Offset 3 | raw = v + 128 | A |
| 139 | 2 | Amp Scaling Offset 4 | raw = v + 128 | A |
| 141 | 2 | Level Key Follow | raw = v + 64 | A |
| 143 | 2 | AEG Release Adjustment | raw = v + 64 | S |
| 149 | 2 | Coarse Tune | raw = v + 64, 16–112 (±48) | A |
| 151 | 2 | Fine Tune | raw = v + 64 | A |
| 153 | 2 | Pitch Velocity Sensitivity | raw = v + 64 | A |
| 155 | 2 | Random Pitch Depth | 0–127 | A |
| 157 | 2 | Pitch Key Follow | raw 64 = 0 % | A |
| 159 | 2 | Pitch Key Follow Center Key | note | S |
| 161 | 2 | Fine Scaling Sensitivity | raw = v + 64 | S |
| 163 | 2 | PEG Hold Time | 0–127 | A |
| 165 | 2 | PEG Attack Time | 0–127 | A |
| 167 | 2 | PEG Decay 1 Time | 0–127 | A |
| 169 | 2 | PEG Decay 2 Time | 0–127 | A |
| 171 | 2 | PEG Release Time | 0–127 | S |
| 173 | 2 | PEG Hold Level | raw = v + 128 | S |
| 175 | 2 | PEG Attack Level | raw = v + 128 | A |
| 177 | 2 | PEG Decay 1 Level | raw = v + 128 | A |
| 179 | 2 | PEG Decay 2 Level | raw = v + 128 | A |
| 181 | 2 | PEG Release Level | raw = v + 128 | S |
| 183 | 2 | PEG Depth | raw = v + 64 | A |
| 185 | 2 | PEG Time Velocity Segment | 0–4 | R |
| 187 | 2 | PEG Time Velocity Sensitivity | raw = v + 64 | A |
| 189 | 2 | PEG Depth Velocity Sensitivity | raw = v + 64 | A |
| 191 | 2 | PEG Depth Velocity Curve | 0–4 | A |
| 193 | 2 | PEG Time Key Follow | raw = v + 64 | A |
| 195 | 2 | (unnamed field) | ESP saves ≥ 124 | S |
| 201 | 2 | Filter Type | enum as FM-X Filter Type (0 LPF24D … 21 Thru) | A |
| 203 | 2 | Filter Cutoff | u16 0–1023 (high byte 0–3) | A |
| 205 | 2 | Filter Cutoff Velocity Sensitivity | raw = v + 64 | A |
| 207 | 2 | Filter Resonance | 0–127 | A |
| 209 | 2 | Filter Resonance Velocity Sensitivity | raw = v + 64 | A |
| 211 | 2 | HPF Cutoff | u16 0–1023 (high byte 0–3) | A |
| 213 | 2 | Filter Distance | raw = v + 128 | S |
| 215 | 2 | Filter Gain | u16, 0.375 dB/step, 230 ≈ 0 dB | A |
| 217 | 2 | FEG Hold Time | 0–127 | A |
| 219 | 2 | FEG Attack Time | 0–127 | A |
| 221 | 2 | FEG Decay 1 Time | 0–127 | S |
| 223 | 2 | FEG Decay 2 Time | 0–127 | A |
| 225 | 2 | FEG Release Time | 0–127 | S |
| 227 | 2 | FEG Hold Level | raw = v + 128 | S |
| 229 | 2 | FEG Attack Level | raw = v + 128 | A |
| 231 | 2 | FEG Decay 1 Level | raw = v + 128 | A |
| 233 | 2 | FEG Decay 2 Level | raw = v + 128 | A |
| 235 | 2 | FEG Release Level | raw = v + 128 | S |
| 237 | 2 | FEG Depth | raw = v + 64 | A |
| 239 | 2 | FEG Time Velocity Segment | 0–4 | R |
| 241 | 2 | FEG Time Velocity Sensitivity | raw = v + 64 | A |
| 243 | 2 | FEG Depth Velocity Sensitivity | raw = v + 64 | A |
| 245 | 2 | FEG Depth Velocity Curve | 0–4 | R |
| 247 | 2 | FEG Time Key Follow | raw = v + 64 | A |
| 249 | 2 | Filter Scaling Center Key | note | S |
| 251 | 2 | Filter Scaling Break Point 1 | note | S |
| 253 | 2 | Filter Scaling Break Point 2 | note | A |
| 255 | 2 | Filter Scaling Break Point 3 | note | S |
| 257 | 2 | Filter Scaling Break Point 4 | note | S |
| 259 | 2 | Filter Scaling Cutoff Offset 1 | raw = v + 128 | S |
| 261 | 2 | Filter Scaling Cutoff Offset 2 | raw = v + 128 | S |
| 263 | 2 | Filter Scaling Cutoff Offset 3 | raw = v + 128 | A |
| 265 | 2 | Filter Scaling Cutoff Offset 4 | raw = v + 128 | A |
| 267 | 2 | Filter Cutoff Key Follow |  | A |
| 269 | 2 | HPF Cutoff Key Follow | raw = v + 64 | A |
| 271 | 2 | Element EQ Type | 0–5 | A |
| 273 | 2 | Element EQ Q | 0–31 | R |
| 275 | 2 | Element EQ Low Frequency |  | A |
| 277 | 2 | Element EQ Low Gain | 32–96 (±12 dB, 2.667 raw/dB) | A |
| 279 | 2 | Element EQ High Frequency | 131–241 | A |
| 281 | 2 | Element EQ High Gain | 32–96 (±12 dB, 2.667 raw/dB) | A |
| 283 | 2 | Element LFO Wave | 0 Saw, 1 Triangle, 2 Square | A |
| 285 | 2 | Element LFO Key On Reset | 0/1 | S |
| 287 | 2 | Element LFO Delay | 0–127 | A |
| 289 | 2 | Element LFO Speed (normal) | 0–63 | S |
| 291 | 2 | Element LFO Amp Mod Depth | 0–127 | A |
| 293 | 2 | Element LFO Pitch Mod Depth | 0–127 | A |
| 295 | 2 | Element LFO Filter Mod Depth | 0–127 | A |
| 297 | 2 | Element LFO Fade In Time | 0–127 | A |
| 299 | 2 | Element LFO Phase Offset | 0–5 | R |
| 301 | 2 | Element LFO Destination 1 Depth Ratio | 0–127 | S |
| 303 | 2 | Element LFO Destination 2 Depth Ratio | 0–127 | S |
| 305 | 2 | Element LFO Destination 3 Depth Ratio | 0–127 | S |
| 307 | 2 | Element LFO Speed (extended) | 0–127 | A |

Filter Type uses the FM-X filter list (0 LPF24D … 21 Thru; `ysfc_enums.FILTER_TYPES_M`). XA Control: 0 Normal, 1 Legato, 2 Key Off, 3 Cycle, 4 Random, 5 A.SW Off, 6 A.SW1 On, 7 A.SW2 On.

---

## FM-X Engine

ESP rel 0 = 12465. Operator n data = ESP rel 207 + (n−1)·123 (OP1 = **12672**). Coarse/Fine are at operator rel 4/6.

### Pre-operator area, filter and FEG

| Abs (part 1) | Rel | B | Parameter | Display | Encoding |
|---:|---|---|---|---|---|
| 12465 | 0 | 1 | Random Pan Depth | 0 … 127 | raw = v |
| 12467 | 2 | 1 | Alternate Pan Depth | L64 … R63 | raw = v +64 |
| 12469 | 4 | 1 | Scaling Pan Depth | -64 … +63 | raw = v +64 |
| 12471 | 6 | 1 | Key On Delay Time Length | 0 … 127 | raw = v |
| 12473 | 8 | 1 | Key On Delay Tempo Sync Switch | OFF … ON | 0=OFF, 1=ON |
| 12475 | 10 | 1 | Key On Delay Note Length | 1/16 … 1/4 x 8 | enum 5=1/16 … 21=1/4 x 8 |
| 12477 | 12 | 1 | Pitch Velocity Sensitivity | -64 … +63 | raw = v +64 |
| 12479 | 14 | 1 | Random Pitch Depth | 0 … 127 | raw = v |
| 12481 | 16 | 1 | Pitch Key Follow Sensitivity | -200% … +200% | table |
| 12483 | 18 | 1 | Pitch Key Follow Sensitivity Center Note | C -2 … G  8 | enum 0=C -2 … 127=G  8 |
| 12485 | 20 | 1 | PEG Initial Level | -50 … +50 | raw = v +50 |
| 12487 | 22 | 1 | PEG Attack Level | -50 … +50 | raw = v +50 |
| 12489 | 24 | 1 | PEG Decay 1 Level | -50 … +50 | raw = v +50 |
| 12491 | 26 | 1 | PEG Decay 2 Level | -50 … +50 | raw = v +50 |
| 12493 | 28 | 1 | PEG Release Level | -50 … +50 | raw = v +50 |
| 12495 | 30 | 1 | PEG Attack Time | 0 … 99 | raw = v |
| 12497 | 32 | 1 | PEG Decay 1 Time | 0 … 99 | raw = v |
| 12499 | 34 | 1 | PEG Decay 2 Time | 0 … 99 | raw = v |
| 12501 | 36 | 1 | PEG Release Time | 0 … 99 | raw = v |
| 12503 | 38 | 1 | PEG Depth Vel Sensitivity | 0 … 7 | 0=0, 1=1, 2=2, 3=3, 4=4, 5=5, 6=6, 7=7 |
| 12505 | 40 | 1 | PEG Depth | 8 oct … 0.5 oct | 0=8 oct, 1=2 oct, 2=1 oct, 3=0.5 oct |
| 12507 | 42 | 1 | PEG Time Key Follow | 0 … 7 | 0=0, 1=1, 2=2, 3=3, 4=4, 5=5, 6=6, 7=7 |
| 12509 | 44 | 1 | 2nd LFO Wave | Triangle … S/H | 0=Triangle, 1=Saw Down, 2=Saw Up, 3=Square, 4=Sine, 5=S/H |
| 12511 | 46 | 1 | 2nd LFO Speed | 0 … 99 | raw = v |
| 12513 | 48 | 1 | 2nd LFO Phase | 0° … 270° | 0=0°, 1=90°, 2=180°, 3=270° |
| 12515 | 50 | 1 | 2nd LFO Delay Time | 0 … 99 | raw = v |
| 12517 | 52 | 1 | 2nd LFO Key On Reset | OFF … ON | 0=OFF, 1=ON |
| 12519 | 54 | 1 | 2nd LFO Pitch Mod Depth | 0 … 99 | raw = v |
| 12521 | 56 | 1 | 2nd LFO Amp Mod Depth | 0 … 99 | raw = v |
| 12523 | 58 | 1 | 2nd LFO Filter Mod Depth | 0 … 99 | raw = v |
| 12525 | 60 | 1 | Algorithm Number | 1 … 88 | raw = v -1 |
| 12527 | 62 | 1 | Feedback Level | 0 … 7 | 0=0, 1=1, 2=2, 3=3, 4=4, 5=5, 6=6, 7=7 |
| 12529 | 64 | 1 | LFO Speed Range | Normal … Extended | 0=Normal, 1=Extended |
| 12531 | 66 | 2 | LFO Extended Speed | 0 … 415 | raw = v |
| 12533 | 68 | 1 | FM Depth | -99 … +99 | raw = v +128 |
| 12535 | 70 | 1 | FM Harmonics | -99 … +99 | raw = v +128 |
| 12537 | 72 | 1 | FM Attack | -99 … +99 | raw = v +128 |
| 12539 | 74 | 1 | FM Decay | -99 … +99 | raw = v +128 |
| 12541 | 76 | 1 | FM Sustain | -99 … +99 | raw = v +128 |
| 12543 | 78 | 1 | FM Release | -99 … +99 | raw = v +128 |
| 12545 | 80 | 1 | FM Texture | -99 … +99 | raw = v +128 |
| 12551 | 86 | 1 | Filter Type | LPF24D … Thru | enum 0=LPF24D … 21=Thru |
| 12553 | 88 | 2 | Filter Cutoff Frequency | 0 … 1023 | raw = v |
| 12555 | 90 | 1 | Filter Cutoff Vel Sensitivity | -64 … +63 | raw = v +64 |
| 12557 | 92 | 1 | Filter Resonance/Width | 0 … 127 | raw = v |
| 12559 | 94 | 1 | Resonance Vel Sensitivity | -64 … +63 | raw = v +64 |
| 12561 | 96 | 2 | HPF Cutoff Frequency | 0 … 1023 | raw = v |
| 12563 | 98 | 1 | Distance | -128 … +127 | raw = v +128 |
| 12565 | 100 | 1 | Filter Gain | 0 … 255 | raw = v |
| 12567 | 102 | 1 | FEG Hold Time | 0 … 127 | raw = v |
| 12569 | 104 | 1 | FEG Attack Time | 0 … 127 | raw = v |
| 12571 | 106 | 1 | FEG Decay 1 Time | 0 … 127 | raw = v |
| 12573 | 108 | 1 | FEG Decay 2 Time | 0 … 127 | raw = v |
| 12575 | 110 | 1 | FEG Release Time | 0 … 127 | raw = v |
| 12577 | 112 | 1 | FEG Hold Level | -128 … +127 | raw = v +128 |
| 12579 | 114 | 1 | FEG Attack Level | -128 … +127 | raw = v +128 |
| 12581 | 116 | 1 | FEG Decay 1 Level | -128 … +127 | raw = v +128 |
| 12583 | 118 | 1 | FEG Decay 2 Level | -128 … +127 | raw = v +128 |
| 12585 | 120 | 1 | FEG Release Level | -128 … +127 | raw = v +128 |
| 12587 | 122 | 1 | FEG Depth | -64 … +63 | raw = v +64 |
| 12589 | 124 | 1 | FEG Time Velocity Sensitivity Segment | Attack … All | 0=Attack, 1=Atk+Dcy, 2=Decay, 3=Atk+Rls, 4=All |
| 12591 | 126 | 1 | FEG Time Vel Sensitivity | -64 … +63 | raw = v +64 |
| 12593 | 128 | 1 | FEG Depth Vel Sensitivity | -64 … +63 | raw = v +64 |
| 12595 | 130 | 1 | FEG Depth / Vel Curve | 0 … 4 | 0=0, 1=1, 2=2, 3=3, 4=4 |
| 12597 | 132 | 1 | FEG Time Key Follow | -64 … +63 | raw = v +64 |
| 12599 | 134 | 1 | FEG Time Key Follow Sensitivity Center Note | C -2 … G  8 | enum 0=C -2 … 127=G  8 |
| 12601 | 136 | 1 | Filter Cutoff Key Follow | -200% … +200% | table |
| 12619 | 154 | 1 | HPF Cutoff Key Follow | -200% … +200% | table |

### Operator (OP1; OPn = + 123·(n−1))

| Abs (part 1) | Rel | B | Parameter | Display | Encoding |
|---:|---|---|---|---|---|
| 12672 | 0 | 1 | Oscillator Key On Reset | OFF … ON | 0=OFF, 1=ON |
| 12674 | 2 | 1 | Oscillator Frequency Mode | Ratio … Fixed | 0=Ratio, 1=Fixed |
| 12680 | 8 | 1 | Detune | -15 … +15 | raw = v +15 |
| 12682 | 10 | 1 | Pitch Key Follow Sensitivity | 0 … 99 | raw = v |
| 12684 | 12 | 1 | Pitch Velocity Sensitivity | -7 … +7 | raw = v +7 |
| 12686 | 14 | 1 | Spectral Form | Sine … Res 2 | 0=Sine, 1=All 1, 2=All 2, 3=Odd 1, 4=Odd 2, 5=Res 1, 6=Res 2 |
| 12688 | 16 | 1 | Spectral Skirt | 0 … 7 | 0=0, 1=1, 2=2, 3=3, 4=4, 5=5, 6=6, 7=7 |
| 12690 | 18 | 1 | Spectral Resonance | 0 … 99 | raw = v |
| 12692 | 20 | 1 | PEG Initial Level | -50 … +50 | raw = v +50 |
| 12694 | 22 | 1 | PEG Attack Level | -50 … +50 | raw = v +50 |
| 12696 | 24 | 1 | PEG Attack Time | 0 … 99 | raw = v |
| 12698 | 26 | 1 | PEG Decay Time | 0 … 99 | raw = v |
| 12700 | 28 | 1 | AEG Attack Level | 0 … 99 | raw = v |
| 12702 | 30 | 1 | AEG Decay 1 Level | 0 … 99 | raw = v |
| 12704 | 32 | 1 | AEG Decay 2 Level | 0 … 99 | raw = v |
| 12706 | 34 | 1 | AEG Release(Hold) Level | 0 … 99 | raw = v |
| 12708 | 36 | 1 | AEG Attack Time | 0 … 99 | raw = v |
| 12710 | 38 | 1 | AEG Decay 1 Time | 0 … 99 | raw = v |
| 12712 | 40 | 1 | AEG Decay 2 Time | 0 … 99 | raw = v |
| 12714 | 42 | 1 | AEG Release Time | 0 … 99 | raw = v |
| 12716 | 44 | 1 | AEG Hold Time | 0 … 99 | raw = v |
| 12718 | 46 | 1 | AEG Time Key Follow | 0 … 7 | 0=0, 1=1, 2=2, 3=3, 4=4, 5=5, 6=6, 7=7 |
| 12720 | 48 | 1 | Operator Level | 0 … 99 | raw = v |
| 12722 | 50 | 1 | Level Scaling Break Point | A -1 … C  8 | enum 0=A -1 … 99=C  8 |
| 12724 | 52 | 1 | Level Scaling Low Depth | 0 … 99 | raw = v |
| 12726 | 54 | 1 | Level Scaling High Depth | 0 … 99 | raw = v |
| 12728 | 56 | 1 | Level Scaling Low Curve | -Linear … +Linear | 0=-Linear, 1=-Exp, 2=+Exp, 3=+Linear |
| 12730 | 58 | 1 | Level Scaling High Curve | -Linear … +Linear | 0=-Linear, 1=-Exp, 2=+Exp, 3=+Linear |
| 12732 | 60 | 1 | Level Velocity Sensitivity | -7 … +7 | raw = v +7 |
| 12734 | 62 | 1 | Pitch Mod Depth Offset | 0 … 7 | 0=0, 1=1, 2=2, 3=3, 4=4, 5=5, 6=6, 7=7 |
| 12736 | 64 | 1 | Amp Mod Depth Offset | 0 … 7 | 0=0, 1=1, 2=2, 3=3, 4=4, 5=5, 6=6, 7=7 |
| 12738 | 66 | 1 | Pitch Controller Sensitivity | -7 … +7 | raw = v +7 |
| 12740 | 68 | 1 | Level Controller Sensitivity | -7 … +7 | raw = v +7 |

---

## Drum Engine

Key k data = block start + 9 + (k−1)·68 (key 1 = **12469**); key k plays MIDI note 23 + k (key 1 = note 24 = C0 with C3 = 60, key 73 = note 96). Drum parts use the common Part Common layout above. All key fields are u16 LE.

| Rel | B | Field | Encoding / range | Status |
|---:|---|---|---|---|
| 0 | 2 | Drum Key Switch | 0/1 | A |
| 2 | 2 | (reserved, must be 0) | 0 | A |
| 4 | 2 | Receive Note Off | 0/1 | S |
| 6 | 2 | Key Assign Mode | 0 Single, 1 Multi | S |
| 8 | 2 | Alternate Group |  | S |
| 10 | 2 | Waveform Number | u16, high byte 0–29 | A |
| 12 | 2 | Pan | raw = v + 64 | A |
| 14 | 2 | Random Pan | 0–127 | A |
| 16 | 2 | Alternate Pan | raw = v + 64 | A |
| 18 | 2 | (unnamed field) | 0–127 | S |
| 20 | 2 | (unnamed field) | default 64 | S |
| 22 | 2 | Drum Key Connect | 0 Thru, 1 InsA, 2 InsB | A |
| 24 | 2 | (unnamed field) | default 64 | S |
| 26 | 2 | Level | 0–127 | A |
| 28 | 2 | Level Velocity Sensitivity | raw = v + 64 | A |
| 30 | 2 | AEG Attack Time | 0–127 | A |
| 32 | 2 | AEG Decay 1 Time | 0–127 | A |
| 34 | 2 | AEG Decay 2 Time | 0–127 | A |
| 36 | 2 | AEG Decay 1 Level | 0–127 | A |
| 38 | 2 | Coarse Tune | raw = v + 64, 16–112 (±48) | A |
| 40 | 2 | Fine Tune | raw = v + 64 | A |
| 42 | 2 | Pitch Velocity Sensitivity | raw = v + 64 | A |
| 44 | 2 | Filter Cutoff | u16 0–1023 (high byte 0–3) | A |
| 46 | 2 | Filter Cutoff Velocity Sensitivity | raw = v + 64 | A |
| 48 | 2 | Filter Resonance | 0–127 | A |
| 50 | 2 | HPF Cutoff | u16 0–1023 (high byte 0–3) | A |
| 52 | 2 | EQ Type | 0–5 | A |
| 54 | 2 | EQ Q | 0–31 | R |
| 56 | 2 | EQ Low Frequency |  | A |
| 58 | 2 | EQ Low Gain | 32–96 (±12 dB, 2.667 raw/dB) | A |
| 60 | 2 | EQ High Frequency | 131–241 | A |
| 62 | 2 | EQ High Gain | 32–96 (±12 dB, 2.667 raw/dB) | A |

---

## AN-X Engine

ESP rel 0 = 12465. Oscillator data OSC1 **12626**, OSC2 12751, OSC3 12876 (stride 125); filter data F1 **13005**, F2 13082 (stride 77); modifier data 13116.

### Pre-oscillator area

| Abs (part 1) | Rel | B | Parameter | Display | Encoding |
|---:|---|---|---|---|---|
| 12465 | 0 | 1 | Random Pan Depth | 0 … 127 | raw = v |
| 12467 | 2 | 1 | Alternate Pan Depth | L64 … R63 | raw = v +64 |
| 12469 | 4 | 1 | Scaling Pan Depth | -64 … +63 | raw = v +64 |
| 12471 | 6 | 1 | Key On Delay Time Length | 0 … 127 | raw = v |
| 12473 | 8 | 1 | Key On Delay Tempo Sync Switch | OFF … ON | 0=OFF, 1=ON |
| 12475 | 10 | 1 | Key On Delay Note Length | 1/16 … 1/4 x 8 | enum 5=1/16 … 21=1/4 x 8 |
| 12477 | 12 | 1 | Unison | Off … 4 | 0=Off, 1=2, 2=4 |
| 12479 | 14 | 1 | Unison Detune | 0 … 15 | raw = v |
| 12481 | 16 | 1 | Unison Spread | 0 … 15 | raw = v |
| 12485 | 20 | 1 | OSC Reset | Off … Full | 0=Off, 1=Phase, 2=Tune, 3=Full |
| 12487 | 22 | 1 | Voltage Drift | 0 … 127 | raw = v |
| 12489 | 24 | 1 | Ageing | -100 … +100 | raw = v +100 |
| 12491 | 26 | 1 | Pitch EG Attack Time | 0 … 255 | raw = v |
| 12493 | 28 | 1 | Pitch EG Decay Time | 0 … 255 | raw = v |
| 12495 | 30 | 2 | Pitch EG Sustain Level | 0 … 511 | raw = v |
| 12497 | 32 | 1 | Pitch EG Release Time | 0 … 255 | raw = v |
| 12499 | 34 | 2 | PEG Time Vel Sensitivity | -255 … +255 | raw = v +256 |
| 12501 | 36 | 1 | Pitch LFO Wave | Saw … Random | 0=Saw, 1=Square, 2=Triangle, 3=Sine, 4=Random |
| 12503 | 38 | 2 | Pitch LFO Speed | 0 … 415 | raw = v |
| 12505 | 40 | 1 | Pitch LFO Key On Reset | OFF … ON | 0=OFF, 1=ON |
| 12507 | 42 | 1 | Pitch LFO Phase | 0° … 330° | raw = 0.0447·v -0.0397 |
| 12509 | 44 | 1 | Pitch LFO Delay Time | 0 … 127 | raw = v |
| 12511 | 46 | 1 | Pitch LFO Fade In Time | 0 … 214 | raw = v |
| 12513 | 48 | 1 | Noise Generator Tone | 0 … 127 | raw = v |
| 12515 | 50 | 1 | Noise Generator Out Select | Filter … Amp | 0=Filter, 1=Amp |
| 12517 | 52 | 2 | Noise Out Level | 0 … 511 | raw = v |
| 12519 | 54 | 2 | Noise Level Vel Sensitivity | -255 … +255 | raw = v +256 |
| 12521 | 56 | 1 | FEG Attack Time | 0 … 255 | raw = v |
| 12523 | 58 | 1 | FEG Decay Time | 0 … 255 | raw = v |
| 12525 | 60 | 2 | FEG Sustain Level | 0 … 511 | raw = v |
| 12527 | 62 | 1 | FEG Release Time | 0 … 255 | raw = v |
| 12529 | 64 | 2 | FEG Time Vel Sensitivity | -255 … +255 | raw = v +256 |
| 12531 | 66 | 1 | Filter LFO Wave | Saw … Random | 0=Saw, 1=Square, 2=Triangle, 3=Sine, 4=Random |
| 12533 | 68 | 2 | Filter LFO Speed | 0 … 415 | raw = v |
| 12535 | 70 | 1 | Filter LFO Key On Reset | OFF … ON | 0=OFF, 1=ON |
| 12537 | 72 | 1 | Filter LFO Phase | 0° … 330° | raw = 0.0447·v -0.0397 |
| 12539 | 74 | 1 | Filter LFO Delay Time | 0 … 127 | raw = v |
| 12541 | 76 | 1 | Filter LFO Fade In Time | 0 … 214 | raw = v |
| 12543 | 78 | 2 | Amplitude Level | 0 … 511 | raw = v |
| 12545 | 80 | 2 | Amp Level Vel Sensitivity | -255 … +255 | raw = v +256 |
| 12547 | 82 | 1 | Amplitude Level LFO Depth | -127 … +127 | raw = v +128 |
| 12549 | 84 | 1 | Amplitude Level Key Follow | 0 … 127 | raw = v |
| 12551 | 86 | 1 | Amplitude Saturator Drive | 0.00dB … 60.00dB | raw = 1.3333·v |
| 12553 | 88 | 1 | Amplitude EG Attack Time | 0 … 255 | raw = v |
| 12555 | 90 | 1 | Amplitude EG Decay Time | 0 … 255 | raw = v |
| 12557 | 92 | 2 | Amplitude EG Sustain Level | 0 … 511 | raw = v |
| 12559 | 94 | 1 | Amplitude EG Release Time | 0 … 255 | raw = v |
| 12561 | 96 | 2 | AEG Time Vel Sensitivity | -255 … +255 | raw = v +256 |
| 12563 | 98 | 1 | Amplitude LFO Wave | Saw … Random | 0=Saw, 1=Square, 2=Triangle, 3=Sine, 4=Random |
| 12565 | 100 | 2 | Amplitude LFO Speed | 0 … 415 | raw = v |
| 12567 | 102 | 1 | Amplitude LFO Key On Reset | OFF … ON | 0=OFF, 1=ON |
| 12569 | 104 | 1 | Amplitude LFO Phase | 0° … 330° | raw = 0.0447·v -0.0397 |
| 12571 | 106 | 1 | Amplitude LFO Delay Time | 0 … 127 | raw = v |
| 12573 | 108 | 1 | Amplitude LFO Fade In Time | 0 … 214 | raw = v |

### Oscillator (OSC1; OSCn = + 125·(n−1))

| Abs (part 1) | Rel | B | Parameter | Display | Encoding |
|---:|---|---|---|---|---|
| 12626 | 0 | 1 | Oscillator Wave | Saw1 … Sine | 0=Saw1, 1=Saw2, 2=Square, 3=Triangle, 4=Sine |
| 12628 | 2 | 1 | Oscillator Octave | 64' … 1' | 0=64', 1=32', 2=16', 3=8', 4=4', 5=2', 6=1' |
| 12630 | 4 | 2 | Oscillator Pitch | -1200cent … +1200cent | table |
| 12632 | 6 | 2 | Oscillator Pitch EG Depth | -4800cent … +4800cent | table |
| 12634 | 8 | 2 | PEG Depth / Vel Sensitivity | -255 … +255 | raw = v +256 |
| 12636 | 10 | 2 | Oscillator Pitch LFO Depth | -4800cent … +4800cent | table |
| 12638 | 12 | 1 | Oscillator Self Sync Pitch | 0cent … 4800cent | raw = 0.04·v |
| 12640 | 14 | 2 | Sync Pitch Vel Sensitivity | -255 … +255 | raw = v +256 |
| 12642 | 16 | 2 | Osc Self Sync EG Depth | -4800cent … +4800cent | raw = 0.04·v +256 |
| 12644 | 18 | 2 | Osc Self Sync LFO Depth | -4800cent … +4800cent | raw = 0.04·v +256 |
| 12646 | 20 | 1 | Oscillator Pulse Width | 1.0% … 99.0% | table |
| 12648 | 22 | 2 | Pulse Width Vel Sensitivity | -255 … +255 | raw = v +256 |
| 12650 | 24 | 1 | Osc Pulse Width EG Depth | -127 … +127 | raw = v +128 |
| 12652 | 26 | 1 | Osc Pulse Width LFO Depth | -127 … +127 | raw = v +128 |
| 12654 | 28 | 1 | Oscillator Wave Shaper | 0 … 255 | raw = v |
| 12656 | 30 | 2 | Wave Shaper Vel Sensitivity | -255 … +255 | raw = v +256 |
| 12658 | 32 | 1 | Osc Wave Shaper EG Depth | -127 … +127 | raw = v +128 |
| 12660 | 34 | 1 | Osc Wave Shaper LFO Depth | -127 … +127 | raw = v +128 |
| 12662 | 36 | 1 | Oscillator FM Level | 0 … 255 | raw = v |
| 12664 | 38 | 2 | Osc FM Level Vel Sensitivity | -255 … +255 | raw = v +256 |
| 12666 | 40 | 1 | Oscillator Ring Level | 0 … 255 | raw = v |
| 12668 | 42 | 2 | Ring Level Vel Sensitivity | -255 … +255 | raw = v +256 |
| 12670 | 44 | 1 | Oscillator Out Select | Filter … Amp | 0=Filter, 1=Amp |
| 12672 | 46 | 1 | Oscillator Out Invert Enable | OFF … ON | 0=OFF, 1=ON |
| 12674 | 48 | 2 | Oscillator Out Level | 0 … 511 | raw = v |
| 12676 | 50 | 2 | Osc Out Level Vel Sensitivity | -255 … +255 | raw = v +256 |
| 12678 | 52 | 1 | Oscillator EG Attack Time | 0 … 255 | raw = v |
| 12680 | 54 | 1 | Oscillator EG Decay Time | 0 … 255 | raw = v |
| 12682 | 56 | 2 | Oscillator EG Sustain Level | 0 … 511 | raw = v |
| 12684 | 58 | 1 | Oscillator EG Release Time | 0 … 255 | raw = v |
| 12686 | 60 | 1 | Oscillator LFO Wave | Saw … Random | 0=Saw, 1=Square, 2=Triangle, 3=Sine, 4=Random |
| 12688 | 62 | 2 | Oscillator LFO Speed | 0 … 415 | raw = v |
| 12690 | 64 | 1 | Oscillator LFO Key On Reset | OFF … ON | 0=OFF, 1=ON |
| 12692 | 66 | 1 | Oscillator LFO Phase | 0° … 330° | raw = 0.0447·v -0.0397 |
| 12694 | 68 | 1 | Oscillator LFO Delay Time | 0 … 127 | raw = v |
| 12696 | 70 | 1 | Oscillator LFO Fade In Time | 0 … 214 | raw = v |

### Filter (F1; F2 = + 77)

| Abs (part 1) | Rel | B | Parameter | Display | Encoding |
|---:|---|---|---|---|---|
| 13005 | 0 | 1 | Filter Type | Thru … BPF6 | enum 0=Thru … 10=BPF6 |
| 13007 | 2 | 2 | Filter Cutoff | 0 … 1023 | raw = v |
| 13009 | 4 | 2 | Filter Cutoff Vel Sensitivity | -255 … +255 | raw = v +256 |
| 13011 | 6 | 2 | Filter Cutoff EG Depth | -9600 … +9600 | raw = 0.02·v +256 |
| 13013 | 8 | 2 | FEG Depth Vel Sensitivity | -255 … +255 | raw = v +256 |
| 13015 | 10 | 2 | Filter Cutoff LFO Depth | -9600 … +9600 | raw = 0.02·v +256 |
| 13017 | 12 | 1 | Filter Cutoff Key Follow | Off … 2oct | 0=Off, 1=1/3oct, 2=1/2oct, 3=2/3oct, 4=1oct, 5=2oct |
| 13019 | 14 | 1 | Filter Resonance | 0 … 255 | raw = v |
| 13021 | 16 | 2 | Resonance Vel Sensitivity | -255 … +255 | raw = v +256 |
| 13023 | 18 | 1 | Filter Saturator Drive | 0.00dB … 60.00dB | raw = 1.3333·v |
| 13025 | 20 | 2 | Drive Vel Sensitivity | -255 … +255 | raw = v +256 |
| 13027 | 22 | 1 | Filter Out Level | -12.000 … +12.000 | raw = 2.6667·v +64 |

### Modifier

| Abs (part 1) | Rel | B | Parameter | Display | Encoding |
|---:|---|---|---|---|---|
| 13116 | 651 | 1 | Modifier Wave Folder | 0 … 255 | raw = v |
| 13118 | 653 | 2 | Wave Folder Vel Sensitivity | -255 … +255 | raw = v +256 |
| 13120 | 655 | 1 | Wave Folder EG Depth | -127 … +127 | raw = v +128 |
| 13122 | 657 | 1 | Wave Folder LFO Depth | -127 … +127 | raw = v +128 |
| 13124 | 659 | 1 | Wave Folder Texture | 0 … 255 | raw = v |
| 13126 | 661 | 1 | Modifier Wave Folder Type | Soft … Hard | 0=Soft, 1=Hard |
| 13128 | 663 | 1 | Modifier EG Attack Time | 0 … 255 | raw = v |
| 13130 | 665 | 1 | Modifier EG Decay Time | 0 … 255 | raw = v |
| 13132 | 667 | 2 | Modifier EG Sustain Level | 0 … 511 | raw = v |
| 13134 | 669 | 1 | Modifier EG Release Time | 0 … 255 | raw = v |
| 13136 | 671 | 2 | Mod EG Time Vel Sensitivity | -255 … +255 | raw = v +256 |
| 13138 | 673 | 1 | Modifier LFO Wave | Saw … Random | 0=Saw, 1=Square, 2=Triangle, 3=Sine, 4=Random |
| 13140 | 675 | 2 | Modifier LFO Speed | 0 … 415 | raw = v |
| 13142 | 677 | 1 | Modifier LFO Key On Reset | OFF … ON | 0=OFF, 1=ON |
| 13144 | 679 | 1 | Modifier LFO Phase | 0° … 330° | raw = 0.0447·v -0.0397 |
| 13146 | 681 | 1 | Modifier LFO Delay Time | 0 … 127 | raw = v |
| 13148 | 683 | 1 | Modifier LFO Fade In Time | 0 … 214 | raw = v |

The Part Common AEG offsets (6849–6855, raw = v + 64) and the AN-X Amplitude EG (12553–12561) are separate controls.

---

## Control Assign

**Common Control Assign (CA_PERF):** 32 slots × 22 bytes, abs 2451..3154, then a 24-byte trailer
**Part Control Assign (CA_PART):** 32 slots × 22 bytes, Part Common rel 1519..2222 (abs 8220 for Part 1), then a 24-byte trailer

### Slot structure (22 bytes)

Verified from `Test-AWM2-Control-ControlAssign-Source_ModWheel_…`, `Test-AWM2_Part_ControlAssign_destination1-8`, `AWM2_00_Init_CA_Source_AsgnKnob1..8`, `CA_CurveType_*`, `CA_Param1_8` and the Control Assign rows written by the Sysex Converter.

| Rel | Field | Encoding | Default |
|---:|---|---|---:|
| +0 | header | u8 | 18 |
| +1 | enabled | bool | 0 |
| +3 | source | enum | 8 (CA_PERF, AsgnKnob1) / 1 (CA_PART, ModWheel) |
| +5 / +6 | destination lo / hi | idx = lo + hi × 256 | 1 / 0 |
| +9 | curve type | enum (0 Standard, 1 Sigmoid, 2 Threshold, 3 Bell, 4 Dogleg … 18 Harmonic, 19 Steps; full list in ESP_ENGINE_REFERENCE 5.2) | 0 |
| +11 | param1 | u8 | 5 |
| +13 | param2 | u8 | 0 |
| +15 | polarity | enum | 0 (Uni = 0, Bi = 1) |
| +17 | depth | u16le, raw = depth + 128 | 192 |

### Destination encoding (critical!)

Destination consists of **two bytes**: `destination_lo` (+5) and `destination_hi` (+6). Together they form an index into the authoritative 414-entry list `CONTROLLER_DESTINATIONS` (`ysfc_enums/controllers.py`):

```
CONTROLLER_DESTINATIONS_idx = destination_lo + destination_hi * 256
```

- For destinations with index **0..255**: write the value in `destination_lo`, `destination_hi=0`
- For destinations with index **256..511** (Performance, MS, Arp, Per-Part Assign Knobs): write `destination_lo = (idx − 256)`, `destination_hi = 1`

### Destination quick reference (verified subset)

For the complete list, see `ysfc_enums/controllers.py` (CONTROLLER_DESTINATIONS, 414 entries).

| Lo | Hi | Idx | Destination | Status |
|---:|---:|---:|---|:---:|
| 1 | 0 | 1 | InsA Param 1 (default) | ★★★★★ |
| 2..24 | 0 | 2..24 | InsA Param 2..24 (linear) | ★★★★★ |
| 25 | 0 | 25 | InsB Param 1 (specific param# in CA+11) | ★★★★★ |
| 50 | 0 | 50 | Part Reverb Send | ★★★★★ |
| 51 | 0 | 51 | Part Variation Send | ★★★★★ |
| 59 | 0 | 59 | Part LFO Destination 3 Depth | ★★★★★ |
| 60 | 0 | 60 | Element Level | ★★★★★ |
| 61 | 0 | 61 | Element Pan | ★★★★★ |
| 62 | 0 | 62 | Element Key On Delay Time | ★★★★★ |
| 85 | 0 | 85 | Element Cutoff Frequency | ★★★★★ |
| 87 | 0 | 87 | Element HPF Cutoff Frequency | ★★★★★ |
| 100 | 1 | 356 | Part Pan | ★★★★★ |
| 105 | 1 | 361 | Arp Gate Time | ★★★★★ |
| 118 | 1 | 374 | Motion Seq Length ("MS Length") | ★★★★★ |
| 142 | 0 | 142 | (alt Filter Cutoff) | ★★★★★ |

### Part After Touch — Part Common rel 600..663 (abs 7301..7364 for Part 1)

A separate 4-slot register with its own 16-byte stride. Has its own smaller destination enum.

| Rel | Field | Encoding | Default |
|---:|---|---|---:|
| +0 | enabled | bool | 0 |
| +2 | destination | enum | 1 (Pitch; 9=FilterCutoff) |
| +6 | param2 | u8 | 0 |
| +8 | param1 | u8 | 5 |
| +10 | curve_type | enum | 0 |
| +12 | polarity | enum | 0 (Uni=0, Bi=1) |
| +14 | (192 in all observed slots; corresponds to CA depth) | u8 | 192 |

---

## Multi/GM 16-part files

Multi/GM files use the same multi-part architecture as standard multi-part Y2L files:

```
Performance Common              6701 bytes
16 × Part Common               92240 bytes (stride 5765)
Engine pool                    42583 bytes (15 × AWM2_stride + 1 × Drum_stride)
DPFM total                    141536 bytes
```

In a Multi/GM Init file, Parts 1–9 and 11–16 are AWM2 (Concert GrandPiano), and Part 10 is Drum (Standard Drum Kit). The 73 drum keys for Part 10 start at file offset 122261.

Multi/GM is supported by the existing multi-part code via `SUBBLOB_POINTER_REL = (5763, 5764)` and `get_subblob_pointer_pos()`. No new fields or structures are required in the serializer.

---

## Encoding conventions

| Notation | Description | Default |
|---|---|---:|
| direct | raw = UI value | varies |
| c64 | UI = raw − 64 | 64 |
| c128 | UI = raw − 128 | 128 |
| c50 | UI = raw − 50 | 50 |
| MIDI | C-2 = 0, C-1 = 12, ..., C3 = 60, ..., G8 = 127 | varies |
| bool | 0 = Off, 1 = On | varies |
| enum | enum-mapped | varies |
| u16le | little-endian 16-bit | varies |

---

## NOISE bytes (filtered out during diff analysis)

Always:
`{22-24, 60-63, 66, 232, 234, 488, 6705-6725}`

Plus CRC/save-counter bytes:
`{710-711, 7411-7412}`

EC-sensitive hash bytes (when Element Count changes):
`{103, 110, 111, 375, 673}`

Not noise (ESP-verified parameters): 102 Unit Multiply, 184–199 Super Knob value per scene, 396–399 Reverb parameters 9–10, 670/671 Super Knob value, 674–721 Assign Knob Left/Mid/Right, 7167/7168 Part 1 Arp 3 Type, 7419 Part 1 Scene 1 Kbd Ctrl.

For Drum-specific testing, also filter:
`{filoffset 680-720, filoffset 7380-7400}` (DPFM sub-blob header noise)

The serializer (`diff_dpfm()`) ignores the blob offsets in `NOISE`: 23, 24, 51, 387, 698, 699, 6723–6725, 7399, 7400 (save counters and the part-name hash). The lists above are the wider sets used for manual analysis.
