# YSFC Forge — Full Context

*MODX M8 firmware 3.0 + ESP Plugin v3.0*
*Foundation: 2010+ binary-verified test files*

---

## Current status

| Engine | Mapped fields | Status |
|---|---:|---:|
| **AWM2** (per element × 8..128) | 128 fields + 8 [INTERN] | ✅ **Verified** |
| **AN-X** (engine total) | 171 fields + 458 [INTERN] | ✅ **Verified** |
| **FM-X** (Pre-OP + 8 × OP) | 141 fields + 863 [INTERN] | ✅ **Verified** |
| **Drum** (per key × 73) | 27 key fields + 27 Part Common | ✅ **Verified** |
| **Part Common** | 88 fields (AWM2/FM-X/AN-X) + 6 (Drum) | ✅ **Core verified** |

**Total field positions in serializer:** ~2057
**Test corpus:** 2010+ binary-verified files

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


All four engines are binary-verified across all known user-editable parameters. Multi/GM 16-part files are supported (15 AWM2 + 1 Drum on Part 10, using the multi-part architecture).

**Structural insight: Drum engine has its own Part Common layout**

Drum does not share the universal AEG offset block (rel +144..+150) used by AWM2/FM-X/AN-X. For Drum the following applies instead:
- Rel +126..+132 = drum AEG (Attack/Decay/Sustain/Release, c64)
- Rel +144/+146 = drum filter cutoff/resonance (c64)

The interpretation of Part Common rel +126..+158 is governed by engine_type. The shared AEG block architecture therefore applies to only three of the four engines.

**On AN-X coverage:** The AN-X engine is fundamentally different from AWM2. AWM2 is a sample player where 8 identical elements share structure — each byte tends to be a direct UI parameter. AN-X is an analog model with complex modulation routing: of the engine pool's 684 bytes, 458 are firmware constants ([INTERN]) including routing matrices and stray flags. The 171 UI fields cover all user-editable parameters.

---

## Performance ↔ Waveform / Sample / Arpeggio linkage

Selective export copies only the dependencies that a chosen set of performances actually uses. A valid Y2L requires catalog IDs to be a **contiguous sequence**, so the export both copies the referenced dependencies and renumbers them, rewriting the in-blob references to match.

**Reference model.** A performance references a USER waveform via a fixed byte structure inside its DPFM blob. Two encodings exist (both byte-verified against ESP ground truth and controlled CFX single-edit pairs):

- `SIG_A`: `00 00 00 28  01(bank)  XX  YY  00  [ID]  00 01 00 01` — element slot
- `SIG_B`: `01 00 00 00  01 00 0C 00  [ID]  00 40` — element config

The byte after `0x28` is the **bank**: `0x01` = USER waveform (the `[ID]` byte indexes the EWFM/EWIM catalog), `0x00` = preset/ROM (ignored). `XX YY` vary (`00 00` or `00 01`); both are matched. `[ID]` is a single byte. The catalog ID lives at `recPayload[10:12]` (big-endian u16) of each EWFM/EWIM `Entr` record.

**Renumbering rule.** Collect the distinct referenced old IDs, sort them, assign new IDs `1..N` (1-based for waveform/sample). Rewrite every `[ID]` byte in each kept performance blob old→new, and write the new IDs into the rebuilt EWFM/EWIM `recPayload[10:12]`. Pure renumbering touches **only** the `[ID]` byte — the bank/Field-2 bytes are untouched.

**Arpeggios.** Arp references live in separate (`80 00 …`) element-pitch blocks using a distinct 0-based ID space. Arp refs sit after a run of `80 00` pairs (pitch table) and optional `00` padding, as one or more `[ARP_ID] 2f` pairs (the ref may repeat up to 4×); `ARP_ID` is a single byte < 21. The renumber rule is identical to waveforms but **0-based**: sort the distinct referenced arp IDs, assign `0..N-1`. EARP/DARP are rebuilt selectively with the new IDs; every kept performance blob has its arp `[ID]` bytes repointed old→new.

**Dependency-section sizing.** Y2L dependency sections are sized **exactly** to payload; MODX rejects any size-field/data slack. Each dep section (EWFM, DWFM, EWIM, DWIM, EARP, DARP), the DPFM performance pool, and the EPFM performance index are all sized to the byte using uniform 8-byte-per-blob framing accumulated then `exactSize(n) = Σ(8 + payload) − 4 + 8` (subtract the one 4-byte first-blob/record over-count, add the section header). A minimal Init/one-record floor is kept for empty selections.

**Container structure.** A valid library file uses ESP's exact 12-chunk layout (`EPFM EWFM EARP ESYS EFVT EWIM DPFM DWFM DARP DSYS DFVT DWIM`, no ECRV/ELST/DCRV/DLST stubs). `u32@0x20` = chunk-count × 8.

**Per-file build stamp.** `u32@0x3c` is a per-file build stamp that is also embedded as a u16 before every EPFM/EWFM/EARP name. It must be the same family within a file; the synthetic header `0x3c` is set to the source file's `0x3c`. EPFM record byte[11] = destination slot index (compact `0,1,2,3` for a 4-perf export).

**DWFM sample-index.** Each DWFM blob is `[4-byte header][N × 64-byte sub-entries]`; at blob offset `60 + 64·k` there is a 4-byte little-endian sample-data index. It must be a pure ascending counter `value[i] = base + i`, where `base` is the first blob sub-entry's original 4-byte LE value and `i` increments once per sub-entry across all blobs in order (full 32-bit LE).

**Fixed directory region.** A valid YSFC library file has a fixed-size directory region: entries from `dirOff` (0x40), FF-padding, a single `0x00` separator at `dirOff+0x150` (= 0x190), and the first chunk at `dirOff+0x151` (= 0x191). MODX computes every chunk's position from this fixed region.

**Per-performance dependency tags (UI).** Each performance row's W/S/Arp chips are gated on whether that specific performance actually references the dependency, using the same binary-verified scanners that drive the selective export (`scanWaveformRefPositions` / `scanArpRefPositions`). EWFM/EWIM share an id-space, so waveform refs gate both W and S; arp refs gate Arp. If a blob can't be read, the code falls back to file-level behaviour. The per-performance info column shows the engine label only (`AWM2`/`FM-X`/`AN-X`).

**Helpers:** `scanWaveformRefPositions`, `scanArpRefPositions`, `renumberPerfBlob`, `setRecPayloadId`, `resolveFileWaveformRefs`, `resolveFileArpRefs`, `getDepsForSelection`, `buildSyntheticY2LBuffer`, `buildDepPayload`, `cloneAndPatchOffLen`, `buildDPFMPayload`, `buildEPFMPayload`, `calcSyntheticDimensions`, `exportMergeToY2L`, `createSyntheticBaseFile`. A conservative copy-all fallback is preserved for any untrusted resolution (parse anomaly, blob < 12000 B, zero refs while a pool exists, or a referenced ID missing from a section catalog). If the chosen base file is also a source of any selected performance, a synthetic container is forced (`baseIsSource`).

---


## Foreword — How to read this document

This is a clean, deduplicated master reference for the YSFC format. Each field is listed once with its correct position, default, encoding and star rating.

**Sources of truth in priority order:**

1. **Binary-verified with test file ★★★★★** — diff-proven. This is authoritative.
2. **Derived from official Yamaha source data (★★★★☆)** — Effect Type List, MIDI table, etc.
3. **Predicted from established pattern (★★★☆☆)** — stride extrapolation, deduction.
4. **[STRUKT]** — structurally characterized but not UI-mapped.
5. **[INTERN]** — MODX-internal, not user-editable (ignored during editing).

**Abbreviations:**

```
u8       = unsigned 8-bit byte
u16le    = unsigned 16-bit little-endian (lo + hi*256)
u32be    = unsigned 32-bit big-endian
c64      = center=64       (raw = UI + 64)
c128     = center=128      (raw = UI + 128)
c256     = center=256      (u16le, raw = UI + 256)
c50      = center=50       (raw = UI + 50)
c504     = center=504      (u16le, AN-X pitch cents)
direct   = raw = UI value directly
bool     = 0=Off, 1=On
enum     = enumerated value
```

**Coordinate system:**

All absolute offsets are `blob[+N]` relative to the **performance blob's start** (where `blob[0..3] = 00 00 00 15`). This is the same as `dp[N+12]` if counted from DPFM payload start.

---

## Table of Contents

1. Y2L file format architecture
2. Container — EPFM / DPFM / ESYS / EFVT / ELST
3. Sub-blob universal model
4. Engine pool (multi-part)
5. Performance Common (Sub-blob 1)
6. Part Common (Sub-blob 2..N)
7. Receive Switch per part
8. Common Assigns (CA structures)
9. Scene Structures
10. MS Sequencer
11. Engine data: AN-X
12. Engine data: AWM2
13. Engine data: FM-X
14. Engine data: Drum
15. Insertion FX
16. Smart Morph
17. UI elements NOT IN BLOB
18. Remaining unmapped regions
19. Modified/Noise flags (filter during diff)
20. Helper functions (serializer)
21. Verification status and test file registry

---

# 1. Y2L file format architecture ★★★★★

The Y2L/Y2U file format consists of a 64-byte file header followed by an alternating sequence of "Entry" (E*) and "Data" (D*) chunks. Each E-chunk indexes entries; each D-chunk holds the corresponding data.

```
File header                 (64 bytes)
EPFM  Performance index     — entries pointing into DPFM
DPFM  Performance data      — main payload
ESYS  System index
DSYS  System data
EFVT  Favorite index
DFVT  Favorite data
ELST  Live Set index        (optional)
DLST  Live Set data         (optional)
```

`.Y2L` (Library file) and `.Y2U` (User file) are byte-for-byte identical — only the file extension differs (the ESP plugin uses the extension to decide which import dialog to present).

## 1.1 File header (64 bytes) ★★★★★

Binary-verified against 1930+ files (Appendix A.3). Earlier versions of this table had wrong field sizes and offsets — the corrected layout is below.

| Offset | Hex | Size | Field | Notes |
|---:|---:|---:|---|---|
| 0 | 0x00 | 16 | Magic + null-pad | `YAMAHA-YSFC\x00\x00\x00\x00\x00` (11 bytes ASCII + 5 null bytes) |
| 16 | 0x10 | 16 | Version + null-pad | `5.1.2\x00…` for Montage M / MODX M; `5.0.1` for MODX classic; `4.0.5` for Montage classic |
| 32 | 0x20 | 4 | Catalogue size | `u32 BE` = block_count × 8; catalogue always starts at 0x40 |
| 36 | 0x24 | 12 | Reserved padding | all `0xFF` |
| 48 | 0x30 | 4 | Library-info length | `u32 BE`; baseline 241 bytes (Montage M / MODX M), 81 bytes (classic) |
| 52 | 0x34 | 8 | Reserved padding | all `0xFF` |
| 60 | 0x3C | 4 | Save counter | `u32 BE`; monotonically increasing per export — **not** a Unix timestamp |

The save counter at 0x3C is part of the noise set (filtered during diff analysis). It is also embedded as a `u16` before every EPFM/EWFM/EARP record name; both must agree or MODX rejects the file. The catalogue always begins at absolute offset `0x40` regardless of the catalogue-size field.

## 1.2 EPFM chunk ★★★★★

EPFM (Entry Performance) is the performance index. It contains a fixed header followed by one Entry record per performance in the file.

```
EPFM chunk header   (8 bytes: 'EPFM' + size u32 BE)
count               (4 bytes u32 BE: number of Entry records)
'Entr'              (4 bytes: global type tag; also serves as the first record's tag)
rec1_size           (4 bytes u32 BE)
rec1_data           (rec1_size bytes)
'Entr' rec2_size rec2_data     ← subsequent records each preceded by their own 'Entr' tag
…
```

Note: the first record has **no** preceding `Entr` tag of its own — the global tag at bytes [4:8] serves that role. Records 2..N each have their own `Entr` tag.

Each Entry record payload (binary-verified against MODX M files):

| Rel | Size | Field | Notes |
|---:|---:|---|---|
| 0 | 4 | Blob size | `u32 BE` — size of this performance's DPFM blob |
| 4 | 4 | DPFM offset | `u32 BE` — offset of blob within DPFM payload |
| 8 | 1 | Constant | `0x00` |
| 9 | 1 | Constant | `0x40` (MODX validates this field) |
| 10 | 1 | Constant | `0x00` |
| 11 | 1 | Dest slot index | compact destination slot (0, 1, 2, … for sequential export) |
| 12 | 1 | Constant | `0x00` |
| 13 | 1 | Multi-engine flag | `0x00` (simplified) |
| 14 | 1 | Constant | `0x00` |
| 15 | 1 | Engine bits | `0x01`=AWM2, `0x02`=FM-X, `0x04`=AN-X; OR-combined for multi-engine parts |
| 16 | 1 | Source flag | `0x00`=ESP Plugin export, `0x02`=MODX hardware export |
| 17 | 1 | Constant | `0x00` |
| 18 | 1 | Category | `0x01`=default |
| 19 | 6 | Padding | all `0x00` |
| 25 | 1 | Constant | `0x30` |
| 26 | 1 | Slot flag | `0x00` (simplified) |
| 27 | var | Name string | `"IDX:ShortName:LongName\0"` — NUL-terminated ASCII |

The name string format is `"{slot_index}:{short_name}:{display_name}\0"`. The **display name** (third field) is what MODX and ESP Plugin show as the performance name — it matches `blob[4:]` exactly. The **short name** (second/middle field) is a truncated category label used internally and is NOT the display name. Example: `"0:Italian XL:Italian Grand XL\0"` — short name `"Italian XL"`, display name `"Italian Grand XL"`.

Note: earlier versions of this documentation had the field order reversed (described as `"IDX:LongName_padded:ShortName\0"`). That description was incorrect.

For a single-performance file the EPFM contains exactly one Entry record. For library files with multiple performances there is one Entry per performance.

## 1.2a v4.x file format differences (Montage classic / MODX classic) ★★★★☆

Files with version string `4.0.5` (Montage classic) or `5.0.1` (MODX classic) differ from the v5.x layout in two important ways:

**EPFM directory structure:** In v4.x files the EPFM chunk at `d[64]` is the directory structure itself — its payload contains chunk pointers (EARP, ESYS, EFVT, DPFM, …), not Entr records. The actual EPFM chunk containing Entr records is embedded further into the file (typically around offset `0x171`) and is not listed in the directory. To find it, scan forward from offset ~200 for the next `'EPFM'` tag with a valid `count + 'Entr'` payload.

**Engine-type byte offset:** In v4.x blobs the engine-type byte sits at `blob[6698]`, not `blob[6700]` as in v5.x. The sub-blob separator `0x00000015` follows immediately at `blob[6699:6703]`.

**Recommendation:** Always use EPFM `rec[15]` (engine bits: `0x01`=AWM2/Drum, `0x02`=FM-X, `0x04`=AN-X) as the primary engine source when reading files of unknown version — it is correct in both v4.x and v5.x. Use `blob[6700]` only as a fallback for confirmed v5.x files.

## 1.3 DPFM chunk ★★★★★

DPFM (Data Performance) contains the actual performance data. The chunk header is followed by a sequence of sub-blobs (one per performance).

```
DPFM header                       (8 bytes: 'DPFM' + size big-endian u32)
Sub-blob 1                        (Performance 1)
Sub-blob 2                        (Performance 2)
...
```

Each sub-blob is itself a self-contained performance — see Section 2 for the sub-blob structure.

For Multi/GM 16-part files, the DPFM contains a single very large sub-blob (~141,536 bytes) representing the 16-part Performance.

## 1.4 ESYS / DSYS (System Settings) ★★★★★

ESYS/DSYS hold system-level settings (master tune, MIDI channels, MIDI routing, etc.). These are typically constant across most files and are not edited via the per-Performance UI.

For most file types, ESYS is 46 bytes and DSYS is 1094 bytes.

## 1.5 EFVT / DFVT (Favorites) ★★★★★

EFVT/DFVT hold the Favorites bitmap (which performances are marked as favorites). EFVT is typically 163 bytes; DFVT is 22219 bytes.

The favorites bitmap is updated when the user toggles a performance as favorite. This is a noise region for performance-editing diffs.

## 1.6 ELST / DLST (Live Set) ★★★★★

ELST/DLST hold Live Set definitions (which performance is assigned to which slot in a Live Set bank). These chunks are absent in single-performance files and present in full library files.

## 1.7 File integrity — NO checksums ★★★★★

The YSFC format has **no checksums or integrity verification**. Any byte can be changed without invalidating the file (as long as the resulting structure is still parseable).

This has several consequences for editor design:

### Bytes that ALWAYS differ between two exports

When the user saves a performance twice without changes, the following bytes will still differ:

```
Date stamp:           offset 24      (4 bytes)
Save counter regions: 6715..6725     (~11 bytes)
```

These bytes are part of the noise set and are filtered out during binary diff analysis.

### Consequences for editor

Since there is no checksum:
- Edits do not require any post-edit fixup
- A modified file is immediately valid as long as the structure is preserved
- Length changes (e.g., changing Element Count) require careful update of length-dependent fields

### Risk: no integrity check

The absence of checksums means a corrupted file cannot be detected by the format itself — only by attempting to load it. Editor implementations should:
- Always keep a backup of the original file
- Verify the round-trip (read → write → read) before destroying the original
- Validate the output by parsing it again before considering the save successful

---

# 2. Sub-blob universal model ★★★★★

A sub-blob is a self-contained Performance representation. Whether the file contains one performance or 256, each Performance is encoded as one sub-blob inside DPFM.

## 2.1 Layout

```
Sub-blob 1: Performance Common         (6701 bytes — shared metadata)
Sub-blob 2: Part 1 Common              (5765 bytes)
Sub-blob 3: Part 2 Common              (5765 bytes)
...
Sub-blob N+1: Part N Common            (5765 bytes)
Engine pool                            (variable size, depends on engine mix)
```

In a single-Part Performance, there is one Part Common (Sub-blob 2) plus a single engine block. In a multi-Part performance, each active Part has its own Part Common followed by its own engine data in the engine pool.

The sub-blob count and Part count are encoded in the Entr bitmask (see Section 3.7).

## 2.2 Sub-blob header (27 bytes) ★★★★★

Each sub-blob begins with a 27-byte header:

```
Bytes 0..3:    Sub-blob type marker
Bytes 4..7:    Sub-blob size (big-endian u32)
Bytes 8..N:    Variable header (name string, etc.)
```

