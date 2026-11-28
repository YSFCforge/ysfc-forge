# YSFC Forge — Kompakt referens

Patch-editor och reverse-engineering-projekt för Yamaha MODX M / Montage M binärformatet (Y2L/Y2U).

**Hårdvara:** MODX M8 firmware 3.0, ESP Plugin v3.0<br>
**Källa:** ESP binärverifierade single-edit-testfiler mot Init Voice baselines (AWM2, AN-X, FM-X, Drum)<br>
**Dataattribuering:** Referenstabeller för är härledda ur Yamahas publicerade MODX M Data List (© Yamaha Corporation) för interoperabilitet; dokumentet återdistribueras inte. Se huvuddokumentet [README](../README_sv.md#dataattribuering ).

---

## Status

| Område | Fält verifierade i ESP | Anmärkning |
|---|---:|---|
| Performance Common | 112 | kodningen för 80 fält bygger på två punkter |
| Part Common (alla motorer) | 226 | identisk för AWM2, FM-X, AN-X och Drum |
| AN-X-motorn | 203 | pre-OSC, 3 oscillatorer, 2 filter, modifier |
| FM-X-motorn | 332 | pre-OP, filter/FEG, 8 operatorer |
| AWM2-element (× 8…128) | 123 | 39 flaggor per element; status A/R/S per fält |
| Drum key (× 73) | 28 | key k = MIDI-not 23 + k |
| Motorpool | struktur | blockstorlekar, magic-värden, länkmarkörer, blobbens slut |

Uppmätt med Yamahas Expanded Softsynth Plugin (ESP) i DawDreamer; kompletta tabeller i [`ESP_ENGINE_REFERENCE_sv.md`](ESP_ENGINE_REFERENCE_sv.md). Multi/GM 16-part-filer använder samma multi-part-arkitektur (Performance Common + 16 × Part Common stride 5765 + motorpool med 15 AWM2 + 1 Drum på Part 10).

---

## Aktuell formatstödmodell

YSFC Forge behandlar för närvarande de Yamaha-filfamiljer som stöds som separata men närbesläktade layouter:

| Familj | Typiska versioner | Filändelser | Aktuell roll i YSFC Forge |
|---|---|---|---|
| MODX M / MONTAGE M long layout | `5.1.x` / moderna `.Y2L`/`.Y2U`-exporter | `.Y2L`, `.Y2U` | Primärt native exportmål |
| MONTAGE M short layout | `4.1.x` / `.X2L`-liknande library-layout | syns ofta som `.Y2L` eller `.X2L` beroende på källa | Experimentell Performance-import; konverteras till long Y2L-layout vid export |
| Legacy MONTAGE | `4.0.x` | `.X7L`, `.X7U` | Experimentell Performance-import/konvertering |
| Legacy MODX / MODX+ | `5.0.x` | `.X8L`, `.X8U` | Experimentell Performance-import/konvertering |

Library Builderns aktuella mål är att exportera valda Performances och nödvändiga beroenden. Den försöker inte klona komplett biblioteksstate. Live Sets, Patterns, Favorites och viss enhetsspecifik biblioteksmetadata ligger avsiktligt utanför aktuell export-scope.

## Aktuell Library Builder-konvertering

| Källtyp | Engines | Beroenden | Notering |
|---|---|---|---|
| Native long `.Y2L`/`.Y2U` | AWM2, FM-X, AN-X, Drum | Selektiva waveforms, samples, arpeggios | Primär stödd väg |
| Legacy `.X7L`/`.X8L` | AWM2, FM-X, Drum | Selektiva waveforms, samples, arpeggios | Konverteras till modern Y2L DPFM-layout; classic AN-X förväntas normalt inte i X7L/X8L-källor |
| MONTAGE M short-layout `.X2L`-liknande filer | AWM2, FM-X, AN-X, Drum | Performance-export; beroenden hanteras när de refereras genom stödda sektioner | Short common/part/engine-regioner expanderas till long Y2L-layout |

AN-X stöds fullt ut i Y2L/Y2U-målformatet. AN-X förväntas normalt inte förekomma i ursprungliga legacy MONTAGE/MODX `.X7L`/`.X8L`-bibliotek; om en classic-källa exponerar en okänd part-typ ska den behandlas som en okänd classic engine, inte antas vara en giltig classic AN-X-källa.

---

## Performance ↔ Waveform-koppling & selektiv export

En performance refererar en USER-waveform via fasta DPFM-blob-strukturer:
`SIG_A` = `00 00 00 28 01 XX YY 00 [ID] 00 01 00 01`, `SIG_B` =
`01 00 00 00 01 00 0C 00 [ID] 00 40`. Byten efter `0x28` är bank
(`01`=user → `[ID]` indexerar EWFM/EWIM-katalogen; `00`=preset, ignoreras).
Katalog-ID = `recPayload[10:12]` (BE u16).

**Renumreringsregel:** sortera unika refererade gamla ID:n → tilldela `1..N`
(1-baserat). Patcha varje `[ID]`-byte gammalt→nytt i behållna blobbar; skriv
nya ID:n i ombyggda EWFM/EWIM. Ren renumrering rör bara `[ID]`-byten.
Arp-refs sitter efter en `80 00`-pitch-serie + valfri `00`-pad som
`([ARP_ID] 2f)`-par (id<21, kan upprepas ≤4×); renumrering är identisk men
**0-baserad** (sortera unika refererade arp-ID:n → `0..N-1`). EARP/DARP byggs
om selektivt; blob-arp-`[ID]`-byte ompekas gammalt→nytt.

**Storlek.** Y2L-beroende-sektioner, DPFM-performance-poolen och
EPFM-performance-indexet storleksanpassas alla exakt efter payload (MODX
avvisar varje storleksfält-/data-slack): uniform 8-byte-per-blob-framing,
`exactSize = Σ(8 + payload) − 4 + 8`. Containern använder ESP:s exakta
12-chunk-layout (`EPFM EWFM EARP ESYS EFVT EWIM DPFM DWFM DARP DSYS DFVT
DWIM`); `u32@0x20` = chunk-antal·8. `u32@0x3c` är en per-fil-byggstämpel,
också inbäddad som u16 före varje EPFM/EWFM/EARP-namn (syntetisk header
`0x3c` = käll-`0x3c`); EPFM-post byte[11] = kompakt destinations-slot-index.
DWFM-blob-offset `60 + 64·k` är ett 4-byte LE sample-index = `base + i`
(base = första blob-sub-postens ursprungliga 4B LE-värde, i per sub-post
över alla blobbar). En giltig library-fil har en fast directory-region:
poster från `0x40`, FF-pad, `0x00`-separator @`0x190`, första chunk @`0x191`.

Hjälpfunktioner: `scanWaveformRefPositions`, `scanArpRefPositions`,
`renumberPerfBlob`, `setRecPayloadId`. Export-vägen renumrerar blobbar +
kataloger; en konservativ kopiera-allt-fallback bevaras vid opålitlig
upplösning. Per-performance W/S/Arp UI-chip villkoras av samma scanners.


## Filstruktur (Y2L container)

### Fil-header (64 bytes, binärverifierad — se Appendix A.3 i engelska YSFC_FORGE_FULL_CONTEXT.md)

| Offset | Hex | Storlek | Fält | Notering |
|---:|---:|---:|---|---|
| 0 | 0x00 | 16 | Magic + null-pad | `YAMAHA-YSFC\x00\x00\x00\x00\x00` |
| 16 | 0x10 | 16 | Version + null-pad | `5.1.2` (Montage M / MODX M); `5.0.1` (MODX); `4.0.5` (Montage) |
| 32 | 0x20 | 4 | Katalogstorlek | `u32 BE` = antal_block × 8; katalogen börjar på 0x40 |
| 36 | 0x24 | 12 | Reserverad | alla `0xFF` |
| 48 | 0x30 | 4 | Library-info-längd | `u32 BE`; 241 bytes (Montage M / MODX M), 81 bytes (classic) |
| 52 | 0x34 | 8 | Reserverad | alla `0xFF` |
| 60 | 0x3C | 4 | Spar-räknare | `u32 BE`; ökar monotont — **inte** Unix-timestamp |

### EPFM Entry-post payload (binärverifierad)

| Rel | Storlek | Fält | Notering |
|---:|---:|---|---|
| 0 | 4 | Blob-storlek | `u32 BE` — DPFM-blob-storlek |
| 4 | 4 | DPFM-offset | `u32 BE` — offset inom DPFM-payload |
| 9 | 1 | Konstant | `0x40` (MODX validerar) |
| 11 | 1 | Destinations-slot | kompakt sekventiellt index (0, 1, 2, …) |
| 15 | 1 | Engine-bitar | `0x01`=AWM2/Drum, `0x02`=FM-X, `0x04`=AN-X; OR-kombinerat |
| 16 | 1 | Käll-flagga | `0x00`=ESP Plugin, `0x02`=MODX hardware |
| 27 | var | Namnsträng | `"{idx}:{kort_namn}:{visnings_namn}\0"` NUL-terminerad ASCII |

Namnsträngsformat: `"{slot_index}:{kort_namn}:{visnings_namn}\0"`. **Tredje fältet** är det faktiska visningsnamnet som visas i MODX/ESP Plugin (matchar `blob[4:]`). Andra fältet är ett kort kategorinamn. Exempel: `"0:Italian XL:Italian Grand XL\0"`.


**v4.x-formatnotering (Montage classic `4.0.5` / MODX classic `5.0.1`):** Engine-type-byten sitter på `blob[6698]`, inte `blob[6700]`. EPFM directory-struktur skiljer sig — se avsnitt 1.2a i YSFC_FORGE_FULL_CONTEXT_sv.md. Använd alltid EPFM `rec[15]` som engine-källa före `blob[6700]` när filversion är okänd.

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

**Filoffset → blob-offset:** `blob = filoffset − start på DPFM Data-payloaden` (691 i en fil med en performance).

---

## Part Common (5765 byte per part, alla motorer)

Part N börjar på blob `6701 + (N-1)*5765`; layouten är **identisk för AWM2, FM-X, AN-X och Drum** (uppmätt i ESP för alla fyra motorerna). Ett urval fält nedan; den kompletta tabellen (226 parametrar med kodningar) finns i [`ESP_ENGINE_REFERENCE_sv.md`](ESP_ENGINE_REFERENCE_sv.md) §5.

| Abs (part 1) | Rel | B | Parameter | Visning | Kodning |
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
| 6843 | 142 | 1 | Envelope Follower Attack | 1ms … 40ms | tabell |
| 6845 | 144 | 1 | Envelope Follower Release | 10ms … 680ms | tabell |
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

Övriga Part Common-fält som verktygen använder (inte ESP-parametrar): mono/poly rel +38, part portamento switch rel +39, element count rel +200, pitch bend range rel +212/+214, portamento time/mode rel +220/+222, Part After Touch rel +600.

**Länkmarkörer** rel +5763/+5764: part 1…P−1 har `(1, nästa parts motorkod)`; sista parten har `(magic för part 1:s motor, 0)`.

---

## Motorpool

```
6695                    P = antal parter (1–16)
S = 6701 + P*5765 - 6   första motorblocket
block N                 S + Σ storlek(block 1 … N-1)
ESP-rel 0 i block N     blockstart + 5
```

| Motor | Kod | Magic (u32 BE på blockstart + 1) | Blockstorlek |
|---|---:|---:|---:|
| AWM2 | 0 | Element Count 1–128 | 4 + 313·n (8 → 2508) |
| Drum | 1 | 73 | 4968 |
| FM-X | 2 | 82 | 1148 |
| AN-X | 3 | 110 | 689 |

En Y2L-blob slutar med en `00` efter sista blocket (13150 byte för en AN-X-part). Ett ESP-state lägger till utfyllnad till en 4-bytegräns och `00 00 00 00 01 00 00 00`. Varje block är en kedja av delblock med u32-längdprefix; varje oscillator, filter, operator och element börjar med 39 on/off-flaggor (default 1). Ändra aldrig ett längdfält; skriv hög byte i element-/key-fält på 2 byte som 0 utom för waveform, cutoff och HPF. Detaljer: [`ESP_ENGINE_REFERENCE_sv.md`](ESP_ENGINE_REFERENCE_sv.md) §2–3, §10.

Abs-värdena nedan gäller part 1 i en enparts-performance (ESP-rel 0 = 12465). För andra parter: `esp_layout.field_offset()` i `serializer/esp_layout.py`.

---

## AWM2 Engine

Element n:s data = blockstart + 9 + (n−1)·313 (element 1 = **12469**). Delblock 1 (rel 0–42) innehåller u8-switchar och de 39 flaggorna; delblock 2–5 innehåller u16 LE-fält. Status: **A** = hörbar effekt bekräftad i ESP, **R** = intervall bekräftat, **S** = offset känd utan hörbar bekräftelse.

| Rel | B | Fält | Kodning / intervall | Status |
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

Filter Type använder FM-X-filterlistan (0 LPF24D … 21 Thru; `ysfc_enums.FILTER_TYPES_M`). XA Control: 0 Normal, 1 Legato, 2 Key Off, 3 Cycle, 4 Random, 5 A.SW Off, 6 A.SW1 On, 7 A.SW2 On.

---

## FM-X Engine

ESP-rel 0 = 12465. Operator n:s data = ESP-rel 207 + (n−1)·123 (OP1 = **12672**). Coarse/Fine ligger på operator-rel 4/6.

### Pre-operator-området, filter och FEG

| Abs (part 1) | Rel | B | Parameter | Visning | Kodning |
|---:|---|---|---|---|---|
| 12465 | 0 | 1 | Random Pan Depth | 0 … 127 | raw = v |
| 12467 | 2 | 1 | Alternate Pan Depth | L64 … R63 | raw = v +64 |
| 12469 | 4 | 1 | Scaling Pan Depth | -64 … +63 | raw = v +64 |
| 12471 | 6 | 1 | Key On Delay Time Length | 0 … 127 | raw = v |
| 12473 | 8 | 1 | Key On Delay Tempo Sync Switch | OFF … ON | 0=OFF, 1=ON |
| 12475 | 10 | 1 | Key On Delay Note Length | 1/16 … 1/4 x 8 | enum 5=1/16 … 21=1/4 x 8 |
| 12477 | 12 | 1 | Pitch Velocity Sensitivity | -64 … +63 | raw = v +64 |
| 12479 | 14 | 1 | Random Pitch Depth | 0 … 127 | raw = v |
| 12481 | 16 | 1 | Pitch Key Follow Sensitivity | -200% … +200% | tabell |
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
| 12601 | 136 | 1 | Filter Cutoff Key Follow | -200% … +200% | tabell |
| 12619 | 154 | 1 | HPF Cutoff Key Follow | -200% … +200% | tabell |

### Operator (OP1; OPn = + 123·(n−1))

| Abs (part 1) | Rel | B | Parameter | Visning | Kodning |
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

Key k:s data = blockstart + 9 + (k−1)·68 (key 1 = **12469**); key k spelar MIDI-not 23 + k (key 1 = not 24 = C0 med C3 = 60, key 73 = not 96). Drum-parter använder den gemensamma Part Common-layouten ovan. Alla key-fält är u16 LE.

| Rel | B | Fält | Kodning / intervall | Status |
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

ESP-rel 0 = 12465. Oscillatordata OSC1 **12626**, OSC2 12751, OSC3 12876 (stride 125); filterdata F1 **13005**, F2 13082 (stride 77); modifier-data 13116.

### Pre-oscillator-området

| Abs (part 1) | Rel | B | Parameter | Visning | Kodning |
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

| Abs (part 1) | Rel | B | Parameter | Visning | Kodning |
|---:|---|---|---|---|---|
| 12626 | 0 | 1 | Oscillator Wave | Saw1 … Sine | 0=Saw1, 1=Saw2, 2=Square, 3=Triangle, 4=Sine |
| 12628 | 2 | 1 | Oscillator Octave | 64' … 1' | 0=64', 1=32', 2=16', 3=8', 4=4', 5=2', 6=1' |
| 12630 | 4 | 2 | Oscillator Pitch | -1200cent … +1200cent | tabell |
| 12632 | 6 | 2 | Oscillator Pitch EG Depth | -4800cent … +4800cent | tabell |
| 12634 | 8 | 2 | PEG Depth / Vel Sensitivity | -255 … +255 | raw = v +256 |
| 12636 | 10 | 2 | Oscillator Pitch LFO Depth | -4800cent … +4800cent | tabell |
| 12638 | 12 | 1 | Oscillator Self Sync Pitch | 0cent … 4800cent | raw = 0.04·v |
| 12640 | 14 | 2 | Sync Pitch Vel Sensitivity | -255 … +255 | raw = v +256 |
| 12642 | 16 | 2 | Osc Self Sync EG Depth | -4800cent … +4800cent | raw = 0.04·v +256 |
| 12644 | 18 | 2 | Osc Self Sync LFO Depth | -4800cent … +4800cent | raw = 0.04·v +256 |
| 12646 | 20 | 1 | Oscillator Pulse Width | 1.0% … 99.0% | tabell |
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

| Abs (part 1) | Rel | B | Parameter | Visning | Kodning |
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

| Abs (part 1) | Rel | B | Parameter | Visning | Kodning |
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

Part Common-AEG-offseten (6849–6855, raw = v + 64) och AN-X Amplitude EG (12553–12561) är separata kontroller.

---

## Control Assign

**Common Control Assign (CA_PERF):** 32 slots × 22 bytes, abs 2451..3154, följt av en 24-byte-trailer
**Part Control Assign (CA_PART):** 32 slots × 22 bytes, Part Common rel 1519..2222 (abs 8220 för Part 1), följt av en 24-byte-trailer

### Slot-struktur (22 bytes)

Verifierat från `Test-AWM2-Control-ControlAssign-Source_ModWheel_…`, `Test-AWM2_Part_ControlAssign_destination1-8`, `AWM2_00_Init_CA_Source_AsgnKnob1..8`, `CA_CurveType_*`, `CA_Param1_8` och de Control Assign-rader som Sysex Converter skriver.

| Rel | Fält | Encoding | Default |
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

### Destination encoding (kritiskt!)

Destination består av **två bytes**: `destination_lo` (+5) och `destination_hi` (+6). Tillsammans utgör de ett index i den auktoritativa 414-entries-listan `CONTROLLER_DESTINATIONS` (`ysfc_enums/controllers.py`):

```
CONTROLLER_DESTINATIONS_idx = destination_lo + destination_hi * 256
```

- För destinationer med index **0..255**: skriv värdet i `destination_lo`, `destination_hi=0`
- För destinationer med index **256..511** (Performance, MS, Arp, Per-Part Assign Knobs): skriv `destination_lo = (idx − 256)`, `destination_hi = 1`

### Destination-snabbreferens (verifierad subset)

För komplett lista, se `ysfc_enums/controllers.py` (CONTROLLER_DESTINATIONS, 414 entries).

| Lo | Hi | Idx | Destination | Status |
|---:|---:|---:|---|:---:|
| 1 | 0 | 1 | InsA Param 1 (default) | ★★★★★ |
| 2..24 | 0 | 2..24 | InsA Param 2..24 (linjärt) | ★★★★★ |
| 25 | 0 | 25 | InsB Param 1 (specifikt param# i CA+11) | ★★★★★ |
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

### Part After Touch — Part Common rel 600..663 (abs 7301..7364 för Part 1)

Separat 4-slot register med egen 16-byte stride. Egen mindre destination-enum.

| Rel | Fält | Encoding | Default |
|---:|---|---|---:|
| +0 | enabled | bool | 0 |
| +2 | destination | enum | 1 (Pitch; 9=FilterCutoff) |
| +6 | param2 | u8 | 0 |
| +8 | param1 | u8 | 5 |
| +10 | curve_type | enum | 0 |
| +12 | polarity | enum | 0 (Uni=0, Bi=1) |
| +14 | (192 i alla observerade slots; motsvarar CA depth) | u8 | 192 |

---

## Multi/GM 16-part-filer

Multi/GM-filer använder samma multi-part-arkitektur som standard multi-part-Y2L-filer:

```
Performance Common              6701 bytes
16 × Part Common               92240 bytes (stride 5765)
Engine pool                    42583 bytes (15 × AWM2_stride + 1 × Drum_stride)
DPFM total                    141536 bytes
```

I en Multi/GM Init-fil är Part 1–9 och 11–16 AWM2 (Concert GrandPiano), och Part 10 är Drum (Standard Drum Kit). De 73 drum keys för Part 10 startar på filoffset 122261.

Multi/GM stöds av befintlig multi-part-kod via `SUBBLOB_POINTER_REL = (5763, 5764)` och `get_subblob_pointer_pos()`. Inga nya fält eller strukturer behövs i serializern.

---

## Encoding-konventioner

| Notation | Beskrivning | Default |
|---|---|---:|
| direct | raw = UI-värde | varierar |
| c64 | UI = raw − 64 | 64 |
| c128 | UI = raw − 128 | 128 |
| c50 | UI = raw − 50 | 50 |
| MIDI | C-2 = 0, C-1 = 12, ..., C3 = 60, ..., G8 = 127 | varierar |
| bool | 0 = Off, 1 = On | varierar |
| enum | enum-mappad | varierar |
| u16le | little-endian 16-bit | varierar |

---

## NOISE-bytes (filtreras vid diff-analys)

Alltid:
`{22-24, 60-63, 66, 232, 234, 488, 6705-6725}`

Plus CRC/save-bonus:
`{710-711, 7411-7412}`

EC-känsliga hash-bytes (vid Element Count-ändringar):
`{103, 110, 111, 375, 673}`

Inte brus (ESP-verifierade parametrar): 102 Unit Multiply, 184–199 Super Knob-värde per scen, 396–399 Reverb-parametrar 9–10, 670/671 Super Knob-värde, 674–721 Assign Knob Left/Mid/Right, 7167/7168 Part 1 Arp 3 Type, 7419 Part 1 Scene 1 Kbd Ctrl.

För Drum-specifik testning, filtrera även:
`{filoffset 680-720, filoffset 7380-7400}` (DPFM sub-blob header brus)

Serializern (`diff_dpfm()`) ignorerar blob-offseten i `NOISE`: 23, 24, 51, 387, 698, 699, 6723–6725, 7399, 7400 (sparräknare och part-namnets hash). Listorna ovan är de bredare mängder som används vid manuell analys.
