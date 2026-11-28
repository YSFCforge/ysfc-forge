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

All four engines are binary-verified (all known parameters). Multi/GM 16-part-files are supported (15 AWM2 + 1 Drum on Part 10, through the multi-part architecture).

**Structural insight: The Drum engine has its own Part Common layout**

Drum does not share the universal AEG offset block (rel +144..+150) as AWM2/FM-X/AN-X. For Drum, the following applies instead:
- Rel +126..+132 = drum AEG (Attack/Decay/Sustain/Release, c64)
- Rel +144/+146 = drum filter cutoff/resonance (c64)

The interpretation of Part Common rel +126..+158 is governed by engine_type. The shared AEG-block-architecture therefore applies only to three of four engines.

**About AN-X coverage:** AN-X-engine is fundamentally different from AWM2. AWM2 is a sample player where 8 identical elements share a structure — each byte tends to be a direct UI parameter. AN-X is an analog model with complex modulation routing: of the engine pool's 684 bytes, 458 firmware constants ([INTERN]) including routing matrices and loose flags. The 171 UI fields cover all user-editable parameters.

---

## Current format and export model

YSFC Forge treats the supported Yamaha file families as separate but closely related layouts:

| Family | Typical versions | File extensions | Current role |
|---|---|---|---|
| MODX M / MONTAGE M long layout | `5.1.x` modern exports | `.Y2L`, `.Y2U` | Primary native export target |
| MONTAGE M short layout | `4.1.x` / `.X2L`-style layout | `.Y2L`, `.X2L`-style sources | Experimental Performance import; expanded to long-layout Y2L/Y2U |
| Legacy MONTAGE | `4.0.x` | `.X7L`, `.X7U` | Experimental Performance import/conversion |
| Legacy MODX / MODX+ | `5.0.x` | `.X8L`, `.X8U` | Experimental Performance import/conversion |

The Library Builder exports selected Performances and the dependencies they require. The tool does not attempt to clone full library state. Live Sets, Patterns, Favorites and device metadata are outside the current export scope.

### Current Library Builder conversion scope

| Source type | Engines | Dependencies | Note |
|---|---|---|---|
| Native long `.Y2L`/`.Y2U` | AWM2, FM-X, AN-X, Drum | Selective waveforms, samples, arpeggios | Primary supported path |
| Legacy `.X7L`/`.X8L` | AWM2, FM-X, Drum | Selective waveforms, samples, arpeggios | Converted to modern Y2L DPFM layout |
| MONTAGE M short-layout `.X2L`-style files | AWM2, FM-X, AN-X, Drum | Converted when referenced through supported sections | Short common/part/engine regions are expanded to long-layout Y2L |

AN-X is fully supported in the modern Y2L/Y2U target format. AN-X is not normally expected to occur in legacy MONTAGE/MODX `.X7L`/`.X8L` libraries; unknown classic part types are treated as unsupported classic engines.

### Current Y2L/User-Arp export model

User Arps are handled both as dependency data and playback/scene state. The current export path:

- remaps EARP/DARP IDs globally in the exported target file
- rewrites scene-level arpeggio references to compact 0-based IDs
- writes Arp Master state for imported classic Performances with active arp references
- avoids mapping classic import-state bytes to Part Mute
- does not use Arp Play Only as a substitute for Arp Master
- clears classic import-state bytes that can affect playback where ESP reference exports show them cleared

This the current model for exports where the file loads but User-Arp-driven scenes would otherwise be silent or play incorrectly.

## Performance ↔ Waveform / Sample / Arpeggio linkage

Selective export copies only the dependencies that a selected set of performances actually uses. A valid Y2L requires that catalog IDs are a **contiguous sequence**, so the export both copies the referenced dependencies and renumbers them, and rewrites the blob references so they match.

**Reference model.** A performance references a USER waveform through a fixed byte structure inside the DPFM blob. Two encodings exist (both byte-verified against ESP ground truth and controlled CFX single-edit pairs):

- `SIG_A`: `00 00 00 28  01(bank)  XX  YY  00  [ID]  00 01 00 01` — element slot
- `SIG_B`: `01 00 00 00  01 00 0C 00  [ID]  00 40` — element config

The byte after `0x28` is the **bank**: `0x01` = USER waveform (`[ID]` byte indexes EWFM/EWIM catalog), `0x00` = preset/ROM (ignored). `XX YY` vary (`00 00` or `00 01`); both are matched. `[ID]` is a single byte. The catalog ID lives in `recPayload[10:12]` (big-endian u16) in each EWFM/EWIM `Entr` record.

**Renumbering rule.** Collect the distinct referenced old IDs, sort them, assign new IDs `1..N` (1-based for waveform/sample). Rewrite every `[ID]` byte in every kept performance blob old→new, and write the new IDs in the rebuilt EWFM/EWIM `recPayload[10:12]`. Pure renumbering touches **only** `[ID]` byte — the bank/Field-2 bytes are not touched.

**Arpeggios.** Arp references live in separate (`80 00 …`) element-pitch-block with a distinct 0-based ID space. Arp-refs sit after a run of `80 00` pairs (pitch table) and optional `00` padding, as one or more `[ARP_ID] 2f` pairs (the ref may repeat up to 4×); `ARP_ID` is a single byte < 21. Renumbering rule is identical to waveform but **0-based**: sort the distinct referenced arp-IDs, assign `0..N-1`. EARP/DARP are rebuilt selectively with the new IDs; each kept performance blob gets its arp-`[ID]` byte repointed old→new.

**Dependency-section sizing.** Y2L dependency sections are sized **exactly** to payload; MODX rejects any size-field/data slack. Each dep section (EWFM, DWFM, EWIM, DWIM, EARP, DARP), DPFM performance pool and EPFM performance index are sized all to the byte using uniform 8-byte-per-blob framing accumulated, then `exactSize(n) = Σ(8 + payload) − 4 + 8` (subtract the single 4-byte first-blob/record over-count, add the section header). A minimal Init/one-record floor is kept for empty selections.

**Container structure.** A valid library file uses ESP's exact 12-chunk layout (`EPFM EWFM EARP ESYS EFVT EWIM DPFM DWFM DARP DSYS DFVT DWIM`, no ECRV/ELST/DCRV/DLST-stubs). `u32@0x20` = chunk count × 8.

**Per-file build stamp.** `u32@0x3c` is a per-file build stamp that is also embedded as u16 before every EPFM/EWFM/EARP name. It must be in the same family within a file; the synthetic header's `0x3c` is set to the source file's `0x3c`. EPFM record byte[11] = destination slot index (compact `0,1,2,3` for a 4-perf export).

**DWFM sample-index.** Each DWFM blob is `[4-byte header][N × 64-byte sub-entries]`; at blob offset `60 + 64·k` there is a 4-byte little-endian sample-data index. It must be a pure ascending counter `value[in] = base + in`, where `base` is the first blob sub-entry's original 4-byte LE value and `in` increments once per sub-entry across all blobs in order (full 32-bit LE).

**Fixed directory region.** A valid YSFC library file has a fixed-size directory region: entries from `dirOff` (0x40), FF-padding, a single `0x00`-separator at `dirOff+0x150` (= 0x190), and the first chunk at `dirOff+0x151` (= 0x191). MODX computes every chunk's position from this fixed region.

**Per-performance dependency tags (UI).** Each performance row's W/S/Arp-chip are gated on whether that specific performance actually references the dependency, using the same binary-verified scanners that drive the selective export (`scanWaveformRefPositions` / `scanArpRefPositions`). EWFM/EWIM share an ID space, so waveform refs gate both W and S; arp refs gate Arp. If a blob cannot be read the code falls back to file-level behavior. The per-performance info column shows only the engine label (`AWM2`/`FM-X`/`AN-X`).

**Helpers:** `scanWaveformRefPositions`, `scanArpRefPositions`, `renumberPerfBlob`, `setRecPayloadId`, `resolveFileWaveformRefs`, `resolveFileArpRefs`, `getDepsForSelection`, `buildSyntheticY2LBuffer`, `buildDepPayload`, `cloneAndPatchOffLen`, `buildDPFMPayload`, `buildEPFMPayload`, `calcSyntheticDimensions`, `exportMergeToY2L`, `createSyntheticBaseFile`. A conservative copy-all fallback is preserved for any untrusted resolution (parse anomaly, blob < 12000 B, zero refs despite a pool, or a referenced ID missing from a section catalog). If the chosen base file is also a source of any selected performance a synthetic container is forced (`baseIsSource`).

---


## Foreword — How to read this document

This a **clean, deduplicated master reference** for the YSFC format. Each field is listed ONCE with correct position, default, encoding and star rating.

**Sources of truth in priority order:**

1. **Binary-verified with test file ★★★★★** — diff-proven. This authoritative.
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

All absolute offsets are `blob[+N]` relative to **the performance blob's start** (where `blob[0..3] = 00 00 00 15`). This the same as `dp[N+12]` if counted from DPFM-payload start.

---

## Content

1. Y2L file format architecture
2. Container — EPFM / DPFM / ESYS / EFVT / ELST
3. Sub-blob universal model
4. Engine pool (multi-part)
5. Performance Common (Sub-blob 1)
6. Part Common (Sub-blob 2..N)
7. Receive Switch per Part
8. Common Assigns (CA-structures)
9. scene Structures
10. MS Sequencer
11. Engine data: AN-X
12. Engine data: AWM2
13. Engine data: FM-X
14. Engine data: Drum
15. Insertion FX
16. Smart Morph
17. UI elements NOT IN BLOB
18. Remaining unmapped regions
19. Modified/Noise-flags (filtrera at diff)
20. Helper-funktioner (serializer)
21. Verification status and test file registry

---

# 1. Y2L file format architecture ★★★★★

Y2L/Y2U-filthe format består of a 64-byte file-header följt of a alternerande sekvens of "Entry" (E*) and "Data" (D*) chunks. each E-chunk indexes entries; each D-chunk innehåller motsvarande data.

```
File header                 (64 bytes)
EPFM  Performance index     — entries pekande in i DPFM
DPFM  Performance data      — huvudpayload
ESYS  System index
DSYS  System data
EFVT  Favorite index
DFVT  Favorite data
ELST  Live Set index        (valfritt)
DLST  Live Set data         (valfritt)
```

`.Y2L` (Library file) and `.Y2U` (User file) is byte-for-byte identiska — bara fileändelsen skiljer (ESP-pluginet uses ändelsen for att avgöra vilken import-dialog that should visas).

## 1.1 File header (64 bytes) ★★★★★

Binary-verified against 1930+ files (Appendix A.3 in English versionen). Tidigare versioner of the här tabellen hade fel fältstorlekar and offset — korrekt layout nedan.

| offset | Hex | Size | Field | Note |
|---:|---:|---:|---|---|
| 0 | 0x00 | 16 | Magic + null-pad | `YAMAHA-YSFC\x00\x00\x00\x00\x00` (11 bytes ASCII + 5 zero-bytes) |
| 16 | 0x10 | 16 | Version + null-pad | `5.1.2\x00…` for Montage M / MODX M; `5.0.1` for MODX classic; `4.0.5` for Montage classic |
| 32 | 0x20 | 4 | Catalogue size | `u32 BE` = antal_block × 8; katalogen starts always on 0x40 |
| 36 | 0x24 | 12 | Reserved padding | all `0xFF` |
| 48 | 0x30 | 4 | Library-info length | `u32 BE`; 241 bytes baseline (Montage M / MODX M), 81 bytes (classic) |
| 52 | 0x34 | 8 | Reserved padding | all `0xFF` |
| 60 | 0x3C | 4 | Spairs-counter | `u32 BE`; increments monotonically per export — **not** Unix-timestamp |

Spairs-räknaren at 0x3C is del of noise set (filtered at diff-analys). It is också inbäddad that `u16` before every EPFM/EWFM/EARP-postname — båda must stämma overens annars rejects MODX the file. Katalogen starts always on absolutoffset `0x40` oavsett katalogstorlek-fältets value.

## 1.2 EPFM chunk ★★★★★

EPFM (Entry Performance) is performance index. It innehåller a fast header följt of a Entry-record per performance in the file.

```
EPFM chunk-header   (8 bytes: 'EPFM' + size u32 BE)
count               (4 bytes u32 BE: count Entry-poster)
'Entr'              (4 bytes: global typ-tagg; fungerar också som tagg för first posten)
rec1_storlek        (4 bytes u32 BE)
rec1_data           (rec1_storlek bytes)
'Entr' rec2_storlek rec2_data     ← efterföljande poster har var sin 'Entr'-tagg
…
```

note: the **first** posten har no own föregående `Entr`-tagg — the globala taggen at byte [4:8] fyller the rollen. Post 2..N har var sin `Entr`-tagg.

each Entry-posts payload (binärverifierad against MODX M-files):

| Rel | Size | Field | Note |
|---:|---:|---|---|
| 0 | 4 | Blob-size | `u32 BE` — storleken on performance blobben in DPFM |
| 4 | 4 | DPFM-offset | `u32 BE` — offset inom DPFM-payload |
| 8 | 1 | constant | `0x00` |
| 9 | 1 | constant | `0x40` (MODX validerar this field) |
| 10 | 1 | constant | `0x00` |
| 11 | 1 | Destinations-slot | compact destinations-index (0, 1, 2, … for sekventiell export) |
| 12 | 1 | constant | `0x00` |
| 13 | 1 | Multi-engine-flag | `0x00` (förenklat) |
| 14 | 1 | constant | `0x00` |
| 15 | 1 | Engine-bitar | `0x01`=AWM2/Drum, `0x02`=FM-X, `0x04`=AN-X; OR-kombinerat for multi-engine |
| 16 | 1 | Käll-flag | `0x00`=ESP Plugin-export, `0x02`=MODX hardware-export |
| 17 | 1 | constant | `0x00` |
| 18 | 1 | Kategori | `0x01`=default |
| 19 | 6 | Padding | all `0x00` |
| 25 | 1 | constant | `0x30` |
| 26 | 1 | Slot-flag | `0x00` (förenklat) |
| 27 | var | Namnsträng | `"IDX:KortNamn:VisningsNamn\0"` — NUL-terminerad ASCII |

Namnsträngens format is `"{slot_index}:{kort_name}:{visnings_name}\0"`. **Visningsthe name** (tredje the field) is it name that MODX and ESP Plugin visar — it matchar `blob[4:]` exactly. **Kortthe name** (second/mellersta the field) is a förkortad kategorietikett for internal bruk and is not visningsthe name. Example: `"0:Italian XL:Italian Grand XL\0"` — kortname `"Italian XL"`, visningsname `"Italian Grand XL"`.

note: tidigare versioner of denna dokumentation hade fältordningen omvänd (beskrevs that `"IDX:LångtNamn_paddat:KortNamn\0"`). It beskrivningen var felaktig.

För a single-performance-file innehåller EPFM exactly a Entry-record. För library fileer with flera performances exists a Entry per performance.

## 1.2a v4.x-filformatsdifferenceer (Montage classic / MODX classic) ★★★★☆

files with versionssträng `4.0.5` (Montage classic) or `5.0.1` (MODX classic) skiljer sig from v5.x-layouten on två important sätt:

**EPFM directory-structure:** I v4.x-files is EPFM-chunken on `d[64]` själva directory-structureen — dess payload innehåller chunk-pekare (EARP, ESYS, EFVT, DPFM, …), not Entr-poster. It faktiska EPFM-chunken with Entr-poster is inbäddad längre in in the file (typiskt runt offset `0x171`) and exists not listad in directory. För att hitta the: skanna framåt from offset ~200 efter next `'EPFM'`-tag with valid `count + 'Entr'`-payload.