The variable header includes the performance/part name and a few metadata fields. The exact layout depends on whether this is the Common sub-blob or a Part sub-blob.

## 2.3 Engine-type detection ★★★★★

The engine type for each Part is encoded at `blob[+6700]` (relative to performance blob start):

```
0 = AWM2
1 = Drum
2 = FM-X
3 = AN-X
```

For multi-part files, the engine type of subsequent parts is derived via the sub-blob pointer model (see Section 3.6).

## 2.4 Per-part address formula ★★★★★

For Part N (1-indexed) within a multi-part Performance:

```
Performance Common base = blob[0]              (6701 bytes)
Part N Common base = blob[6701 + (N-1) * 5765] (5765 bytes per part)
```

So:
- Part 1 Common: bytes 6701..12465
- Part 2 Common: bytes 12466..18230
- Part 3 Common: bytes 18231..23995
- ...

For a single-Part Performance, only Part 1 is present. The engine pool begins immediately after the Part Common(s).

## 2.5 Verification ★★★★★

The 5765-byte Part Common stride is verified by:
- 16 × stride 5765 in Multi/GM 16-part files (verified)
- Multiple multi-part Y2U files showing identical Part Common structure replicated at stride 5765
- The sub-blob pointer at rel +5763/+5764 (Section 3.6) always lies at this offset within each Part Common

## 2.6 Edit-flag bytes per sub-blob

Each sub-blob has internal edit-flag bytes that increment on edit. These are part of the noise set and are filtered during diff analysis:

- `blob[+6715]`: Performance edit counter (increments on every Performance save)
- `blob[+6716]`: Subtype counter
- `blob[+6721]`: Edit-related byte

These bytes change on every save regardless of which parameter was edited.

---

# 3. Engine pool (multi-part) ★★★★★

In multi-part files, engine data is stored in a shared pool after all sub-blobs.

## 3.1 Pool layout

Measured in ESP (`ESP_ENGINE_REFERENCE.md` §2): one block per Part in Part order. Every block starts with a `00` byte (the terminator of the preceding structure) followed by a u32 big-endian magic value; ESP rel 0 = block start + 5.

```
[00][u32 magic][engine data] [00][u32 magic][engine data] … [00]
```

A Y2L blob ends with one `00` after the last block. An ESP state also holds padding to a 4-byte boundary and `00 00 00 00 01 00 00 00`.

## 3.2 Block sizes ★★★★★

| Engine | Magic | Block size in the pool | Engine data (block − 5) |
|---|---:|---:|---:|
| **AN-X** | 110 | 689 | 684 |
| **AWM2** | Element Count n (1–128) | 4 + 313·n (8 → 2508) | 313·n − 1 |
| **FM-X** | 82 | 1148 | 1143 |
| **Drum** | 73 | 4968 | 4963 |

## 3.3 Pool start address

```python
S = 6701 + P * 5765 - 6      # P = blob[6695]
```

One Part: S = 12460, ESP rel 0 = 12465. Multi/GM with 16 Parts: S = 98935.

## 3.4 Block start ★★★★★

A block starts `00` + u32 BE magic: AN-X `00 00 00 00 6E`, FM-X `00 00 00 00 52`, Drum `00 00 00 00 49`, AWM2 `00 00 00 00 nn` (nn = Element Count 1–128; 8 in the Init performance). The magic is the number of elements/keys or the length of the first sub-block.

## 3.5 Pool addressing

```python
block_start(N) = S + sum(block_size(part k) for k in 1..N-1)
esp_rel0(N)    = block_start(N) + 5
```

`serializer/esp_layout.py`: `walk_engine_blocks(blob)` reads the block chain (mixed engines and every AWM2 element count) and `field_offset()` returns the address of a field in any Part.

## 3.6 Multi-part "linked list" pointer model ★★★★★

Each Part Common contains a 2-byte pointer that determines whether this is the last Part and what engine the next Part uses:

```
SUBBLOB_POINTER_REL = (5763, 5764)
```

For Part N's Part Common (located at `blob[6701 + (N-1) * 5765]`), the pointer bytes are at:

```
pos_marker = 6701 + (N-1) * 5765 + 5763
pos_next   = 6701 + (N-1) * 5765 + 5764
```

**Decoding:**

```python
marker = blob[pos_marker]
next_val = blob[pos_next]

if marker == 1:
    # Not the last Part; next_val identifies Part N+1's engine type
    # next_val: 0=AWM2, 1=Drum, 2=FM-X, 3=AN-X
    is_last = False
    next_engine = ENGINE_TYPE_VALUES[next_val]
else:
    # This IS the last Part; marker IS the engine-type magic byte for Part 1
    # marker: 8=AWM2, 110=AN-X, 82=FM-X, 73=Drum
    is_last = True
    part1_engine = ENGINE_MAGIC_TO_NAME[marker]
```

This means:
- Each Part's pointer tells you the engine type of the NEXT Part (if any)
- The LAST Part's pointer wraps around and tells you the engine type of Part 1
- This forms a circular linked list of engine types

## 3.7 Entr bitmask for active parts ★★★★★

The number of active Parts is encoded in an Entr-record bitmask within EPFM. This bitmask has one bit per Part (1 = active).

For a 16-Part Multi/GM file, all 16 bits are set. For a single-Part Performance, only bit 0 is set.

## 3.8 Helper API for multi-part pointer

```python
SUBBLOB_POINTER_REL = (5763, 5764)
ENGINE_MAGIC_BYTES  = {'ANX': 110, 'AWM2': 8, 'FMX': 82, 'Drum': 73}

def get_subblob_pointer_pos(part_idx):
    """Position of Part N's pointer (1-indexed)."""
    sub_blob_start = 6701 + (part_idx - 1) * 5765
    return (sub_blob_start + 5763, sub_blob_start + 5764)

def read_subblob_pointer(blob, part_idx):
    """Returns (is_last, next_or_part1_engine)."""
    pos0, pos1 = get_subblob_pointer_pos(part_idx)
    marker, next_val = blob[pos0], blob[pos1]
    if marker == 1:
        return False, ENGINE_TYPE_VALUES[next_val]
    return True, ENGINE_MAGIC_TO_NAME[marker]
```

## 3.9 Multi/GM 16-part files ★★★★★

**Multi/GM file type** is the YSFC 16-part multitimbral configuration. It is used as a GM-compatible tone generator (Multi/GM Performance with drums assigned to Part 10 per the GM standard).

**The file structure follows the documented multi-part model exactly:**

| Component | Size | Content |
|---|---:|---|
| Performance Common (sub-blob 1) | 6701 bytes | Standard Performance Common |
| 16 × Part Common (sub-blobs 2-17) | 5765 bytes each = 92240 bytes | Stride 5765 between parts |
| Engine pool | 42583 bytes | 15 × AWM2 (2508) + 1 × Drum (4968) from S = 98935, plus the closing `00` |
| **DPFM total** | **141536 bytes** | Verified |

**Empirically verified:**

- 16 occurrences of "Concert GrandPiano" (AWM2 default waveform name) with stride 5765 between Part Common instances
- Stride jumps to 11530 (2 × 5765) between Part 9 → Part 11 because Part 10 is Drum (has a different default waveform)
- 73 drum keys at fo 122261 (Part 10 engine data starting position) with stride 68
- 72 of 73 drum keys have SW=1 in Multi/GM Init

**File size vs single-Part files:**

| File type | DPFM | Total file size |
|---|---:|---:|
| AWM2 single-part | 14981 | 38985 |
| AN-X single-part | 13162 | 37166 |
| FM-X single-part | 13682 | 37625 |
| Drum single-part | 17441 | 41427 |
| **Multi/GM 16-part** | **141536** | **165530** |

**Engine types per part in Multi/GM Init:**

- Parts 1-9: AWM2 (Concert GrandPiano)
- Part 10: Drum (Standard Drum Kit)
- Parts 11-16: AWM2 (Concert GrandPiano)

**Addressing convention:**

Multi/GM uses **exactly the same addressing model** as other multi-part files:
- Performance Common: `blob[0:6701]` (same fields as single-Part)
- Part N Common: `blob[6701 + (N-1)*5765 : 6701 + N*5765]` for N=1..16
- Engine pool: starts after the last Part Common
  - Part N engine base = engine_pool_start + sum(engine_stride for parts 1..N-1)

The addressing is **already supported** by existing serializer code via:
- `SUBBLOB_POINTER_REL = (5763, 5764)`
- `get_subblob_pointer_pos(part_idx)`
- `ENGINE_MAGIC_BYTES`

**Implication for editor:** Multi/GM requires **no new structures** or fields in the serializer. All documented and binary-verified Part Common, Engine Pool and Drum Key fields work identically on Multi/GM files — just with 16 parts instead of 1.

---

# 4. Performance Common (Sub-blob 1) ★★★★★

Region: `blob[0:6701]` (6701 bytes). Verified with ~25 binary-tested UI fields, multiple u16le pairs, and ~3000 bytes of constant padding.

## 4.1 Header (sub-blob 1 header, same as blob header)

| abs | Size | Field | Encoding | Status |
|---|---|---|---|---|
| 0..3 | 4 b | Sub-blob length prefix `00 00 00 15` | constant | ★★★★★ |
| 4..21 | 18 b | **Performance Name** | ASCII, space-padded | ★★★★★ |
| 22 | 1 b | Null terminator | 0x00 | ★★★★★ |
| 23..24 | 2 b | Timestamp/save counter — NOISE | ignored | ★★★★★ |
| 25..26 | 2 b | 0x00 0x00 | constant | ★★★★★ |

## 4.2 Performance Toggles + Single Fields

| abs | Field | Encoding | Default | Status |
|---|---|---|---|---|
| 29 | portamentoMasterSwitch | bool | 0=OFF | ★★★★★ |
| 30 | ribbonAssign1Mode | bool | 1=Latch (0=Moment) | ★★★★★ |
| 31 | ribbonAssign2Mode | bool | 1=Latch | ★★★★★ |
| 33 | ribbonMode (Hold/Reset) | bool | 1 | ★★★★★ |
| 34 | reverbOnOff | bool | 1=ON | ★★★★★ |
| 35 | variationOnOff | bool | 1=ON | ★★★★★ |
| 37 | masterFxOnOff | bool | 0=OFF | ★★★★★ |
| 38 | arpMasterOn | bool | 0 | ★★★★☆ |
| 39 | msMasterOn | bool | 0=OFF | ★★★★★ |
| 50 | commonAudioSwitch | bool | 1=ON | ★★★★★ |
| 56 | **smartMorphEnable** | bool | 0 (1 if SM active) | ★★★★★ |
| 57 | sliderDirection | bool | 0=Normal (1=Reverse) | ★★★★★ |
| 66 | modifiedFlag — NOISE | edit-state | varies | ★★★★★ |
| 68 | **Performance Volume = EF Master Output** | direct, 0..127 | 127 | ★★★★★ |
| 70 | **Performance Pan** | c64, -63..+63 | 64 (Center) | ★★★★★ |
| 92 | **Performance Tempo** | direct BPM (u8) | 120 | ★★★★★ |
| 94 | **Performance Portamento Time** | c64, −64..+63 | 64 | ★★★★★ | `Portamento_Time_50` |
| 104 | lastActiveScene | u8 (0=Scene1, 7=Scene8) | 0 | ★★★★★ |
| 216 | ribbonGridMode | enum (0=Cont, 1=5step) | 0 | ★★★★★ |

**UI aliasing:** Some bytes have two UI labels. `blob[+68]` is called "Performance Volume" in the Performance Edit view but "EF Master Output" in the Envelope Follower view — **the same physical byte**.

Performance-level offsets for the Part AEG, FEG and filter (ESP-verified, `raw = value + 64`, range −64…+63):

| abs | Field |
|---:|---|
| 72 / 74 / 76 / 78 | AEG Attack Time / Decay Time / Sustain Level / Release Time offset |
| 80 / 82 / 84 / 86 | FEG Attack Time / Decay Time / Release Time / Depth offset |
| 88 / 90 | Cutoff Frequency / Resonance offset |
| 96 / 98 | USB Main / Assign Monitor Volume (direct 0…127) |

## 4.2.1 Structural metadata bytes ★★★★★

Fundamental bytes that control blob architecture. Must be set correctly when writing.

| abs | Field | Encoding | Evidence |
|---|---|---|---|
| 6695 | **Max active Part index** | u8, 1..16 (HIGHEST number, NOT count) | 4 multi-part files, 100% correlation |
| 6700 | **Engine Type (Part 1)** | u8 enum: 0=AWM2, 1=Drum, 2=FMX, 3=ANX | 30+ engine-specific files, 100% correlation |
| 12464..12465 | **Part 2 engine prefix** | u8 × 2, engine-specific in multi-part | Engine-discriminating in sub-blob 2 |

**Examples of Max Active Part:**

- Part 1 only → `blob[+6695] = 1`
- Parts 1+2 → `blob[+6695] = 2`
- Parts 3+5 (non-consecutive) → `blob[+6695] = 5` (= highest, not count of 2)

**Consequence for editor:**

```python
def set_part_metadata(blob, active_part_indices, engine_part1):
    """active_part_indices: list of 1-based part numbers
       engine_part1: 'AWM2', 'Drum', 'FMX', or 'ANX'"""
    blob[6695] = max(active_part_indices)
    blob[6700] = {'AWM2': 0, 'Drum': 1, 'FMX': 2, 'ANX': 3}[engine_part1]
```

## 4.3 Hardware Ribbon Control

Summary of Ribbon-related fields (all ★★★★★):

| abs | Field | Encoding | Default |
|---|---|---|---|
| 30 | ribbonAssign1Mode | bool | 1=Latch |
| 31 | ribbonAssign2Mode | bool | 1=Latch |
| 33 | ribbonMode (Hold/Reset) | bool | 1=Reset (0=Hold) |
| 57 | sliderDirReverse | bool | 0=Normal |
| 216 | ribbonGridMode | enum | 0=Continuous |

## 4.4 Assign Knob → Super Knob Link ★★★★★

8 bytes at `blob[40:48]`, one per Assign Knob 1–8 (ESP-verified: Assign Knob 3 = abs 42, Assign Knob 5 = abs 44). Scene Struct 1 holds a copy per scene.

| abs | Field | Encoding | Default |
|---|---|---|---|
| 40 + (k−1) | Assign Knob k → Super Knob link | u8 bool | 1 = On |
| 1717 + 71·(s−1) + (k−1) | copy for scene s in Scene Struct 1 | u8 bool | 1 |

```python
def get_sk_link_addr(knob, mirror=False):
    """knob = Assign Knob 1..8; mirror=True: copy in Scene Struct 1 (scene 1)."""
    base = 1717 if mirror else 40
    return base + (knob - 1)
```

## 4.5 Common FX Routing ★★★★★

| abs | Field | Encoding | Default |
|---|---|---|---|
| 112 | revReturn | direct | 64 |
| 114 | revPan | c64 | 64 (Center) |
| 118 | varReturn | direct | 96 |
| 120 | varPan | c64 | 64 |
| 122 | varToRevSend | direct | 0 |
| 124 | revSend | direct | 0 |
| 128 | sideChainMaster | enum 127=OFF, 17=Master | 127 |
| 130 | varSend | direct | 0 |

## 4.6 Common CC Numbers ★★★★★