**Engine-type-the bytes offset:** I v4.x-blobbar sitter engine-type-the byte on `blob[6698]`, not `blob[6700]` that in v5.x. Sub-blob-separatorn `0x00000015` follows direkt on `blob[6699:6703]`.

**Rekommendation:** used always EPFM `rec[15]` (engine bits: `0x01`=AWM2/Drum, `0x02`=FM-X, `0x04`=AN-X) that primärkälla for agine-typ at läsning of files with unknown version — it is korrekt in både v4.x and v5.x. used `blob[6700]` bara that fallback for bekräftade v5.x-files.

## 1.3 DPFM chunk ★★★★★

DPFM (Data Performance) innehåller the faktiska performance-datan. Chunk-headern följs of a sekvens of sub-blobs (a per performance).

```
DPFM header                       (8 bytes: 'DPFM' + size big-endian u32)
Sub-blob 1                        (Performance 1)
Sub-blob 2                        (Performance 2)
...
```

each sub-blob is själv a self-contained performance — se section 2 for sub-blob-structureen.

För Multi/GM 16-part-files innehåller DPFM a single mycket stor sub-blob (~141 536 bytes) that representerar the 16-part-Performance.

## 1.4 ESYS / DSYS (System Settings) ★★★★★

ESYS/DSYS innehåller system-level-inställnnor (master tune, MIDI-kanaler, MIDI-routing etc.). Dessa is typiskt konstanta over the flesta files and is edited not via per-Performance UI.

För the flesta filtyper is ESYS 46 bytes and DSYS 1094 bytes.

## 1.5 EFVT / DFVT (Favorites) ★★★★★

EFVT/DFVT innehåller Favorites-bitmappen (vilka performances is markerade that favoriter). EFVT is typiskt 163 bytes; DFVT is 22 219 bytes.

Favorites-bitmappen uppdateras when the user togglar a performance that favorit. This a noise-region for performance-redigerings-diffs.

## 1.6 ELST / DLST (Live Set) ★★★★★

ELST/DLST innehåller Live Set-definitioner (vilken performance that is assignd to vilken slot in a Live Set-bank). Dessa chunks is missing in single-performance-files and exists with in fullständiga library fileer.

## 1.7 File integrity — NO checksums ★★★★★

YSFC-the format has **no checksums or integritetsverifiering**. Vilken byte that helst can ändras without att the file blir ovalid (as long as the resulterande structureen fortfarande is parseable).

This har flera konsekvenser for editor-design:

### bytes that ALWAYS differ between two exports

När användaren spairsar a performance två gånger without ändrnor the following will bytes still att skilja:

```
Date stamp:           offset 24      (4 bytes)
Save counter regions: 6715..6725     (~11 bytes)
Misc internal:        7167-7168, 7419
```

Dessa bytes are del of noise set and filtered at binär-diff-analys.

### Consequence for editor

Eftersom it not exists någon checksum:
- Edits kräver no post-edit-fixup
- A modifierad file is omedelbart valid as long as structureen is preserverad
- Längdändrnor (t.ex. ändring of Element Count) require careful update of längd-dependency field

### Risk: no integrity check

Frånvaron of checksums betyder att a korrupt file not can upptäckas of själva the format — only by att attempting to load the. Editor-implementationer should:
- always keep a backup of original filen
- Verify round-trip (read → write → read) before originalet förstörs
- Validera output genom att parse:a it igen before saven is considered that lyckad

---

# 2. Sub-blob universal model ★★★★★

A sub-blob is a self-contained Performance-representation. Oavsett om the file innehåller a or 256 performances, is each Performance kodad that a sub-blob inuti DPFM.

## 2.1 layout

```
Sub-blob 1: Performance Common         (6701 bytes — shared metadata)
Sub-blob 2: Part 1 Common              (5765 bytes)
Sub-blob 3: Part 2 Common              (5765 bytes)
...
Sub-blob N+1: Part N Common            (5765 bytes)
Engine pool                            (variabel size, beror på engine-mix)
```

I a single-Part Performance exists a Part Common (Sub-blob 2) plus a enda engine-block. I a multi-Part performance har each active Part sin own Part Common följd of sin own engine-data in engine-poolen.

Sub-blob-antalet and Part-antalet is kodat in Entr-bitmasken (se section 3.7).

## 2.2 Sub-blob header (27 bytes) ★★★★★

each sub-blob starts with a 27-byte header:

```
bytes 0..3:    Sub-blob type marker
bytes 4..7:    Sub-blob size (big-endian u32)
bytes 8..N:    Variabel header (name-string etc.)
```

It variabla headern inkluderar performance/part-name and några metadata-field. It exactlya layouten beror on om this Common-sub-bloben or a Part-sub-blob.

## 2.3 Engine-typ-detection ★★★★★

Engine-typen for each Part is kodad at `blob[+6700]` (relative to performance blob-start):

```
0 = AWM2
1 = Drum
2 = FM-X
3 = AN-X
```

För multi-part-files härleds engine-typen for efterföljande parts via sub-blob-pointer-modellen (se section 3.6).

## 2.4 Per-part address-formel ★★★★★

För Part N (1-indexerad) inom a multi-part Performance:

```
Performance Common base = blob[0]              (6701 bytes)
Part N Common base = blob[6701 + (N-1) * 5765] (5765 bytes per Part)
```

Så:
- Part 1 Common: bytes 6701..12465
- Part 2 Common: bytes 12466..18230
- Part 3 Common: bytes 18231..23995
- ...

A single-Part Performance contains only Part 1. The engine pool starts at S = 6701 + P·5765 − 6 (see 3.3).

## 2.5 Verification ★★★★★

It 5765-byte Part Common stride is verified genom:
- 16 × stride 5765 in Multi/GM 16-part-files (verified)
- Flera multi-part Y2U-files that visar identisk Part Common-structure replikerad at stride 5765
- Sub-blob-pointern at rel +5763/+5764 (section 3.6) is located always at denna offset inom each Part Common

## 2.6 Edit-flag-bytes per sub-blob

each sub-blob har interna edit-flag-bytes that ökar at edit. Dessa is del of noise set and filtered at diff-analys:

- `blob[+6715]`: Performance edit counter (ökar at each Performance-save)
- `blob[+6716]`: Subtype counter
- `blob[+6721]`: Edit-relaterad byte

Dessa bytes ändras at each spairs oavsett vilken parameter that redigerades.

---

# 3. Engine pool (multi-part) ★★★★★

I multi-part-files lagras engine-data in a shared pool efter all sub-blobs.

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
| **AWM2** | element slots n (8–128) | 4 + 313·n (8 → 2508) | 313·n − 1 |
| **FM-X** | 82 | 1148 | 1143 |
| **Drum** | 73 | 4968 | 4963 |

## 3.3 Pool start address

```python
S = 6701 + P * 5765 - 6      # P = blob[6695]
```

One Part: S = 12460, ESP rel 0 = 12465. Multi/GM with 16 Parts: S = 98935.

## 3.4 Block start ★★★★★

A block starts `00` + u32 BE magic: AN-X `00 00 00 00 6E`, FM-X `00 00 00 00 52`, Drum `00 00 00 00 49`, AWM2 `00 00 00 00 08` (8 element slots; 16/32/64/128 with more). The magic is the number of elements/keys or the length of the first sub-block.

## 3.5 Pool addressing

```python
block_start(N) = S + sum(block_size(part k) for k in 1..N-1)
esp_rel0(N)    = block_start(N) + 5
```

`serializer/esp_layout.py`: `walk_engine_blocks(blob)` reads the block chain (mixed engines and every AWM2 element count) and `field_offset()` returns the address of a field in any Part.

## 3.6 Multi-part "linked list"-pointer-modell ★★★★★

each Part Common innehåller a 2-byte pointer that avgör om this last Part and vilken engine next Part uses:

```
SUBBLOB_PONOTR_REL = (5763, 5764)
```

För Part N:s Part Common (placerad at `blob[6701 + (N-1) * 5765]`), is pointer-the byte on:

```
pos_marker = 6701 + (N-1) * 5765 + 5763
pos_next   = 6701 + (N-1) * 5765 + 5764
```

**Decoding:**

```python
marker = blob[pos_marker]
next_val = blob[pos_next]

if marker == 1:
    # not last Part; next_val identifierar Part N+1:s engine-typ
    # next_val: 0=AWM2, 1=Drum, 2=FM-X, 3=AN-X
    is_last = False
    next_engine = ENGINE_TYPE_VALUES[next_val]
else:
    # Detta ÄR last Part; marker ÄR engine-typ-magic-the byte för Part 1
    # marker: 8=AWM2, 110=AN-X, 82=FM-X, 73=Drum
    is_last = True
    part1_engine = ENGINE_MAGIC_TO_NAME[marker]
```

This betyder:
- each Parts pointer berättar engine-typen for next Part (om någon)
- last Part:s pointer wrap:ar runt and berättar engine-typen for Part 1
- This bildar a cirkulär linked list of engine-typer

## 3.7 Entr-bitmask for active parts ★★★★★

Antalet active Parts is kodat in a Entr-record-bitmask inom EPFM. Denna bitmask har a bit per Part (1 = active).

För a 16-Part Multi/GM-file is all 16 bitar satta. För a single-Part Performance is bara bit 0 satt.

## 3.8 Helper-API for multi-part-pointer

```python
SUBBLOB_PONOTR_REL = (5763, 5764)
ENGINE_MAGIC_BYTES  = {'ANX': 110, 'AWM2': 8, 'FMX': 82, 'Drum': 73}

def get_subblob_pointer_pos(part_idx):
    """position för Part N:s pointer (1-indexerat)."""
    sub_blob_start = 6701 + (part_idx - 1) * 5765
    return (sub_blob_start + 5763, sub_blob_start + 5764)

def read_subblob_pointer(blob, part_idx):
    """Returnerar (is_last, next_or_part1_engine)."""
    pos0, pos1 = get_subblob_pointer_pos(part_idx)
    marker, next_val = blob[pos0], blob[pos1]
    if marker == 1:
        return False, ENGINE_TYPE_VALUES[next_val]
    return True, ENGINE_MAGIC_TO_NAME[marker]
```

## 3.9 Multi/GM 16-part-files ★★★★★

**Multi/GM file type** is YSFC 16-part multitimbral-konfigurationen. It is used that a GM-kompatibel tongenerator (Multi/GM Performance with drums assigned to Part 10 enligt GM-standarden).

**Filstructureen follows the dokumenterade multi-part-modellen exactly:**

| Component | Size | Content |
|---|---:|---|
| Performance Common (sub-blob 1) | 6701 bytes | Default Performance Common |
| 16 × Part Common (sub-blobs 2-17) | 5765 bytes vardera = 92240 bytes | Stride 5765 between parts |
| Engine pool | 42583 bytes | 15 × AWM2 (2508) + 1 × Drum (4968) from S = 98935, plus the closing `00` |
| **DPFM total** | **141536 bytes** | verified |

**Empiriskt verified:**

- 16 förekomster of "Concert GrandPiano" (AWM2 default-waveform-name) with stride 5765 between Part Common-instanser
- Stride hoppairs to 11530 (2 × 5765) between Part 9 → Part 11 because Part 10 is Drum (har annat default-waveform-name)
- 73 drum keys on fo 122261 (Part 10 engine-data startposition) with stride 68
- 72 of 73 drum keys har SW=1 in Multi/GM Init

**Filstorlek vs single-Part-files:**

| File type | DPFM | Total file size |
|---|---:|---:|
| AWM2 single-part | 14981 | 38985 |
| AN-X single-part | 13162 | 37166 |
| FM-X single-part | 13682 | 37625 |
| Drum single-part | 17441 | 41427 |
| **Multi/GM 16-part** | **141536** | **165530** |

**Engine-typer per Part in Multi/GM Init:**

- Parts 1-9: AWM2 (Concert GrandPiano)
- Part 10: Drum (Default Drum Kit)
- Parts 11-16: AWM2 (Concert GrandPiano)

**Addresseringskonvention:**

Multi/GM uses **exactly same addressingsmodell** that second multi-part-files:
- Performance Common: `blob[0:6701]` (same field that single-Part)
- Part N Common: `blob[6701 + (N-1)*5765 : 6701 + N*5765]` for N=1..16
- Engine pool: starts efter last Part Common
  - Part N engine base = engine_pool_start + sum(engine_stride for parts 1..N-1)

Addresseringen is **redan supported** of befintlig serializer-kod via:
- `SUBBLOB_PONOTR_REL = (5763, 5764)`
- `get_subblob_pointer_pos(part_idx)`
- `ENGINE_MAGIC_BYTES`

**Implikation for editor:** Multi/GM kräver **no new structures** or field in serializern. all dokumenterade and binärverifierade Part Common, Engine Pool and Drum Key-field fungerar identiskt on Multi/GM-files — bara with 16 parts istället for 1.

---

# 4. Performance Common (Sub-blob 1) ★★★★★

Region: `blob[0:6701]` (6701 bytes). Verified with ~25 binärtestade UI-fields + flera u16le-pairs + ~3000 bytes constant padding.

## 4.1 Header (sub-blob 1 header, same that blob-header)

| abs | Size | Field | Encoding | Status |
|---|---|---|---|---|
| 0..3 | 4 b | Sub-blob length prefix `00 00 00 15` | constant | ★★★★★ |
| 4..21 | 18 b | **Performance Name** | ASCII, space-padded | ★★★★★ |
| 22 | 1 b | Null terminator | 0x00 | ★★★★★ |
| 23..24 | 2 b | Timestamp/save-counter — NOISE | ignored | ★★★★★ |
| 25..26 | 2 b | 0x00 0x00 | constant | ★★★★★ |

## 4.2 Performance Toggles + Single Fields

| abs | Field | Encoding | Default | Status | Test file |
|---|---|---|---|---|---|
| 29 | portamentoMasterSwitch | bool | 0=OFF | ★★★★★ | `Portamento_ON.Y2L` |
| 30 | ribbonAssign1Mode | bool | 1=Latch (0=Moment) | ★★★★★ | `RibbonAssign_BothMoment` |
| 31 | ribbonAssign2Mode | bool | 1=Latch | ★★★★★ | `RibbonAssign_BothMoment` |
| 33 | ribbonMode (Hold/Reset) | bool | 1 | ★★★★★ | `RibbonMode_Hold` |
| 34 | reverbOnOff | bool | 1=ON | ★★★★★ | `Reverb_Off` |
| 35 | variationOnOff | bool | 1=ON | ★★★★★ | `Variation_Off` |
| 37 | masterFxOnOff | bool | 0=OFF | ★★★★★ | `MasterFX_ON` |
| 38 | arpMasterOn (?) | bool | 0 | ★★★★☆ | `ArpMasterON` (delar offset with OSC Mute/Solo edit-state) |
| 39 | msMasterOn | bool | 0=OFF | ★★★★★ | `MSMasterON` |
| 50 | commonAudioSwitch | bool | 1=ON | ★★★★★ | `CommonAudio_Off` |
| 56 | **smartMorphEnable** | bool | 0 (1 om SM active) | ★★★★★ | `TEST-FMX-SMARTMORPH` |
| 57 | sliderDirection | bool | 0=Normal (1=Reverse) | ★★★★★ | |
| 66 | modifiedFlag — NOISE | edit-state | varies | ★★★★★ | (filtered) |
| 68 | **Performance Volume = EF Master Output** | direct, 0..127 | 127 | ★★★★★ | `TEST5-1-VOL50` (UI-aliasing) |
| 70 | **Performance Pan** | c64, -63..+63 | 64 (Center) | ★★★★★ | `TEST5-4-PAN` |
| 92 | **Performance Tempo** | direct BPM (u8) | 120 | ★★★★★ | `TEST5-2-TEMPO90` |
| 94 | **Performance Portamento Time** | direct (possibly c64) | 64 | ★★★★★ | `Portamento_Time_50` |
| 104 | lastActiveScene | u8 (0=Scene1, 7=Scene8) | 0 | ★★★★★ | `Scene1`, `Scene2`, ... |
| 216 | ribbonGridMode | enum (0=Cont, 1=5step) | 0 | ★★★★★ | `RibbonGrid_5step` |

**UI-aliasing:** Vissa bytes har två UI-labels. `blob[+68]` heter "Performance Volume" in Performance Edit men "EF Master Output" in Envelope Follower-vyn — **same fysiska byte**. confirmed: `EnvelopeFollowerOutput_Master_90.Y2L` ändrar exactly `blob[+68]` from 127 → 90.

⚠️ **`blob[+80]` and `blob[+82]`** har constant value `0x40` in all testade files and ändras not of någon known UI-parameter. copy verbatim.

⚠️ **`blob[+654]`** ändras in 9+ orelaterade tester (EF Part change, många InsertionAssign edits) — it is a **side-effect-flag**, not a parameter. filtered at diff.

## 4.2.1 Structural metadata bytes ★★★★★

Fundamentala bytes that styr blob-architecture. must sättas korrekt at skrivning.

| abs | Field | Encoding | Bevis |
|---|---|---|---|
| 6695 | **Max active Part-index** | u8, 1..16 (highest nummer, not count) | 4 multi-part-files, korrelation 100% |
| 6700 | **Engine Type (Part 1)** | u8 enum: 0=AWM2, 1=Drum, 2=FMX, 3=ANX | 30+ engine-specifika files, korrelation 100% |
| 12464..12465 | **Part 2 engine-prefix** | u8 × 2, engine-specifika in multi-part | Engine-discriminating in sub-blob 2 |

**Example on Max Active Part:**

- Part 1 only → `blob[+6695] = 1`
- Parts 1+2 → `blob[+6695] = 2`
- Parts 3+5 (icke-konsekutiva) → `blob[+6695] = 5` (= highest, not antalet 2)

**Consequence for editor:**

```python
def set_part_metadata(blob, active_part_indices, engine_part1):
    """active_part_indices: list of 1-baserade part-numbers
       engine_part1: 'AWM2', 'Drum', 'FMX', or 'ANX'"""
    blob[6695] = max(active_part_indices)
    blob[6700] = {'AWM2': 0, 'Drum': 1, 'FMX': 2, 'ANX': 3}[engine_part1]
```

## 4.3 Hardware Ribbon Control

summary of Ribbon-relaterade field (all ★★★★★):

| abs | Field | Encoding | Default |
|---|---|---|---|
| 30 | ribbonAssign1Mode | bool | 1=Latch |
| 31 | ribbonAssign2Mode | bool | 1=Latch |
| 33 | ribbonMode (Hold/Reset) | bool | 1=Reset (0=Hold) |
| 57 | sliderDirReverse | bool | 0=Normal |
| 216 | ribbonGridMode | enum | 0=Continuous |

## 4.4 SuperKnob Link Per scene ★★★★★

8 bytes at `blob[40:48]` (a byte per scene), plus mirror in scene Struct 1.

| abs | Field | Encoding | Default |
|---|---|---|---|
| 40..47 | skLinkScene1..8 | u8 bool | 1=ON |
| 1717..1724 | (mirror inom scene Struct 1) | u8 bool | 1 |

Mirror is replikerad data — uppdateras pairsallellt.

```python
def get_sk_link_addr(scene, mirror=False):
    """scene = 1..8"""
    base = 1717 if mirror else 40
    return base + (scene - 1)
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
| 164 | fsAssignDest | enum | ★★★☆☆ (untested encoding) |
| 166 | msTriggerCC | 89 | ★★★★★ |
| 168..182 | assignKnob1..8 CC | 17..24 (stride 2) | ★★★★★ |

**Hard-coded in firmware (NOT IN BLOB):**
- scene CC (= 92)
- Super Knob CC (= 95)
- Footswitch Assign (= Arp Sw)

## 4.7 Per-scene SuperKnob Value ★★★★★

8 × u16le at `blob[184:200]` (a u16le per scene).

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

Region `blob[376:428]` (52 bytes). 26 field.

| abs | Field | Encoding |
|---|---|---|
| 34 | reverbOnOff (in toggle-area) | bool, default 1 |
| 376 | reverbCategory | u8 enum |
| 377 | version-byte | constant 1 |
| 380..381 | reverbType | u16le, default 32 |
| 382..383 | reverbPreset | u16le, default 10 |
| 384..426 | 22 × u16le pairsams (Type-specifika) | stride 2 |

För Shimmer Reverb-typ is the 22 pairsametrarna: Shimmer Gain, Shimmer Fdbk, Shimmer HPF, Shimmer LPF, P1/P2 Balance, P1&P2 Panning, Pitch 1, Fine 1, Pitch 2, Fine 2, Cross-Feedback, Color, Reverb Time, Initial Delay, Diffusion, Size, P1&P2 Dly Ofs, Mod Depth, Mod Speed, AM Depth, AM Freq, AM Waveform. second Reverb Types uses same slots with different tolknnor.

## 4.9 Variation FX ★★★★★

Region `blob[432:484]` (52 bytes). 28 field.

| abs | Field | Encoding |
|---|---|---|
| 35 | variationOnOff (in toggle-area) | bool, default 1 |
| 432 | variationType | u8 enum |
| 436..482 | 24 × u16le pairsams | stride 2 |

För M/S EQ Compressor-typ matchar pairsametrarna Master FX-layouten (24 pairsam-mall).

## 4.10 Master EQ ★★★★★ / ★★★★☆

Region `blob[560:593]`. Per-band-stride is icke-uniform (Low uses 8 bytes pga shelf-typ; övriga 6 bytes).

| abs | Field | Encoding | Default | Status |
|---|---|---|---|---|
| 560 | meqLowGain | c64 (±24 dB) | 64 | ★★★★★ |
| 562 | meqLowFreq | u8 logaritmisk ~6 raw/oct | 12 | ★★★★★ |
| 564 | meqLowQ | direct (raw = UI × 10) | 7 (=0.7) | ★★★★★ |
| 566 | meqLowType | enum 0=Shelf, 1=Peak | 0 | ★★★★★ |
| 568 | meqLowMidGain | c64 | 64 | ★★★★★ |
| 570 | meqLowMidFreq | u8 logaritmisk | 20 | ★★★★☆ (predicted) |
| 572 | meqLowMidQ | u8 direct | 7 | ★★★★★ |
| 574 | meqMidGain | c64 | 64 | ★★★★★ |
| 576 | meqMidFreq | u8 logaritmisk | 28 | ★★★★★ |
| 578 | meqMidQ | u8 direct | 7 | ★★★★★ |
| 580 | meqHiMidGain | c64 | 64 | ★★★★★ |
| 582 | meqHiMidFreq | u8 logaritmisk | 44 | ★★★★☆ (predicted) |
| 584 | meqHiMidQ | u8 direct | 7 | ★★★★★ |
| 586 | meqHighGain | c64 | 64 | ★★★★★ |
| 588 | meqHighFreq | u8 logaritmisk | 52 | ★★★★★ |
| 592 | meqHighType | enum 0=Shelf, 1=Peak | 0 | ★★★★★ |

**Design-anteckning:** När Q ändras can Type-flag auto-uppdateras (+566 = 0 → 1 at Q-max). UI-logik: Q is meningsfullt bara for Peak-type, not Shelf.

**★★★★☆ predikterade field:** Lo Mid Freq (570) and Hi Mid Freq (582) saknar dedikerade clean-1-diff testfiler. Stride-mönstret (6-byte block for icke-Low-band) gör positionerna highest sannolika men not empiriskt bevisade. Kandidater for framtida verifiering.

## 4.11 Master FX ★★★★★

Region `blob[598:650]` (52 bytes). 26 field. Identisk structure with Reverb/Variation FX.

| abs | Field | Encoding |
|---|---|---|
| 37 | masterFxOnOff (toggle) | bool, default 0=OFF |
| 598..599 | masterFxType | u16le, default 32 (M/S EQ Compressor=80) |
| 602..648 | 24 × u16le pairsams | stride 2 |

För M/S EQ Compressor-typ: M/S Balance, M Threshold, M Makeup Gain, S Threshold, S Makeup Gain, Stereo Expand, Comp Type, M Comp Curve, S Comp Curve, M Gain, S Gain, EQ position, M EQ Low Freq/Gain/Q, M EQ High Freq/Gain/Q, S EQ Low Freq/Gain/Q, S EQ High Freq/Gain/Q.

## 4.12 SuperKnob Mid-position ★★★★★

Region `blob[670:723]`.

| abs | Field | Encoding | Default |
|---|---|---|---|
| 670..671 | commonSuperKnobValue | u16le | 512 |
| 672 | midPositionEnable | bool | 0 |
| 674..721 | 8 assigns × 6 bytes | stride 6 per assign | - |

Per assign (N=0..7), abs = 674 + N × 6:

| relative | Field | Encoding | Default |
|---|---|---|---|
| +0 | AssignN LeftPosition | u8 | 0 |
| +2 | AssignN MidPosition | u16le | 512 |
| +4 | AssignN RightPosition | u16le | 1023 |

## 4.13 Region [732:766] [STRUKT] ★★★★★

34 bytes, structureellt karaktäriserat men UI-funktion not identifierad.

```
[732:760]  14 × u16le-values
[760:766]  6 byte trailer
```

**Default-values:** `[31, 31, 15, 7, 23, 7, 23, 15, 15, 23, 7, 23, 7, 15]`

Pattern: all values tillhör "8N − 1"-familjen (possible bit-mask). UI-funktion unknown. Patch editor: reads and writes tillbaka oförändrat.

## 4.14 Audio In + Envelope Follower ★★★★★

| abs | Field | Encoding | Default |
|---|---|---|---|
| 48 | audioInInsASwitchCommon | bool | 1=ON |
| 49 | audioInInsBSwitchCommon | bool | 1=ON |
| 766 | **audioInVolume = EF AD Output Level** | direct (UI-aliasing) | 100 |
| 768 | audioInPan | c64 | 64 (Center) |
| 770 | audioInRevSend | direct | 0 |
| 772 | audioInVarSend | direct | 0 |
| 774 | audioInInsConnect | enum 1=A→B (default), 2=B→A | 1 |
| 778 | audioInDryLevel | direct | 127 |
| 130 | Master Effect Envelope Follower Gain | raw = 2·dB + 64 | 64 (=0 dB) |
| 132 | Master Effect Envelope Follower Attack | 1 … 40 ms | |
| 134 | Master Effect Envelope Follower Release | 10 … 680 ms | |

**UI-aliasing:**
- `blob[+766]` har två UI-labels — "Audio In Volume" and "EF AD Output Level". same fysiska byte.
- `blob[+48, +49]` (Common-vyn) styr same logiska funktion that `blob[+6734, +6735]` (Part-vyn, section 5.1). UI har två paths for Audio In Insertion A/B switches.

**Audio In Mute & Solo — NOT IN BLOB ★★★★★:**
Mute- and Solo-knappairsna on Audio In-raden in Mixing-vyn (flik "Audio")
is **UI-state**, not persisterad data. verified with TEST5R3-AUDIO_MUTE_ON.Y2L:
toggling of Mute → 0 signal-diffs in hela blob. Editor behover not hantera dessa.

## 4.15 Common Assign Names ★★★★★

Region `blob[2280:2447]` (8 strängar × 21 bytes = 168 bytes).

```
COMMON_ASSIGN_NAMES_BASE   = 2279
COMMON_ASSIGN_NAMES_STRIDE = 21
COMMON_ASSIGN_NAMES_LEN    = 16  # max chars
```

Default: "Assign 1", "Assign 2", ..., "Assign 8".

```python
def get_common_assign_name_addr(slot):
    """slot = 1..8. ASCII starts vid +1 from base (len-prefix vid +0)."""
    return 2279 + 1 + (slot - 1) * 21