Region `blob[152:184]`, all u8 direct (raw = MIDI CC#), stride 2 per field.

| abs | Field | Default | Status |
|---|---|---|---|
| 152 | ribbonCC | 16 | ★★★★★ |
| 154 | breathCC | 2 | ★★★★★ |
| 156 | footCtrl1CC | 11 | ★★★★★ |
| 158 | footCtrl2CC | 96 | ★★★★★ |
| 160 | assignSw1CC | 86 | ★★★★★ |
| 162 | assignSw2CC | 87 | ★★★★★ |
| 164 | fsAssignDest | enum | ★★★☆☆ |
| 166 | msTriggerCC | 89 | ★★★★★ |
| 168..182 | assignKnob1..8 CC | 17..24 (stride 2) | ★★★★★ |

**Hard-coded in firmware (NOT IN BLOB):**
- Scene CC (= 92)
- Super Knob CC (= 95)
- Footswitch Assign (= Arp Sw)

## 4.7 Per-Scene SuperKnob Value ★★★★★

8 × u16le at `blob[184:200]` (one u16le per scene).

| abs | Field | Encoding | Default |
|---|---|---|---|
| 184..185 | sceneSuperKnob_1 | u16le | 512 (mid) |
| 186..187 | sceneSuperKnob_2 | u16le | 512 |
| 188..189 | sceneSuperKnob_3 | u16le | 512 |
| ... | ... | ... | ... |
| 198..199 | sceneSuperKnob_8 | u16le | 512 |

```python
def get_scene_superknob_addr(scene):
    """scene = 1..8"""
    return 184 + (scene - 1) * 2
```

## 4.8 Reverb FX ★★★★★

Region `blob[376:428]` (52 bytes). 26 fields.

| abs | Field | Encoding |
|---|---|---|
| 34 | reverbOnOff (in toggle area) | bool, default 1 |
| 376 | reverbCategory | u8 enum |
| 377 | version byte | constant 1 |
| 380..381 | reverbType | u16le, default 32 |
| 382..383 | reverbPreset | u16le, default 10 |
| 384..426 | 22 × u16le params (Type-specific) | stride 2 |

For Shimmer Reverb type, the 22 parameters are: Shimmer Gain, Shimmer Fdbk, Shimmer HPF, Shimmer LPF, P1/P2 Balance, P1&P2 Panning, Pitch 1, Fine 1, Pitch 2, Fine 2, Cross-Feedback, Color, Reverb Time, Initial Delay, Diffusion, Size, P1&P2 Dly Ofs, Mod Depth, Mod Speed, AM Depth, AM Freq, AM Waveform. Other Reverb Types use the same slots with different interpretations.

## 4.9 Variation FX ★★★★★

Region `blob[432:484]` (52 bytes). 28 fields.

| abs | Field | Encoding |
|---|---|---|
| 35 | variationOnOff (in toggle area) | bool, default 1 |
| 432 | variationType | u8 enum |
| 436..482 | 24 × u16le params | stride 2 |

For M/S EQ Compressor type, the parameters match the Master FX layout (24-param template).

## 4.10 Master EQ ★★★★★ / ★★★★☆

Region `blob[560:593]`. Per-band stride is non-uniform (Low uses 8 bytes due to shelf type; others 6 bytes).

| abs | Field | Encoding | Default | Status |
|---|---|---|---|---|
| 560 | meqLowGain | c64 (±24 dB) | 64 | ★★★★★ |
| 562 | meqLowFreq | u8 logarithmic ~6 raw/oct | 12 | ★★★★★ |
| 564 | meqLowQ | direct (raw = UI × 10) | 7 (=0.7) | ★★★★★ |
| 566 | meqLowType | enum 0=Shelf, 1=Peak | 0 | ★★★★★ |
| 568 | meqLowMidGain | c64 | 64 | ★★★★★ |
| 570 | meqLowMidFreq | u8 logarithmic | 20 | ★★★★☆ |
| 572 | meqLowMidQ | u8 direct | 7 | ★★★★★ |
| 574 | meqMidGain | c64 | 64 | ★★★★★ |
| 576 | meqMidFreq | u8 logarithmic | 28 | ★★★★★ |
| 578 | meqMidQ | u8 direct | 7 | ★★★★★ |
| 580 | meqHiMidGain | c64 | 64 | ★★★★★ |
| 582 | meqHiMidFreq | u8 logarithmic | 44 | ★★★★☆ |
| 584 | meqHiMidQ | u8 direct | 7 | ★★★★★ |
| 586 | meqHighGain | c64 | 64 | ★★★★★ |
| 588 | meqHighFreq | u8 logarithmic | 52 | ★★★★★ |
| 592 | meqHighType | enum 0=Shelf, 1=Peak | 0 | ★★★★★ |

**Design note:** When Q is changed, the Type flag can auto-update (+566 = 0 → 1 at Q-max). UI logic: Q is meaningful only for Peak type, not Shelf.

**★★★★☆ predicted fields:** Lo Mid Freq (570) and Hi Mid Freq (582) lack dedicated clean-1-diff test files. The stride pattern (6-byte block for non-Low bands) makes the positions highly likely but not empirically proven. Candidates for future verification.

## 4.11 Master FX ★★★★★

Region `blob[598:650]` (52 bytes). 26 fields. Structure identical to Reverb/Variation FX.

| abs | Field | Encoding |
|---|---|---|
| 37 | masterFxOnOff (toggle) | bool, default 0=OFF |
| 598..599 | masterFxType | u16le, default 32 (M/S EQ Compressor=80) |
| 602..648 | 24 × u16le params | stride 2 |

For M/S EQ Compressor type: M/S Balance, M Threshold, M Makeup Gain, S Threshold, S Makeup Gain, Stereo Expand, Comp Type, M Comp Curve, S Comp Curve, M Gain, S Gain, EQ Position, M EQ Low Freq/Gain/Q, M EQ High Freq/Gain/Q, S EQ Low Freq/Gain/Q, S EQ High Freq/Gain/Q.

## 4.12 SuperKnob Mid-Position ★★★★★

Region `blob[670:723]`.

| abs | Field | Encoding | Default |
|---|---|---|---|
| 670..671 | commonSuperKnobValue | u16le | 512 |
| 672 | midPositionEnable | bool | 0 |
| 674..721 | 8 assigns × 6 bytes | stride 6 per assign | - |

Per assign (N=0..7), abs = 674 + N × 6:

| Relative | Field | Encoding | Default |
|---|---|---|---|
| +0 | AssignN LeftPosition | u8 | 0 |
| +2 | AssignN MidPosition | u16le | 512 |
| +4 | AssignN RightPosition | u16le | 1023 |

## 4.13 Region [732:766] [STRUKT] ★★★★★

34 bytes, structurally characterized but UI function not identified.

```
[732:760]  14 × u16le values
[760:766]  6-byte trailer
```

**Default values:** `[31, 31, 15, 7, 23, 7, 23, 15, 15, 23, 7, 23, 7, 15]`

Pattern: all values belong to the "8N − 1" family (possible bit-mask). UI function unknown. Patch editor: read and write back unchanged.

## 4.14 Audio In + Envelope Follower ★★★★★

| abs | Field | Encoding | Default |
|---|---|---|---|
| 48 | audioInInsASwitchCommon | bool | 1=ON |
| 49 | audioInInsBSwitchCommon | bool | 1=ON |
| 766 | **audioInVolume = EF AD Output Level** | direct (UI aliasing) | 100 |
| 768 | audioInPan | c64 | 64 (Center) |
| 770 | audioInRevSend | direct | 0 |
| 772 | audioInVarSend | direct | 0 |
| 774 | audioInInsConnect | enum 1=A→B (default), 2=B→A | 1 |
| 778 | audioInDryLevel | direct | 127 |
| 130 | Master Effect Envelope Follower Gain | raw = 2·dB + 64 | 64 (=0 dB) |
| 132 | Master Effect Envelope Follower Attack | 1 … 40 ms | |
| 134 | Master Effect Envelope Follower Release | 10 … 680 ms | |

**UI aliasing:**
- `blob[+766]` has two UI labels — "Audio In Volume" and "EF AD Output Level". Same physical byte.
- `blob[+48, +49]` (Common view) controls the same logical function as `blob[+6734, +6735]` (Part view, section 5.1). The UI has two paths for Audio In Insertion A/B switches.

**Audio In Mute & Solo — NOT IN BLOB ★★★★★:**
The Mute and Solo buttons on the Audio In row in the Mixing view (Audio tab) are **UI state**, not persisted data. Toggling Mute results in 0 signal-diffs in the entire blob. The editor does not need to handle these.

## 4.15 Common Assign Names ★★★★★

Region `blob[2280:2447]` (8 strings × 21 bytes = 168 bytes).

```
COMMON_ASSIGN_NAMES_BASE   = 2279
COMMON_ASSIGN_NAMES_STRIDE = 21
COMMON_ASSIGN_NAMES_LEN    = 16  # max chars
```

Default: "Assign 1", "Assign 2", ..., "Assign 8".

```python
def get_common_assign_name_addr(slot):
    """slot = 1..8. ASCII starts at +1 from base (length prefix at +0)."""
    return 2279 + 1 + (slot - 1) * 21
```

## 4.16 CA_PERF (Common Assigns Performance) ★★★★★

See section 7 — identical structure to CA_PART (difference: scope flag).

## 4.17 Stride-106 Zone/Control block [STRUKT]

5 groups × 8 blocks = 40 blocks total, ~3300 bytes:

| Group | Region | Block count |
|---|---|---|
| 1 | `[840:1710]` | 8 blocks |
| 2 | `[3186:4043]` | 8 blocks |
| 3 | `[4083:4943]` | 8 blocks |
| 4 | `[4943:5826]` | 8 blocks |
| 5 | `[5942:6700]` | 8 blocks |

**Hypothesis:** Per-part Aftertouch/Velocity tables or Mod Source mappings. UI function not identified. Patch editor: read/write verbatim.

## 4.X Control Assign — 32 slots ★★★★★

UI: **Common / Control / Control Assign**. Routes controllers (Mod Wheel, Assign Knobs, Aftertouch, Foot Controllers etc.) to parameters.

**Position:** `[2451:3155]` = 32 slots × 22 bytes, followed by the 24-byte trailer (section 7.7). This is CA_PERF; the slot layout is given in section 7.2 and is shared with CA_PART (Part Common rel 1519).

Evidence: `Test-AWM2-Control-ControlAssign-Source_ModWheel_Detsination1_Volume_CurveType_Bell_Polarity_Bi_Param1_4_Param2_3.Y2L` sets Source = ModWheel (rel +3 = 1), Param1 = 4 (rel +11), Polarity = Bi (rel +15), Curve Type = Bell (rel +9 = 3) and Param2 = 3 (rel +13).

---

# 5. Part Common (Sub-blob 2..N) ★★★★★

Each Part Common is **5765 bytes** (sub-blob payload + 27-byte header).

The structure is shared by AWM2, FM-X, AN-X (with slight engine-specific interpretation in a few fields), and partially shared by Drum (which has its own layout for some byte ranges — see section 13.3).

## 5.1 Part Common single fields (Part 1, abs) ★★★★★

Absolute addresses for Part 1; Part N adds `(N-1) * 5765`. Rows marked ESP are measured in ESP (complete list: `ESP_ENGINE_REFERENCE.md` §5); the other rows come from controlled binary tests.

| abs | rel | Field | Encoding | Source |
|---|---|---|---|---|
| 6731 | 30 | Part Mode | 0=Internal, 1=External | ESP |
| 6732 | 31 | Keyboard Control Switch | 0=OFF, 1=ON | ESP |
| 6733 | 32 | Mute Switch | 0=OFF, 1=ON | ESP |
| 6734 | 33 | Insertion FX A Switch | 0=OFF, 1=ON | ESP |
| 6735 | 34 | Insertion FX B Switch | 0=OFF, 1=ON | ESP |
| 6736 | 35 | Element Pan Switch | 0=OFF, 1=ON | ESP |
| 6737 | 36 | Motion Seq Part Switch | 0=OFF, 1=ON | ESP |
| 6738 | 37 | Key Assign Mode | 0=Single, 1=Multi | ESP |
| 6739 | 38 | Mono/Poly | bool | binary test |
| 6740 | 39 | Part Portamento Switch | bool | binary test |
| 6744 | 43 | Receive Switches (26, rel 43–70) | bool block | binary test |
| 6775 | 74 | Program Change Switch (external mode) | bool | binary test |
| 6776 | 75 | Bank Select Switch (external mode) | bool | binary test |
| 6790 | 89 | Pan Switch (external mode) | bool | binary test |
| 6791 | 90 | Volume/Expression Switch (external mode) | bool | binary test |
| 6801 | 100 | Arpeggio Part Switch | bool | binary test |
| 6802 | 101 | Arp Play Only | bool | binary test |
| 6819 | 118 | Velocity Limit Low | u8 | binary test |
| 6821 | 120 | Velocity Limit High | u8 | binary test |
| 6827 | 126 | Velocity Depth | raw = v + 64 | binary test |
| 6829 | 128 | Velocity Offset | raw = v + 64 | binary test |
| 6831 | 130 | Volume | raw = v | ESP |
| 6833 | 132 | Pan | raw = v +64 | ESP |
| 6835 | 134 | Reverb Send | raw = v | ESP |
| 6837 | 136 | Variation Send | raw = v | ESP |
| 6839 | 138 | Dry Level | raw = v | ESP |
| 6841 | 140 | Envelope Follower Gain | raw = 2·v +64 | ESP |
| 6843 | 142 | Envelope Follower Attack | ESP table | ESP |
| 6845 | 144 | Envelope Follower Release | ESP table | ESP |
| 6847 | 146 | Part Output | enum (0 = Main L&R, 9 = USB1&2, 125 = Off) | binary test |
| 6849 | 148 | AEG Attack Time | raw = v +64 | ESP |
| 6851 | 150 | AEG Decay Time | raw = v +64 | ESP |
| 6853 | 152 | AEG Sustain Level | raw = v +64 | ESP |
| 6855 | 154 | AEG Release Time | raw = v +64 | ESP |
| 6857 | 156 | FEG Attack Time | raw = v +64 | ESP |
| 6859 | 158 | FEG Decay Time | raw = v +64 | ESP |
| 6861 | 160 | FEG Sustain Level | raw = v +64 | ESP |
| 6863 | 162 | FEG Release Time | raw = v +64 | ESP |
| 6865 | 164 | FEG Depth | raw = v +64 | ESP |
| 6867 | 166 | Filter Cutoff Frequency | raw = v +64 | ESP |
| 6869 | 168 | Filter Resonance/Width | raw = v +64 | ESP |
| 6901 | 200 | Element Count (AWM2) | 1–128 | ESP state |
| 6903 | 202 | Pitch Control Group | enum | binary test |
| 6913 | 212 | Pitch Bend Range Upper | raw = semitones + 64 | binary test |
| 6915 | 214 | Pitch Bend Range Lower | raw = semitones + 64 | binary test |
| 6921 | 220 | Portamento Time | u8 | binary test |
| 6923 | 222 | Portamento Mode | 0 = Fingered, 1 = Full | binary test |
| 7273 | 572 | Tx/Rx Channel | enum | binary test |

The Part Common also holds the Part LFO, Motion Sequencer, EQ and insertion fields in sections 5.2..5.12.

## 5.2 Part LFO (all engines) ★★★★★

The Part LFO is part of Part Common and has the same addresses for AWM2, FM-X, AN-X and Drum.

| abs (Part 1) | rel | Bytes | Field (ESP name) | Display | Encoding |
|---|---|---|---|---|---|
| 6770 | 69 | 1 | LFO Tempo Sync | OFF … ON | 0=OFF, 1=ON |
| 6771 | 70 | 1 | LFO Loop Switch | Loop on … Loop off | 0=Loop on, 1=Loop off |
| 7199 | 498 | 1 | LFO Phase | 0° … 270° | 0=0°, 1=90°, 2=120°, 3=180°, 4=240°, 5=270° |
| 7201 | 500 | 1 | LFO Wave | Triangle … User | enum 0=Triangle … 12=User |
| 7203 | 502 | 1 | LFO Speed | 0 … 63 | raw = v |
| 7205 | 504 | 1 | LFO Tempo Speed | 1/16 … 1/4 x 64 | enum 5=1/16 … 24=1/4 x 64 |
| 7207 | 506 | 1 | LFO Delay Time | 0 … 127 | raw = v |
| 7209 | 508 | 1 | LFO Fade In Time | 0 … 127 | raw = v |
| 7211 | 510 | 1 | LFO Hold Time | 0 … Hold | enum 0=0 … 127=Hold |
| 7213 | 512 | 1 | LFO Fade Out Time | 0 … 127 | raw = v |
| 7215 | 514 | 1 | LFO Key On Reset | Off … 1st-On | 0=Off, 1=Each-On, 2=1st-On |
| 7265 | 564 | 1 | LFO Random Speed Depth | 0 … 127 | raw = v |

Destinations (rel +516 … +526, not ESP parameters): destination n at rel `+516 + 4·(n−1)`, depth at `+518 + 4·(n−1)`. FM-X special destinations: 70 = Pan, 72 = Filter Cutoff, 74 = Feedback, 75 = Op Freq, 77 = Op Detune, 78 = Op Level.

## 5.3 Part envelope follower and mixer ★★★★★

| abs (Part 1) | rel | Bytes | Field (ESP name) | Display | Encoding |
|---|---|---|---|---|---|
| 6831 | 130 | 1 | Volume | 0 … 127 | raw = v |
| 6833 | 132 | 1 | Pan | L63 … R63 | raw = v +64 |
| 6835 | 134 | 1 | Reverb Send | 0 … 127 | raw = v |
| 6837 | 136 | 1 | Variation Send | 0 … 127 | raw = v |
| 6839 | 138 | 1 | Dry Level | 0 … 127 | raw = v |
| 6841 | 140 | 1 | Envelope Follower Gain | -24.0dB … 24.0dB | raw = 2·v +64 |
| 6843 | 142 | 1 | Envelope Follower Attack | 1ms … 40ms | ESP table |
| 6845 | 144 | 1 | Envelope Follower Release | 10ms … 680ms | ESP table |

## 5.4 Part Motion Sequencer and Assignable Knobs ★★★★★

| abs (Part 1) | rel | Bytes | Field (ESP name) | Display | Encoding |
|---|---|---|---|---|---|
| 6871 | 170 | 2 | Assignable Knob 1 Value | 0 … 1023 | raw = v |
| 6873 | 172 | 2 | Assignable Knob 2 Value | 0 … 1023 | raw = v |
| 6875 | 174 | 2 | Assignable Knob 3 Value | 0 … 1023 | raw = v |
| 6877 | 176 | 2 | Assignable Knob 4 Value | 0 … 1023 | raw = v |
| 6879 | 178 | 2 | Assignable Knob 5 Value | 0 … 1023 | raw = v |
| 6881 | 180 | 2 | Assignable Knob 6 Value | 0 … 1023 | raw = v |
| 6883 | 182 | 2 | Assignable Knob 7 Value | 0 … 1023 | raw = v |
| 6885 | 184 | 2 | Assignable Knob 8 Value | 0 … 1023 | raw = v |
| 6889 | 188 | 1 | Motion Seq Amplitude | -127 … +127 | raw = v +128 |
| 6891 | 190 | 1 | Motion Seq Pulse Shape | -100 … +100 | raw = 0.5·v +64 |
| 6893 | 192 | 1 | Motion Seq Smooth | -127 … +127 | raw = v +128 |
| 6895 | 194 | 1 | Motion Seq Random | 0 … 127 | raw = v |

## 5.5 Part AEG / FEG / filter offsets (all engines) ★★★★★

| abs (Part 1) | rel | Bytes | Field (ESP name) | Display | Encoding |
|---|---|---|---|---|---|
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

The engine-specific envelopes and filters are in the engine block (§10–13).

## 5.6 Part Pitch Bend / Detune / Note Shift ★★★★★

| abs (Part 1) | rel | Bytes | Field (ESP name) | Display | Encoding |
|---|---|---|---|---|---|
| 6917 | 216 | 1 | Detune | -12.8Hz … +12.7Hz | raw = 10·v +128 |
| 6919 | 218 | 1 | Note Shift | -48 … +48 | raw = v +64 |
| 6913 | 212 | 1 | Pitch Bend Range Upper (not an ESP parameter) | | raw = semitones + 64 |
| 6915 | 214 | 1 | Pitch Bend Range Lower (not an ESP parameter) | | raw = semitones + 64 |

## 5.7 Part 3-band EQ ★★★★★

| abs (Part 1) | rel | Bytes | Field (ESP name) | Display | Encoding |
|---|---|---|---|---|---|
| 6939 | 238 | 1 | 3-band EQ Low Frequency | 50.1Hz … 2.00kHz | ESP table |
| 6941 | 240 | 1 | 3-band EQ Low Gain | -12.00dB … +12.00dB | raw = 2.6667·v +64 |
| 6943 | 242 | 1 | 3-band EQ Mid Frequency | 139.7Hz … 10.1kHz | ESP table |
| 6945 | 244 | 1 | 3-band EQ Mid Gain | -12.00dB … +12.00dB | raw = 2.6667·v +64 |
| 6947 | 246 | 1 | 3-band EQ Mid Q | 0.7 … 10.3 | raw = 3.2218·v -2.2502 |
| 6949 | 248 | 1 | 3-band EQ High Frequency | 503.8Hz … 14.0kHz | ESP table |
| 6951 | 250 | 1 | 3-band EQ High Gain | -12.00dB … +12.00dB | raw = 2.6667·v +64 |

## 5.8 Part 2-band EQ, legato and insertion routing ★★★★★

| abs (Part 1) | rel | Bytes | Field (ESP name) | Display | Encoding |
|---|---|---|---|---|---|
| 6931 | 230 | 1 | Legato Slope | 0 … 7 | 0=0, 1=1, 2=2, 3=3, 4=4, 5=5, 6=6, 7=7 |
| 6935 | 234 | 1 | Ins to Reverb Send Level | 0 … 127 | raw = v |
| 6937 | 236 | 1 | Ins to Variation Send Level | 0 … 127 | raw = v |
| 6953 | 252 | 1 | 2-band EQ 1 Type | Thru … Peak/Dip | 0=Thru, 1=LPF, 2=HPF, 3=Low Shelf, 4=Hi Shelf, 5=Peak/Dip |
| 6955 | 254 | 1 | 2-band EQ 1 Frequency | 63.0Hz … 18.0kHz | ESP table |
| 6957 | 256 | 1 | 2-band EQ 1 Gain | -12.0dB … +12.0dB | raw = 2·v +64 |
| 6959 | 258 | 1 | 2-band EQ 1 Q | 0.1 … 12.0 | raw = 10·v |
| 6961 | 260 | 1 | 2-band EQ 2 Type | Thru … Peak/Dip | 0=Thru, 1=LPF, 2=HPF, 3=Low Shelf, 4=Hi Shelf, 5=Peak/Dip |
| 6963 | 262 | 1 | 2-band EQ 2 Frequency | 63.0Hz … 18.0kHz | ESP table |
| 6965 | 264 | 1 | 2-band EQ 2 Gain | -12.0dB … +12.0dB | raw = 2·v +64 |
| 6967 | 266 | 1 | 2-band EQ 2 Q | 0.1 … 12.0 | raw = 10·v |
| 6969 | 268 | 1 | 2-band EQ Output Level | -12.0dB … +12.0dB | raw = 2·v +64 |
| 6971 | 270 | 1 | Insertion-A Side Chain Part | Part 1 … Off | enum 0=Part 1 … 127=Off |
| 6973 | 272 | 1 | Insertion-B Side Chain Part | Part 1 … Off | enum 0=Part 1 … 127=Off |

## 5.9 Arp Common ★★★★★

Per-Part Arp Common (34 fields). See full list in section 19.

| Rel | Field | Encoding | Default |
|---|---|---|---|
| +73..+74 | partArpVelLimitLow/High | u8 | 1/127 |
| +75..+76 | partArpNoteLimitLow/High | MIDI | 0/127 |
| +77 | partArpKeyMode | enum | 0 |
| +78 | partArpUnit | enum | 0 |
| +79 | partArpSwing | c64 | 64 |
| +80 | partArpOctaveRange | c64 | 64 |
| +82 | partArpQuantizeValue | enum | 0 |
| +83 | partArpQuantizeStrength | direct | 0 |
| +84 | partArpPlayOnly | bool | 0 |
| ... | (additional Arp params) | ... | ... |

## 5.10 Region [7094:7165] — Arp Individual data [STRUKT]

71 bytes of Arp-related individual phrase data. Structurally identified, UI function not fully mapped at field level. Patch editor: read/write verbatim.

## 5.11 Part Assign Names ★★★★★

8 strings × 21 bytes per Part. Stride 21, max 16 chars per name.

```python
def get_part_assign_name_addr(part, slot):
    """part = 1..N, slot = 1..8"""
    part_base = 6708 + (part - 1) * 5765
    return part_base + ASSIGN_NAMES_REL + 1 + (slot - 1) * 21
```

## 5.12 CA_PART (Per-Part Common Assigns) ★★★★★

See section 7 — same structure as CA_PERF. CA_PART has 8 slots per Part.

## 5.13 AWM2 Control Source block ★★★★☆

AWM2-specific 8-source control routing structure within Part Common.

Each source has: id, depth, polarity, curve. 8 sources × 5 bytes = 40 bytes.

| Rel | Field |
|---|---|
| +0 | source_id (enum: ModWheel, AfterTouch, etc.) |
| +1 | depth |
| +2 | polarity (Uni/Bi) |
| +3 | curve_type |
| +4 | reserved |

The exact rel offset within Part Common depends on the AWM2 sub-layout; refer to the AWM2 engine section (12) for details.

---

# 6. Receive Switch per Part ★★★★★

Each Part has a Receive Switch (RcvSw) bitmap controlling which MIDI controllers it responds to.

## 6.1 Block architecture

```
RCV_SW_BLOCK_SIZE = 26 bytes per Part
```

The 26-byte block contains one bit per receivable controller (Pitch Bend, Modulation Wheel, Sustain, Sostenuto, Soft Pedal, Foot Controller 1/2, Breath, Expression, Pan, Volume, etc.).

The block layout is **identical across all 4 engines** (AWM2/AN-X/FM-X/Drum).

## 6.2 RcvSw positions (26/26 mapped)

| Rel | Field | Encoding | Default |
|---:|---|---|---:|
| +0 | rcvSw_PitchBend | bool | 1 |
| +1 | rcvSw_ModWheel | bool | 1 |
| +2 | rcvSw_AfterTouch | bool | 1 |
| +3 | rcvSw_PolyAT | bool | 1 |
| +4 | rcvSw_ChannelAT | bool | 1 |
| +5 | rcvSw_Sustain | bool | 1 |
| +6 | rcvSw_Sostenuto | bool | 1 |
| +7 | rcvSw_SoftPedal | bool | 1 |
| +8 | rcvSw_FootCtrl1 | bool | 1 |
| +9 | rcvSw_FootCtrl2 | bool | 1 |
| +10 | rcvSw_FootSwitch | bool | 1 |
| +11 | rcvSw_Breath | bool | 1 |
| +12 | rcvSw_Volume | bool | 1 |
| +13 | rcvSw_Pan | bool | 1 |
| +14 | rcvSw_Expression | bool | 1 |
| +15 | rcvSw_Bank | bool | 1 |
| +16 | rcvSw_Program | bool | 1 |
| +17 | rcvSw_RPN_NRPN | bool | 1 |
| +18 | rcvSw_Asw1 | bool | 1 |
| +19 | rcvSw_Asw2 | bool | 1 |
| +20 | rcvSw_Ribbon | bool | 1 |
| +21 | rcvSw_MS_Trigger | bool | 1 |
| +22..+25 | (reserved) | bool | 1 |

## 6.3 RcvSw helpers

```python
RCV_SW_BLOCK_REL = 5648  # within Part Common
RCV_SW_BLOCK_SIZE = 26

def get_rcv_sw_addr(part, controller_idx):
    """part = 1..N, controller_idx = 0..25"""
    part_base = 6701 + (part - 1) * 5765
    return part_base + RCV_SW_BLOCK_REL + controller_idx
```

## 6.4 RcvSw — NOT IN BLOB ★★★★★

Some receive switches visible in the UI are **not** stored in the Performance blob:
- Master Tune (global system setting in ESYS/DSYS)
- MIDI Channel In/Out (global, not per-Performance)
- Local Control On/Off (UI state)

These are not Performance-level data and should not be edited via the per-Performance blob.

---

# 7. Common Assigns (CA structures) ★★★★★

## 7.1 CA constants

```python
CA_PERF_BASE = 2451      # 32 slots × 22 bytes
CA_PART_BASE_REL = 1519  # within Part Common (abs 8220 for Part 1), 32 slots × 22 bytes
CA_STRIDE = 22
CA_PERF_COUNT = 32
CA_PART_COUNT = 32
```

## 7.2 CA slot layout (22 bytes per slot) ★★★★★

| Rel | Field | Encoding | Default |
|---:|---|---|---|
| +0 | header | u8 | 18 |
| +1 | sw (enabled) | bool | 0 = Off |
| +3 | source | enum (CA_SOURCE, section 7.4) | 8 (CA_PERF) / 1 (CA_PART) |
| +5 / +6 | destination lo / hi | idx = lo + hi × 256 (section 7.5) | 1 / 0 |
| +9 | curveType | enum (section 7.6) | 0 |
| +11 | param1 | direct | 5 |
| +13 | param2 | direct | 0 |
| +15 | polarity | bool 0 = UNI, 1 = BI | 0 |
| +17 | depth | u16le, raw = depth + 128 | 192 (0xC0) |

Rel +17 varies in active slots (observed 148, 162 and 168) and is written by the Sysex Converter as `depth + 128` from the legacy Ratio value. Its label in the ESP UI is not confirmed. Rel +0 (18) is constant in all observed slots. Curve Type at +9 and Param2 at +13 are ESP-verified (Dogleg: +9 = 4, +11 = 7, +13 = 3).

## 7.3 Difference CA_PERF vs CA_PART

Same slot layout; the default Source (rel +3) differs:
- **CA_PERF:** rel +3 = 8 (AsgnKnob1) in all 32 slots
- **CA_PART:** rel +3 = 1 (ModWheel) in all 32 slots

## 7.4 CA Source enum

42 controller sources are defined. See `ysfc_enums/controllers.py` (`CONTROLLER_SOURCES`).

Common values:
- 0 = Pitch Bend
- 1 = Mod Wheel
- 2 = After Touch
- 8 = None
- 17..24 = Assign Knob 1..8

## 7.5 CA Destination enum (verified subset)

The complete list has 414 entries (see `CONTROLLER_DESTINATIONS`).

### Encoding (critical!)

Destination consists of **two bytes**: `destination_lo` (+5) and `destination_hi` (+6):

```
CONTROLLER_DESTINATIONS_idx = destination_lo + destination_hi * 256
```

- For destinations with index **0..255**: write the value in `destination_lo`, `destination_hi=0`
- For destinations with index **256..511** (Performance, MS, Arp, Per-Part Assign Knobs): write `destination_lo = (idx − 256)`, `destination_hi = 1`

Quick reference:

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

## 7.6 CA CurveType enum (Preset bank, ESP-verified)

| value | Curve |
|---|---|
| 0 | Standard |
| 1 | Sigmoid |
| 2 | Threshold |
| 3 | Bell |
| 4 | Dogleg |
| 5 | FM |
| 6 | AM |
| 7 | M |
| 8 | Discrete Saw |
| 9 | Smooth Saw |
| 10 | Triangle |
| 11 | Square |
| 12 | Trapezoid |
| 13 | Tilt Sine |
| 14 | Bounce |
| 15 | Resonance |
| 16 | Sequence |
| 17 | Hold |
| 18 | Harmonic |
| 19 | Steps |

## 7.7 Block-end signature (trailer)

Each CA slot ends with byte `0xC0` (192) at rel +16 — this is the "endmark" that delimits one slot from the next. Always preserved.

---

# 8. Scene Structures ★★★★★

Two separate structures: Scene Struct 1 (performance-global flags) and Scene Struct 2 (per-Part Lane snapshots).

## 8.1 Scene Struct 1 — performance-global ★★★★★

```
SCENE_STRUCT1_BASE   = 1710
SCENE_STRUCT1_STRIDE = 71
SCENE_COUNT          = 8
```

**Region:** `blob[1710:2278]` = 568 bytes (8 scenes × 71 bytes).

**Per-scene fields (9 fields within 71-byte record):**

| Relative | Field | Encoding | Default |
|---|---|---|---|
| +0 | sceneArp | bool | 0 |
| +1 | sceneMotionSeq | bool | 0 |
| +2 | sceneSuperKnob | bool | 0 |
| +3 | sceneMixing | bool | 0 |
| +4 | sceneAEG | bool | 0 |
| +5 | sceneArpMsFx | bool | 0 |
| +6 | sceneSuperKnobLink | bool | 0 |
| +15 | sceneKbdCtrl | bool | 0 |
| +16 | sceneNoteLimit | bool | 0 |

**Per-scene SuperKnob value mirror:** `blob[+1710 + N*71 + 25..26]` (u16le, same data as per-scene SK array at abs 184).

```python
def scene_struct1_abs(field_name, scene_idx):
    """scene_idx: 0..7"""
    return 1710 + scene_idx * 71 + SCENE_STRUCT1_FIELDS[field_name]
```

**Cross-scene verification:**
- Scene 4 SuperKnob @ 1925 = 1710 + 3×71 + 2 ✓
- Scene 8 ArpMsFx @ 2212 = 1710 + 7×71 + 5 ✓
- Scene 8 SuperKnob @ 2209 = 1710 + 7×71 + 2 ✓

## 8.2 Scene Struct 2 — per-Part Lane ★★★★★

```
SCENE_STRUCT2_BASE   = 7421
SCENE_STRUCT2_STRIDE = 84
```

**Region:** `blob[7421:8093]` = 672 bytes (8 scenes × 84 bytes).

**Per-scene fields (11 fields):**

| Relative | Field | Live mirror abs | Encoding |
|---|---|---|---|
| +0 | sceneSwing | 6887 | c128 |
| +2 | sceneUnit | 7097 | enum |
| +4 | sceneGateTime | 7119 | direct |
| +6 | sceneVelocity | 7117 | direct |
| +8 | sceneAmp | 6889 | c128 |
| +10 | sceneShape | 6891 | c64 |
| +12 | sceneSmooth | 6893 | c128 |
| +14 | sceneRandom | 6895 | direct |
| +20 | sceneNoteLimitLow | 6823 | MIDI note |
| +22 | sceneNoteLimitHigh | 6825 | MIDI note |
| +24 | sceneNoteShift | 6919 | c64 |

**Note:** KbdCtrl and NoteLimit per-part toggles are in **Struct 1** (rel 15, 16), not in Struct 2. The UI listing is confusing on this point.

## 8.3 Side effects during scene editing

- `blob[+32]` changes during Scene Common Offset toggle (performance-level master switch)
- `blob[+7417]` changes when Scene1 AEG Offset is turned Off (160→115, mechanism unknown)
- `blob[+7419]` changes on every per-part scene edit (modified flag, +1)

---

# 9. MS Sequencer ★★★★★

Region: `blob[8929:12404]` (in Part Common). Stride **884 bytes per lane** × 4 lanes.

**Lane bases (Part 1):**

| Lane | Base (abs) |
|---|---|
| Lane 1 | 8929 |
| Lane 2 | 9813 |
| Lane 3 | 10697 |
| Lane 4 | 11581 |

(Difference 884 ✓ verified across all 4 lanes.)

## 9.1 Per-lane offsets (relative from lane base) ★★★★★

| Rel | Field | Encoding | Default |
|---|---|---|---|
| +0 | LaneSwitch | bool | 0 |
| +1 | MSFXSwitch | bool | 1 |
| +2 | Trigger | bool | 0 |
| +3 | Loop | bool | 1 |
| +8 | SyncSwitch | bool | 0 |
| +10 | Speed | u8 direct | 63 |
| +12 | Sync_Tempo_Unit | u8 (3=default, 9=400%) | 3 |
| +14 | KeyOnReset | u8 (0=Off, 2=1stOn) | 0 |
| +16 | LaneVelLimit_Low | direct | 1 |
| +18 | LaneVelLimit_High | direct | 127 |
| +20 | DelayTime | direct | 0 |
| +22 | DelaySteps | direct | 0 |
| +24 | FadeInTime | direct | 0 |
| +26 | FadeInSteps | direct | 0 |
| +36 | Amp | direct | 127 |
| +38 | Smooth | direct | 0 |
| +42 | Polarity | bool (0=UNI, 1=BI) | 0 |
| +44 | MSGrid | u8 (3=default, 1=60) | 3 |
| +116 | PulseA Type | u8 (0=Standard, 2=Threshold) | 0 |
| +118 | PulseA Prm1 | direct | 5 |
| +120 | PulseA Prm2 | direct | 0 |
| +122 | ControlA Switch | bool | 1 |
| +124 | ControlA ControlSwitch | bool | 0 |
| +128 | PulseB Type | u8 | 0 |
| +130 | PulseB Prm1 | direct | 5 |
| +132 | PulseB Prm2 | direct | 0 |
| +134 | ControlB Switch | bool | 1 |
| +136 | ControlB ControlSwitch | bool | 0 |

## 9.2 Common Motion Sequencer (Performance Common) ★★★★★

Six Performance Common fields control Motion Seq globally for the entire Performance.

**UI name vs internal terminology:** In the UI view "Motion Seq > Common / Lane" the section is called "Common". These fields are **not per-Lane** — they apply to all Lanes and all Parts. The correct name is "Common Motion Seq" or "Performance MS".

| abs | Field | Encoding | Default |
|---|---|---|---|
| 100..101 | Common MS Swing | u16le c128 | 128 |
| 102 | Common MS Unit | u8 enum (3=1/16, 0=50%) | 3 |
| 358 | ArpSelect | u8 0-indexed | 0 (=Arp1) |
| 360 | SyncQuantize | u8 | 0 (=OFF) |
| 654 | MSSelect | u8, 0-indexed | 0 (=MS1) | ★★★★★ ESP |
| 656..657 | Common MS Amplitude | u16le c128 | 128 |
| 658..659 | Common MS Shape | u16le c64 | 64 |
| 660..661 | Common MS Smooth | u16le c128 | 128 |
| 662..663 | Common MS Random | u16le c128 | 128 |

## 9.3 Part Motion Sequencer (Part Common) ★★★★★

Six Part Common fields that control Motion Seq for the entire Part (all 4 Lanes in the part). In the UI view these appear under the "Part" section, distinct from the "Common" section above.

The View Lane dropdown does **not** affect these bytes — it only controls the Edit Part Sequencer view's display.

| abs (Part 1) | Rel (sub-blob +N) | Field | Encoding | Default |
|---:|---:|---|---|---:|
| 6887..6888 | +186 | Part MS Swing | u16le c128 | 128 |
| 6889..6890 | +188 | Part MS Amplitude | u16le c128 | 128 |
| 6891..6892 | +190 | Part MS Shape | u16le c64 | 64 |
| 6893..6894 | +192 | Part MS Smooth | u16le c128 | 128 |
| 6895 | +194 | Part MS Random | u8 direct 0..100 | 0 |
| 7097 | +396 | Part MS Unit | u8 enum (3=1/16, 0=50%) | 3 |

**Stride:** 5765 bytes between parts (Part 2 Swing @ 12652 = 6887 + 5765).

**Shared offsets:** `abs 6887` is shared with "Arp Swing" (same byte used for both functions). `abs 7097` is shared with "Arp Unit".

## 9.4 Per-lane data (Lane block) ★★★★★

| abs | Field | Encoding | Default |
|---|---|---|---|
| 12753 | Part seq-field | u8 (3=default, 4=seq-sync) | 3 |
| 13116 | Part arp-field | u8 (0=default, 9=arp-active) | 0 |

---

# 10. Engine data: AN-X ★★★★★

Measured in ESP (`ESP_ENGINE_REFERENCE.md` §6). Block 689 bytes, magic 110. abs values are for Part 1 of a one-Part performance (ESP rel 0 = 12465); other Parts: `esp_layout.field_offset()`.

```
u32 110 | 110 B pre-oscillator                                       rel 0–109
u32 3   | 3 × oscillator: u32 39 | 39 flags | u32 78 | 78 B data      O1 data rel 161 (abs 12626), stride 125
u32 2   | 2 × filter:     u32 39 | 39 flags | u32 30 | 30 B data      F1 data rel 540 (abs 13005), stride 77
u32 34  | 34 B modifier                                                 data rel 651–684 (abs 13116)
```

## 10.1 Oscillator (OSC1; OSCn = + 125·(n−1)) ★★★★★

| abs (Part 1) | rel | Bytes | Field (ESP name) | Display | Encoding |
|---|---|---|---|---|---|
| 12626 | 0 | 1 | Oscillator Wave | Saw1 … Sine | 0=Saw1, 1=Saw2, 2=Square, 3=Triangle, 4=Sine |
| 12628 | 2 | 1 | Oscillator Octave | 64' … 1' | 0=64', 1=32', 2=16', 3=8', 4=4', 5=2', 6=1' |
| 12630 | 4 | 2 | Oscillator Pitch | -1200cent … +1200cent | ESP table |
| 12632 | 6 | 2 | Oscillator Pitch EG Depth | -4800cent … +4800cent | ESP table |
| 12634 | 8 | 2 | PEG Depth / Vel Sensitivity | -255 … +255 | raw = v +256 |
| 12636 | 10 | 2 | Oscillator Pitch LFO Depth | -4800cent … +4800cent | ESP table |
| 12638 | 12 | 1 | Oscillator Self Sync Pitch | 0cent … 4800cent | raw = 0.04·v |
| 12640 | 14 | 2 | Sync Pitch Vel Sensitivity | -255 … +255 | raw = v +256 |
| 12642 | 16 | 2 | Osc Self Sync EG Depth | -4800cent … +4800cent | raw = 0.04·v +256 |
| 12644 | 18 | 2 | Osc Self Sync LFO Depth | -4800cent … +4800cent | raw = 0.04·v +256 |
| 12646 | 20 | 1 | Oscillator Pulse Width | 1.0% … 99.0% | ESP table |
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

## 10.2 Filter (F1; F2 = + 77) ★★★★★

| abs (Part 1) | rel | Bytes | Field (ESP name) | Display | Encoding |
|---|---|---|---|---|---|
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

## 10.3 Modifier (Wave Folder, Modifier EG, Modifier LFO) ★★★★★

| abs (Part 1) | rel | Bytes | Field (ESP name) | Display | Encoding |
|---|---|---|---|---|---|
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

## 10.4 Pre-oscillator area ★★★★★

| abs (Part 1) | rel | Bytes | Field (ESP name) | Display | Encoding |
|---|---|---|---|---|---|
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

The Part Common AEG offsets (6849–6855) and the Amplitude EG above (12553–12561) are separate controls.

## 10.5 Unit flags

Every oscillator and filter starts with `u32 39` and 39 on/off flags (default 1): OSC1 12579–12621, OSC2 12704–12746, OSC3 12829–12871, F1 12958–13000, F2 13035–13077. ESP does not expose them; keep them unchanged. They are the *Controller Box Switch* blocks of the MODX M Data List.

## 10.6 Part LFO destinations for AN-X ★★★★★

The Part LFO destination rows are Part Common fields (rel +516/+518, +520/+522, +524/+526; §5.2) with the same addresses for all engines. AN-X destination values include Osc Level = 83 and InsA Param 3/5/7 = 3/5/6. Per-oscillator depth ratios are not identified in ESP; OSC rel +67/+69/+71 are the high bytes of Oscillator LFO Phase/Delay/Fade In.

## 10.9 AWM2 Element Count ★★★★★

An AWM2 Part holds 1–128 elements (**Element Count** in ESP Part Settings). The count is stored in Part Common rel 200 (abs 6901 for Part 1; non-AWM2 parts keep 8) and as the AWM2 block magic (u32 at block start + 1, low byte abs 12464 for Part 1 of a one-Part performance). Each element is 313 bytes; the block is 4 + 313·n bytes and every following byte moves by (n − 8)·313. Element n data = block start + 9 + (n − 1)·313 (Part 1: 12469 + (n − 1)·313). Drum, FM-X (8 operators) and AN-X (3 oscillators) have fixed block sizes.

---

# 11. Engine data: AWM2 ★★★★★

Block 4 + 313·n bytes, magic = Element Count n (1–128). Measured in ESP by byte sweeps (`ESP_ENGINE_REFERENCE.md` §8).

```
u32 n (Element Count)
n × element (313 B):
   u32 43  | 43 B   rel 0–42:    switches (rel 0, 1, 2, 6) + 39 flags (rel 3–5, 7–42)
   u32 40  | 40 B   rel 47–86:   group, waveform, pan, XA, limits, connect, key on delay
   u32 54  | 54 B   rel 91–144:  amplitude, AEG, level scaling
   u32 48  | 48 B   rel 149–196: pitch, PEG
   u32 108 | 108 B  rel 201–308: filter, FEG, filter scaling, element EQ, element LFO
```

Sub-block lengths sit at rel 43–46, 87–90, 145–148 and 197–200; rel 309–312 is the `u32 43` of the next element. Fields in sub-blocks 2–5 are u16 LE; write the high byte as 0 except waveform (0–29), cutoff and HPF (0–3).

## 11.1 Element fields ★★★★★

| rel | Bytes | Field | Encoding / range | Status | Note |
|---|---|---|---|---|---|
| 0 | 1 | Element Switch | 0/1 | ESP audible |  |
| 1 | 1 | Key On Delay Tempo Sync | 0/1 | ESP audible |  |
| 2 | 1 | Half Damper Switch | 0/1 | ESP offset |  |
| 6 | 1 | Extended LFO Switch | 0/1 | ESP offset | selects LFO speed rel 289 (normal) or rel 307 (extended) |
| 49 | 2 | Element Group | 0–7 | ESP range |  |
| 51 | 2 | Waveform Number | u16, high byte 0–29 | ESP audible | high byte in use |
| 59 | 2 | Pan | raw = v + 64 | ESP audible |  |
| 61 | 2 | Random Pan | 0–127 | ESP offset |  |
| 63 | 2 | Alternate Pan | raw = v + 64 | ESP audible |  |
| 65 | 2 | Scaling Pan | raw = v + 64 | ESP audible |  |
| 67 | 2 | XA Control | 0–7 | ESP audible |  |
| 69 | 2 | Note Limit Low | note 0–127 | ESP audible |  |
| 71 | 2 | Note Limit High | note 0–127 | ESP audible |  |
| 73 | 2 | Velocity Limit Low | 1–127 | ESP audible |  |
| 75 | 2 | Velocity Limit High | 1–127 | ESP audible |  |
| 77 | 2 | Velocity Cross Fade | 0–127 | ESP offset |  |
| 79 | 2 | Key On Delay Time Length | 0–127 | ESP audible |  |
| 81 | 2 | Element Connect | 0 Thru, 1 InsA, 2 InsB | ESP range |  |
| 85 | 2 | Key On Delay Note Length | 5–21 | ESP range |  |
| 91 | 2 | Element Level | 0–127 | ESP audible |  |
| 93 | 2 | Level Velocity Sensitivity | raw = v + 64 | ESP audible | strong effect: < 64 attenuates high velocities, > 64 low velocities |
| 95 | 2 | AEG Offset |  | ESP offset |  |
| 97 | 2 | Level Velocity Curve | 0–4 | ESP range |  |
| 99 | 2 | AEG Attack Time | 0–127 | ESP audible |  |
| 101 | 2 | AEG Decay 1 Time | 0–127 | ESP audible |  |
| 103 | 2 | AEG Decay 2 Time | 0–127 | ESP audible |  |
| 105 | 2 | AEG Half Damper Time | 0–127 | ESP offset |  |
| 107 | 2 | AEG Release Time | 0–127 | ESP audible |  |
| 109 | 2 | AEG Initial Level | 0–127 | ESP audible |  |
| 111 | 2 | AEG Attack Level | 0–127 | ESP audible |  |
| 113 | 2 | AEG Decay 1 Level | 0–127 | ESP audible |  |
| 115 | 2 | AEG Decay 2 Level | 0–127 | ESP audible |  |
| 117 | 2 | AEG Time Velocity Segment | 0–4 | ESP range |  |
| 119 | 2 | AEG Time Velocity Sensitivity | raw = v + 64 | ESP audible |  |
| 121 | 2 | AEG Time Key Follow | raw = v + 64 | ESP audible |  |
| 123 | 2 | Amp Scaling Center Key | note | ESP offset |  |
| 125 | 2 | Amp Scaling Break Point 1 | note | ESP offset |  |
| 127 | 2 | Amp Scaling Break Point 2 | note | ESP audible |  |
| 129 | 2 | Amp Scaling Break Point 3 | note | ESP offset |  |
| 131 | 2 | Amp Scaling Break Point 4 | note | ESP offset |  |
| 133 | 2 | Amp Scaling Offset 1 | raw = v + 128 | ESP offset |  |
| 135 | 2 | Amp Scaling Offset 2 | raw = v + 128 | ESP offset |  |
| 137 | 2 | Amp Scaling Offset 3 | raw = v + 128 | ESP audible |  |
| 139 | 2 | Amp Scaling Offset 4 | raw = v + 128 | ESP audible |  |
| 141 | 2 | Level Key Follow | raw = v + 64 | ESP audible |  |
| 143 | 2 | AEG Release Adjustment | raw = v + 64 | ESP offset |  |
| 149 | 2 | Coarse Tune | raw = v + 64, 16–112 (±48) | ESP audible |  |
| 151 | 2 | Fine Tune | raw = v + 64 | ESP audible |  |
| 153 | 2 | Pitch Velocity Sensitivity | raw = v + 64 | ESP audible |  |
| 155 | 2 | Random Pitch Depth | 0–127 | ESP audible |  |
| 157 | 2 | Pitch Key Follow | raw 64 = 0 % | ESP audible |  |
| 159 | 2 | Pitch Key Follow Center Key | note | ESP offset |  |
| 161 | 2 | Fine Scaling Sensitivity | raw = v + 64 | ESP offset |  |
| 163 | 2 | PEG Hold Time | 0–127 | ESP audible |  |
| 165 | 2 | PEG Attack Time | 0–127 | ESP audible |  |
| 167 | 2 | PEG Decay 1 Time | 0–127 | ESP audible |  |
| 169 | 2 | PEG Decay 2 Time | 0–127 | ESP audible |  |
| 171 | 2 | PEG Release Time | 0–127 | ESP offset |  |
| 173 | 2 | PEG Hold Level | raw = v + 128 | ESP offset |  |
| 175 | 2 | PEG Attack Level | raw = v + 128 | ESP audible |  |
| 177 | 2 | PEG Decay 1 Level | raw = v + 128 | ESP audible |  |
| 179 | 2 | PEG Decay 2 Level | raw = v + 128 | ESP audible |  |
| 181 | 2 | PEG Release Level | raw = v + 128 | ESP offset |  |
| 183 | 2 | PEG Depth | raw = v + 64 | ESP audible |  |
| 185 | 2 | PEG Time Velocity Segment | 0–4 | ESP range |  |
| 187 | 2 | PEG Time Velocity Sensitivity | raw = v + 64 | ESP audible |  |
| 189 | 2 | PEG Depth Velocity Sensitivity | raw = v + 64 | ESP audible |  |
| 191 | 2 | PEG Depth Velocity Curve | 0–4 | ESP audible |  |
| 193 | 2 | PEG Time Key Follow | raw = v + 64 | ESP audible |  |
| 195 | 2 | (unnamed field) | ESP saves ≥ 124 | ESP offset | not exposed in the ESP UI |
| 201 | 2 | Filter Type | enum as FM-X Filter Type (0 LPF24D … 21 Thru) | ESP audible | list per Yamaha MODX M Data List; a written 20 was saved as 15 |
| 203 | 2 | Filter Cutoff | u16 0–1023 (high byte 0–3) | ESP audible | high byte in use |
| 205 | 2 | Filter Cutoff Velocity Sensitivity | raw = v + 64 | ESP audible |  |
| 207 | 2 | Filter Resonance | 0–127 | ESP audible |  |
| 209 | 2 | Filter Resonance Velocity Sensitivity | raw = v + 64 | ESP audible |  |
| 211 | 2 | HPF Cutoff | u16 0–1023 (high byte 0–3) | ESP audible | high byte in use |
| 213 | 2 | Filter Distance | raw = v + 128 | ESP offset |  |
| 215 | 2 | Filter Gain | u16, 0.375 dB/step, 230 ≈ 0 dB | ESP audible | 96 → −51 dB, 192 → −15 dB, 255 → +9 dB; 1–64 silent |
| 217 | 2 | FEG Hold Time | 0–127 | ESP audible |  |
| 219 | 2 | FEG Attack Time | 0–127 | ESP audible |  |
| 221 | 2 | FEG Decay 1 Time | 0–127 | ESP offset |  |
| 223 | 2 | FEG Decay 2 Time | 0–127 | ESP audible |  |
| 225 | 2 | FEG Release Time | 0–127 | ESP offset |  |
| 227 | 2 | FEG Hold Level | raw = v + 128 | ESP offset |  |
| 229 | 2 | FEG Attack Level | raw = v + 128 | ESP audible |  |
| 231 | 2 | FEG Decay 1 Level | raw = v + 128 | ESP audible |  |
| 233 | 2 | FEG Decay 2 Level | raw = v + 128 | ESP audible |  |
| 235 | 2 | FEG Release Level | raw = v + 128 | ESP offset |  |
| 237 | 2 | FEG Depth | raw = v + 64 | ESP audible |  |
| 239 | 2 | FEG Time Velocity Segment | 0–4 | ESP range |  |
| 241 | 2 | FEG Time Velocity Sensitivity | raw = v + 64 | ESP audible |  |
| 243 | 2 | FEG Depth Velocity Sensitivity | raw = v + 64 | ESP audible |  |
| 245 | 2 | FEG Depth Velocity Curve | 0–4 | ESP range |  |
| 247 | 2 | FEG Time Key Follow | raw = v + 64 | ESP audible |  |
| 249 | 2 | Filter Scaling Center Key | note | ESP offset |  |
| 251 | 2 | Filter Scaling Break Point 1 | note | ESP offset |  |
| 253 | 2 | Filter Scaling Break Point 2 | note | ESP audible |  |
| 255 | 2 | Filter Scaling Break Point 3 | note | ESP offset |  |
| 257 | 2 | Filter Scaling Break Point 4 | note | ESP offset |  |
| 259 | 2 | Filter Scaling Cutoff Offset 1 | raw = v + 128 | ESP offset |  |
| 261 | 2 | Filter Scaling Cutoff Offset 2 | raw = v + 128 | ESP offset |  |
| 263 | 2 | Filter Scaling Cutoff Offset 3 | raw = v + 128 | ESP audible |  |
| 265 | 2 | Filter Scaling Cutoff Offset 4 | raw = v + 128 | ESP audible |  |
| 267 | 2 | Filter Cutoff Key Follow |  | ESP audible |  |
| 269 | 2 | HPF Cutoff Key Follow | raw = v + 64 | ESP audible |  |
| 271 | 2 | Element EQ Type | 0–5 | ESP audible |  |
| 273 | 2 | Element EQ Q | 0–31 | ESP range |  |
| 275 | 2 | Element EQ Low Frequency |  | ESP audible |  |
| 277 | 2 | Element EQ Low Gain | 32–96 (±12 dB, 2.667 raw/dB) | ESP audible |  |
| 279 | 2 | Element EQ High Frequency | 131–241 | ESP audible |  |
| 281 | 2 | Element EQ High Gain | 32–96 (±12 dB, 2.667 raw/dB) | ESP audible |  |
| 283 | 2 | Element LFO Wave | 0 Saw, 1 Triangle, 2 Square | ESP audible |  |
| 285 | 2 | Element LFO Key On Reset | 0/1 | ESP offset |  |
| 287 | 2 | Element LFO Delay | 0–127 | ESP audible |  |
| 289 | 2 | Element LFO Speed (normal) | 0–63 | ESP offset |  |
| 291 | 2 | Element LFO Amp Mod Depth | 0–127 | ESP audible |  |
| 293 | 2 | Element LFO Pitch Mod Depth | 0–127 | ESP audible |  |
| 295 | 2 | Element LFO Filter Mod Depth | 0–127 | ESP audible |  |
| 297 | 2 | Element LFO Fade In Time | 0–127 | ESP audible |  |
| 299 | 2 | Element LFO Phase Offset | 0–5 | ESP range |  |
| 301 | 2 | Element LFO Destination 1 Depth Ratio | 0–127 | ESP offset |  |
| 303 | 2 | Element LFO Destination 2 Depth Ratio | 0–127 | ESP offset |  |
| 305 | 2 | Element LFO Destination 3 Depth Ratio | 0–127 | ESP offset |  |
| 307 | 2 | Element LFO Speed (extended) | 0–127 | ESP audible | 0 = static, 127 = very fast |

---

# 12. Engine data: FM-X ★★★★★

Block 1148 bytes, magic 82. ESP rel 0 = 12465 (Part 1). Measured in ESP (`ESP_ENGINE_REFERENCE.md` §7).

```
u32 82  | 82 B pre-operator                                        rel 0–81
u32 70  | 70 B filter + FEG                                         data rel 86–155
u32 8   | 8 × operator: u32 39 | 39 flags | u32 76 | 76 B data    O1 data rel 207 (abs 12672), stride 123
```

## 12.1 Pre-operator area, filter and FEG ★★★★★

| abs (Part 1) | rel | Bytes | Field (ESP name) | Display | Encoding |
|---|---|---|---|---|---|
| 12465 | 0 | 1 | Random Pan Depth | 0 … 127 | raw = v |
| 12467 | 2 | 1 | Alternate Pan Depth | L64 … R63 | raw = v +64 |
| 12469 | 4 | 1 | Scaling Pan Depth | -64 … +63 | raw = v +64 |
| 12471 | 6 | 1 | Key On Delay Time Length | 0 … 127 | raw = v |
| 12473 | 8 | 1 | Key On Delay Tempo Sync Switch | OFF … ON | 0=OFF, 1=ON |
| 12475 | 10 | 1 | Key On Delay Note Length | 1/16 … 1/4 x 8 | enum 5=1/16 … 21=1/4 x 8 |
| 12477 | 12 | 1 | Pitch Velocity Sensitivity | -64 … +63 | raw = v +64 |
| 12479 | 14 | 1 | Random Pitch Depth | 0 … 127 | raw = v |
| 12481 | 16 | 1 | Pitch Key Follow Sensitivity | -200% … +200% | ESP table |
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
| 12601 | 136 | 1 | Filter Cutoff Key Follow | -200% … +200% | ESP table |
| 12619 | 154 | 1 | HPF Cutoff Key Follow | -200% … +200% | ESP table |

## 12.2 Operator (OP1; OPn = + 123·(n−1)) ★★★★★

Coarse/Fine are at operator rel 4/6 (abs 12676/12678); they are not ESP parameters.

| abs (Part 1) | rel | Bytes | Field (ESP name) | Display | Encoding |
|---|---|---|---|---|---|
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

# 13. Engine data: Drum ★★★★★

Block 4968 bytes = 00 + u32 73 + 73 × (u32 64 + 64 B). Key k data = block start + 9 + (k−1)·68 (Part 1: `12469 + (k−1)·68`); key k plays MIDI note 23 + k (key 1 = note 24 = C0 with C3 = 60). Drum Parts use the common Part Common layout. All key fields are u16 LE.

## 13.1 Drum key fields ★★★★★

| rel | Bytes | Field | Encoding / range | Status | Note |
|---|---|---|---|---|---|
| 0 | 2 | Drum Key Switch | 0/1 | ESP audible |  |
| 2 | 2 | (reserved, must be 0) | 0 | ESP audible | non-zero silences the key; ESP saves 0 |
| 4 | 2 | Receive Note Off | 0/1 | ESP offset |  |
| 6 | 2 | Key Assign Mode | 0 Single, 1 Multi | ESP offset |  |
| 8 | 2 | Alternate Group |  | ESP offset | ESP saves the value unclamped |
| 10 | 2 | Waveform Number | u16, high byte 0–29 | ESP audible | high byte in use |
| 12 | 2 | Pan | raw = v + 64 | ESP audible |  |
| 14 | 2 | Random Pan | 0–127 | ESP audible |  |
| 16 | 2 | Alternate Pan | raw = v + 64 | ESP audible |  |
| 18 | 2 | (unnamed field) | 0–127 | ESP offset |  |
| 20 | 2 | (unnamed field) | default 64 | ESP offset |  |
| 22 | 2 | Drum Key Connect | 0 Thru, 1 InsA, 2 InsB | ESP audible |  |
| 24 | 2 | (unnamed field) | default 64 | ESP offset |  |
| 26 | 2 | Level | 0–127 | ESP audible |  |
| 28 | 2 | Level Velocity Sensitivity | raw = v + 64 | ESP audible | strong effect, as element rel 93 |
| 30 | 2 | AEG Attack Time | 0–127 | ESP audible |  |
| 32 | 2 | AEG Decay 1 Time | 0–127 | ESP audible |  |
| 34 | 2 | AEG Decay 2 Time | 0–127 | ESP audible |  |
| 36 | 2 | AEG Decay 1 Level | 0–127 | ESP audible |  |
| 38 | 2 | Coarse Tune | raw = v + 64, 16–112 (±48) | ESP audible |  |
| 40 | 2 | Fine Tune | raw = v + 64 | ESP audible |  |
| 42 | 2 | Pitch Velocity Sensitivity | raw = v + 64 | ESP audible |  |
| 44 | 2 | Filter Cutoff | u16 0–1023 (high byte 0–3) | ESP audible | high byte in use |
| 46 | 2 | Filter Cutoff Velocity Sensitivity | raw = v + 64 | ESP audible |  |
| 48 | 2 | Filter Resonance | 0–127 | ESP audible |  |
| 50 | 2 | HPF Cutoff | u16 0–1023 (high byte 0–3) | ESP audible | high byte in use |
| 52 | 2 | EQ Type | 0–5 | ESP audible |  |
| 54 | 2 | EQ Q | 0–31 | ESP range | same range as the element EQ Q |
| 56 | 2 | EQ Low Frequency |  | ESP audible |  |
| 58 | 2 | EQ Low Gain | 32–96 (±12 dB, 2.667 raw/dB) | ESP audible |  |
| 60 | 2 | EQ High Frequency | 131–241 | ESP audible |  |
| 62 | 2 | EQ High Gain | 32–96 (±12 dB, 2.667 raw/dB) | ESP audible |  |

---

# 14. Insertion FX — 89 types ★★★★★ / ★★★★☆

Insertion FX (InsA and InsB) is engine-independent.

## 14.1 Encoding

```
InsA type: Part Common rel 282 (lo) / 283 (hi), abs 6983 / 6984 for Part 1
InsB type: Part Common rel 338 (lo) / 339 (hi), abs 7039 / 7040 for Part 1
TypeIndex = hi * 128 + lo
InsA parameters start at rel 286 (stride 2); fxA+N below = rel 282 + N
```

## 14.2 FX_TYPE_INDEX (all Insertion FX types)

★★★★★ = binary-verified with test file
★★★★☆ = derived from Effect Type List + MSB/LSB formula

```
THRU                 = 0      ★★★★★

CHORUS:
G CHORUS             = 384    ★★★★☆
2 MODULATOR          = 400    ★★★★☆
SPX CHORUS           = 416    ★★★★☆
SYMPHONIC            = 432    ★★★★★ (lo=48, hi=3)
ENSEMBLE DETUNE      = 448    ★★★★☆

COMPRESSOR:
VCM COMPRESSOR 376   = 1024   ★★★★☆
CLASSIC COMPRESSOR   = 1040   ★★★★★ (lo=16, hi=8)
MULTI BAND COMP      = 1056   ★★★★☆
UNI COMP DOWN        = 1072   ★★★★☆
UNI COMP UP          = 1080   ★★★★☆
PARALLEL COMP        = 1088   ★★★★☆

DELAY:
CROSS DELAY          = 256    ★★★★★ (lo=0, hi=2)
TEMPO CROSS DELAY    = 272    ★★★★☆
TEMPO DELAY MONO     = 288    ★★★★☆
TEMPO DELAY STEREO   = 296    ★★★★☆
CONTROL DELAY        = 304    ★★★★☆
DELAY LR             = 320    ★★★★☆
DELAY LCR            = 336    ★★★★☆
ANALOG DELAY RETRO   = 352    ★★★★☆
ANALOG DELAY MODERN  = 360    ★★★★☆

DISTORTION:
AMP SIMULATOR 1      = 896    ★★★★☆
AMP SIMULATOR 2      = 912    ★★★★☆
COMP DISTORTION      = 928    ★★★★★ (lo=32, hi=7)
COMP DISTORTION DELAY = 944    ★★★★☆
US COMBO             = 960    ★★★★☆
JAZZ COMBO           = 961    ★★★★☆
US HIGH GAIN         = 962    ★★★★☆
BRITISH LEAD         = 963    ★★★★☆
MULTI FX             = 964    ★★★★☆
SMALL STEREO         = 965    ★★★★☆
BRITISH COMBO        = 966    ★★★★☆
BRITISH LEGEND       = 967    ★★★★☆

FLANGER:
VCM FLANGER          = 512    ★★★★☆
CONTROL FLANGER      = 520    ★★★★☆
CLASSIC FLANGER      = 528    ★★★★★ (lo=16, hi=4)
TEMPO FLANGER        = 544    ★★★★☆
DYNAMIC FLANGER      = 560    ★★★★☆

LO-FI:
LO-FI                = 1408   ★★★★☆
NOISY                = 1424   ★★★★★ (lo=16, hi=11)
DIGITAL TURNTABLE    = 1440   ★★★★☆
BIT CRUSHER          = 1456   ★★★★☆

MISC:
VCM EQ 501           = 1664   ★★★★☆
PRESENCE             = 1672   ★★★★★ (lo=8, hi=13)
HARMONIC ENHANCER    = 1680   ★★★★☆
STEREOPHONIC OPTIMIZER = 1688   ★★★★☆
TALKING MODULATOR    = 1696   ★★★★☆
WAVE FOLDER          = 1704   ★★★★★ (lo=40, hi=13)
VCM MINI FILTER      = 1705   ★★★★☆
DAMPER RESONANCE     = 1712   ★★★★☆
PITCH CHANGE         = 1728   ★★★★☆
VCM MINI BOOSTER     = 1730   ★★★★☆
EARLY REFLECTION     = 1744   ★★★★☆
VOCODER              = 1760   ★★★★☆
NOISE GATE+COMP+EQ   = 1776   ★★★★☆

PHASER:
VCM PHASER MONO      = 640    ★★★★☆
VCM PHASER STEREO    = 656    ★★★★☆
CONTROL PHASER       = 664    ★★★★☆
TEMPO PHASER         = 672    ★★★★★ (lo=32, hi=5)
DYNAMIC PHASER       = 688    ★★★★☆

REVERB:
SPX HALL             = 130    ★★★★★ (lo=2, hi=1)
SPX ROOM             = 146    ★★★★☆
SPX STAGE            = 176    ★★★★☆
GATED REVERB         = 208    ★★★★☆
REVERSE REVERB       = 216    ★★★★☆

TECH:
RING MODULATOR       = 1536   ★★★★☆
DYNAMIC RING MODULATOR = 1552   ★★★★☆
DYNAMIC FILTER       = 1568   ★★★★☆
CONTROL FILTER       = 1576   ★★★★☆
AUTO SYNTH           = 1584   ★★★★☆
SPIRALIZER P         = 1592   ★★★★☆
TEMPO SPIRALIZER P   = 1593   ★★★★☆
ISOLATOR             = 1600   ★★★★☆
SLICE                = 1616   ★★★★★ (lo=80, hi=12)
SPIRALIZER F         = 1624   ★★★★☆
TEMPO SPIRALIZER F   = 1625   ★★★★☆
TECH MODULATION      = 1632   ★★★★☆
VINYL BREAK          = 1648   ★★★★☆
BEAT REPEAT EVEN     = 1656   ★★★★☆
BEAT REPEAT TRIPLET  = 1657   ★★★★☆
BEAT REPEAT EVEN+TRIPLET = 1658   ★★★★☆
BEAT REPEAT FREE     = 1659   ★★★★☆

TREMOLO&ROTARY:
AUTO PAN             = 768    ★★★★☆
TREMOLO              = 784    ★★★★★ (lo=16, hi=6)
ROTARY SPEAKER 1     = 800    ★★★★☆
ROTARY SPEAKER 2     = 816    ★★★★☆

WAH:
VCM AUTO WAH         = 1280   ★★★★★ (lo=0, hi=10)
VCM TOUCH WAH        = 1296   ★★★★☆
VCM PEDAL WAH        = 1312   ★★★★☆
```

Complete per-slot availability (Reverb, Variation, InsA/InsB, Master) is in `serializer/ysfc_enums/fx_types.py`.

**Helpers:**

```python
def fx_type_bytes(name):
    """Returns (lo, hi) for an InsertionFX name."""
    idx = FX_TYPE_INDEX.get(name.upper(), 0)
    return (idx & 0x7F, (idx >> 7) & 0x7F)

def fx_name_from_bytes(lo, hi):
    """Returns FX name from (lo, hi) bytes."""
    return FX_INDEX_TO_NAME.get(hi * 128 + lo, f'UNKNOWN({hi*128+lo})')
```

## 14.3 LFO Speed encoding (all FX) ★★★★★

`raw = round(Hz × 23.7045)`

Data points: 0.46 Hz→11, 0.80→19, 1.09→26, 1.30→31, 1.60→38, 1.98→47.

## 14.4 Symphonic + Classic Flanger parameters (specific)

**SYMPHONIC (12/12 ★★★★★):**

| fxA+ | Field | Encoding | Default |
|---|---|---|---|
| 4 | LFO Speed | raw=round(Hz×23.7) | 11 (=0.46 Hz) |
| 6 | LFO Depth | direct | 25 |
| 8 | Delay Offset | table index | 1 (≈0 ms) |
| 14 | EQ Low Freq | table index | 22 |
| 16 | EQ Low Gain | c64 | 64 |
| 18 | EQ High Freq | table index | 48 |
| 20 | EQ High Gain | c64 | 64 |
| 22 | Dry/Wet | direct | 64 |
| 24 | EQ Mid Freq | table index | 38 |
| 26 | EQ Mid Gain | c64 | 64 |
| 28 | EQ Mid Width | table index | 7 |

**CLASSIC FLANGER (16/16 ★★★★★):**

Like Symphonic + three specific fields:

| fxA+ | Field | Encoding | Default |
|---|---|---|---|
| 10 | Delay Offset | table index | 24 (=0.65 ms) |
| 12 | Feedback | raw = percent+100 | 151 (=51%) |
| 30 | Mod Phase | raw = phase_idx × 2 | (180°=16) |
| 32 | FB High Damp | raw = value × 10 | 9 (=0.9) |
| 34 | Analog Feel | direct | 0 |

(The remaining 49 FX types use the same 22-param template as Reverb/Variation FX in the Common area, with different interpretations per Type.)

---

# 15. Smart Morph ★★★★★

Smart Morph is not a parameter but a complete file-format extension.

## 15.1 Detection ★★★★★

Two separate indicators (yielding the same answer):

```python
def is_smart_morph(blob, file_data):
    # Indicator 1: byte in performance blob
    if blob[56] == 1:
        return True
    # Indicator 2: DSOM chunk in container
    return b'DSOM' in file_data[64:200]  # in directory
```

## 15.2 Container extension

Smart Morph adds **4 chunks** to the Y2L file:

| Chunk | Size (typical) | Function |
|---|---|---|
| ESPG | 71 b | Edit Smart Performance Group (header) |
| ESOM | 71 b | Edit Smart Morph (metadata) |
| DSPG | 794 b | Data Smart Performance Group |
| **DSOM** | **~900 KB** | Data Smart Morph — embedded YAMAHA-SOM file |

## 15.3 Performance blob changes when Smart Morph is enabled

Besides `blob[+56] = 1`:

| abs | NORMAL | SmartMorph | Interpretation |
|---|---|---|---|
| +56 | 0 | 1 | Smart Morph enable ★★★★★ |
| +66 | 0 | 16 | Side effect (correlates with SM activation) ★★★★★ |
| +728..+735 | 0 | u16le array | Index/pointer to morph keyframes ★★★★☆ |

## 15.4 DSOM payload structure

```
DSOM chunk payload:
  +0    u32be: count = 1
  +4    'Data' (4 bytes)
  +8    u32be: inner_size
  +12   embedded YAMAHA-SOM file
```

## 15.5 Embedded YAMAHA-SOM format ★★★☆☆

A separate format, not standard YSFC:

```
+0..11   "YAMAHA-SOM\0"  magic
+11..15  ?
+16..32  "2.1.0\0..."    version
+32..48  ?
+48..52  "FIRM"          (firmware identifier?)
+52..56  ?
+56..60  "MAPI"          (MIDI mapping?)
+60..    ... custom data ...
```

**Not mapped yet.** Separate reverse-engineering project.

## 15.6 Editor strategy (Opaque blob)

1. Detect Smart Morph at load
2. Show warning: "Smart Morph data preserved — engine parameters editable, but not morph keyframes"
3. Allow editing of regular parameters (Performance/Part fields)
4. On save: copy DSOM/ESPG/ESOM/DSPG **verbatim**, modify only the performance blob

This doesn't close the door for full Smart Morph support later when YAMAHA-SOM is reverse-engineered.

---

# 16. UI elements NOT IN BLOB ★★★★★

The following UI elements exist but are NOT saved in the performance blob:

## 16.1 Hardware Events (RcvSw)

- **Pitch Bend** — hardware-global
- **Ch. After Touch** — hardware-global
- **Poly. After Touch** — hardware-global

## 16.2 UI state

- **Performance Favorite (Star)** — stored separately (DFVT chunk)
- **MS Sequencer Lane Select** — UI state, not saved
- **OP Mute / OP Solo** (FM-X) — real-time state
- **Audio In Mute / Solo** — UI state

## 16.3 Hardware-global settings

- **Global Tuning**
- **MC Flag**
- **System FX**
- **Transmit Switch**

## 16.4 Hard-coded in firmware

- Scene CC (= 92)
- Super Knob CC (= 95)
- Footswitch Assign (= Arp Sw)

---

# 17. Modified / Noise flags ★★★★★

Bytes that change on save without representing parameter data. **Filtered during diff. Must be preserved on write.**

| Position | Function |
|---|---|
| `file[63]` | Save counter (outer container) |
| `file[399]` | Save counter (copy inside EPFM) |
| `blob[+22]` | Sub-blob 1 edit state (part of timestamp) |
| `blob[+23]`, `blob[+24]` | Sub-blob 1 (Common) timestamp/edit state |
| `blob[+66]` | Common-area side-effect flag |
| `blob[+232]`, `blob[+234]` | Common-area edit flags (parallel, 1→0) |
| `blob[+6724]`, `blob[+6725]` | Sub-blob 2 (Part 1) timestamp |
| `blob[+7167]`, `blob[+7168]` | Arp-related edit flags (250→0 / 10→0) |
| `blob[+7419]` | Scene edit counter (per-Scene edit triggers 0→1) |
| Sub-blob N: +23, +24 | Per-part edit state (pattern repeats) |
| **Drum [6715, 6716, 6721]** | Drum-key collateral bytes |

```python
NOISE_BLOB = {
    22, 23, 24, 66,            # Sub-blob 1 timestamp + edit flags
    232, 234,                  # Common-area edit flags
    6724, 6725,                # Sub-blob 2 timestamp
    7167, 7168, 7419,          # Arp/Scene edit counters
}
NOISE_FILE = {63, 399}
DRUM_COLLATERAL = {6715, 6716, 6721}
```

⚠️ **Note:** `blob[+358]` (Arpeggio Select), `blob[+376]` (Reverb Category) and `blob[+654]` (Motion Seq Select) are parameters and must not be filtered during diffing.
- `blob[+7419]` = per-Scene edit counter

Editor: write the correct UI value — MODX handles edit-flag updates automatically.

---

# 18. Remaining unmapped regions

~50 nz (non-zero) bytes are "really unknown" (after this analysis). Another ~201 nz bytes are confirmed OPAQUE — firmware-constant data not exposed in the UI.

## 18.1 OPAQUE internal regions (~201 nz bytes)

**Defining properties:**
- 0 test files in the 1626-file corpus modify these bytes
- Bit-for-bit identical across all 4 engines (AWM2/Drum/FMX/ANX)
- Contains repeating block structures (CA trailers, u16le patterns)

| Region | Size | nz | Engine-agnostic |
|---|---:|---:|:---:|
| `[487:525]` | 38 b | 17 | ✓ |
| `[732:766]` | 34 b | 14 | ✓ |
| `[788:840]` | 52 b | 17 | ✓ |
| `[5843:5893]` | 50 b | 21 | ✓ |
| `[6971:6983]` | 12 b | 4 | ✓ |
| `[7275:7290]` | 15 b | 7 | ✓ |
| Stride-106 Group 1 `[840:1710]` | 870 b | ~80 | ✓ |
| Stride-106 Group 2 `[3186:4043]` | 857 b | ~70 | ✓ |
| Stride-106 Group 3 `[4083:4943]` | 860 b | ~70 | ✓ |
| Stride-106 Group 4 `[4943:5826]` | 883 b | ~70 | ✓ |

**Practical consequence:** Editor MUST preserve these byte-for-byte. Do NOT try to interpret or modify them — this is Yamaha-internal firmware data.

```python
OPAQUE_INTERNAL_REGIONS = [
    (487, 525), (732, 766), (788, 840),
    (5843, 5893), (6971, 6983), (7275, 7290),
]
STRIDE_106_GROUPS = [
    (840, 1710), (3186, 4043), (4083, 4943),
    (4943, 5826), (5942, 6700),  # Group 5: Scene/Part-related
]
```

## 18.2 Stride-106 Group 5 — Scene/Part-related

Distinct from Groups 1-4: **updated automatically on multi-part write**. Specifically `blob[+6695]` (max active part) lies in Group 5.

Other bytes in Group 5 reflect internal state of part arrangement and should be copied verbatim without interpretation.

## 18.3 Truly unknown (~50 nz bytes)

Bytes that are neither mapped UI fields nor confirmed OPAQUE — potential future UI fields that need dedicated tests:

| Region | nz | Location |
|---|---:|---|
| `[70:104]` remaining | ~2 | Performance-level offsets 70…102 are mapped (ESP); 92 = Tempo |
| `[130:153]` (besides 152=Ribbon CC) | 8 | Between Common toggles and Hardware Ribbon |
| `[232:246]` | 4 | Small Common region |
| `[357:377]` remaining | 2 | 357 and 375 (Arp offsets 358…370 and Reverb FX from 376 are mapped) |
| `[4043:4063]` (besides 4044) | 7 | Between Stride-106 groups |
| `[12453:12466]` (besides 12464-65) | 1 | Pre-engine padding |
| Scattered individual bytes | ~12 | Between known fields |

## 18.4 Unmapped toggle bytes

abs **32, 36** — 2 toggles where UI function is not definitively identified.

## 18.5 Byte coverage summary

```
Total bytes (ANX Init Base):     13150
Non-zero bytes:                   3766
UI-mapped (★★★★★/★★★★☆):       ~2523     (67.0% of nz)
Structurally mapped:             ~1041     (27.7% of nz)
OPAQUE (firmware-constant):       ~201     ( 5.3% of nz)
Truly unknown:                    ~50      ( 1.3% of nz)
```

**Practical implication:** ~98.7% non-zero coverage achieved. The remaining 1.3% is preserved verbatim — no functionality loss for the editor.

## 18.6 Recommended test files for full parameter coverage

Five dedicated tests would eliminate the last unknown bytes:

1. `TEST-PERF-TOGGLES-71-91.Y2L` — sequential toggles 71-91
2. `TEST-COMMON-131-152.Y2L` — Common bytes between 131-152
3. `TEST-PERF-EFX-EXTRA.Y2L` — bytes between Master FX and Reverb FX
4. `TEST-MS-LANE-INTERFACE.Y2L` — abs 4044 vs 8929 Lane interface
5. `TEST-CONTROL-NAMES-238.Y2L` — Common abs 232, 234, 238

The remaining ~196 bytes (Stride-106 + OPAQUE) **are confirmed not exposed** and need no further testing.

---

# 19. Helper functions (serializer API)

## 19.1 Address calculation ★★★★★

```python
SUBBLOB_HEADER_SIZE  = 27
SUBBLOB_COMMON_SIZE  = 6701
SUBBLOB_DEFAULT_SIZE = 5765
PART1_SUBBLOB_START  = 6701

def subblob_start(part_idx):       # part_idx = 0..15
    return 6701 + part_idx * 5765

def payload_start(part_idx):
    return subblob_start(part_idx) + 27

def part_field_abs(part_idx, payload_offset):
    return payload_start(part_idx) + payload_offset

# Volume: payload_offset=103, rel_part=130, Part 1 abs=6831
```

## 19.2 Engine pool ★★★★★

`serializer/esp_layout.py` holds the ESP-verified structure and field tables:

```python
from esp_layout import walk_engine_blocks, field_offset, get_value, set_value
blocks = walk_engine_blocks(blob)            # part, engine, start, size, magic, rel0
off, size = field_offset(blob, 'ANX_FILTER', 'filter_cutoff', part=2, unit=1)
engine_pool_start(P) = 6701 + P*5765 - 6
engine_block_size('AWM2', n) = 4 + 313*n; 'AN-X' 689; 'FM-X' 1148; 'Drum' 4968
```

## 19.3 AWM2 Element ★★★★★

```python
AWM2_ELEM1_BASE     = 12469   # element 1 data, Part 1
AWM2_ELEMENT_STRIDE = 313
awm2_element_base(block_start, n) = block_start + 9 + (n-1)*313
```

## 19.4 FM-X OP ★★★★★

```python
FMX_OP1_BASE  = 12672   # operator 1 data, Part 1 (ESP rel 207)
FMX_OP_STRIDE = 123
```

## 19.5 AN-X OSC ★★★★★

```python
ANX_OSC1_BASE   = 12626  # oscillator 1 data, Part 1 (ESP rel 161), stride 125
ANX_FILTER_BASE = 13005  # filter 1 data (ESP rel 540), stride 77
```

## 19.6 Drum-key ★★★★★

```python
DRUM_KEY1_BASE  = 12469   # key 1 data, Part 1
DRUM_KEY_STRIDE = 68
DRUM_KEY_COUNT  = 73      # key k = MIDI note 23 + k
```

## 19.7 Receive Switch ★★★★★

```python
RCV_SWITCH_REL_OFFSET = 43
RCV_SWITCH_BLOCK_SIZE = 28

def get_rcv_switch_addr(sub_blob_start, switch_pos):
    return sub_blob_start + 43 + switch_pos

def get_rcv_switch_addr_by_name(sub_blob_start, name):
    return sub_blob_start + 43 + RCV_SWITCH_POS[name]
```

## 19.8 CA structures ★★★★★

```python
CA_STRIDE       = 22
CA_SLOT_COUNT   = 32
CA_TRAILER_SIZE = 24
CA_PERF_BASE    = 2451
CA_PART_BASE    = 8220
CA_PERF_TRAILER = 3155
CA_PART_TRAILER = 8924

def ca_slot_addr(scope, slot_idx):
    """scope: 'perf' or 'part'; slot_idx: 0..31"""
    base = 2451 if scope == 'perf' else 8220
    return base + slot_idx * 22
```

## 19.9 Scene ★★★★★

```python
SCENE_STRUCT1_BASE   = 1710
SCENE_STRUCT1_STRIDE = 71
SCENE_STRUCT2_BASE   = 7421
SCENE_STRUCT2_STRIDE = 84
SCENE_COUNT          = 8

def scene_struct1_abs(field_name, scene_idx):
    return 1710 + scene_idx * 71 + SCENE_STRUCT1_FIELDS[field_name]

def scene_struct2_abs(field_name, scene_idx):
    return 7421 + scene_idx * 84 + SCENE_STRUCT2_FIELDS[field_name]

def get_scene_superknob_addr(scene):
    """scene = 1..8"""
    return 184 + (scene - 1) * 2

def get_sk_link_addr(scene, mirror=False):
    """scene = 1..8"""
    base = 1717 if mirror else 40
    return base + (scene - 1)
```

## 19.10 Names ★★★★★

```python
COMMON_ASSIGN_NAMES_BASE   = 2279
COMMON_ASSIGN_NAMES_STRIDE = 21
COMMON_ASSIGN_NAMES_LEN    = 16
PART_ASSIGN_NAMES_BASE     = 8048
PART_ASSIGN_NAMES_STRIDE   = 21
PART_ASSIGN_NAMES_LEN      = 16

def get_assign_name_addr(slot, scope='common'):
    """slot: 1..8"""
    base = 2279 if scope == 'common' else 8048
    return base + 1 + (slot - 1) * 21
```

## 19.11 FX utilities ★★★★★

```python
def fx_type_bytes(name):
    idx = FX_TYPE_INDEX.get(name.upper(), 0)
    return (idx & 0x7F, (idx >> 7) & 0x7F)

def fx_name_from_bytes(lo, hi):
    return FX_INDEX_TO_NAME.get(hi * 128 + lo, f'UNKNOWN({hi*128+lo})')
```

## 19.12 Structural metadata bytes ★★★★★

During both read and write of a performance, these bytes must be correct.

```python
ENGINE_TYPE_BYTE = 6700  # 0=AWM2, 1=Drum, 2=FMX, 3=ANX
ENGINE_TYPE_VALUES = {0: 'AWM2', 1: 'Drum', 2: 'FMX', 3: 'ANX'}
ENGINE_TYPE_BY_NAME = {v: k for k, v in ENGINE_TYPE_VALUES.items()}

MAX_ACTIVE_PART_BYTE = 6695  # 1..16, highest active part number

def get_engine_type_byte(blob):
    return ENGINE_TYPE_VALUES.get(blob[ENGINE_TYPE_BYTE], 'Unknown')

def get_max_active_part(blob):
    return blob[MAX_ACTIVE_PART_BYTE]

def set_engine_type_byte(blob, engine_name):
    """engine_name: 'AWM2' | 'Drum' | 'FMX' | 'ANX'"""
    blob[ENGINE_TYPE_BYTE] = ENGINE_TYPE_BY_NAME[engine_name]

def set_max_active_part(blob, max_part_idx):
    """max_part_idx: 1..16 (HIGHEST active part number)"""
    blob[MAX_ACTIVE_PART_BYTE] = max_part_idx

def validate_engine_consistency(blob):
    """Verify that engine byte matches sub-blob 2 name suffix."""
    engine_byte_name = get_engine_type_byte(blob)
    engine_name_str = parse_engine_type_from_name(blob, 6701)
    if engine_name_str == 'Unknown':
        return True, f"OK (byte only): {engine_byte_name}"
    if engine_byte_name == engine_name_str:
        return True, f"OK: {engine_byte_name}"
    return False, f"Mismatch: byte says {engine_byte_name}, name says {engine_name_str}"
```

## 19.13 AWM2 Control Source ★★★★☆

```python
AWM2_CONTROL_SOURCE_BASE       = 7300   # Part 1, abs
AWM2_CONTROL_SOURCE_STRIDE     = 18
AWM2_CONTROL_SOURCE_SLOT_COUNT = 4

def get_awm2_control_source_addr(slot_idx, field_rel, sub_blob_start=6701):
    """slot_idx: 0..3, field_rel: rel-offset from slot base."""
    part_offset = sub_blob_start - 6701
    slot_base = AWM2_CONTROL_SOURCE_BASE + slot_idx * AWM2_CONTROL_SOURCE_STRIDE
    return slot_base + field_rel + part_offset
```

## 19.14 Motion Sequencer fields ★★★★★

The UI view "Motion Seq > Common / Lane" has TWO sections with 6 fields each:

**"Common" (Performance Common area, applies to all parts):**
```python
COMMON_MOTION_SEQ = dict(
    swing=100,        # u16le c128, default 128
    unit=102,         # u8 enum (3=1/16 default)
    amplitude=656,    # u16le c128, default 128
    shape=658,        # u16le c64, default 64
    smooth=660,       # u16le c128, default 128
    random=662,       # u16le c128, default 128
)
```

**"Part" (Part Common area, applies to all 4 Lanes in this Part):**
```python
PART_MOTION_SEQ_REL = dict(
    swing_rel=186,     # u16le c128 (abs 6887 = 6701 + 186)
    amplitude_rel=188, # u16le c128
    shape_rel=190,     # u16le c64
    smooth_rel=192,    # u16le c128
    random_rel=194,    # u8 direct 0..100
    unit_rel=396,      # u8 enum (abs 7097 = 6701 + 396)
)

def get_part_motion_seq_addr(part_idx, field):
    """Returns abs address for Part N's Motion Seq Part field."""
    sub_blob_start = 6701 + (part_idx - 1) * 5765
    return sub_blob_start + PART_MOTION_SEQ_REL[f'{field}_rel']
```

**The View Lane dropdown (1-4)** in the UI only controls which Lane is shown in the Edit Part Sequencer view — it does **NOT** change which bytes are affected by the Common/Part fields above. Both sections are Part-level (or Performance-level for Common), not per-Lane.

**Per-Lane data** (Lane Switch, Lane Velocity Limits, MS Grid, Pulse A/B, etc.) lies in the sub-blob 2 Lane data area [8929+, stride 884 per Lane]:
- Lane 1 LaneSwitch @ blob[+8929]
- Lane 2 LaneSwitch @ blob[+9813]
- Lane 3 LaneSwitch @ blob[+10697]
- Lane 4 LaneSwitch @ blob[+11581]

**Backward compatibility:** `LANE1_COMMON` is an alias for `COMMON_MOTION_SEQ`.

## 19.15 Multi-part pointer API ★★★★★

```python
SUBBLOB_POINTER_REL = (5763, 5764)
ENGINE_MAGIC_BYTES  = {'ANX': 110, 'AWM2': 8, 'FMX': 82, 'Drum': 73}
ENGINE_MAGIC_TO_NAME = {v: k for k, v in ENGINE_MAGIC_BYTES.items()}

def get_subblob_pointer_pos(part_idx):
    """Position for Part N's pointer (1-indexed)."""
    sub_blob_start = 6701 + (part_idx - 1) * 5765
    return (sub_blob_start + 5763, sub_blob_start + 5764)

def read_subblob_pointer(blob, part_idx):
    """Returns (is_last, next_or_part1_engine)."""
    pos0, pos1 = get_subblob_pointer_pos(part_idx)
    marker = blob[pos0]
    if marker == 1:
        return False, ENGINE_TYPE_VALUES[blob[pos1]]
    return True, ENGINE_MAGIC_TO_NAME[marker]

def write_subblob_pointer_continuation(blob, part_idx, next_engine_name):
    pos0, pos1 = get_subblob_pointer_pos(part_idx)
    blob[pos0] = 1
    blob[pos1] = ENGINE_TYPE_BY_NAME[next_engine_name]

def write_subblob_pointer_last(blob, part_idx, part1_engine_name):
    """Note: part1_engine_name = first engine in pool (= Part 1's engine)."""
    pos0, pos1 = get_subblob_pointer_pos(part_idx)
    blob[pos0] = ENGINE_MAGIC_BYTES[part1_engine_name]
    blob[pos1] = 0

def get_entr_bitmask(max_active_part):
    """(1 << N) - 1 where N = max_active_part."""
    return (1 << max_active_part) - 1
```

## 19.16 Opaque regions registry ★★★★★

```python
# Regions that MUST be preserved byte-for-byte. 0 test files modify them.
OPAQUE_INTERNAL_REGIONS = [
    (487, 525),    # 38 b
    (732, 766),    # 34 b — 14 × u16le firmware-constant
    (788, 840),    # 52 b — CA-like + 14b end-marker
    (5843, 5893),  # 50 b
    (6971, 6983),  # 12 b — Part Common
    (7275, 7290),  # 15 b — Part Common after Tx Rx Channel
]

STRIDE_106_GROUPS = [
    (840, 1710),   # Group 1 — opaque
    (3186, 4043),  # Group 2 — opaque
    (4083, 4943),  # Group 3 — opaque
    (4943, 5826),  # Group 4 — opaque
    (5942, 6700),  # Group 5 — Scene/Part-related
]

def is_opaque_byte(offset):
    """Returns True if offset is in an opaque region."""
    for start, end in OPAQUE_INTERNAL_REGIONS:
        if start <= offset < end:
            return True
    for start, end, *_ in STRIDE_106_GROUPS[:4]:  # Groups 1-4 are fully opaque
        if start <= offset < end:
            return True
    return False
```

## 19.17 File-level constants & save counter ★★★★★

```python
FILE_SAVE_COUNTER_POS = 60         # u32be, increments +1 per save
FILE_INNER_SAVE_COUNTER_POS = 396  # u32be, = file[60:64] - 1
CHUNK_CATALOG_POS = 64             # 6 × 8 bytes
CHUNK_NAMES = ['EPFM', 'ESYS', 'EFVT', 'DPFM', 'DSYS', 'DFVT']

def read_save_counter(file_data):
    """Returns u32be save counter from file[60:64]."""
    import struct
    return struct.unpack('>I', file_data[60:64])[0]

def write_save_counter(file_data, value):
    """Write save counter to file[60:64] AND inner counter file[396:400]=value-1."""
    import struct
    file_data[60:64] = struct.pack('>I', value)
    file_data[396:400] = struct.pack('>I', max(0, value - 1))
```

## 19.18 EPFM Entr-record builder ★★★★★

```python
ENTR_PART_BITMASK_OFFSET = 18      # rel Entr payload start
ENTR_INNER_COUNTER_OFFSET = 23

def build_entr_payload(perf_name, part1_name, max_active_part,
                       save_counter, dpfm_size):
    import struct
    name_str = f"256:{perf_name}:{part1_name}\0"
    name_bytes = name_str.encode('latin-1')
    payload = bytearray(27 + len(name_bytes))
    payload[0:4]   = struct.pack('>I', dpfm_size)
    payload[4:8]   = struct.pack('>I', 0x0000000C)
    payload[8:12]  = struct.pack('>I', 0x00400000)
    payload[12:16] = struct.pack('>I', 0x00000004)
    payload[16:18] = b'\x02\x00'
    payload[18]    = get_entr_bitmask(max_active_part)  # (1<<N)-1
    payload[19:23] = b'\x00\x00\x00\x00'
    payload[23:27] = struct.pack('>I', save_counter - 1)
    payload[27:]   = name_bytes
    return payload
```

---

# 20. Verification status and test file registry

## 20.1 Summary per engine

| Engine / Section | Status | Verified |
|---|---|---|
| Container (EPFM/DPFM/ESYS/EFVT/DSYS/DFVT) | COMPLETE | ★★★★★ |
| Sub-blob universal model | COMPLETE | ★★★★★ (all 16 parts × all 4 engines) |
| Engine-pool structure | COMPLETE | ★★★★★ |
| Performance Common (~30 fields) | COMPLETE | ★★★★★ |
| Part Common (~25 fields) | COMPLETE | ★★★★★ |
| Receive Switch (26/26) | COMPLETE | ★★★★★ (except pos 22 = INTERN) |
| Common Assigns (CA_PERF + CA_PART, 32 slots) | COMPLETE | ★★★★★ |
| Scene Struct 1 (9 fields × 8 scenes) | COMPLETE | ★★★★★ |
| Scene Struct 2 (11 fields × 8 scenes) | COMPLETE | ★★★★★ (per part, ESP-verified) |
| Master EQ (15 fields) | COMPLETE | 13 × ★★★★★ + 2 × ★★★★☆ (LoMid/HiMid Freq) |
| Reverb FX (26 fields) | COMPLETE | ★★★★★ |
| Variation FX (28 fields) | COMPLETE | ★★★★★ |
| Master FX (26 fields) | COMPLETE | ★★★★★ |
| Common CC + Hardware Ribbon | COMPLETE | ★★★★★ |
| Audio In + Envelope Follower | COMPLETE | ★★★★★ |
| Per-Part 3-band EQ (7 fields) | COMPLETE | ★★★★★ |
| Per-Part 2-band EQ (9 fields) | COMPLETE | ★★★★★ |
| AN-X engine (684 b) | COMPLETE | ★★★★★ mapped & verified (171 fields + 458 [INTERN]) |
| AWM2 engine (2503 b) | COMPLETE | ★★★★★ mapped & verified (128 fields + 8 [INTERN]) |
| FM-X engine (1143 b) | COMPLETE | ★★★★★ mapped & verified (141 fields + 863 [INTERN]) |
| Drum engine (4963 b) | COMPLETE | ★★★★★ mapped & verified (27 fields × 73 keys + 27 Part Common) |
| Multi/GM 16-part files | COMPLETE | ★★★★★ verified DPFM=141536 bytes |
| Insertion FX (89 types) | COMPLETE | 14 × ★★★★★ + 75 × ★★★★☆ |
| Smart Morph | DETECTION COMPLETE | ★★★★★ (DSOM payload not mapped) |
| MS Sequencer (4 lanes) | COMPLETE | ★★★★★ Lane base + 29 fields/lane |

## 20.2 List of fields claimed complete but without dedicated test reference

Areas that are documented but where no clean test file was found in the corpus. Candidates for future verification:

- **Master EQ Lo Mid Freq (570)** — predicted from stride
- **Master EQ Hi Mid Freq (582)** — predicted from stride
- **FS Assign destination encoding (abs 164)** — ★★★☆☆
- **AN-X OSC2 / OSC3 EG fields** — stride-extrapolated from OSC1, not directly tested per-field
- **AN-X Filter 2 fields** — stride-extrapolated from Filter 1
- **FMX LFO Destinations 71, 73, 76** — UI-deduced from enum position
- **CA Sources 2-7, 11-15** — only PB/MW/Knob1-3 binary-verified
- **AWM2 Element 2-8** — stride-verified but not per-field per element

Practical consequence: these fields follow established patterns and can be used in the editor but should be marked ★★★★☆ until explicitly verified.

## 20.3 Statistics from test corpus

```
Total Y2L test files analyzed:        2010+
Clean 1-byte diff tests:               385
2-byte (u16le) diff tests:             293
Multi-byte diff tests (params + side effects):  ~700
Empty/identical tests:                 ~248

AWM2 corpus:    408 files (full observed coverage)
AN-X corpus:    799 files (full observed coverage)
FM-X corpus:    425 files (full observed coverage)
Drum corpus:     84 files (full observed coverage)
Multi/GM:         1 file  (baseline verified)

Unique offsets binary-verified with ≥1 clean test:  ~200 (u8) + ~21 (u16le) = 221
Unique offsets verified with ≥3 independent tests:  ~25
Offset with max test count (Detune):  37 independent tests
```

## 20.4 Patch Editor — implementation status

Recommended architecture:

1. **Read performance** from Y2L → parse via EPFM directory → DPFM → blob
2. **Decode parameters** via offset tables + encoding functions
3. **UI layer** per engine/section (FM-X OP, AWM2 Elem, AN-X OSC, Drum-key)
4. **Encode + write** changed bytes back to blob
5. **Export** new Y2L via `buildYSFC` function

**Editor read path needs:**
- Detect number of sub-blobs (search for `00 00 00 15 "Init …"` headers)
- For Part N ≥ 2: use `part_field_abs(N-1, payload_offset)`
- Engine data always lies in the last sub-blob (solo) or in the engine pool (multi-part)

**Editor write path needs:**
- When editing Part N: ensure that sub-blob N exists
- Create empty sub-blob placeholders for all parts up to N
- Engine data is moved to the last sub-blob / engine pool

**Preserved data (preserve verbatim):**
- ESYS/DSYS/EFVT/DFVT chunks (engine-independent)
- Smart Morph chunks (ESPG/ESOM/DSPG/DSOM)
- Stride-106 Zone/Control blocks (Common region)
- Region [732:766] (14 × u16le)
- Region [788:840], [5843:5893], abs 7300 and [7365:7419] (not UI-mapped)
- Modified-flag bytes (copied from source on merge)
- Header byte CA+0 (18) in each CA slot
- Drum collateral bytes [6715, 6716, 6721]

---

# 21. Lessons learned and process

## 21.1 UI aliasing (one byte → multiple UI labels)

Some bytes have two UI labels depending on the UI view:

| Byte | UI Label 1 | UI Label 2 |
|---|---|---|
| `blob[+68]` | Performance Volume | EF Master Output |
| `blob[+6831]` | Part Volume | EF Part Output |
| `blob[+766]` | Audio In Volume | EF AD Output Level |

The editor must present both labels in their respective UI sections but understand that they write to the same physical byte.

## 21.2 Side-effect flags

Some bytes are changed by many unrelated UI operations:

| Byte | Behavior |
|---|---|
| `blob[+66]` | Common-area side-effect flag — changes on many Common edits |
| `blob[+23/24]`, sub-blob `+23/24` per N | Timestamp/edit counter |

These ARE NOISE — should be filtered during diff analysis, but must be written correctly on round-trip.

## 21.3 Verification methodology

A controlled test (change X in UI, export, diff) is the gold standard. At least 3-4 data points are needed for encoding certainty (center=64 vs center=128 vs direct, etc.). Statistical correlation across the corpus without targeted tests can produce false positives.

Star ratings are assigned only when evidence exists:
- **★★★★★** = binary-verified with specific test file
- **★★★★☆** = derived from official source data or established pattern
- **★★★☆☆** = predicted without empirical confirmation
- **[INTERN]** = MODX-internal, not user-editable (ignored during editing)
- **[STRUKT]** = structurally characterized but UI function not identified

## 21.4 Address convention

All addresses are blob offsets (0 = first byte of the performance blob, the payload of the DPFM `Data` entry). AWM2 element fields are measured from the element data start (element 1 = 12469 for Part 1); the serializer uses the same origin for `AWM2_ELEMENT_FIELDS`, `AWM2_ELEM_LAYOUT` and `AWM2_ELEM1_BASE`. A file offset is the blob offset plus the start of the DPFM `Data` payload, which depends on the file (691 in a file with one performance).

## 21.5 Engine-specific divergence

Most byte positions in Part Common have the same meaning across all 4 engines. The exceptions are:

- **Drum Part Common rel +144/+146** are filter fields, not AEG offsets
- **Drum file-offset convention** differs (+669 vs +687)
- **FM-X has Pre-OP fields** at engine-pool rel +0..+147 (not present in other engines)
- **AN-X has 5 routing matrices** in the engine pool (200 bytes, [INTERN])

When implementing an editor, dispatch on engine_type before interpreting these regions.

---

# Appendix A: Step 1 — Header verification ★★★★★

*Added 2026-05-20. This appendix is the result of an isolated verification
pass of the Y2L/Y2U header against arachsys/montage-documented
YSFC 4.0.5 (Montage classic) and 5.0.1 (MODX classic). Sections 1.1–1.7
in the main document were written prior to this verification; this
appendix takes precedence in case of any conflicts.*

## A.1 Corpus and methodology

**Corpus:** 1930 test files (1928 .Y2L + 2 .Y2U) exported from MODX M
across test steps 1–113, plus the baseline pair
`AWM2_00_Init_Normal.Y2L/.Y2U` and `SmartMorph.Y2L/.Y2U`.

**Methodology:** Isolate one hypothesis per field. Read expected value via
big-endian unpack from specific abs offset, compare against expected
pattern from X7/X8/YSFC 5.0.1, aggregate across corpus.

**Tools:** `test_step1_header.py` (per-file report) + `step1_aggregate.py`
(corpus statistics) + `investigate_libinfo.py` (libinfo detail).

## A.2 Per-hypothesis results

| ID | Hypothesis | Status | Result |
|----|------------|:------:|--------|
| H1.1 | Magic = "YAMAHA-YSFC" @ 0x00..0x0F | 🟢 | 1930/1930 pass |
| H1.2 | Version string @ 0x10..0x1F | 🟢 | All `5.1.2` |
| H1.3 | Catalogue size (BE32) @ 0x20 | 🟢 | All divisible by 8 |
| H1.4 | Padding 0x24..0x2F = 12 × 0xff | 🟢 | 1930/1930 |
| H1.5 | Library-info length (BE32) @ 0x30 | 🟢 | Fits-in-file, but new baseline |
| H1.6 | Padding 0x34..0x3B = 8 × 0xff | 🟢 | 1930/1930 |
| H1.7 | Timestamp (BE32) @ 0x3C | 🟢 | Counter model, not Unix epoch |
| H1.8 | Catalogue @ 0x40 starts with 'E'/'D' ID | 🟢 | All EPFM |
| H1.9 | Catalogue = {4-byte ID, BE32 offset} entries | 🟢 | All offsets valid + sorted |
| H1.10 | Library-info follows directly after catalogue | 🟢 | 1930/1930 |
| H1.11 | Empty library-info = 80×0xff + 0x00 = 81 b | 🔴 | **241 b** (240×0xff + 1×0x00) |

**Overall outcome: 🟢 Green with one calibration.** 10 of 11 hypotheses
confirmed word-for-word. The H1.11 deviation is a *parameter* change
within the same structure, not a structural change — the test plan
explicitly predicted this as a possible outcome ("Montage M has probably
extended this for 16 libraries or similar").

## A.3 Verified header layout

```
abs    field                                value / note
─────────────────────────────────────────────────────────────────
0x00   magic + null-pad (16 b)              b'YAMAHA-YSFC\x00\x00\x00\x00\x00'
0x10   version string + null-pad (16 b)     b'5.1.2'
0x20   catalogue size  (u32 BE)             = block_count × 8
0x24   reserved padding (12 b)              all 0xff
0x30   library-info length (u32 BE)         baseline 241 b
0x34   reserved padding (8 b)               all 0xff
0x3C   timestamp / save counter (u32 BE)    monotonically increasing counter
0x40   catalogue entries                    N × (4-byte ID + u32 BE offset)
0x40 + cat_size
       library-info area
0x40 + cat_size + libinfo_len
       first block chunk (always EPFM)
```

## A.4 Central findings

### A.4.1 Version string: `5.1.2`

All 1930 files report the exact same version string:
```
b"5.1.2\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
```

This is **not 6.0.0** — Yamaha has bumped YSFC from 5.0.1 (MODX) to 5.1.2
for Montage M / MODX M, a minor version step. The structure is
fundamentally backward-compatible.

### A.4.2 Library-info baseline went from 81 to 241 bytes

| Platform | Empty library-info area |
|----------|-------------------------|
| Montage classic (X7L) / MODX (Y2L 5.0.1) | 80×0xff + 1×0x00 = **81 b** |
| Montage M / MODX M (Y2L/Y2U 5.1.2) | 240×0xff + 1×0x00 = **241 b** |

Interpretation: Yamaha has extended the library slot count from **8 to 24**
(240/10 = 24 reserved 10-byte slots), consistent with Montage M's
expanded hardware capacity. Cook's slot-block structure is confirmed in
files with populated library-info (see A.4.5).

### A.4.3 Timestamp is a counter, not RTC

Values lie in the range `0x00003e00 – 0x00003e1d` (15872–15901) across
the test corpus — too small for Unix epoch. Values increase monotonically
per export operation. Y2L and Y2U exports of "the same" performance
produce close but not identical counter values (typically differing by
1–2). Montage M has **not** added an RTC timestamp.

### A.4.4 Block-ID universe

Distinct block IDs across all 1930 files:

| ID | File count | Interpretation |
|----|-----------:|----------------|
| `EPFM` / `DPFM` | 1930 | Performance — standard, always present |
| `ESYS` / `DSYS` | 1930 | System settings |
| `EFVT` / `DFVT` | 1930 | Favorites |
| `ESPG` / `DSPG` | 4 | SmartMorph Performance Grid + 32×32 PNG |
| `ESOM` / `DSOM` | 4 | SmartMorph Original Morph (1024×876) |
| `ELST` / `DLST` | 2 | Live Set (matches section 1.6) |
| `ESON` / `DSON` | 1 | **NOT previously documented** — only in Analysis_Set_v1.Y2L |

### A.4.5 Catalogue size distribution

| Catalogue size | Block count | File count | Note |
|---------------:|------------:|-----------:|------|
| 48 b | 6 | 1924 | Baseline (EPFM/DPFM, ESYS/DSYS, EFVT/DFVT) |
| 64 b | 8 | 2 | Step 72 — contains ELST/DLST |
| 80 b | 10 | 3 | SmartMorph (adds 4 SM blocks) |
| 96 b | 12 | 1 | Analysis_Set_v1.Y2L — SmartMorph + ESON/DSON |

### A.4.6 Y2L vs Y2U — header identical, payload differs minimally

The header structure is identical between file extensions. Raw byte
comparison:

| Pair | Bytes differing | Detail |
|------|----------------:|--------|
| `AWM2_00_Init_Normal.Y2L/.Y2U` | 6 | 1 in timestamp + 5 in payload (separate export) |
| `SmartMorph.Y2L/.Y2U` | 2 | Only timestamp LSB + one counter |

The SmartMorph pair confirms that Y2L and Y2U *can* be near-identical
byte-for-byte copies; the AWM2 pair shows that two separate exports of
"the same performance" produce more differences (separate save-counter
states). The relevant conclusion is that **a parser for Y2L can read Y2U
unchanged**.

## A.5 Implications for parser and serializer

### A.5.1 New constants in serializer

Added to `ysfc_serializer.py` (Step 1 verified):

```python
YSFC_MAGIC_POS         = 0x00    # 16 bytes magic + null-pad
YSFC_VERSION_POS       = 0x10    # 16 bytes version + null-pad
YSFC_CAT_SIZE_POS      = 0x20    # u32be: catalogue size (= entries × 8)
YSFC_LIBINFO_LEN_POS   = 0x30    # u32be: library-info area length
YSFC_TIMESTAMP_POS     = 0x3C    # u32be: save counter
YSFC_CATALOG_POS       = 0x40    # first catalogue entry
YSFC_VERSION_M_SERIES  = b'5.1.2'
YSFC_LIBINFO_EMPTY_LEN = 241     # empty library-info: 240 × 0xff + 1 × 0x00
```

Existing `FILE_SAVE_COUNTER_POS = 60` (= 0x3C) and `CHUNK_CATALOG_POS = 64`
(= 0x40) are unchanged — Step 1 confirmed these were already correct.

### A.5.2 Differences from documented layout in section 1.1

**Section 1.1 has been corrected** (as of this revision) to match the verified layout in A.3. The original table was written before Step 1 verification and contained the following errors — listed here for historical reference:

- Magic described as 8 bytes, version as 8 bytes at offset 8 — correct is 16+16 bytes
- "Library type @ offset 16" — that field is the version string
- "Catalog offset @ offset 20" — that field is `catalogue size`; the catalogue is always at 0x40
- "Date stamp @ offset 24" — timestamp / save counter is at offset 0x3C
- Library-info area (offset 0x30) was not mentioned

The constants in the serializer were always correct (right offsets 0x3C/0x40). Only the documentation comments were wrong.

### A.5.3 Header reading can be shared between generations

Our parser's header reading only needs two parameterizations:
1. Add `"5.1.2"` to acceptable version strings (in addition to `"4.0.5"`,
   `"5.0.1"`).
2. Remove the hardcoded `EMPTY_LIBINFO_SIZE = 81`; always read from
   offset 0x30 without pre-validation (`YSFC_LIBINFO_LEN_POS`).

No other changes are needed for catalogue parsing, magic validation, or
timestamp reading.

## A.6 Questions left for Step 4 and 5

- **MAX_LIBRARY_SLOTS = 24?** — Preliminary, based on 240/10. To be
  confirmed in Step 4 against the two Step 72 files with populated
  library-info area (4230 bytes).
- **ESON/DSON block semantics** — Only one file (Analysis_Set_v1.Y2L)
  contains these. To be mapped in Step 5.
- **The 5 payload byte differences between the AWM2 pair Y2L/Y2U** — at
  offsets 0x18e–0x18f, 0x2c6, 0x1cf3–0x1cf4. Section 1.7 mentions similar
  noise bytes in the range 6715..6725 and 7167–7168, 7419. 0x1cf3–0x1cf4
  (=7411–7412) lies close to the 7419 noise position and is likely the
  same phenomenon.

---

**End of YSFC Forge Full Context.**