```

## 4.16 CA_PERF (Common Assigns Performance) ★★★★★

Se section 7 — identisk structure that CA_PART (difference: scope-flag).

## 4.17 Stride-106 Zone/Control-block [STRUKT]

5 grupper × 8 block = 40 block totalt, ~3300 bytes:

| Group | Region | block count |
|---|---|---|
| 1 | `[840:1710]` | 8 block |
| 2 | `[3186:4043]` | 8 block |
| 3 | `[4083:4943]` | 8 block |
| 4 | `[4943:5826]` | 8 block |
| 5 | `[5942:6700]` | 8 block |

**Hypotes:** per-part Aftertouch/Velocity-tabeller or Mod Source-mappnnor. UI-funktion not identifierad. Patch editor: läs/write verbatim.

## 4.X Control Assign — 32 slots ★★★★★

UI: **Common / Control / Control Assign** — möjliggör att routea controllers
(Mod Wheel, Aftertouch, Foot Controllers etc.) to pairsametrar in Performance.
verified with `Test-AWM2-Control-ControlAssign-Source_ModWheel_Detsination1_Volume_CurveType_Bell_Polarity_Bi_Param1_4_Param2_3.Y2L`.

**position:** `[2451:3155]` = 32 slots × 22 bytes = 704 bytes totalt.

```python
CONTROL_ASSIGN_BASE = 2451
CONTROL_ASSIGN_STRIDE = 22
CONTROL_ASSIGN_COUNT = 32  # 8 Assign Knobs × 4 Destinations per Knob
```

**Slot-structure (22 bytes, rel 0..21):**

| Rel | Field | Encoding | Default | Interpretation |
|----:|---|---|---:|---|
| 0 | slot_signature | u8 const | 18 | always 18 in all 32 slots |
| 1 | source_set | u8 bool | 0 | 0=Off, 1=Source active |
| 3 | source_id | u8 enum | 8 | 8=None default, 1=ModWheel/CC#1 (Yamaha enum) |
| 5 | dest_pairsam_lo | u8 | 1 | Destination parameter low byte |
| 6 | dest_pairsam_hi | u8 | 0 | Destination pairsam hi / flag |
| 9 | pairsam2 | u8 | 0 | Parameter 2 (test: 0→3) |
| 11 | pairsam1 | u8 | 5 | Parameter 1 (test: 5→4) |
| 13 | curve_type | u8 enum | 0 | Curve typ (test: 0→3 for "Bell") |
| 15 | polarity | u8 enum | 0 | 0=Uni, 1=Bi |
| 17 | slot_endmark | u8 const | 192 | always 192 (0xC0) in all slots |

**32 slots layout:** likely **8 Assign Knobs × 4 Destinations per Knob** (matchar Yamaha-modellen where each knob can ha 4 destination-rows). or alternativt 8 Knobs × 4 Curve-slots.

**note:** This **Common-nivå** (Performance-globalt), not per Part or per Element. It stämmer overens with din feedback om att Controller Sets is Common-nivå.

**Source-enum (source_id rel +3):** 8=None, 1=ModWheel (CC#1). Fler values behover verifieras with dedikerade tester.

---

# 5. Part Common (Sub-blob 2..N) ★★★★★

each Part Common is **5765 bytes** (sub-blob payload + 27-byte header).

```
Part N sub-blob start = 6701 + (N-1) × 5765
Part N payload start  = sub_blob_start + 27
```

Per-Part rel-offsets is **identiska over all 16 parts** inom same engine. offsets nedan is abs for Part 1 (sub_blob_start = 6701).

## 5.1 Part Common Single-fields (Part 1, abs) ★★★★★

| abs | rel_part | Field | Encoding | Default | Status | Test file |
|---|---|---|---|---|---|---|
| 6731 | 30 | **partMode** | enum 0=Internal, 1=External | 0 | ★★★★★ | `Test-AWM2_PartMode_External` |
| 6732 | 31 | partKbdCtrlOn | bool | 1=ON | ★★★★★ | |
| 6733 | 32 | **partMute** | bool | 0=unmuted | ★★★★★ | `TEST5R3-T5i-Part1-Mute-ON` |
| 6734 | 33 | **Insertion FX A Switch** | bool | 1=ON | ★★★★★ | `TEST5R3-T1a-AudioInsA-OFF` |
| 6735 | 34 | **Insertion FX B Switch** | bool | 1=ON | ★★★★★ | `TEST5R3-T1b-AudioInsB-OFF` |
| 6737 | 36 | Motion Seq Part Switch | bool | 1 | ★★★★★ | `MSMaster_verify` |
| 6740 | 39 | partPortamentoOn | bool | 1=ON | ★★★★★ | |
| 6743..6770 | 43..70 | **Receive Switches** (26 st) | bool block | mest 1=ON | ★★★★★ | Se section 6 (AWM2-) |
| 6775 | 74 | **partPgmChangeSw** (ext-only) | bool | 1=ON | ★★★★★ | `Test-AWM2_PgmChange-toggle_Off` |
| 6776 | 75 | **partBankSelectSw** (ext-only) | bool | 1=ON | ★★★★★ | `Test-AWM2_BankSelect-toogle_Off` |
| 6790 | 89 | **partPanSw** (ext-only) | bool | 1=ON | ★★★★★ | `Test-AWM2_Pan-toggle_Off` |
| 6791 | 90 | **partVolExpSw** (ext-only) | bool | 1=ON | ★★★★★ | `Test-AWM2_VolExp-toggle_Off` |
| 6801 | 100 | **partArpMasterOn** | bool | 1=ON | ★★★★★ | must is preserved/sättas korrekt for User-Arp playback |
| 6802 | 101 | **partArpPlayOnly** | bool | 0 | ★★★★★ | should not användas that ersättning for Arp Master |
| 6831 | 130 | **partVolume = EF Part Output** (UI-aliasing) | direct, 0..127 | 100 | ★★★★★ | `Part1_Volume_127`, `EnvelopeFollowerOutput_70` |
| 6833 | 132 | **partPan** | c64 | 64 (=C) | ★★★★★ | `TEST5R3-T2b-Mixing-Part1-PanL20` |
| 6835 | 134 | **partRevSend** | direct, 0..127 | 0 | ★★★★★ | `TEST5R3-T2c-Mixing-Part1-Rev50` |
| 6837 | 136 | **partVarSend** | direct, 0..127 | 0 | ★★★★★ | `TEST5R3-T2d-Mixing-Part1-Var50` |
| 6839 | 138 | **partDryLevel** | direct, 0..127 | 127 | ★★★★★ | `TEST5R3-T2e-Mixing-Part1-Dry80` |
| 6849 | 148 | partAEGOffset | c64 | 64 | ★★★★★ | `Part1_AEGOffSet_20` |
| 6865 | 164 | partFEGDepthOffset | c64 | 64 | ★★★★★ | `Filter_FEG_Depth_20`, `FEGDepth_50` |
| 6867 | 166 | partFilterCutoffOffset | c64 | 64 | ★★★★★ | `Filter_Cutoff_20`, `FilterOffset_20` |
| 6869 | 168 | partResonanceOffset | c64 | 64 | ★★★★★ | `Filter_Resonance_20` |
| 6913 | 212 | partPitchBendRangeUpper | c64 | 66 (= +2) | ★★★★★ | `TEST-PB+24`, `TEST-PB-24`, `TEST-PB0` |
| 6915 | 214 | partPitchBendRangeLower | c64 | 62 (= −2) | ★★★★★ | (Drum-test) |
| 6917 | 216 | partDetune | c128 | 128 (= 0 Hz) | ★★★★★ | 37 oberoende `Detune_*` tester |
| 6919 | 218 | partNoteShift | c64 | 64 (= 0 st) | ★★★★★ | (Drum-test) |
| **6983** | **282** | **partInsA_Type** ★★★★★ | u8 enum (0=Thru, ...) | 0 | ★★★★★ | `Test-AWM2_InsertionA-Type-SPXRoom` |
| **6984** | **283** | **partInsA_SubType** | u8 | 0 | ★★★★★ | (same) |
| **6987..7015** | **286..314** | **partInsA_Param1..15** | u8 stride 2 | 0 (set by Type) | ★★★★★ | (Insertion-tester) |
| 7273 | 572 | partTxRxChannel | enum 0=Ch1...15=Ch16, 127=OFF | 0 | ★★★★★ | |
| **7287** | **586** | **partMidiVolume** (ext-only) | u8 direct | 100 | ★★★★★ | `Test-AWM2_MidiVolume_50` |
| **7289** | **588** | **partMidiPan** (ext-only) | u8 c64 | 64 | ★★★★★ | `Test-AWM2_MidiPan_R6` |
| **7295** | **594** | **partMidiPgmNum** (ext-only) | u8 direct | 0 | ★★★★★ | `Test-AWM2_MidiPgmNum_030` |

**UI-aliasing:** `blob[+6831]` is **Part 1 Volume** in Mixing-vyn (samt
Part Edit-vyn) and **EF Part 1 Output** in EF-vyn. same fysiska byte.
confirmed: `AWM2_00_Init_Part1_Volume_127.Y2L` (100→127),
`EnvelopeFollowerOutput_70.Y2L` (100→70) and
`TEST5R3-T2a-Mixing-Part1-Vol80.Y2L` (100→80) ändrar exactly same offset.

**Per-Part Mixer-block:** bytes 6831/6833/6835/6837/6839 (stride 2) bildar
Performance Mixing-vyns 5 field per Part: Volume / Pan / RevSend / VarSend / DryLevel.

**Audio In Insertion-aliasing:** `abs 48, 49` (Common-area) ändras of
"Common / Audio Routing"-UI-vyn (Performance-level), medan `blob[+6734, +6735]`
(Part Common) ändras of "Common / Audio / Insertion A/B toggle"-vyn (per-Part).
UI har **två paths** for same logiska funktion. Editor must hantera båda.

**Part Mute/Solo:** Part Mute @ abs 6733 is persisterad (TEST5R3-T5i),
medan Part Solo is **UI-only state** and persisteras not in blob
(TEST5R3-T5j gav 0 signal-diffs).

**User-Arp-säkerhetsregel:** `partMute` at rel +32, `partArpMasterOn` at rel +100 and `partArpPlayOnly` at rel +101 is sepairsata persisterade tillstånd. A korrekt Y2L-export can aktivera Arp Master när a Part har active User-Arp scene-referenser, men får not sätta Part Mute and får not behandla Arp Play Only that likvärdigt with Arp Master.

**Part Mode (rel +30) ★★★★★:** `partMode` = 0 (Internal, default) or 1 (External).
När External is aktiverat skickar Part:n MIDI to externa enheter and följande
field blir relevanta (märkta "ext-only" in tabellen):
- `partPgmChangeSw` (rel 74), `partBankSelectSw` (rel 75)
- `partPanSw` (rel 89), `partVolExpSw` (rel 90)
- `partMidiVolume` (rel 586), `partMidiPan` (rel 588), `partMidiPgmNum` (rel 594)

Dessa field exists in blob also när Part Mode = Internal (defaults bibehålls),
men UI visar dem bara när External is aktiverat.

**Per-Part Insertion FX structure (rel +282..+314) ★★★★★:**

InsA/InsB is **PART-NIVÅ** (not per-element). Element ROUTAS to InsA/InsB
via element-the field `elem_connect` (rel +81 in element). Strukturen is **same
over all engine-typer** (AWM2/AN-X/FM-X verified).

layout per Part:
- rel +282 = InsA Type (u8 enum; 0=Thru default, 18=SPXRoom, 48=Symphonic,
  32=CompDistorsion, 68=MultiFX, 80=GatedReverb, ...)
- rel +283 = InsA Sub-type/Variation
- rel +286, +288, +290, +292, +294, +296, +298, +300, +302, +304, +306, +308,
  +310, +312, +314 = InsA Param 1-15 (stride 2)

**Param-betydelser vary with InsA Type** — a Reverb-effekt har second
parameter-name än a Distorsion-effekt. Editor must hålla sepairsat
mapping `(InsA_Type, pairsam_idx) → pairsam_name`.

**InsB:** Strukturen is located direkt efter InsA with 56 bytes betweenrum:
- InsA Type @ rel +282 (abs 6983)
- InsB Type @ rel +338 (abs 7039) ★★★★★ verified with `Test-AWM2_InsertionB-Type-Reverb_SPXRoom`
- InsB Sub-type @ rel +339
- InsB Param 1-15 @ rel +342, +344, +346, ..., +370 (stride 2)

Båda har identisk structure (Type/Sub-type/Params 1-15). Totalt 56 bytes per Insertion-block.

**Ej persisterad:** `ModControl Display Filter` (UI-vyn for att filtrera Control Assign-listan
per Source = ModWheel/CC#16/etc.) is UI-only state and persisteras not in blob — verified
with `Test-AWM2_ModControl-DisplayFilter_ModWheel.Y2L` that var byte-for-byte identisk with
`Test-AWM2_InsertionB-Type-Reverb_SPXRoom.Y2L` förutom save counter.

**Per-Part Mod Source-table (rel +600..+663) ★★★★★:**

UI: **Edit / Part / Mod/Control / Control Assign** — låter användaren routea
Source (Aftertouch, CC, etc.) to pairsametrar on Part-nivå.

position: `Part rel +600..+663` = **4 slots × 16 bytes** (64 bytes).

```python
PER_PART_MOD_SOURCE_REL_BASE = 600   # rel inom Part sub-blob (abs 7301 för Part 1)
PER_PART_MOD_SOURCE_STRIDE = 16
PER_PART_MOD_SOURCE_COUNT = 4
```

**Slot-structure (16 bytes, rel 0..15):**

| Rel | Field | Encoding | Default | Test-value |
|----:|---|---|---:|---|
| 0 | source_set | u8 bool | 0 | 0→1 (Source aktiverad) |
| 2 | signature | u8 | 1 | 1→2 (AT that source) |
| 6 | pairsam2 | u8 | 0 | 0→3 (test pairsam2=3) |
| 8 | pairsam1 | u8 | 5 | 5→4 (test pairsam1=4) |
| 10 | curve_type | u8 enum | 0 | 0→3 (Bell) |
| 12 | polarity | u8 enum | 0 | 0=Uni, 1=Bi |
| 14 | endmark | u8 const | 192 (0xC0) | always |

**note — UI-only field:** Element-Switch (AllElement / Element1 / Element2 / Element3
for a AT-assign) persisteras not in blob.: 4 different files
with different Element-switch gav IDENTISKA byte-diffs.

**different structure än Common ControlAssign:**
- Common ControlAssign har stride 22 bytes and 32 slots
- Per-Part Mod Source har stride 16 bytes and 4 slots
- only 4 source-slots per Part räcker because Common-nivån har the 32 slots

```python
PART_COMMON_REL = dict(
    partMode_rel     = 30,    # ★★★★★ (0=Internal, 1=External)
    kbdCtrlOn_rel    = 31,
    partMute_rel     = 32,    # ★★★★★ (Part Solo är UI-only, not i blob)
    audioInInsASw_rel = 33,
    audioInInsBSw_rel = 34,
    msPartSwitch_rel = 36,
    portamentoOn_rel = 39,
    # rel +43..+70: Receive Switches (26 st) — se section 6
    pgmChangeSw_rel  = 74,    # ★★★★★ ext-only
    bankSelectSw_rel = 75,    # ★★★★★ ext-only
    panSw_rel        = 89,    # ★★★★★ ext-only
    volExpSw_rel     = 90,    # ★★★★★ ext-only
    arpMasterOn_rel  = 100,
    volume_rel       = 130,   # = EF Part Output (UI-aliasing)
    pan_rel          = 132,
    revSend_rel      = 134,
    varSend_rel      = 136,
    dryLevel_rel     = 138,
    aegOffset_rel    = 148,
    feg_depth_offset_rel = 164,
    filter_cutoff_offset_rel = 166,
    resonance_offset_rel = 168,
    pbRangeUpper_rel = 212,
    pbRangeLower_rel = 214,
    detune_rel       = 216,
    noteShift_rel    = 218,
    insertionA_type_rel = 282, # ★★★★★ Per-Part InsA struct start
    txRxChannel_rel  = 572,
    midiVolume_rel   = 586,   # ★★★★★ ext-only
    midiPan_rel      = 588,   # ★★★★★ ext-only
    midiPgmNum_rel   = 594,   # ★★★★★ ext-only
)

def get_part_common_field(sub_blob_start, field_name):
    return sub_blob_start + PART_COMMON_REL[field_name + '_rel']
```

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

Region `blob[6802:7165]`.

| abs (Part 1) | Field | Encoding | Default |
|---|---|---|---|
| 6802 | arpPlayOnly | bool | 0 |
| 6804 | arpLoop | bool | 1=On |
| 6805 | arpStartQuantize | bool | 1 |
| 6806 | arpRandomSFX | bool | 1 |
| 6807 | arpKeyOnControl | bool | 1 |
| 6887 | arpSwing / lane1PartSwing | c128 | 128 |
| 6889 | lane1PartAmplitude | c128 | 128 |
| 6891 | lane1PartShape | c64 | 64 |
| 6893 | lane1PartSmooth | c128 | 128 |
| 6895 | lane1PartRandom | direct 0..100 | 0 |
| 6905 | arpGroup | u8 (0=Off, 1=A, 0x10=P) | 0 |
| 6917 | arpEnableArea | u8 (0x80=idle, 0x89=active) | 0x80 |
| 7095 | arpHold | u8 (0=SyncOff, 1=Off, 2=On) | 1 |
| 7097 | arpUnit / lane1PartUnit | enum (0=100%, 3=1/16) | 3 |
| 7099 | arpNoteLimit_Low | MIDI note | 0 |
| 7101 | arpNoteLimit_High | MIDI note | 127 |
| 7103 | arpVelLimit_Low | direct | 1 |
| 7105 | arpVelLimit_High | direct | 127 |
| 7107 | arpKeyMode | u8 (0=normal, 1=Thru) | 0 |
| 7109 | arpVelocityMode | u8 (0=normal, 1=Thru) | 0 |
| 7111 | arpChangeTiming | u8 (1=beat, 0=Real-Time) | 1 |
| 7113 | arpQuantizeValue | u8 (3=120, 2=80) | 3 |
| 7115 | arpQuantizeStrength | direct 0..100 | 0 |
| 7117 | arpVelocityRate | direct 0..200 | 100 |
| 7119 | arpGateTimeRate | direct 0..200 | 100 |
| 7121 | arpAccentVelThreshold | direct 0..127 | 0 |
| 7123 | arpOctaveRange | c64 | 64 |
| 7125 | arpOctaveShift | c64 | 64 |
| 7127 | arpTriggerMode | u8 (0=normal, 1=toggle) | 0 |
| 7129 | arpVelocityOffset | c64 | 64 |
| 7131 | arpIndividualVelocity (Arp1) | u8 (0x80+n) | 128 |
| 7133 | arpIndividualGateTime (Arp1) | u8 (0x80+n) | 128 |
| 7163 | arp1Name typeId | u8 arpeggio bank/type index | 79 |
| 7164 | arp1Name patternId | u8 pattern within type | 25 |

## 5.10 Region [7094:7165] — Arp Individual data [STRUKT]

71 bytes. Contenter per-arp-step velocity/gate-array (u16le-array, mest c64=64 / 0x80=128). verified field: abs 7131 = velocity.

```
ARP_INDIVIDUAL_BASE = 7094
ARP_INDIVIDUAL_SIZE = 71
ARP_INDIVIDUAL_VELOCITY_PART1 = 7131
```

## 5.11 Part Assign Names ★★★★★

Region `blob[8049:8217]` (8 strängar × 21 bytes = 168 bytes).

```
PART_ASSIGN_NAMES_BASE   = 8048
PART_ASSIGN_NAMES_STRIDE = 21
PART_ASSIGN_NAMES_LEN    = 16
```

Default: "Assign 1", "Assign 2", ..., "Assign 8".

## 5.12 CA_PART (Per-Part Common Assigns) ★★★★★

Se section 7 — identisk structure that CA_PERF.

## 5.13 AWM2 Control Source-block ★★★★☆

Region `blob[7300:7372]` in Part Common (relative to sub-blob 2 start = +599..+671).
**4 slots × 18 bytes** = 72 bytes. Hanterar AWM2 PolyAT/AT/Velocity-mapping
for Part (skilt from CA_PART that is generell CA-structure).

```
AWM2_CONTROL_SOURCE_BASE        = 7300   # Part 1, abs
AWM2_CONTROL_SOURCE_STRIDE      = 18     # bytes per slot
AWM2_CONTROL_SOURCE_SLOT_COUNT  = 4
```

**Per-slot layout (relative to slot-bas):**

| Rel | Field | Encoding | Bevis |
|---|---|---|---|
| +1 | Control Source Switch | bool | `Control_Source_PolyAT_*` |
| +3 | Control Destination ID | u8 enum (1=Resonance, 9=Filter, 10=Cutoff) | ★★★★☆ |
| +5 | Control Source Type | u8 (PolyAT/AT/MW source-id) | ★★★☆☆ |
| +7 | Control Depth | u8 direct | ★★★★☆ |
| +9 | Control Curve | u8 enum 0..5 | ★★★★☆ |
| +11 | Control Param 1 | u8 direct | ★★★★☆ |
| +13 | Control Param 2 | u8 direct | ★★★★☆ |

Addressering: `slot_addr = AWM2_CONTROL_SOURCE_BASE + slot_idx * 18`.
Övriga bytes inom slot (+0, +2, +4, +6, ...) is padding or unknown.

Verificationsbas: tester `Control_Source_PolyAT_Destination1_*`.

---

# 6. Receive Switch per Part ★★★★★

## 6.1 block-architecture

each Part har a 28-byte Receive Switch-block:

```
RCV_SWITCH_REL_OFFSET = 43   # relative to sub-blob start
RCV_SWITCH_BLOCK_SIZE = 28   # 26 switchar + 2 byte block-end markörer
RCV_SWITCH_COUNT      = 26
```

**Address for Part N's RcvSw:** `sub_blob_start(N) + 43`

**Engine-agnostiskt:** Strukturen is **identisk for AWM2, AN-X, FM-X and Drum**
(verified with `Test_AWM2_Part1_RcvSw_BankSelect_OFF` @ Pos 1 = abs 6745
and `Test_AWM2_Part1_RcvSw_FC1_Off` @ Pos 11 = abs 6755).

## 6.2 RcvSw-positions (26/26 mapped)

| Pos | Switch | Default | Status |
|---|---|---|---|
| 0 | PC | 1 | ★★★★★ |
| 1 | Bank Select | 1 | ★★★★★ |
| 2 | CC | 1 | ★★★★★ |
| 3 | A.Knob 1 | 1 | ★★★★★ |
| 4 | A.Knob 2 | 1 | ★★★★★ |
| 5 | A.Knob 3 | 1 | ★★★★★ |
| 6 | A.Knob 4 | 1 | ★★★★★ |
| 7 | A.Knob 5 | 1 | ★★★★★ |
| 8 | A.Knob 6 | 1 | ★★★★★ |
| 9 | A.Knob 7 | 1 | ★★★★★ |
| 10 | A.Knob 8 | 1 | ★★★★★ |
| 11 | FC1 | 1 | ★★★★★ |
| 12 | FC2 | 1 | ★★★★★ |
| 13 | MW | 1 | ★★★★★ |
| 14 | Sustain | 1 | ★★★★★ |
| 15 | Pan | 1 | ★★★★★ |
| 16 | Vol/Exp | 1 | ★★★★★ |
| 17 | RB | 1 | ★★★★★ |
| 18 | BC | 1 | ★★★★★ |
| 19 | FS | 1 | ★★★★★ |
| 20 | A.Sw 1 | 1 | ★★★★★ |
| 21 | A.Sw 2 | 1 | ★★★★★ |
| 22 | [INTERN] reserved | 1 | [INTERN] (default 1, not UI-exponerat) |
| 23 | MS Trigger | 1 | ★★★★★ |
| 24 | Porta Switch | 1 | ★★★★★ |
| 25 | Porta Time | 1 | ★★★★★ |
| 26..27 | block-end markers | 0 | ★★★★★ |

## 6.3 RcvSw helpers

```python
RCV_SWITCH_POS = {
    'PC':0, 'BankSelect':1, 'CC':2,
    'AKnob1':3, 'AKnob2':4, 'AKnob3':5, 'AKnob4':6,
    'AKnob5':7, 'AKnob6':8, 'AKnob7':9, 'AKnob8':10,
    'FC1':11, 'FC2':12, 'MW':13, 'Sustain':14, 'Pan':15,
    'VolExp':16, 'RB':17, 'BC':18, 'FS':19,
    'ASw1':20, 'ASw2':21,
    # pos 22: reserved/internal
    'MSTrigger':23, 'PortaSw':24, 'PortaTime':25,
}

def get_rcv_switch_addr(sub_blob_start, switch_pos):
    return sub_blob_start + 43 + switch_pos

def get_rcv_switch_addr_by_name(sub_blob_start, name):
    return sub_blob_start + 43 + RCV_SWITCH_POS[name]
```

## 6.4 RcvSw — NOT IN BLOB ★★★★★

Hardware events lagras not in performance blob (hanteras on MODX-instrument-nivå):

- **Pitch Bend**
- **Ch.After Touch**
- **Poly.After Touch**

---

# 7. Common Assigns (CA structures) ★★★★★

Två identiska 32-slot-structures: a Performance-nivå (CA_PERF), a Part-nivå (CA_PART).

## 7.1 CA-constants

```
CA_STRIDE        = 22       # bytes per slot
CA_SLOT_COUNT    = 32       # totalt slots per structure
CA_TRAILER_SIZE  = 24       # block-end signature
CA_TOTAL_SIZE    = 728      # 32×22 + 24

CA_PERF_BASE     = 2451     # → ends @ 3179
CA_PART_BASE     = 8220     # → ends @ 8948
CA_PERF_TRAILER  = 3155     # = CA_PERF_BASE + 32*22
CA_PART_TRAILER  = 8924     # = CA_PART_BASE + 32*22
```

Slot N abs offset: `CA_BASE + N × 22` (N = 0..31).

**Slots 17–32** is bit-for-bit identiska with slots 1–16 in Init Voice — in UI exponeras typiskt bara 16, men the format reserverar 32.

## 7.2 CA-slot layout (22 bytes per slot) ★★★★★

| relative | Field | Encoding | Default |
|---|---|---|---|
| +0 | header | u8 | 18 |
| +1 | sw | bool | 0=Off |
| +3 | source | enum (CA_SOURCE) | 1=ModWheel |
| +5 | destination | enum (CA_DESTINATION) | 1=Volume |
| +9 | curveType | enum (Default=0, Harmonic=18) | 0 |
| +11 | pairsam1 | direct | 5 |
| +13 | pairsam2 | direct | 0 |
| +15 | polarity | bool 0=UNI, 1=BI | 0 |
| +17 | depth — [INTERN] | u8, MODX-internal | 192 (0xC0) |

⚠️ **+17 (depth) is MODX-internal** — uppdateras automatiskt of MODX at each Store (that timestamp-bytes). ignored at patch-editing, should not be written.

## 7.3 Difference CA_PERF vs CA_PART

byte +3 (scope-flag) skiljer sig:
- **CA_PERF:** byte +3 = 8 in all 32 slots (default)
- **CA_PART:** byte +3 = 1 in all 32 slots (default)

## 7.4 CA Source enum

| value | Source | Status |
|---|---|---|
| 0 | PitchBend | ★★★★★ |
| 1 | ModWheel (default) | ★★★★★ |
| 2 | AfterTouch | not verified |
| 3 | FootCtrl | not verified |
| 4 | FootSw | not verified |
| 5 | Breath | not verified |
| 6, 7 | (CC-values) | not verified |
| 8 | Knob1 | ★★★★★ |
| 9 | Knob2 | ★★★★★ |
| 10 | Knob3 | ★★★★★ |
| 11..15 | Knob4..Knob8 | not verified |

## 7.5 CA Destination enum (verified subset)

InsA Param-serien is linjär: raw = pairsam_nr (1..24). InsB uses fast raw=25 with pairsam# in CA+11.

### Encoding (critical)

Destination består of **två bytes** in slot-structureen: `destination_lo` (slot rel +4) and `destination_hi` (slot rel +5). Tillsammans utgör the a index in the auktoritativa 414-entries-listan `CONTROLLER_DESTINATIONS` (`ysfc_enums/controllers.py`):

```
CONTROLLER_DESTINATIONS_idx = destination_lo + destination_hi * 256
```

- För destinationer with index **0..255**: `destination_lo` = idx, `destination_hi = 0`
- För destinationer with index **256..511** (Per-Part Assign Knobs, Performance, Arp, Motion Seq): `destination_lo = idx - 256`, `destination_hi = 1`

I tabellen nedan har "value"-kolumnen historiskt skrivit `lo`-the byte and underförstått `hi=1` for values 100, 105, 118 — dessa is egentligen `idx=356, 361, 374` in the fulla listan.

| Lo | Hi | Idx | Destination | Status |
|---:|---:|---:|---|---|
| 1 | 0 | 1 | Volume (default) / InsA Param 1 | ★★★★★ |
| 2..24 | 0 | 2..24 | InsA Param 2..24 | ★★★★★ (linjärt) |
| 25 | 0 | 25 | InsB Param | ★★★★★ (fast raw, pairsam# in CA+11) |
| 50 | 0 | 50 | Rev Send | ★★★★★ |
| 51 | 0 | 51 | Var Send | ★★★★★ |
| 59 | 0 | 59 | P.LFO Depth 3 | ★★★★★ |
| 60 | 0 | 60 | Element Level (0x3C) | ★★★★★ |
| 61 | 0 | 61 | Element Pan (0x3D) | ★★★★★ |
| 62 | 0 | 62 | Element Delay (0x3E) | ★★★★★ |
| 85 | 0 | 85 | Filter Cutoff (0x55) | ★★★★★ |
| 87 | 0 | 87 | HPF Cutoff (0x57) | ★★★★★ |
| 100 | 1 | 356 | Part Pan (0x64) | ★★★★★ |
| 105 | 1 | 361 | Arp Gate Time (0x69) | ★★★★★ |
| 118 | 1 | 374 | MS Length / Motion Seq Length (0x76) | ★★★★★ |
| 142 | 0 | 142 | Filter Cutoff (alt) | ★★★★★ |

För komplett lista (414 entries), se `ysfc_enums/controllers.py`.

## 7.6 CA CurveType enum (verified subset)

| value | Curve |
|---|---|
| 0 | Default (default) |
| 1 | Sigmoid |
| 2 | Threshold |
| 18 | Harmonic |
| 19 | Steps |

## 7.7 block-end signature (trailer)

24 byte trailer efter all 32 slots:

```
04 00 00 00 04 00 01 00 01 00 00 00 14 00 00 3f 00 03 00 00 00 01 00 7f
```

Identisk in både CA_PERF and CA_PART. same signatur is used också that "block-end marker" in region [788:840].

## 7.8 AWM2 AfterTouch Register ★★★★★

Sepairsat from CA-blocket — eget litet AT-register with own destination-encoding.

| abs (Part 1) | Field | Encoding | Default |
|---|---|---|---|
| 7293 (= PART+593) | atSwitch | bool | 0=Off |
| 7295 (= PART+595) | atDestination | enum | 1=Pitch |

**AT Destination enum:**
- 1 = Pitch (default) ★★★★★
- 9 = FilterCutoff ★★★★★

---

## 7.9 Control Assign-structures ★★★★★

tre relaterade Control Assign-structures, totalt **944 bytes**.

### Common Control Assign — abs 2452..3155 (704 bytes)

**32 slots × 22 bytes stride** at abs 2452.

This motsvarar `[COMMON] Control > Control Assign` in ESP-plugins UI (bild 30/31).
Strukturen is "global routing": Source = AsgnKnob/CC/AT etc., Destination =
a specifik parameter in a Part.

Default-baseline (Init Normal AWM2):
```
[0, 0, 8, 0, 1, 0, 0, 0, 0, 0, 5, 0, 0, 0, 0, 0, 192, 0, 0, 0, 0, 18]
 |     |     |                       |                            |
 |     |     |                       |                            +-- trailer (18, kanske curve+polarity packat)
 |     |     |                       +-- endmark (192 = 0xC0)
 |     |     +-- source_id (default 1 = AsgnKnob1)
 |     +-- destination_lo (default 8 = ?)
 +-- enabled flag (0=inactive)
```

**Per-slot field (relativa offset):**
| +rel | Field | Encoding | Default |
|---:|---|---|---:|
| +0 | enabled | u8 bool | 0 |
| +2 | destination_lo | u8 enum | 8 |
| +4 | source_id | u8 | 1 |
| +10 | pairsam_a | u8 | 5 |
| +16 | endmark | u8 const | 192 (0xC0) |
| +21 | trailer | u8 | 18 |

**verified with tester:**
- Test-AMW2_Part_ControlAssign_destination1-8: slot 1..8 aktiverades with
  destinations 8/9/10/11/12/13/14/15 (verifiering att slots har 22-byte stride).
- Test-AMW2_Part_AfterTouch_destination1-4: same structure men sources 226-233
  (AT-relaterade source-values).

### Part After Touch — Part rel +600..+663 (64 bytes)

**4 slots × 16 bytes stride** at Part rel +600.

This motsvarar `[PART] Mod/Control > After Touch` in ESP-plugins UI (bild 17).
Per-part AT-mapping: 4 destination-slots where each slot specificerar var
Aftertouch should routea (default Source: Poly AT, Destination: Pitch).

Default-baseline:
```
[0, 0, 1, 0, 0, 0, 0, 0, 5, 0, 0, 0, 0, 0, 192, 0]
 |     |                 |                |
 |     |                 |                +-- endmark
 |     |                 +-- pairsam_a
 |     +-- destination enum (1=Pitch default)
 +-- enabled flag
```

| +rel | Field | Encoding | Default |
|---:|---|---|---:|
| +0 | enabled | u8 bool | 0 |
| +2 | destination | u8 enum | 1 (Pitch) |
| +6 | pairsam2 | u8 | 0 |
| +8 | pairsam1 | u8 | 5 |
| +10 | curve_type | u8 enum | 0 (3=Bell) |
| +12 | polarity | u8 enum | 0 (Uni=0, Bi=1) |
| +14 | endmark | u8 const | 192 |

### Part Control Assign — Part rel +1520..+1695 (176 bytes) — verified with 35 BEFINTLIGA TESTER

**8 slots × 22 bytes stride** at Part rel +1520.

This motsvarar `[PART] Mod/Control > Part Control Assign` in ESP-plugin (bild 18).
Per-part Control Assign-mapping: 8 slots with same 22-byte structure that
Common Control Assign.

Default-baseline (Init Normal AWM2):
```
[0, 0, 1, 0, 1, 0, 0, 0, 0, 0, 5, 0, 0, 0, 0, 0, 192, 0, 0, 0, 0, 18]
```

**Slot-relativa field (verified from 35 AWM2_00_Init_CA_*-tester):**

| +rel | Field | Encoding | Default | Note |
|---:|---|---|---:|---|
| +0 | enabled | u8 bool | 0 | 0→1 at edit |
| +2 | dest_category | u8 | 1 | → 8 at all edits (valid flag) |
| +3 | dest_category_hi | u8 | 0 | |
| +4 | destination_lo | u8 enum | 1 | Faktisk destination |
| +5 | destination_hi | u8 | 0 | 1 for values >127 |
| +8 | pairsam2_or_curve_aux | u8 | 0 | Param2 / Steps-count / Threshold-aux |
| +10 | pairsam1_or_curve_pri | u8 | 5 | Param1 and curve primary (delas) |
| +12 | curve_secondary | u8 | 0 | Sigmoid→3, Threshold→1 |
| +14 | polarity | u8 enum | 0 | Uni=0, Bi=1 |
| +16 | endmark | u8 const | 192 | 0xC0 |
| +21 | trailer | u8 | 18 | |

**Destination enum (slot +4) — verified values:**

| Enum | Destination |
|---:|---|
| 1 | InsA Param1 (default) |
| 50 | Rev Send |
| 60 | Element Level |
| 61 | Element Pan |
| 87 | HPF Cutoff |
| 100 | Part Pan |
| 118 | MS Length |

(values >127 sätter destination_hi=1.)

**Curve Type-system (komplext, fields +10 + +12 + +8):**

| Curve | +8 | +10 | +12 | Note |
|---|---:|---:|---:|---|
| Default | 0 | 5 | 0 | Default (no ändring at edit) |
| Sigmoid | 0 | 2 | 3 | |
| Steps | 19 | 2 | 0 | 3-byte konfiguration |
| Threshold | 2 | 0 | 1 | 3-byte konfiguration |

**note: Param1 and Curve Type delar byte +10.** När man väljer a non-Default
kurva is used +10 for "curve primary code", medan in Default-läge is +10 = Param1.
This a polyvalent field where tolkningen beror on curve_secondary (+12).

verified from: AWM2_00_Init_CA_Source_AsgnKnob1..8, CA_CurveType_Sigmoid/Default/Steps/Threshold,
CA_Polarity_Bi/Uni, CA_Param1_8, CA_Param2_3, CA_Source_AsgnKnob1_Destination1_*

### Hur structureerna samarbetar

När man editerar `AsgnKnob 1 → Part 1 Assign 1` in UI (bild 31):
- **Common Control Assign slot N** sätter Source + global Destination.
- **Part 1 Control Assign slot M** specificerar per-Part destination-detaljer.
- Båda skrivs samtidigt när routing skapas in UI.

This a **double-layer routing-system**: Common is globalt, Part is
specifikt. Strukturerna is **identiska** (22 bytes stride), bara different basaddresser.

---

# 8. scene Structures ★★★★★

Två sepairsata structures: scene Struct 1 (perf-globala flags) and scene Struct 2 (per-Part Lane snapshots).

## 8.1 scene Struct 1 — perf-globala ★★★★★

```
SCENE_STRUCT1_BASE   = 1710
SCENE_STRUCT1_STRIDE = 71
SCENE_COUNT          = 8
```

**Region:** `blob[1710:2278]` = 568 bytes (8 scenes × 71 bytes).

**Per-scene field (9 field inom 71-byte record):**

| relative | Field | Encoding | Default |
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

**Per-scene SuperKnob value mirror:** `blob[+1710 + N*71 + 25..26]` (u16le, same data that per-scene SK-array at abs 184).

```python
def scene_struct1_abs(field_name, scene_idx):
    """scene_idx: 0..7"""
    return 1710 + scene_idx * 71 + SCENE_STRUCT1_FIELDS[field_name]
```

**Cross-scene-verifiering:**
- scene 4 SuperKnob @ 1925 = 1710 + 3×71 + 2 ✓
- scene 8 ArpMsFx @ 2212 = 1710 + 7×71 + 5 ✓
- scene 8 SuperKnob @ 2209 = 1710 + 7×71 + 2 ✓

## 8.2 scene Struct 2 — per-part Lane ★★★★★

```
SCENE_STRUCT2_BASE   = 7421
SCENE_STRUCT2_STRIDE = 84
```

**Region:** `blob[7421:8093]` = 672 bytes (8 scenes × 84 bytes).

**Per-scene field (11 field):**

| relative | Field | Live mirror abs | Encoding |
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

**Note:** KbdCtrl and NoteLimit per-part-toggles is located in **Struct 1** (rel 15, 16), not in Struct 2. UI-listan is förvirrande on the punkten.

**Hypotes (not verified):** scene Struct 2 is troligen active-part-baserad (84 bytes räcker not for 16 parts × 11 field).

## 8.3 Side effects at scene-editing

- `blob[+32]` ändras at scene Common offset toggle (perf-nivå master switch)
- `blob[+7417]` ändras at Scene1 AEG offset Off (160→115, mekanism unknown)
- `blob[+7419]` ändras at each per-part scene-editing (modified-flag, +1)

---

# 9. MS Sequencer ★★★★★

Region: `blob[8929:12404]` (in Part Common). Stride **884 bytes per lane** × 4 lanes.

**Lane-baser (Part 1):**

| Lane | Bas (abs) |
|---|---|
| Lane 1 | 8929 |
| Lane 2 | 9813 |
| Lane 3 | 10697 |
| Lane 4 | 11581 |

(Differens 884 ✓ verified over all 4 lanes.)

## 9.1 Per-lane offsets (relative from lane-bas) ★★★★★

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
| +116 | PulseA Type | u8 (0=Default, 2=Threshold) | 0 |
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

Sex Performance Common-field that styr Motion Seq globalt for hela
Performance. verified with dedikerade testfiler (`Sequencer_Lane1_Common_*`)
samt TEST5R3-T4b/c/d (Lane 2/3/4 Swing-test → same byte 100).

**UI-name vs internal terminologi:** I UI-vyn "Motion Seq > Common / Lane"
heter sektionen "Common". Test fileernas name (`Lane1_Common_*`) is
missvisande — the fields is **not per-Lane**, the applies all Lanes and all
Parts. Korrekt name is "Common Motion Seq" or "Performance MS".

| abs | Field | Encoding | Default | Bevis |
|---|---|---|---|---|
| 100..101 | Common MS Swing | u16le c128 | 128 | `Lane1_Common_Swing_50` |
| 102 | Common MS Unit | u8 enum (3=1/16, 0=50%) | 3 | `Lane1_Common_Unit_50%` |
| 358 | ArpSelect | u8 0-indexerat | 0 (=Arp1) | (multi-test) |
| 360 | SyncQuantize | u8 | 0 (=OFF) | `Arp_Common_SyncQuantize_120` |
| 654 | MSSelect | u8 0-indexerat | 0 (=MS1) — note: kollision with side-effect-flag (section 17) | |
| 656..657 | Common MS Amplitude | u16le c128 | 128 | `Lane1_Common_Amplitude_50` |
| 658..659 | Common MS Shape | u16le c64 | 64 | `Lane1_Common_Shape_50` |
| 660..661 | Common MS Smooth | u16le c128 | 128 | `Lane1_Common_Smooth_50` |
| 662..663 | Common MS Random | u16le c128 | 128 | `Lane1_Common_Random_50` |

## 9.3 Part Motion Sequencer (Part Common) ★★★★★

Sex Part Common-field that styr Motion Seq for hela Part (all 4 Lanes
in parten). I UI-vyn syns dessa under "Part"-sektionen, distinkt from
"Common"-sektionen ovan.

**verified** testfiler (`Lane1_Part_*`) samt TEST5R3-T4b-ViewLane2-Swing50
(View Lane 2 + Part Swing 50 → same byte 6887 that with View Lane 1).
View Lane-dropdown påverkar **not** dessa bytes — the styr only
Edit Part Sequencer-vyns visning.

| abs (Part 1) | Rel (sub-blob +N) | Field | Encoding | Default |
|---:|---:|---|---|---:|
| 6887..6888 | +186 | Part MS Swing | u16le c128 | 128 |
| 6889..6890 | +188 | Part MS Amplitude | u16le c128 | 128 |
| 6891..6892 | +190 | Part MS Shape | u16le c64 | 64 |
| 6893..6894 | +192 | Part MS Smooth | u16le c128 | 128 |
| 6895 | +194 | Part MS Random | u8 direct 0..100 | 0 |
| 7097 | +396 | Part MS Unit | u8 enum (3=1/16, 0=50%) | 3 |

**Stride:** 5765 bytes between parts (Part 2 Swing @ 12652 = 6887 + 5765).

**Shared offsets:** `abs 6887` delas with "Arp Swing" (same byte is used
for båda funktionerna). `abs 7097` delas with "Arp Unit".

## 9.4 Per-lane data (Lane-block) ★★★★★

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

An AWM2 Part holds 8, 16, 32, 64 or 128 element slots. The count is stored in Part Common rel +196 (abs 6897) and as the AWM2 block magic (u32 at block start + 1, low byte abs 12464 for Part 1). Each slot is 313 bytes; the block is 4 + 313·n bytes and every following byte moves by (n − 8)·313. Element n data = block start + 9 + (n − 1)·313 (Part 1: 12469 + (n − 1)·313).

---

# 11. Engine data: AWM2 ★★★★★

Block 4 + 313·n bytes, magic = element slots n. Measured in ESP by byte sweeps (`ESP_ENGINE_REFERENCE.md` §8).

```
u32 n (element slots)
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

# 14. Insertion FX — COMPLETE (57 typer) ★★★★★ / ★★★★☆

Insertion FX (InsA and InsB) applies engine-oberoende.

## 14.1 Encoding

```
fxA: abs = PART + 275 (InsA), PART + 332 (InsB)
fxA[0] = lo-byte av 7-bit type index
fxA[1] = hi-byte av 7-bit type index
TypeIndex = hi * 128 + lo
```

## 14.2 FX_TYPE_INDEX (komplett table)

★★★★★ = binärverifierat with testfil
★★★★☆ = härlett from Effect Type List + MSB/LSB-formel

```
THRU                 = 0      ★★★★★

REVERB:
SPX HALL             = 130    ★★★★★ (lo=2, hi=1)
SPX ROOM             = 146    ★★★★☆
SPX STAGE            = 176    ★★★★☆
GATED REVERB         = 208    ★★★★☆
REVERSE REVERB       = 216    ★★★★☆

DELAY:
CROSS DELAY          = 256    ★★★★★ (lo=0, hi=2)
TEMPO CROSS DELAY    = 272    ★★★★☆
TEMPO DELAY MONO     = 288    ★★★★☆
TEMPO DELAY STEREO   = 296    ★★★★☆
CONTROL DELAY        = 304    ★★★★☆
DELAY LR             = 320    ★★★★☆
DELAY LCR            = 336    ★★★★☆
ANALOG DELAY RETRO   = 352    ★★★★☆
ANALOG DELAY modern  = 360    ★★★★☆

CHORUS:
G CHORUS             = 384    ★★★★☆
2 MODULATOR          = 400    ★★★★☆
SPX CHORUS           = 416    ★★★★☆
SYMPHONIC            = 432    ★★★★★ (lo=48, hi=3)
ENSEMBLE DETUNE      = 448    ★★★★☆

FLANGER:
VCM FLANGER          = 512    ★★★★☆
CONTROL FLANGER      = 520    ★★★★☆
CLASSIC FLANGER      = 528    ★★★★★ (lo=16, hi=4)
TEMPO FLANGER        = 544    ★★★★☆
DYNAMIC FLANGER      = 560    ★★★★☆

PHASER:
VCM PHASER MONO      = 640    ★★★★☆
VCM PHASER STEREO    = 656    ★★★★☆
CONTROL PHASER       = 664    ★★★★☆
TEMPO PHASER         = 672    ★★★★★ (lo=32, hi=5)
DYNAMIC PHASER       = 688    ★★★★☆

TREMOLO & ROTARY:
AUTO PAN             = 768    ★★★★☆
TREMOLO              = 784    ★★★★★ (lo=16, hi=6)
ROTARY SPEAKER 1     = 800    ★★★★☆
ROTARY SPEAKER 2     = 816    ★★★★☆

DISTORTION:
AMP SIMULATOR 1      = 896    ★★★★☆
AMP SIMULATOR 2      = 912    ★★★★☆
COMP DISTORTION      = 928    ★★★★★ (lo=32, hi=7)
COMP DISTORTION DELAY= 944    ★★★★☆
US COMBO             = 960    ★★★★☆
JAZZ COMBO           = 961    ★★★★☆
US HIGH GAIN         = 962    ★★★★☆
BRITISH LEAD         = 963    ★★★★☆
MULTI FX             = 964    ★★★★☆
SMALL STEREO         = 965    ★★★★☆
BRITISH COMBO        = 966    ★★★★☆
BRITISH LEGEND       = 967    ★★★★☆

COMPRESSOR:
VCM COMPRESSOR 376   = 1024   ★★★★☆
CLASSIC COMPRESSOR   = 1040   ★★★★★ (lo=16, hi=8)
MULTI BAND COMP      = 1056   ★★★★☆
UNI COMP DOWN        = 1072   ★★★★☆
UNI COMP UP          = 1080   ★★★★☆
PARALLEL COMP        = 1088   ★★★★☆

WAH:
VCM AUTO WAH         = 1280   ★★★★★ (lo=0, hi=10)

LO-FI:
NOISY                = 1424   ★★★★★ (lo=16, hi=11)

TECH:
SLICE                = 1616   ★★★★★ (lo=80, hi=12)

MISC:
PRESENCE             = 1672   ★★★★★ (lo=8, hi=13)
WAVE FOLDER          = 1704   ★★★★★ (lo=40, hi=13)
```

**Helpers:**

```python
def fx_type_bytes(name):
    """Returnerar (lo, hi) för ett InsertionFX-name."""
    idx = FX_TYPE_INDEX.get(name.upper(), 0)
    return (idx & 0x7F, (idx >> 7) & 0x7F)

def fx_name_from_bytes(lo, hi):
    """Returnerar FX-name from (lo, hi) bytes."""
    return FX_INDEX_TO_NAME.get(hi * 128 + lo, f'UNKNOWN({hi*128+lo})')
```

## 14.3 LFO Speed encoding (all FX) ★★★★★

`raw = round(Hz × 23.7045)`

Datapunkter: 0.46 Hz→11, 0.80→19, 1.09→26, 1.30→31, 1.60→38, 1.98→47.

## 14.4 Symphonic + Classic Flanger pairsametrar (specifika)

**SYMPHONIC (12/12 ★★★★★):**

| fxA+ | Field | Encoding | Default |
|---|---|---|---|
| 4 | LFO Speed | raw=round(Hz×23.7) | 11 (=0.46 Hz) |
| 6 | LFO Depth | direct | 25 |
| 8 | Delay offset | tabellindex | 1 (≈0 ms) |
| 14 | EQ Low Freq | tabellindex | 22 |
| 16 | EQ Low Gain | c64 | 64 |
| 18 | EQ High Freq | tabellindex | 48 |
| 20 | EQ High Gain | c64 | 64 |
| 22 | Dry/Wet | direct | 64 |
| 24 | EQ Mid Freq | tabellindex | 38 |
| 26 | EQ Mid Gain | c64 | 64 |
| 28 | EQ Mid Width | tabellindex | 7 |

**CLASSIC FLANGER (16/16 ★★★★★):**

Som Symphonic + tre specifika field:

| fxA+ | Field | Encoding | Default |
|---|---|---|---|
| 10 | Delay offset | tabellindex | 24 (=0.65 ms) |
| 12 | Feedback | raw = percent+100 | 151 (=51%) |
| 30 | Mod Phase | raw = phase_idx × 2 | (180°=16) |
| 32 | FB High Damp | raw = value × 10 | 9 (=0.9) |
| 34 | Analog Feel | direct | 0 |

(Övriga 49 FX-typer uses same 22-pairsam-mall that Reverb/Variation FX in Common-area with different tolknnor per Type.)

---

# 15. Smart Morph ★★★★★

Smart Morph is not a parameter without a komplett filformat-utbyggnad.

## 15.1 Detektion ★★★★★

Två sepairsata indikatorer (ger same svar):

```python
def is_smart_morph(blob, file_data):
    # Indikator 1: byte i performance blob
    if blob[56] == 1:
        return True
    # Indikator 2: DSOM-chunk i container
    return b'DSOM' in file_data[64:200]  # i directory
```

**Verification:** `TEST-FMX-NORMAL.Y2L` har `blob[+56] = 0`, `TEST-FMX-SMARTMORPH.Y2L` har `blob[+56] = 1`. Clean direkt-diff over 1081 bytes (multiple side effects), men the isolerade nyckelthe byte is just `+56`.

## 15.2 Container-utbyggnad

Smart Morph lägger to **4 chunks** in Y2L-the file:

| Chunk | Size (typisk) | Function |
|---|---|---|
| ESPG | 71 b | Edit Smart Performance Group (header) |
| ESOM | 71 b | Edit Smart Morph (metadata) |
| DSPG | 794 b | Data Smart Performance Group |
| **DSOM** | **~900 KB** | Data Smart Morph — embeddad YAMAHA-SOM-file |

## 15.3 Performance-blob-ändrnor at Smart Morph

Förutom `blob[+56] = 1`:

| abs | NORMAL | SmartMorph | Interpretation |
|---|---|---|---|
| +56 | 0 | 1 | Smart Morph enable ★★★★★ |
| +66 | 0 | 16 | Side-effect (korrelerar with SM-aktivering) ★★★★★ |
| +728..+735 | 0 | u16le-array | Index/pekare to morph-keyframes ★★★★☆ |

## 15.4 DSOM-payload-structure

```
DSOM-chunk-payload:
  +0    u32be: count = 1
  +4    'Data' (4 bytes)
  +8    u32be: inner_size
  +12   embeddat YAMAHA-SOM-file
```

## 15.5 Embeddat YAMAHA-SOM-format ★★★☆☆

Eget format, not default YSFC:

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

**not mappat ännu.** Eget reverse-engineering-projekt.

## 15.6 Editor-strategi (Opaque-blob)

1. Detektera Smart Morph at load
2. Visa varning: "Smart Morph data preserverad — engine-pairsametrar redigerbara, men not morph-keyframes"
3. toåt editing of reguljära pairsametrar (Performance/Part-field)
4. Vid save: copy DSOM/ESPG/ESOM/DSPG **verbatim**, modifiera bara performance blobben

Stänger not dörren for full Smart Morph-support senare när YAMAHA-SOM reverse-engineeras.

---

# 16. UI elements NOT IN BLOB ★★★★★

Följande UI-element existerar men spairsas not in performance blob:

## 16.1 Hardware Events (RcvSw)

- **Pitch Bend** — hardware-globalt
- **Ch.After Touch** — hardware-globalt
- **Poly.After Touch** — hardware-globalt

## 16.2 UI-state

- **Performance Favorite (Star)** — sepairsat lagrad
- **MS Sequencer Lane Select** — UI-state, not spairsad
- **OP Mute / OP Solo** (FM-X) — real-time state

## 16.3 Hardware-globala settings

- **Global Tuning**
- **MC Flag**
- **System FX**
- **Transmit Switch**

## 16.4 Hard-coded in firmware

- scene CC (= 92)
- Super Knob CC (= 95)
- Footswitch Assign (= Arp Sw)

---

# 17. Modified / Noise flags ★★★★★

bytes that ändras at spairs without att representera parameterdata. **filtered at diff. must is preserved at write.**

| position | Function |
|---|---|
| `file[63]` | Save counter (yttre container) |
| `file[399]` | Save counter (kopia inuti EPFM) |
| `blob[+22]` | Sub-blob 1 edit-state (del of timestamp) |
| `blob[+23]`, `blob[+24]` | Sub-blob 1 (Common) timestamp/edit-state |
| `blob[+66]` | Common-area side-effect-flag |
| `blob[+232]`, `blob[+234]` | Common-area edit-flags (pairsallella, 1→0) |
| `blob[+358]` | Arp/FX edit-counter (2→0 in 25+ tester) |
| `blob[+376]` | Reverb edit-state-flag (samexisterar with Reverb Category) |
| `blob[+654]` | Multi-trigger side-effect (9+ orelaterade tester) |
| `blob[+6724]`, `blob[+6725]` | Sub-blob 2 (Part 1) timestamp |
| `blob[+7167]`, `blob[+7168]` | Arp-relaterade edit-flags (250→0 / 10→0) |
| `blob[+7419]` | scene edit-counter (per-scene edit triggar 0→1) |
| Sub-blob N: +23, +24 | Per-part-edit-state (mönstret upprepas) |
| **CA+17** | MODX-internal byte in each CA-slot |
| **Drum [6715, 6716, 6721]** | Drum-key kollaterala bytes |

```python
NOISE_BLOB = {
    22, 23, 24, 66,            # Sub-blob 1 timestamp + edit flags
    232, 234, 358, 376, 654,   # Common-area side-effect flags
    6724, 6725,                # Sub-blob 2 timestamp
    7167, 7168, 7419,          # Arp/scene edit-counters
}
NOISE_FILE = {63, 399}
DRUM_COLLATERAL = {6715, 6716, 6721}
```

⚠️ **note:** Vissa NOISE-offsets samexisterar with riktiga pairsametrar:
- `blob[+376]` = Reverb Category (verklig pairsam) MEN triggas också that side-effect
- `blob[+7419]` = per-scene edit-counter

Editor: write korrekt UI-value — MODX hanterar edit-flag-uppdaternor automatiskt.

---

# 18. Remaining unmapped regions

~50 bytes nz is "riktigt unknown" (efter denna analys). Övriga ~201 nz bytes
is confirmed OPAQUE — firmware-constant data that not exponeras in UI.

## 18.1 OPAQUE internal regions (~201 nz bytes)

**Definitionsegenskaper:**
- 0 testfiler in 1626-fils-korpus modifierar dessa bytes
- Bit-for-bit identiska over all 4 engines (AWM2/Drum/FMX/ANX)
- Contenter upprepande block-structures (CA-trailers, u16le-mönster)

| Region | Size | nz | Engine-agnostisk |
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

**Praktisk konsekvens:** Editor must preserva dessa byte-for-byte. Försök
not att tolka or modifiera dem — it is Yamaha-internal firmware-data.

```python
OPAQUE_NOTRNAL_REGIONS = [
    (487, 525), (732, 766), (788, 840),
    (5843, 5893), (6971, 6983), (7275, 7290),
]
STRIDE_106_GROUPS = [
    (840, 1710), (3186, 4043), (4083, 4943),
    (4943, 5826), (5942, 6700),  # Group 5: scene/Part-related
]
```

## 18.2 Stride-106 Group 5 — scene/Part-related

Distinkt from Groups 1-4: **uppdateras automatiskt at multi-part-skrivning**.
Specifikt `blob[+6695]` (max active part) is located in Group 5.

Övriga bytes in Group 5 reflekterar internal state of part-arrangement and
should is copied verbatim without tolkning.

## 18.3 Riktigt unknown (~50 nz bytes)

bytes that varken is mapped UI-field or bekräftade OPAQUE — potentiella
framtida UI-field that behover dedikerade tester:

| Region | nz | Plats |
|---|---:|---|
| `[70:104]` återstående | ~14 | Perf-level toggles (3 of 17 mapped) |
| `[130:153]` (utover 152=Ribbon CC) | 8 | Mellan Common toggles and Hardware Ribbon |
| `[232:246]` | 4 | Liten Common-region |
| `[357:377]` (utover NOISE 358, 376) | 4 | Mellan Master FX and Reverb FX |
| `[4043:4063]` (utover 4044) | 7 | Mellan Stride-106 grupper |
| `[12453:12466]` (utover 12464-65) | 1 | Pre-engine padding |
| Spridda enstaka bytes | ~12 | Mellan known field |

## 18.4 unmapped toggle-bytes

abs **32, 36** — 2 toggles where UI-funktion not is slutvalidt identifierad.

## 18.5 summary byte-täckning

```
Total bytes (ANX Init Base):     13150
Non-zero bytes:                   3766
UI-mappat (★★★★★/★★★★☆):       ~2523     (67.0% av nz)
Strukturellt mappat:             ~1041     (27.7% av nz)
OPAQUE (firmware-constant):       ~201     ( 5.3% av nz)
Riktigt unknown:                    ~50      ( 1.3% av nz)
```

**Praktisk implikation:** ~98,7% non-zero coverage uppnådd. Återstående 1,3%
preserveras verbatim — no funktionalitetsförlust for editor.

## 18.6 Konsoliderad verified teknisk täckning ★★★★★

This section bevarar aktuella tekniska slutsatser that ursprungligen togs fram under fokuserade analys-pass. It is not a changelog; it is aktuell implementation-/referenskunskap that not får tappas bort när äldre utforskande antecknnor tas bort.

### AN-X engine coverage

AN-X engine-poolen is considered that fullständigt mappad for known användarredigerbara field. It aktuella modellen is:

| Kategori | Current tolkning |
|---|---|
| UI-mapped field | 171 fields, inklusive oscillator-, noise-, filter-, WaveFolder-, Mod LFO-destination- and EG-relaterade field |
| Interna bytes | 458 firmware-/internbytes that is copied or seedas from verified baseline |
| Remaining varierande omappade bytes | 0 known |

important AN-X-field that must finnas kvar in referensen/serializern:

- Noise: `noise_tone`, `noise_connect`, `noise_unknown`
- Amp AEG: `amp_aeg_release`, `amp_aeg_time_vel`, `amp_aeg_sustain_hi`, `amp_aeg_time_vel_marker`
- OSC1/2/3: waveform, octave, pitch, PEG depth markers, pitch LFO depth, sync pitch, pulse width, shaper, connect and velocity-relaterade field
- OSC EG per oscillator: attack, decay, sustain, release where the exists
- Filter / WaveFolder: `filter2_type`, `wavefolder_eg_depth`, `wavefolder_texture`
- Mod LFO matrix-trailers: OSC1/OSC2/OSC3/filter destination-trailers with default 127

It explicita flat-mappningen of OSC-field is säkrare än att anta perfekt uniform stride for all OSC-field. Serializern should preserve known AN-X interna/routing-constants byte-for-byte or seeda dem from verified baseline.

### AWM2 element coverage

AWM2 element-structureen is considered that fullständigt mappad for known användarredigerbara field. Återstående non-UI-bytes are firmware-/internkonstanter or padding that should is preserved/stängas, not exponeras that redigerbara pairsametrar.

Kritiska AWM2-slutsatser:

| Rel | Field | Encoding / status |
|---:|---|---|
| +159 | `pegKFCenterNote` | MIDI-note; UI-confirmed Pitch EG Center Key |
| +237 | `feg_depth` | verified FEG Depth |
| +239 | `feg_segment` | verified FEG Segment |
| +241 | `feg_time_vel` | verified FEG Time/Vel |
| +243 | `feg_depth_vel` | c64, binärverifierad with dedikerad single-edit-test |
| +245 | `feg_curve` / `filter_curve` | verified FEG Curve |
| +247 | `feg_time_key` / `filter_time_key` | verified FEG Time/Key |
| +249 | `feg_center_key` / `filter_scaling_center_key` | verified FEG Center Key |
| +289 | `lfoSpeed` | normal LFO speed när Extended LFO is of |

Konflikten kring rel `+243` is löst: the field is `feg_depth_vel`, not a orelaterad unknown byte. PEG/FEG-symmetrin is `FEG = PEG + 54` for motsvarande Segment, Time/Vel, Depth/Vel, Curve, Time/Key and Center Key.

AWM2 internkonstanter that should vara closed inkluderar rel `+46`, `+90`, `+148`, `+200`, padding at `+309..+311` samt relaterade routing-/trailer-bytes. Extended LFO-default is `1` (ON), not `0`.

Addresskonventionerna får not blandas ihop:

| Convention | Element 1 base | Användning |
|---|---:|---|
| audit abs | 12469 | dokumentation and binära testoffsets |
| `AWM2_ELEM_LAYOUT`, `AWM2_ELEMENT_FIELDS`, `AWM2_ELEM1_BASE` | 12469 | element data start (serializer) |


### FM-X engine coverage

FM-X is considered that fullständigt mappad for aktuell användarredigerbar täckning. It aktuella modellen is:

| Kategori | Current tolkning |
|---|---|
| UI-mapped field | 141 fields |
| Interna bytes | firmware-/internbytes (OP +62..+70 excluded; these are now mapped UI/modulation fields) |
| Remaining varierande omappade bytes | 0 known |

important FM-X-field that must finnas kvar in referensen/serializern:

- PEG: `fmx_peg_center_key`, `fmx_peg_level_decay2`, `fmx_peg_level_release`, `fmx_peg_time_attack`, `fmx_peg_time_decay1`, `fmx_peg_time_release`, `fmx_peg_depth`
- 2nd LFO / algorithm: `fmx_2nd_lfo_phase`, `fmx_2nd_lfo_delay`, `fmx_algorithm`, `fmx_feedback`
- Part Filter / FEG: resonance velocity, hold/release time, hold/attack/decay/sustain/release levels, depth, segment, time velocity, depth velocity, curve, time key and center key
- Filter Scaling: fyra breakpoints and fyra cutoff offsets
- Per-OP-field: key-on reset, frequency mode, fixed-mode pitch key/velocity, AEG levels, level velocity, per-OP 2nd LFO pitch/amp mod destinations

FM-X OP-stride is 123 bytes. Per-OP-toäggen is:

| Rel inom OP | Field | Status |
|---:|---|---|
| +58 | `op_2nd_lfo_pitch_mod_dest` | UI-field |
| +60 | `op_2nd_lfo_amp_mod_dest` | UI-field |
| +62 | `op_pitch_controller_sensitivity` | UI/control field; neutral 0 |
| +64 | `op_level_controller_sensitivity` | UI/control field; neutral 0 |
| +66 | `op_1st_lfo_dest1_depth_ratio` | UI/modulation field; default 127 |
| +68 | `op_1st_lfo_dest2_depth_ratio` | UI/modulation field; default 127 |
| +70 | `op_1st_lfo_dest3_depth_ratio` | UI/modulation field; default 127 |

För OP1..OP8 upprepas positionerna with stride 123. These +62..+70 fields are verified user/modulation parameters and must not be classified as internal trailer bytes.

### Drum engine coverage

Drum uses annan offsetkonvention and annan Part Common-tolkning än AWM2/FM-X/AN-X. Drum key-mappningen and Drum Part Common-the fields is considered that fullständigt mapped for aktuell UI-täckning.

| Region | Current status |
|---|---|
| DRUM_KEY, 73 keys | 27 UI-field per key, binärverifierade |
| DRUM_KEY internbytes | cirka 38 internbytes per key |
| DRUM_PART_COMMON | 27 UI-field, binärverifierade |
| Insertion FX | shared Part-level InsA/InsB-structure |

File offsets depend on the file: file offset = blob offset + start of the DPFM `Data` payload (for example 687 in the AWM2/AN-X/FM-X baselines and 669 in the Drum baseline used for the tests).

Drum key-zonen uses 73 keys with 68-byte stride. Key-mönstret `01 00 00 00 00 00 01 00` identifierar SW=1 and AssignMode=1. known key-positions inkluderar Key 1 at filoffset 13138, Key 36 at 15518 and Key 73 at 18034 in verified baseline-konvention.

Drum-key interna icke-zero-constants:

| Rel | value | Status |
|---:|---:|---|
| +18 | 90 | [INTERN], constant |
| +67 | 64 | [INTERN], constant |

Drum Part Common-field that must finnas kvar:

| Abs | Field | Encoding / default |
|---:|---|---|
| 6815 | `drumPartMainCategory` | enum, default 16 |
| 6849 | `drumPartFilterAegAttack` | c64, default 64 |
| 6851 | `drumPartFilterAegDecay` | c64, default 64 |
| 6853 | `drumPartFilterAegSustain` | c64, default 64 |
| 6855 | `drumPartFilterAegRelease` | c64, default 64 |
| 6903 | `drumPartControlGroup` | enum, default 0 |

Drum does not share the universal AEG offset block on same sätt as AWM2/FM-X/AN-X. För Drum applies rel `+126..+132` that Drum AEG, and rel `+144/+146` that Drum filter cutoff/resonance. The interpretation of Part Common rel `+126..+158` is wherefor agine-specifik.

### Remaining test-coverage note

It aktuella referensen behandlar Stride-106 and opaque/preserved regions that icke-användarredigerbara tills a framtida kontrollerat single-edit-test visar något annat. no aktuell exportväg should modifiera dessa regioner annat än genom att copy dem from källan or from verified baseline.

# 19. Helper-funktioner (serializer-API)

## 19.1 Address-beräkning ★★★★★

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

## 19.9 scene ★★★★★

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

## 19.11 FX-utilities ★★★★★

```python
def fx_type_bytes(name):
    idx = FX_TYPE_INDEX.get(name.upper(), 0)
    return (idx & 0x7F, (idx >> 7) & 0x7F)

def fx_name_from_bytes(lo, hi):
    return FX_INDEX_TO_NAME.get(hi * 128 + lo, f'UNKNOWN({hi*128+lo})')
```

## 19.12 Structural metadata bytes ★★★★★

Vid både read and write of performance must dessa bytes vara korrekta.

```python
ENGINE_TYPE_BYTE = 6700  # 0=AWM2, 1=Drum, 2=FMX, 3=ANX
ENGINE_TYPE_VALUES = {0: 'AWM2', 1: 'Drum', 2: 'FMX', 3: 'ANX'}
ENGINE_TYPE_BY_NAME = {v: k for k, v in ENGINE_TYPE_VALUES.items()}

MAX_ACTIVE_PART_BYTE = 6695  # 1..16, highest active part-nummer

def get_engine_type_byte(blob):
    return ENGINE_TYPE_VALUES.get(blob[ENGINE_TYPE_BYTE], 'Unknown')

def get_max_active_part(blob):
    return blob[MAX_ACTIVE_PART_BYTE]

def set_engine_type_byte(blob, engine_name):
    """engine_name: 'AWM2' | 'Drum' | 'FMX' | 'ANX'"""
    blob[ENGINE_TYPE_BYTE] = ENGINE_TYPE_BY_NAME[engine_name]

def set_max_active_part(blob, max_part_idx):
    """max_part_idx: 1..16 (highest part-nummer som är active)"""
    blob[MAX_ACTIVE_PART_BYTE] = max_part_idx

def validate_engine_consistency(blob):
    """Verify att engine-byte matchar sub-blob 2 name suffix."""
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
    """slot_idx: 0..3, field_rel: rel-offset from slot-bas."""
    part_offset = sub_blob_start - 6701
    slot_base = AWM2_CONTROL_SOURCE_BASE + slot_idx * AWM2_CONTROL_SOURCE_STRIDE
    return slot_base + field_rel + part_offset
```

## 19.14 Motion Sequencer field ★★★★★

UI-vy "Motion Seq > Common / Lane" har TVÅ sections with 6 field vardera:

**"Common" (Performance Common-area, applies all parts):**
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

**"Part" (Part Common-area, applies all 4 Lanes in denna Part):**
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
    """Returnerar abs address för Part N:s Motion Seq Part-field."""
    sub_blob_start = 6701 + (part_idx - 1) * 5765
    return sub_blob_start + PART_MOTION_SEQ_REL[f'{field}_rel']
```

**View Lane-dropdown (1-4)** in UI styr only vilken Lane that visas in
Edit Part Sequencer-vyn — the ändrar **not** vilka bytes that påverkas
of Common/Part-the fields ovan. Båda sektionerna is Part-level (or
Performance-level for Common), not per-Lane.

verified: TEST5R3-T4b-ViewLane2-Swing50 — ändring of "View Lane: 2"
+ Part Swing påverkar same byte (6887) that with View Lane 1.

**Per-Lane data** (Lane Switch, Lane Velocity Limits, MS Grid, Pulse A/B m.fl.)
is located in sub-blob 2 Lane-data-area [8929+, stride 884 per Lane]:
- Lane 1 LaneSwitch @ blob[+8929]
- Lane 2 LaneSwitch @ blob[+9813]
- Lane 3 LaneSwitch @ blob[+10697]
- Lane 4 LaneSwitch @ blob[+11581]

**Bakåtkompatibilitet:** `LANE1_COMMON` is alias for `COMMON_MOTION_SEQ`.

## 19.15 Multi-part pointer API ★★★★★

```python
SUBBLOB_PONOTR_REL = (5763, 5764)
ENGINE_MAGIC_BYTES  = {'ANX': 110, 'AWM2': 8, 'FMX': 82, 'Drum': 73}
ENGINE_MAGIC_TO_NAME = {v: k for k, v in ENGINE_MAGIC_BYTES.items()}

def get_subblob_pointer_pos(part_idx):
    """Pos för Part N:s pointer (1-indexerat)."""
    sub_blob_start = 6701 + (part_idx - 1) * 5765
    return (sub_blob_start + 5763, sub_blob_start + 5764)

def read_subblob_pointer(blob, part_idx):
    """Returnerar (is_last, next_or_part1_engine)."""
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
    """note: part1_engine_name = first engine i pool (= Part 1:s engine)."""
    pos0, pos1 = get_subblob_pointer_pos(part_idx)
    blob[pos0] = ENGINE_MAGIC_BYTES[part1_engine_name]
    blob[pos1] = 0

def get_entr_bitmask(max_active_part):
    """(1 << N) - 1 where N = max_active_part."""
    return (1 << max_active_part) - 1
```

## 19.16 Opaque-regions registry ★★★★★

```python
# Regioner som must preserveras byte-för-byte. 0 testfiler modifierar dem.
OPAQUE_NOTRNAL_REGIONS = [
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
    (5942, 6700),  # Group 5 — scene/Part-related
]

def is_opaque_byte(offset):
    """Returnerar True om offset är i en opaque-region."""
    for start, end in OPAQUE_NOTRNAL_REGIONS:
        if start <= offset < end:
            return True
    for start, end, *_ in STRIDE_106_GROUPS[:4]:  # Groups 1-4 are fully opaque
        if start <= offset < end:
            return True
    return False
```

## 19.17 File-level constants & save counter ★★★★★

```python
FILE_SAVE_COUNTER_POS = 60         # u32be, ökar +1 per spairs
FILE_INNER_SAVE_COUNTER_POS = 396  # u32be, = file[60:64] - 1
CHUNK_CATALOG_POS = 64             # 6 × 8 bytes
CHUNK_NAMES = ['EPFM', 'ESYS', 'EFVT', 'DPFM', 'DSYS', 'DFVT']

def read_save_counter(file_data):
    """Returnerar u32be save counter from file[60:64]."""
    import struct
    return struct.unpack('>I', file_data[60:64])[0]

def write_save_counter(file_data, value):
    """write save counter to file[60:64] and inner counter file[396:400]=value-1."""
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

## 20.1 summary per engine

| Engine / section | Status | verified |
|---|---|---|
| Container (EPFM/DPFM/ESYS/EFVT/DSYS/DFVT) | COMPLETE | ★★★★★ |
| Sub-blob universala modellen | COMPLETE | ★★★★★ (all 16 parts × all 4 engines) |
| Engine pool structure | COMPLETE | ★★★★★ |
| Performance Common (~30 field) | COMPLETE | ★★★★★ |
| Part Common (~25 field) | COMPLETE | ★★★★★ |
| Receive Switch (26/26) | COMPLETE | ★★★★★ (utom pos 22 = internal) |
| Common Assigns (CA_PERF + CA_PART, 32 slots) | COMPLETE | ★★★★★ |
| scene Struct 1 (9 field × 8 scenes) | COMPLETE | ★★★★★ |
| scene Struct 2 (11 field × 8 scenes) | COMPLETE | ★★★★★ (hypotes: active-part) |
| Master EQ (15 field) | COMPLETE | 13 × ★★★★★ + 2 × ★★★★☆ (LoMid/HiMid Freq) |
| Reverb FX (26 field) | COMPLETE | ★★★★★ |
| Variation FX (28 field) | COMPLETE | ★★★★★ |
| Master FX (26 field) | COMPLETE | ★★★★★ |
| Common CC + Hardware Ribbon | COMPLETE | ★★★★★ |
| Audio In + Envelope Follower | COMPLETE | ★★★★★ |
| Per-Part 3-band EQ (7 field) | COMPLETE | ★★★★★ |
| Per-Part 2-band EQ (9 field) | COMPLETE | ★★★★★ |
| AN-X engine (684 b) | COMPLETE | ★★★★★ OSC1 verified, OSC2/3 stride-bekräftade |
| AWM2 engine (2503 b) | COMPLETE | ★★★★★ Element 1 verified, 8 elements verified |
| FM-X engine (1143 b) | COMPLETE | ★★★★★ 8 OPs × 21 fields + LFO matriser |
| Drum engine (4963 b) | COMPLETE | ★★★★★ 73 keys × 27 fields + 21 Part Common |
| Insertion FX (57 typer) | COMPLETE | 12 × ★★★★★ + 45 × ★★★★☆ |
| Smart Morph | DETEKTION KLAR | ★★★★★ (DSOM-payload not kartlagd) |
| MS Sequencer (4 lanes) | COMPLETE | ★★★★★ Lane-bas + 29 field/lane |

## 20.2 Lista over field påstådda complete men without test-referens

Regionn that is dokumenterade men where vi not hittade a clean testfil in korpusen. Kandidater for framtida verifiering:

- **Master EQ Lo Mid Freq (570)** — predicted from stride
- **Master EQ Hi Mid Freq (582)** — predicted from stride
- **FS Assign destination encoding (abs 164)** — ★★★☆☆
- **AN-X OSC2 / OSC3 EG-field** — stride-extrapolerade from OSC1, not direkt testade per-field
- **AN-X Filter 2 field** — stride-extrapolerade from Filter 1
- **FMX LFO Destinations 71, 73, 76** — UI-deduced from enum-position
- **CA Sources 2-7, 11-15** — only PB/MW/Knob1-3 binärverifierade
- **AWM2 Element 2-8** — stride-verified men not per-field per element

Praktisk konsekvens: dessa field follows etablerade mönster and can användas in editor men should markeras ★★★★☆ tills explicit verified.

## 20.3 Statistik from testkorpus

```
Total Y2L-testfiler analyserade:     1626
Clean 1-byte diff tester:             385
2-byte (u16le) diff tester:           293
Multi-byte diff tester (pairsametrar + side-effects):  ~700
Tomma/identiska tester:               ~248

Unika offsets binärverifierade with ≥1 clean test:  ~200 (u8) + ~21 (u16le) = 221
Unika offsets verified with ≥3 oberoende tester:  ~25
offsets with max test-count (Detune):  37 oberoende tester
```

## 20.4 Patch Editor — implementation status

Rekommenderad architecture:

1. **Läs performance** from Y2L → parse via EPFM directory → DPFM → blob
2. **Decode pairsametrar** via offset-tabeller + encoding-funktioner
3. **UI-lager** per engine/section (FM-X OP, AWM2 Elem, AN-X OSC, Drum-key)
4. **Encode + write** ändrade bytes tillbaka to blob
5. **Exportera** new Y2L via `buildYSFC`-funktion

**Editor read-path behover:**
- Detektera count sub-blobs (söka efter `00 00 00 15 "Init …"` headers)
- För Part N ≥ 2: used `part_field_abs(N-1, payload_offset)`
- Engine data is located always in last sub-blobben (solo) or in engine-pool (multi-part)

**Editor write-path behover:**
- Vid editing of Part N: säkerställ att sub-blob N existerar
- Skapa tomma sub-blob-platshållare for all parts up to N
- Engine data flyttas to last sub-blobben / engine-pool

**Bevarad data (preserve verbatim):**
- ESYS/DSYS/EFVT/DFVT chunks (engine-oberoende)
- Smart Morph chunks (ESPG/ESOM/DSPG/DSOM)
- Stride-106 Zone/Control-blocks (Common region)
- Region [732:766] (14 × u16le)
- Region [788:840], [5843:5893], [7300:7419] (not UI-mapped)
- Modified-flag-bytes (is copied from source at merge)
- CA+17 byte in each CA-slot (MODX-internal)
- Drum kollaterala bytes [6715, 6716, 6721]

---

# 21. Lessons and process

## 21.1 UI-aliasing (a byte → flera UI-labels)

Vissa bytes har två UI-labels dependency on UI-vy:

| byte | UI Label 1 | UI Label 2 |
|---|---|---|
| `blob[+68]` | Performance Volume | EF Master Output |
| `blob[+6831]` | Part Volume | EF Part Output |
| `blob[+766]` | Audio In Volume | EF AD Output Level |

Editor must presentera båda labels in sina respektive UI-sections men förstå att the writes same fysiska byte.

## 21.2 Side-effect-flags

Vissa bytes ändras of många orelaterade UI-operationer:

| byte | Beteende |
|---|---|
| `blob[+66]` | Common-area side-effect-flag — ändras at många Common-edits |
| `blob[+654]` | Multi-trigger — minst 9 different edit-typer ändrar denna |
| `blob[+23/24]`, sub-blob `+23/24` per N | Timestamp/edit-counter |

Dessa ÄR NOISE — should filtered at diff-analys, men must be written korrekt at round-trip.

## 21.3 Verificationsmetodik

Kontrollerat test (ändra X in UI, exportera, diff) is guldstandard. Minst 3-4 datapunkter behövs for acoding-säkerhet (center=64 vs center=128 vs direct osv). Statistisk korrelation over korpus without riktade tester can ge falska positiva.

Stjärnbetyg sätts först när bevis exists:
- **★★★★★** = binärverifierat with specifik testfil (lista in section 20)
- **★★★★☆** = härlett from officiell källdata or etablerat mönster
- **★★★☆☆** = predicted without empirisk bekräftelse

---

**Slutet on YSFC Forge Full Context.**

