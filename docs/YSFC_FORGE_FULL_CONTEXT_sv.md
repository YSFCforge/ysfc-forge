# YSFC Forge — Full Context

*MODX M8 firmware 3.0 + ESP Plugin v3.0*
*Underlag: 2010+ binärverifierade testfiler*

---

## Aktuell status

| Engine | Mappade fält | Status |
|---|---:|---:|
| **AWM2** (per element × 8..128) | 128 fält + 8 [INTERN] | ✅ **Verifierad** |
| **AN-X** (engine totalt) | 171 fält + 458 [INTERN] | ✅ **Verifierad** |
| **FM-X** (Pre-OP + 8 × OP) | 141 fält + 863 [INTERN] | ✅ **Verifierad** |
| **Drum** (per key × 73) | 27 key-fält + 27 Part Common | ✅ **Verifierad** |
| **Part Common** | 88 fält (AWM2/FM-X/AN-X) + 6 (Drum) | ✅ **Kärna verifierad** |

**Total fält-positioner i serializer:** ~2057
**Testkorpus:** 2010+ binärverifierade filer

Alla fyra engines är binärverifierade (alla kända parametrar). Multi/GM 16-part-filer stöds (15 AWM2 + 1 Drum på Part 10, via multi-part-arkitekturen).

**Strukturell insikt: Drum-engine har egen Part Common-layout**

Drum delar inte det universella AEG-offset-blocket (rel +144..+150) som AWM2/FM-X/AN-X. För Drum gäller istället:
- Rel +126..+132 = drum AEG (Attack/Decay/Sustain/Release, c64)
- Rel +144/+146 = drum filter cutoff/resonance (c64)

Tolkningen av Part Common rel +126..+158 styrs av engine_type. Den delade AEG-block-arkitekturen gäller alltså bara för tre av fyra engines.

**Om AN-X coverage:** AN-X-engine är fundamentalt annorlunda än AWM2. AWM2 är en sample-spelare där 8 identiska element delar struktur — varje byte tenderar att vara en direkt UI-parameter. AN-X är en analog-modell med komplex modulation-routing: av engine-poolens 684 bytes är 458 firmware-konstanter ([INTERN]) inklusive routing-matriser och lösa flaggor. De 171 UI-fälten täcker alla user-editable parametrar.

---

## Aktuell format- och exportmodell

YSFC Forge behandlar de Yamaha-filfamiljer som stöds som separata men närbesläktade layouter:

| Familj | Typiska versioner | Filändelser | Aktuell roll |
|---|---|---|---|
| MODX M / MONTAGE M long layout | `5.1.x` moderna exporter | `.Y2L`, `.Y2U` | Primärt native exportmål |
| MONTAGE M short layout | `4.1.x` / `.X2L`-liknande layout | `.Y2L`, `.X2L`-liknande källor | Experimentell Performance-import; expanderas till long-layout Y2L/Y2U |
| Legacy MONTAGE | `4.0.x` | `.X7L`, `.X7U` | Experimentell Performance-import/konvertering |
| Legacy MODX / MODX+ | `5.0.x` | `.X8L`, `.X8U` | Experimentell Performance-import/konvertering |

Library Builder exporterar valda Performances och de beroenden de kräver. Verktyget försöker inte klona komplett biblioteksstate. Live Sets, Patterns, Favorites och enhetsmetadata ligger utanför aktuell export-scope.

### Aktuell Library Builder-konvertering

| Källtyp | Engines | Beroenden | Notering |
|---|---|---|---|
| Native long `.Y2L`/`.Y2U` | AWM2, FM-X, AN-X, Drum | Selektiva waveforms, samples, arpeggios | Primär stödd väg |
| Legacy `.X7L`/`.X8L` | AWM2, FM-X, Drum | Selektiva waveforms, samples, arpeggios | Konverteras till modern Y2L DPFM-layout |
| MONTAGE M short-layout `.X2L`-liknande filer | AWM2, FM-X, AN-X, Drum | Konverteras när de refereras genom stödda sektioner | Short common/part/engine-regioner expanderas till long-layout Y2L |

AN-X stöds fullt ut i det moderna Y2L/Y2U-målformatet. AN-X förväntas normalt inte förekomma i legacy MONTAGE/MODX `.X7L`/`.X8L`-bibliotek; okända classic part-typer behandlas som ej stödda classic engines.

### Aktuell Y2L/User-Arp-exportmodell

User Arps hanteras både som beroendedata och som playback-/scene-state. Den aktuella exportvägen:

- remappar EARP/DARP-ID:n globalt i den exporterade målfilen
- skriver om scene-level arpeggio-referenser till kompakta 0-baserade ID:n
- skriver Arp Master-state för importerade classic-Performances med aktiva arp-referenser
- undviker att classic import-state-bytes mappas till Part Mute
- använder inte Arp Play Only som ersättning för Arp Master
- nollar classic import-state-bytes som kan påverka uppspelning där ESP-referensexporter visar dem nollade

Detta är den aktuella modellen för exporter där filen laddar men User-Arp-drivna scenes annars skulle bli tysta eller spela fel.

## Performance ↔ Waveform / Sample / Arpeggio-koppling

Selektiv export kopierar bara de beroenden som en vald uppsättning performances faktiskt använder. En giltig Y2L kräver att katalog-ID:n är en **kontinuerlig sekvens**, så exporten både kopierar de refererade beroendena och renumrerar dem, och skriver om blob-referenserna så att de matchar.

**Referensmodell.** En performance refererar en USER-waveform via en fast byte-struktur i DPFM-blobben. Två kodningar finns (båda byte-verifierade mot ESP-facit och kontrollerade CFX-en-ändrings-par):

- `SIG_A`: `00 00 00 28  01(bank)  XX  YY  00  [ID]  00 01 00 01` — element-slot
- `SIG_B`: `01 00 00 00  01 00 0C 00  [ID]  00 40` — element-config

Byten efter `0x28` är **bank**: `0x01` = USER-waveform (`[ID]`-byten indexerar EWFM/EWIM-katalogen), `0x00` = preset/ROM (ignoreras). `XX YY` varierar (`00 00` eller `00 01`); båda matchas. `[ID]` är en enda byte. Katalog-ID:t ligger i `recPayload[10:12]` (big-endian u16) i varje EWFM/EWIM `Entr`-post.

**Renumreringsregeln.** Samla unika refererade gamla ID:n, sortera dem, tilldela nya ID:n `1..N` (1-baserat för waveform/sample). Skriv om varje `[ID]`-byte i varje behållen performance-blob gammalt→nytt, och skriv de nya ID:n i de ombyggda EWFM/EWIM `recPayload[10:12]`. Ren renumrering rör **endast** `[ID]`-byten — bank/Field-2-byte rörs inte.

**Arpeggios.** Arp-referenser ligger i separata (`80 00 …`) element-pitch-block med en egen 0-baserad ID-rymd. Arp-refs sitter efter en serie `80 00`-par (pitch-tabell) och valfri `00`-padding, som ett eller flera `[ARP_ID] 2f`-par (ref kan upprepas upp till 4×); `ARP_ID` är en enda byte < 21. Renumreringsregeln är identisk med waveform men **0-baserad**: sortera de unika refererade arp-ID:n, tilldela `0..N-1`. EARP/DARP byggs om selektivt med de nya ID:n; varje behållen performance-blob får sina arp-`[ID]`-byte ompekade gammalt→nytt.

**Beroende-sektionsstorlek.** Y2L-beroende-sektioner storleksanpassas **exakt** efter payload; MODX avvisar varje storleksfält-/data-slack. Varje dep-sektion (EWFM, DWFM, EWIM, DWIM, EARP, DARP), DPFM-performance-poolen och EPFM-performance-indexet storleksanpassas alla till byten med uniform 8-byte-per-blob-framing ackumulerat, sedan `exactSize(n) = Σ(8 + payload) − 4 + 8` (dra av den enda 4-byte-första-blob/post-överräkningen, lägg till sektionsheadern). Ett minimalt Init/en-posts-golv behålls för tomma urval.

**Containerstruktur.** En giltig library-fil använder ESP:s exakta 12-chunk-layout (`EPFM EWFM EARP ESYS EFVT EWIM DPFM DWFM DARP DSYS DFVT DWIM`, inga ECRV/ELST/DCRV/DLST-stubbar). `u32@0x20` = chunk-antal × 8.

**Per-fil-byggstämpel.** `u32@0x3c` är en per-fil-byggstämpel som också är inbäddad som u16 före varje EPFM/EWFM/EARP-namn. Den måste vara samma familj inom en fil; den syntetiska headerns `0x3c` sätts till källfilens `0x3c`. EPFM-post byte[11] = destinations-slot-index (kompakt `0,1,2,3` för en 4-perf-export).

**DWFM sample-index.** Varje DWFM-blob är `[4-byte header][N × 64-byte sub-poster]`; vid blob-offset `60 + 64·k` finns ett 4-byte little-endian sample-data-index. Det måste vara en ren stigande räknare `value[i] = base + i`, där `base` är första blob-sub-postens ursprungliga 4-byte LE-värde och `i` ökar en gång per sub-post över alla blobbar i ordning (full 32-bit LE).

**Fast directory-region.** En giltig YSFC library-fil har en fast directory-region: poster från `dirOff` (0x40), FF-padding, en enda `0x00`-separator vid `dirOff+0x150` (= 0x190), och första chunk vid `dirOff+0x151` (= 0x191). MODX beräknar varje chunks position utifrån denna fasta region.

**Per-performance beroende-taggar (UI).** Varje performance-rads W/S/Arp-chip villkoras på om just den performancen faktiskt refererar beroendet, via samma binärverifierade scanners som driver den selektiva exporten (`scanWaveformRefPositions` / `scanArpRefPositions`). EWFM/EWIM delar ID-rymd, så waveform-refs villkorar både W och S; arp-refs villkorar Arp. Om en blob inte kan läsas faller koden tillbaka till fil-nivå. Per-performance-infokolumnen visar endast engine-etiketten (`AWM2`/`FM-X`/`AN-X`).

**Hjälpfunktioner:** `scanWaveformRefPositions`, `scanArpRefPositions`, `renumberPerfBlob`, `setRecPayloadId`, `resolveFileWaveformRefs`, `resolveFileArpRefs`, `getDepsForSelection`, `buildSyntheticY2LBuffer`, `buildDepPayload`, `cloneAndPatchOffLen`, `buildDPFMPayload`, `buildEPFMPayload`, `calcSyntheticDimensions`, `exportMergeToY2L`, `createSyntheticBaseFile`. En konservativ kopiera-allt-fallback bevaras vid varje opålitlig upplösning (parsningsavvikelse, blob < 12000 B, noll refs trots pool, eller ett refererat ID som saknas i en sektionskatalog). Om den valda basfilen också är en källa till någon vald performance tvingas en syntetisk container (`baseIsSource`).

---


## Förord — Hur detta dokument läses

Detta är en **clean, deduplicerad master-referens** för YSFC-formatet. Varje fält listas EN gång med korrekt position, default, encoding och stjärnbetyg.

**Sanningskällor i prioritetsordning:**

1. **Binärverifierat med testfil ★★★★★** — diff-bevisat. Detta är auktoritativt.
2. **Härlett från officiell Yamaha-källdata (★★★★☆)** — Effect Type List, MIDI tabell, etc.
3. **Predikterat från etablerat mönster (★★★☆☆)** — stride-extrapolering, deduktion.
4. **[STRUKT]** — strukturellt karaktäriserat men ej UI-mappat.
5. **[INTERN]** — MODX-internt, ej user-editable (ignoreras vid edit).

**Förkortningar:**

```
u8       = unsigned 8-bit byte
u16le    = unsigned 16-bit little-endian (lo + hi*256)
u32be    = unsigned 32-bit big-endian
c64      = center=64       (raw = UI + 64)
c128     = center=128      (raw = UI + 128)
c256     = center=256      (u16le, raw = UI + 256)
c50      = center=50       (raw = UI + 50)
c504     = center=504      (u16le, AN-X pitch cents)
direct   = raw = UI-värde direkt
bool     = 0=Off, 1=On
enum     = uppräknat värde
```

**Koordinatsystem:**

Alla absoluta offsets är `blob[+N]` relativt **performance-blobens början** (där `blob[0..3] = 00 00 00 15`). Detta är samma som `dp[N+12]` om man räknar från DPFM-payload-start.

---

## Innehåll

1. Y2L filformat-arkitektur
2. Container — EPFM / DPFM / ESYS / EFVT / ELST
3. Sub-blob universell modell
4. Engine-pool (multi-part)
5. Performance Common (Sub-blob 1)
6. Part Common (Sub-blob 2..N)
7. Receive Switch per part
8. Common Assigns (CA-strukturer)
9. Scene Structures
10. MS Sequencer
11. Engine-data: AN-X
12. Engine-data: AWM2
13. Engine-data: FM-X
14. Engine-data: Drum
15. Insertion FX
16. Smart Morph
17. UI-element EJ I BLOB
18. Kvarvarande okartlagda regioner
19. Modified/Noise-flaggor (filtrera vid diff)
20. Helper-funktioner (serializer)
21. Verifieringsstatus och testfil-register

---

# 1. Y2L filformat-arkitektur ★★★★★

Y2L/Y2U-filformatet består av en 64-byte fil-header följt av en alternerande sekvens av "Entry" (E*) och "Data" (D*) chunks. Varje E-chunk indexerar entries; varje D-chunk innehåller motsvarande data.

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

`.Y2L` (Library file) och `.Y2U` (User file) är byte-för-byte identiska — bara filändelsen skiljer (ESP-pluginet använder ändelsen för att avgöra vilken import-dialog som ska visas).

## 1.1 File header (64 bytes) ★★★★★

Binärverifierad mot 1930+ filer (Appendix A.3 i engelska versionen). Tidigare versioner av den här tabellen hade fel fältstorlekar och offset — korrekt layout nedan.

| Offset | Hex | Storlek | Fält | Notering |
|---:|---:|---:|---|---|
| 0 | 0x00 | 16 | Magic + null-pad | `YAMAHA-YSFC\x00\x00\x00\x00\x00` (11 bytes ASCII + 5 noll-bytes) |
| 16 | 0x10 | 16 | Version + null-pad | `5.1.2\x00…` för Montage M / MODX M; `5.0.1` för MODX classic; `4.0.5` för Montage classic |
| 32 | 0x20 | 4 | Katalogstorlek | `u32 BE` = antal_block × 8; katalogen börjar alltid på 0x40 |
| 36 | 0x24 | 12 | Reserverad padding | alla `0xFF` |
| 48 | 0x30 | 4 | Library-info-längd | `u32 BE`; 241 bytes baseline (Montage M / MODX M), 81 bytes (classic) |
| 52 | 0x34 | 8 | Reserverad padding | alla `0xFF` |
| 60 | 0x3C | 4 | Spar-räknare | `u32 BE`; ökar monotont per export — **inte** Unix-timestamp |

Spar-räknaren vid 0x3C är del av noise-setet (filtreras vid diff-analys). Den är också inbäddad som `u16` före varje EPFM/EWFM/EARP-postnamn — båda måste stämma överens annars avvisar MODX filen. Katalogen börjar alltid på absolutoffset `0x40` oavsett katalogstorlek-fältets värde.

## 1.2 EPFM chunk ★★★★★

EPFM (Entry Performance) är performance-indexet. Den innehåller en fast header följt av en Entry-record per performance i filen.

```
EPFM chunk-header   (8 bytes: 'EPFM' + storlek u32 BE)
count               (4 bytes u32 BE: antal Entry-poster)
'Entr'              (4 bytes: global typ-tagg; fungerar också som tagg för första posten)
rec1_storlek        (4 bytes u32 BE)
rec1_data           (rec1_storlek bytes)
'Entr' rec2_storlek rec2_data     ← efterföljande poster har var sin 'Entr'-tagg
…
```

Obs: den **första** posten har ingen egen föregående `Entr`-tagg — den globala taggen vid byte [4:8] fyller den rollen. Post 2..N har var sin `Entr`-tagg.

Varje Entry-posts payload (binärverifierad mot MODX M-filer):

| Rel | Storlek | Fält | Notering |
|---:|---:|---|---|
| 0 | 4 | Blob-storlek | `u32 BE` — storleken på performance-blobben i DPFM |
| 4 | 4 | DPFM-offset | `u32 BE` — offset inom DPFM-payload |
| 8 | 1 | Konstant | `0x00` |
| 9 | 1 | Konstant | `0x40` (MODX validerar detta fält) |
| 10 | 1 | Konstant | `0x00` |
| 11 | 1 | Destinations-slot | kompakt destinations-index (0, 1, 2, … för sekventiell export) |
| 12 | 1 | Konstant | `0x00` |
| 13 | 1 | Multi-engine-flagga | `0x00` (förenklat) |
| 14 | 1 | Konstant | `0x00` |
| 15 | 1 | Engine-bitar | `0x01`=AWM2/Drum, `0x02`=FM-X, `0x04`=AN-X; OR-kombinerat för multi-engine |
| 16 | 1 | Käll-flagga | `0x00`=ESP Plugin-export, `0x02`=MODX hardware-export |
| 17 | 1 | Konstant | `0x00` |
| 18 | 1 | Kategori | `0x01`=default |
| 19 | 6 | Padding | alla `0x00` |
| 25 | 1 | Konstant | `0x30` |
| 26 | 1 | Slot-flagga | `0x00` (förenklat) |
| 27 | var | Namnsträng | `"IDX:KortNamn:VisningsNamn\0"` — NUL-terminerad ASCII |

Namnsträngens format är `"{slot_index}:{kort_namn}:{visnings_namn}\0"`. **Visningsnamnet** (tredje fältet) är det namn som MODX och ESP Plugin visar — det matchar `blob[4:]` exakt. **Kortnamnet** (andra/mellersta fältet) är en förkortad kategorietikett för internt bruk och är INTE visningsnamnet. Exempel: `"0:Italian XL:Italian Grand XL\0"` — kortnamn `"Italian XL"`, visningsnamn `"Italian Grand XL"`.

Obs: tidigare versioner av denna dokumentation hade fältordningen omvänd (beskrevs som `"IDX:LångtNamn_paddat:KortNamn\0"`). Den beskrivningen var felaktig.

För en single-performance-fil innehåller EPFM exakt en Entry-record. För library-filer med flera performances finns en Entry per performance.

## 1.2a v4.x-filformatsskillnader (Montage classic / MODX classic) ★★★★☆

Filer med versionssträng `4.0.5` (Montage classic) eller `5.0.1` (MODX classic) skiljer sig från v5.x-layouten på två viktiga sätt:

**EPFM directory-struktur:** I v4.x-filer är EPFM-chunken på `d[64]` själva directory-strukturen — dess payload innehåller chunk-pekare (EARP, ESYS, EFVT, DPFM, …), inte Entr-poster. Den faktiska EPFM-chunken med Entr-poster är inbäddad längre in i filen (typiskt runt offset `0x171`) och finns inte listad i directory. För att hitta den: skanna framåt från offset ~200 efter nästa `'EPFM'`-tag med giltig `count + 'Entr'`-payload.

**Engine-type-bytens offset:** I v4.x-blobbar sitter engine-type-byten på `blob[6698]`, inte `blob[6700]` som i v5.x. Sub-blob-separatorn `0x00000015` följer direkt på `blob[6699:6703]`.

**Rekommendation:** Använd alltid EPFM `rec[15]` (engine bits: `0x01`=AWM2/Drum, `0x02`=FM-X, `0x04`=AN-X) som primärkälla för engine-typ vid läsning av filer med okänd version — det är korrekt i både v4.x och v5.x. Använd `blob[6700]` bara som fallback för bekräftade v5.x-filer.

## 1.3 DPFM chunk ★★★★★

DPFM (Data Performance) innehåller den faktiska performance-datan. Chunk-headern följs av en sekvens av sub-blobs (en per performance).

```
DPFM header                       (8 bytes: 'DPFM' + storlek big-endian u32)
Sub-blob 1                        (Performance 1)
Sub-blob 2                        (Performance 2)
...
```

Varje sub-blob är själv en self-contained performance — se sektion 2 för sub-blob-strukturen.

För Multi/GM 16-part-filer innehåller DPFM en enda mycket stor sub-blob (~141 536 bytes) som representerar den 16-part-Performance.

## 1.4 ESYS / DSYS (System Settings) ★★★★★

ESYS/DSYS innehåller system-level-inställningar (master tune, MIDI-kanaler, MIDI-routing etc.). Dessa är typiskt konstanta över de flesta filer och redigeras inte via per-Performance UI.

För de flesta filtyper är ESYS 46 bytes och DSYS 1094 bytes.

## 1.5 EFVT / DFVT (Favorites) ★★★★★

EFVT/DFVT innehåller Favorites-bitmappen (vilka performances är markerade som favoriter). EFVT är typiskt 163 bytes; DFVT är 22 219 bytes.

Favorites-bitmappen uppdateras när användaren togglar en performance som favorit. Detta är en noise-region för performance-redigerings-diffs.

## 1.6 ELST / DLST (Live Set) ★★★★★

ELST/DLST innehåller Live Set-definitioner (vilken performance som är tilldelad till vilken slot i ett Live Set-bank). Dessa chunks saknas i single-performance-filer och finns med i fullständiga library-filer.

## 1.7 Filintegritet — INGA checksums ★★★★★

YSFC-formatet har **inga checksums eller integritetsverifiering**. Vilken byte som helst kan ändras utan att filen blir ogiltig (så länge den resulterande strukturen fortfarande är parsebar).

Detta har flera konsekvenser för editor-design:

### Bytes som ALLTID skiljer mellan två exports

När användaren sparar en performance två gånger utan ändringar kommer följande bytes ändå att skilja:

```
Date stamp:           offset 24      (4 bytes)
Save counter regions: 6715..6725     (~11 bytes)
Misc internal:        7167-7168, 7419
```

Dessa bytes är del av noise-setet och filtreras vid binär-diff-analys.

### Konsekvens för editor

Eftersom det inte finns någon checksum:
- Edits kräver ingen post-edit-fixup
- En modifierad fil är omedelbart giltig så länge strukturen är preserverad
- Längdändringar (t.ex. ändring av Element Count) kräver noggrann uppdatering av längd-beroende fält

### Risk: ingen integritetskontroll

Frånvaron av checksums betyder att en korrupt fil inte kan upptäckas av själva formatet — bara genom att försöka ladda den. Editor-implementationer bör:
- Alltid behålla en backup av originalfilen
- Verifiera round-trip (read → write → read) innan originalet förstörs
- Validera output genom att parse:a det igen innan saven betraktas som lyckad

---

# 2. Sub-blob universell modell ★★★★★

En sub-blob är en self-contained Performance-representation. Oavsett om filen innehåller en eller 256 performances, är varje Performance kodad som en sub-blob inuti DPFM.

## 2.1 Layout

```
Sub-blob 1: Performance Common         (6701 bytes — delad metadata)
Sub-blob 2: Part 1 Common              (5765 bytes)
Sub-blob 3: Part 2 Common              (5765 bytes)
...
Sub-blob N+1: Part N Common            (5765 bytes)
Engine pool                            (variabel storlek, beror på engine-mix)
```

I en single-Part Performance finns en Part Common (Sub-blob 2) plus ett enda engine-block. I en multi-Part performance har varje aktiv Part sin egen Part Common följd av sin egen engine-data i engine-poolen.

Sub-blob-antalet och Part-antalet är kodat i Entr-bitmasken (se sektion 3.7).

## 2.2 Sub-blob header (27 bytes) ★★★★★

Varje sub-blob börjar med en 27-byte header:

```
Bytes 0..3:    Sub-blob type marker
Bytes 4..7:    Sub-blob storlek (big-endian u32)
Bytes 8..N:    Variabel header (name-sträng etc.)
```

Den variabla headern inkluderar performance/part-namn och några metadata-fält. Den exakta layouten beror på om detta är Common-sub-bloben eller en Part-sub-blob.

## 2.3 Engine-typ-detection ★★★★★

Engine-typen för varje Part är kodad vid `blob[+6700]` (relativt performance blob-start):

```
0 = AWM2
1 = Drum
2 = FM-X
3 = AN-X
```

För multi-part-filer härleds engine-typen för efterföljande parts via sub-blob-pointer-modellen (se sektion 3.6).

## 2.4 Per-part adress-formel ★★★★★

För Part N (1-indexerad) inom en multi-part Performance:

```
Performance Common base = blob[0]              (6701 bytes)
Part N Common base = blob[6701 + (N-1) * 5765] (5765 bytes per part)
```

Så:
- Part 1 Common: bytes 6701..12465
- Part 2 Common: bytes 12466..18230
- Part 3 Common: bytes 18231..23995
- ...

För en single-Part Performance finns bara Part 1. Motorpoolen börjar på S = 6701 + P·5765 − 6 (se 3.3).

## 2.5 Verifiering ★★★★★

Den 5765-byte Part Common stride är verifierad genom:
- 16 × stride 5765 i Multi/GM 16-part-filer (verifierat)
- Flera multi-part Y2U-filer som visar identisk Part Common-struktur replikerad vid stride 5765
- Sub-blob-pointern vid rel +5763/+5764 (sektion 3.6) ligger alltid vid denna offset inom varje Part Common

## 2.6 Edit-flag-bytes per sub-blob

Varje sub-blob har interna edit-flag-bytes som ökar vid edit. Dessa är del av noise-setet och filtreras vid diff-analys:

- `blob[+6715]`: Performance edit counter (ökar vid varje Performance-save)
- `blob[+6716]`: Subtype counter
- `blob[+6721]`: Edit-relaterad byte

Dessa bytes ändras vid varje spar oavsett vilken parameter som redigerades.

---

# 3. Engine-pool (multi-part) ★★★★★

I multi-part-filer lagras engine-data i en delad pool efter alla sub-blobs.

## 3.1 Pool layout

Uppmätt i ESP (`ESP_ENGINE_REFERENCE_sv.md` §2): ett block per part i part-ordning. Varje block börjar med en `00`-byte (avslutningen av föregående struktur) följd av ett u32 big-endian magic-värde; ESP-rel 0 = blockstart + 5.

```
[00][u32 magic][motordata] [00][u32 magic][motordata] … [00]
```

En Y2L-blob slutar med en `00` efter sista blocket. Ett ESP-state har dessutom utfyllnad till en 4-bytegräns och `00 00 00 00 01 00 00 00`.

## 3.2 Blockstorlekar ★★★★★

| Engine | Magic | Blockstorlek i poolen | Motordata (block − 5) |
|---|---:|---:|---:|
| **AN-X** | 110 | 689 | 684 |
| **AWM2** | element-platser n (8–128) | 4 + 313·n (8 → 2508) | 313·n − 1 |
| **FM-X** | 82 | 1148 | 1143 |
| **Drum** | 73 | 4968 | 4963 |

## 3.3 Poolens startadress

```python
S = 6701 + P * 5765 - 6      # P = blob[6695]
```

En part: S = 12460, ESP-rel 0 = 12465. Multi/GM med 16 parter: S = 98935.

## 3.4 Blockets början ★★★★★

Blocket börjar `00` + u32 BE magic: AN-X `00 00 00 00 6E`, FM-X `00 00 00 00 52`, Drum `00 00 00 00 49`, AWM2 `00 00 00 00 08` (8 element-platser; 16/32/64/128 med fler). Magic-värdet är antalet element/keys respektive längden på det första delblocket.

## 3.5 Adressering i poolen

```python
block_start(N) = S + sum(block_size(part k) for k in 1..N-1)
esp_rel0(N)    = block_start(N) + 5
```

`serializer/esp_layout.py`: `walk_engine_blocks(blob)` läser blockkedjan (blandade motorer och alla AWM2-elementantal) och `field_offset()` ger adressen till ett fält i en valfri part.

## 3.6 Multi-part "linked list"-pointer-modell ★★★★★

Varje Part Common innehåller en 2-byte pointer som avgör om detta är sista Part och vilken engine nästa Part använder:

```
SUBBLOB_POINTER_REL = (5763, 5764)
```

För Part N:s Part Common (placerad vid `blob[6701 + (N-1) * 5765]`), är pointer-byten på:

```
pos_marker = 6701 + (N-1) * 5765 + 5763
pos_next   = 6701 + (N-1) * 5765 + 5764
```

**Decoding:**

```python
marker = blob[pos_marker]
next_val = blob[pos_next]

if marker == 1:
    # Inte sista Part; next_val identifierar Part N+1:s engine-typ
    # next_val: 0=AWM2, 1=Drum, 2=FM-X, 3=AN-X
    is_last = False
    next_engine = ENGINE_TYPE_VALUES[next_val]
else:
    # Detta ÄR sista Part; marker ÄR engine-typ-magic-byten för Part 1
    # marker: 8=AWM2, 110=AN-X, 82=FM-X, 73=Drum
    is_last = True
    part1_engine = ENGINE_MAGIC_TO_NAME[marker]
```

Detta betyder:
- Varje Parts pointer berättar engine-typen för NÄSTA Part (om någon)
- SISTA Part:s pointer wrap:ar runt och berättar engine-typen för Part 1
- Detta bildar en cirkulär linked list av engine-typer

## 3.7 Entr-bitmask för aktiva parts ★★★★★

Antalet aktiva Parts är kodat i en Entr-record-bitmask inom EPFM. Denna bitmask har en bit per Part (1 = aktiv).

För en 16-Part Multi/GM-fil är alla 16 bitar satta. För en single-Part Performance är bara bit 0 satt.

## 3.8 Helper-API för multi-part-pointer

```python
SUBBLOB_POINTER_REL = (5763, 5764)
ENGINE_MAGIC_BYTES  = {'ANX': 110, 'AWM2': 8, 'FMX': 82, 'Drum': 73}

def get_subblob_pointer_pos(part_idx):
    """Position för Part N:s pointer (1-indexerat)."""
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

## 3.9 Multi/GM 16-part-filer ★★★★★

**Multi/GM file type** är YSFC 16-part multitimbral-konfigurationen. Den används som en GM-kompatibel tongenerator (Multi/GM Performance med drums tilldelat till Part 10 enligt GM-standarden).

**Filstrukturen följer den dokumenterade multi-part-modellen exakt:**

| Komponent | Storlek | Innehåll |
|---|---:|---|
| Performance Common (sub-blob 1) | 6701 bytes | Standard Performance Common |
| 16 × Part Common (sub-blobs 2-17) | 5765 bytes vardera = 92240 bytes | Stride 5765 mellan parts |
| Engine pool | 42583 bytes | 15 × AWM2 (2508) + 1 × Drum (4968) from S = 98935, plus the closing `00` |
| **DPFM total** | **141536 bytes** | Verifierat |

**Empiriskt verifierat:**

- 16 förekomster av "Concert GrandPiano" (AWM2 default-waveform-namn) med stride 5765 mellan Part Common-instanser
- Stride hoppar till 11530 (2 × 5765) mellan Part 9 → Part 11 eftersom Part 10 är Drum (har annat default-waveform-namn)
- 73 drum keys på fo 122261 (Part 10 engine-data startposition) med stride 68
- 72 av 73 drum keys har SW=1 i Multi/GM Init

**Filstorlek vs single-Part-filer:**

| Filtyp | DPFM | Total filstorlek |
|---|---:|---:|
| AWM2 single-part | 14981 | 38985 |
| AN-X single-part | 13162 | 37166 |
| FM-X single-part | 13682 | 37625 |
| Drum single-part | 17441 | 41427 |
| **Multi/GM 16-part** | **141536** | **165530** |

**Engine-typer per part i Multi/GM Init:**

- Parts 1-9: AWM2 (Concert GrandPiano)
- Part 10: Drum (Standard Drum Kit)
- Parts 11-16: AWM2 (Concert GrandPiano)

**Adresseringskonvention:**

Multi/GM använder **exakt samma adresseringsmodell** som andra multi-part-filer:
- Performance Common: `blob[0:6701]` (samma fält som single-Part)
- Part N Common: `blob[6701 + (N-1)*5765 : 6701 + N*5765]` för N=1..16
- Engine pool: börjar efter sista Part Common
  - Part N engine base = engine_pool_start + sum(engine_stride for parts 1..N-1)

Adresseringen är **redan stödd** av befintlig serializer-kod via:
- `SUBBLOB_POINTER_REL = (5763, 5764)`
- `get_subblob_pointer_pos(part_idx)`
- `ENGINE_MAGIC_BYTES`

**Implikation för editor:** Multi/GM kräver **inga nya strukturer** eller fält i serializern. Alla dokumenterade och binärverifierade Part Common, Engine Pool och Drum Key-fält fungerar identiskt på Multi/GM-filer — bara med 16 parts istället för 1.

---

# 4. Performance Common (Sub-blob 1) ★★★★★

Område: `blob[0:6701]` (6701 bytes). Verifierad med ~25 binärtestade UI-fält + flera u16le-par + ~3000 bytes konstant padding.

## 4.1 Header (sub-blob 1 header, samma som blob-header)

| abs | Storlek | Fält | Encoding | Status |
|---|---|---|---|---|
| 0..3 | 4 b | Sub-blob length prefix `00 00 00 15` | konstant | ★★★★★ |
| 4..21 | 18 b | **Performance Name** | ASCII, space-padded | ★★★★★ |
| 22 | 1 b | Null terminator | 0x00 | ★★★★★ |
| 23..24 | 2 b | Timestamp/save-counter — NOISE | ignoreras | ★★★★★ |
| 25..26 | 2 b | 0x00 0x00 | konstant | ★★★★★ |

## 4.2 Performance Toggles + Single Fields

| abs | Fält | Encoding | Default | Status | Testfil |
|---|---|---|---|---|---|
| 29 | portamentoMasterSwitch | bool | 0=OFF | ★★★★★ | `Portamento_ON.Y2L` |
| 30 | ribbonAssign1Mode | bool | 1=Latch (0=Moment) | ★★★★★ | `RibbonAssign_BothMoment` |
| 31 | ribbonAssign2Mode | bool | 1=Latch | ★★★★★ | `RibbonAssign_BothMoment` |
| 33 | ribbonMode (Hold/Reset) | bool | 1 | ★★★★★ | `RibbonMode_Hold` |
| 34 | reverbOnOff | bool | 1=ON | ★★★★★ | `Reverb_Off` |
| 35 | variationOnOff | bool | 1=ON | ★★★★★ | `Variation_Off` |
| 37 | masterFxOnOff | bool | 0=OFF | ★★★★★ | `MasterFX_ON` |
| 38 | arpMasterOn (?) | bool | 0 | ★★★★☆ | `ArpMasterON` (delar offset med OSC Mute/Solo edit-state) |
| 39 | msMasterOn | bool | 0=OFF | ★★★★★ | `MSMasterON` |
| 50 | commonAudioSwitch | bool | 1=ON | ★★★★★ | `CommonAudio_Off` |
| 56 | **smartMorphEnable** | bool | 0 (1 om SM aktiv) | ★★★★★ | `TEST-FMX-SMARTMORPH` |
| 57 | sliderDirection | bool | 0=Normal (1=Reverse) | ★★★★★ | |
| 66 | modifiedFlag — NOISE | edit-state | varies | ★★★★★ | (filtreras) |
| 68 | **Performance Volume = EF Master Output** | direct, 0..127 | 127 | ★★★★★ | `TEST5-1-VOL50` (UI-aliasing) |
| 70 | **Performance Pan** | c64, -63..+63 | 64 (Center) | ★★★★★ | `TEST5-4-PAN` |
| 92 | **Performance Tempo** | direct BPM (u8) | 120 | ★★★★★ | `TEST5-2-TEMPO90` |
| 94 | **Performance Portamento Time** | direct (möjligen c64) | 64 | ★★★★★ | `Portamento_Time_50` |
| 104 | lastActiveScene | u8 (0=Scene1, 7=Scene8) | 0 | ★★★★★ | `Scene1`, `Scene2`, ... |
| 216 | ribbonGridMode | enum (0=Cont, 1=5step) | 0 | ★★★★★ | `RibbonGrid_5step` |

**UI-aliasing:** Vissa bytes har två UI-labels. `blob[+68]` heter "Performance Volume" i Performance Edit men "EF Master Output" i Envelope Follower-vyn — **samma fysiska byte**. Bekräftat: `EnvelopeFollowerOutput_Master_90.Y2L` ändrar exakt `blob[+68]` från 127 → 90.

⚠️ **`blob[+80]` och `blob[+82]`** har konstant värde `0x40` i alla testade filer och ändras inte av någon känd UI-parameter. Kopiera verbatim.

⚠️ **`blob[+654]`** ändras i 9+ orelaterade tester (EF Part change, många InsertionAssign edits) — det är en **side-effect-flagga**, inte en parameter. Filtreras vid diff.

## 4.2.1 Strukturella metadata-bytes ★★★★★

Fundamentala bytes som styr blob-arkitekturen. Måste sättas korrekt vid skrivning.

| abs | Fält | Encoding | Bevis |
|---|---|---|---|
| 6695 | **Max aktiv Part-index** | u8, 1..16 (HÖGSTA nummer, INTE antal) | 4 multi-part-filer, korrelation 100% |
| 6700 | **Engine Type (Part 1)** | u8 enum: 0=AWM2, 1=Drum, 2=FMX, 3=ANX | 30+ engine-specifika filer, korrelation 100% |
| 12464..12465 | **Part 2 engine-prefix** | u8 × 2, engine-specifika i multi-part | Engine-discriminating i sub-blob 2 |

**Exempel på Max Active Part:**

- Part 1 only → `blob[+6695] = 1`
- Parts 1+2 → `blob[+6695] = 2`
- Parts 3+5 (icke-konsekutiva) → `blob[+6695] = 5` (= högsta, inte antalet 2)

**Konsekvens för editor:**

```python
def set_part_metadata(blob, active_part_indices, engine_part1):
    """active_part_indices: list of 1-baserade part-numbers
       engine_part1: 'AWM2', 'Drum', 'FMX', eller 'ANX'"""
    blob[6695] = max(active_part_indices)
    blob[6700] = {'AWM2': 0, 'Drum': 1, 'FMX': 2, 'ANX': 3}[engine_part1]
```

## 4.3 Hardware Ribbon Control

Sammanfattning av Ribbon-relaterade fält (alla ★★★★★):

| abs | Fält | Encoding | Default |
|---|---|---|---|
| 30 | ribbonAssign1Mode | bool | 1=Latch |
| 31 | ribbonAssign2Mode | bool | 1=Latch |
| 33 | ribbonMode (Hold/Reset) | bool | 1=Reset (0=Hold) |
| 57 | sliderDirReverse | bool | 0=Normal |
| 216 | ribbonGridMode | enum | 0=Continuous |

## 4.4 SuperKnob Link Per Scene ★★★★★

8 bytes vid `blob[40:48]` (en byte per scen), plus mirror i Scene Struct 1.

| abs | Fält | Encoding | Default |
|---|---|---|---|
| 40..47 | skLinkScene1..8 | u8 bool | 1=ON |
| 1717..1724 | (mirror inom Scene Struct 1) | u8 bool | 1 |

Mirror är replikerad data — uppdateras parallellt.

```python
def get_sk_link_addr(scene, mirror=False):
    """scene = 1..8"""
    base = 1717 if mirror else 40
    return base + (scene - 1)
```

## 4.5 Common FX Routing ★★★★★

| abs | Fält | Encoding | Default |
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

Område `blob[152:184]`, alla u8 direct (raw = MIDI CC#), stride 2 per fält.

| abs | Fält | Default | Status |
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

**Hard-coded i firmware (EJ I BLOB):**
- Scene CC (= 92)
- Super Knob CC (= 95)
- Footswitch Assign (= Arp Sw)

## 4.7 Per-Scene SuperKnob Value ★★★★★

8 × u16le vid `blob[184:200]` (en u16le per scen).

| abs | Fält | Encoding | Default |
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

Område `blob[376:428]` (52 bytes). 26 fält.

| abs | Fält | Encoding |
|---|---|---|
| 34 | reverbOnOff (i toggle-area) | bool, default 1 |
| 376 | reverbCategory | u8 enum |
| 377 | version-byte | konstant 1 |
| 380..381 | reverbType | u16le, default 32 |
| 382..383 | reverbPreset | u16le, default 10 |
| 384..426 | 22 × u16le params (Type-specifika) | stride 2 |

För Shimmer Reverb-typ är de 22 parametrarna: Shimmer Gain, Shimmer Fdbk, Shimmer HPF, Shimmer LPF, P1/P2 Balance, P1&P2 Panning, Pitch 1, Fine 1, Pitch 2, Fine 2, Cross-Feedback, Color, Reverb Time, Initial Delay, Diffusion, Size, P1&P2 Dly Ofs, Mod Depth, Mod Speed, AM Depth, AM Freq, AM Waveform. Andra Reverb Types använder samma slots med olika tolkningar.

## 4.9 Variation FX ★★★★★

Område `blob[432:484]` (52 bytes). 28 fält.

| abs | Fält | Encoding |
|---|---|---|
| 35 | variationOnOff (i toggle-area) | bool, default 1 |
| 432 | variationType | u8 enum |
| 436..482 | 24 × u16le params | stride 2 |

För M/S EQ Compressor-typ matchar parametrarna Master FX-layouten (24 param-mall).

## 4.10 Master EQ ★★★★★ / ★★★★☆

Område `blob[560:593]`. Per-band-stride är icke-uniform (Low använder 8 bytes pga shelf-typ; övriga 6 bytes).

| abs | Fält | Encoding | Default | Status |
|---|---|---|---|---|
| 560 | meqLowGain | c64 (±24 dB) | 64 | ★★★★★ |
| 562 | meqLowFreq | u8 logaritmisk ~6 raw/oct | 12 | ★★★★★ |
| 564 | meqLowQ | direct (raw = UI × 10) | 7 (=0.7) | ★★★★★ |
| 566 | meqLowType | enum 0=Shelf, 1=Peak | 0 | ★★★★★ |
| 568 | meqLowMidGain | c64 | 64 | ★★★★★ |
| 570 | meqLowMidFreq | u8 logaritmisk | 20 | ★★★★☆ (predikterat) |
| 572 | meqLowMidQ | u8 direct | 7 | ★★★★★ |
| 574 | meqMidGain | c64 | 64 | ★★★★★ |
| 576 | meqMidFreq | u8 logaritmisk | 28 | ★★★★★ |
| 578 | meqMidQ | u8 direct | 7 | ★★★★★ |
| 580 | meqHiMidGain | c64 | 64 | ★★★★★ |
| 582 | meqHiMidFreq | u8 logaritmisk | 44 | ★★★★☆ (predikterat) |
| 584 | meqHiMidQ | u8 direct | 7 | ★★★★★ |
| 586 | meqHighGain | c64 | 64 | ★★★★★ |
| 588 | meqHighFreq | u8 logaritmisk | 52 | ★★★★★ |
| 592 | meqHighType | enum 0=Shelf, 1=Peak | 0 | ★★★★★ |

**Design-anteckning:** När Q ändras kan Type-flag auto-uppdateras (+566 = 0 → 1 vid Q-max). UI-logik: Q är meningsfullt bara för Peak-type, inte Shelf.

**★★★★☆ predikterade fält:** Lo Mid Freq (570) och Hi Mid Freq (582) saknar dedikerade clean-1-diff testfiler. Stride-mönstret (6-byte block för icke-Low-band) gör positionerna högsta sannolika men ej empiriskt bevisade. Kandidater för framtida verifiering.

## 4.11 Master FX ★★★★★

Område `blob[598:650]` (52 bytes). 26 fält. Identisk struktur med Reverb/Variation FX.

| abs | Fält | Encoding |
|---|---|---|
| 37 | masterFxOnOff (toggle) | bool, default 0=OFF |
| 598..599 | masterFxType | u16le, default 32 (M/S EQ Compressor=80) |
| 602..648 | 24 × u16le params | stride 2 |

För M/S EQ Compressor-typ: M/S Balance, M Threshold, M Makeup Gain, S Threshold, S Makeup Gain, Stereo Expand, Comp Type, M Comp Curve, S Comp Curve, M Gain, S Gain, EQ Position, M EQ Low Freq/Gain/Q, M EQ High Freq/Gain/Q, S EQ Low Freq/Gain/Q, S EQ High Freq/Gain/Q.

## 4.12 SuperKnob Mid-Position ★★★★★

Område `blob[670:723]`.

| abs | Fält | Encoding | Default |
|---|---|---|---|
| 670..671 | commonSuperKnobValue | u16le | 512 |
| 672 | midPositionEnable | bool | 0 |
| 674..721 | 8 assigns × 6 bytes | stride 6 per assign | - |

Per assign (N=0..7), abs = 674 + N × 6:

| Relativ | Fält | Encoding | Default |
|---|---|---|---|
| +0 | AssignN LeftPosition | u8 | 0 |
| +2 | AssignN MidPosition | u16le | 512 |
| +4 | AssignN RightPosition | u16le | 1023 |

## 4.13 Region [732:766] [STRUKT] ★★★★★

34 bytes, strukturellt karaktäriserat men UI-funktion ej identifierad.

```
[732:760]  14 × u16le-värden
[760:766]  6 byte trailer
```

**Default-värden:** `[31, 31, 15, 7, 23, 7, 23, 15, 15, 23, 7, 23, 7, 15]`

Pattern: alla värden tillhör "8N − 1"-familjen (möjlig bit-mask). UI-funktion okänd. Patch editor: läser och skriver tillbaka oförändrat.

## 4.14 Audio In + Envelope Follower ★★★★★

| abs | Fält | Encoding | Default |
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
- `blob[+766]` har två UI-labels — "Audio In Volume" och "EF AD Output Level". Samma fysiska byte.
- `blob[+48, +49]` (Common-vyn) styr samma logiska funktion som `blob[+6734, +6735]` (Part-vyn, sektion 5.1). UI har två paths för Audio In Insertion A/B switches.

**Audio In Mute & Solo — EJ I BLOB ★★★★★:**
Mute- och Solo-knapparna på Audio In-raden i Mixing-vyn (flik "Audio")
är **UI-state**, inte persisterad data. Verifierat med TEST5R3-AUDIO_MUTE_ON.Y2L:
toggling av Mute → 0 signal-diffs i hela blob. Editor behöver ej hantera dessa.

## 4.15 Common Assign Names ★★★★★

Område `blob[2280:2447]` (8 strängar × 21 bytes = 168 bytes).

```
COMMON_ASSIGN_NAMES_BASE   = 2279
COMMON_ASSIGN_NAMES_STRIDE = 21
COMMON_ASSIGN_NAMES_LEN    = 16  # max chars
```

Default: "Assign 1", "Assign 2", ..., "Assign 8".

```python
def get_common_assign_name_addr(slot):
    """slot = 1..8. ASCII börjar vid +1 från base (len-prefix vid +0)."""
    return 2279 + 1 + (slot - 1) * 21
```

## 4.16 CA_PERF (Common Assigns Performance) ★★★★★

Se sektion 7 — identisk struktur som CA_PART (skillnad: scope-flag).

## 4.17 Stride-106 Zone/Control-block [STRUKT]

5 grupper × 8 block = 40 block totalt, ~3300 bytes:

| Grupp | Område | Antal block |
|---|---|---|
| 1 | `[840:1710]` | 8 block |
| 2 | `[3186:4043]` | 8 block |
| 3 | `[4083:4943]` | 8 block |
| 4 | `[4943:5826]` | 8 block |
| 5 | `[5942:6700]` | 8 block |

**Hypotes:** per-part Aftertouch/Velocity-tabeller eller Mod Source-mappningar. UI-funktion ej identifierad. Patch editor: läs/skriv verbatim.

## 4.X Control Assign — 32 slots ★★★★★

UI: **Common / Control / Control Assign** — möjliggör att routea controllers
(Mod Wheel, Aftertouch, Foot Controllers etc.) till parametrar i Performance.
Verifierat med `Test-AWM2-Control-ControlAssign-Source_ModWheel_Detsination1_Volume_CurveType_Bell_Polarity_Bi_Param1_4_Param2_3.Y2L`.

**Position:** `[2451:3155]` = 32 slots × 22 bytes = 704 bytes totalt.

```python
CONTROL_ASSIGN_BASE = 2451
CONTROL_ASSIGN_STRIDE = 22
CONTROL_ASSIGN_COUNT = 32  # 8 Assign Knobs × 4 Destinations per Knob
```

**Slot-struktur (22 bytes, rel 0..21):**

| Rel | Fält | Encoding | Default | Tolkning |
|----:|---|---|---:|---|
| 0 | slot_signature | u8 const | 18 | Alltid 18 i alla 32 slots |
| 1 | source_set | u8 bool | 0 | 0=Off, 1=Source aktiv |
| 3 | source_id | u8 enum | 8 | 8=None default, 1=ModWheel/CC#1 (Yamaha enum) |
| 5 | dest_param_lo | u8 | 1 | Destination parameter low byte |
| 6 | dest_param_hi | u8 | 0 | Destination param hi / flag |
| 9 | param2 | u8 | 0 | Parameter 2 (test: 0→3) |
| 11 | param1 | u8 | 5 | Parameter 1 (test: 5→4) |
| 13 | curve_type | u8 enum | 0 | Curve typ (test: 0→3 för "Bell") |
| 15 | polarity | u8 enum | 0 | 0=Uni, 1=Bi |
| 17 | slot_endmark | u8 const | 192 | Alltid 192 (0xC0) i alla slots |

**32 slots layout:** Sannolikt **8 Assign Knobs × 4 Destinations per Knob** (matchar Yamaha-modellen där varje knob kan ha 4 destination-rader). Eller alternativt 8 Knobs × 4 Curve-slots.

**Notera:** Detta är **Common-nivå** (Performance-globalt), INTE per Part eller per Element. Det stämmer överens med din feedback om att Controller Sets är Common-nivå.

**Källa-enum (source_id rel +3):** 8=None, 1=ModWheel (CC#1). Fler värden behöver verifieras med dedikerade tester.

---

# 5. Part Common (Sub-blob 2..N) ★★★★★

Varje Part Common är **5765 bytes** (sub-blob payload + 27-byte header).

```
Part N sub-blob start = 6701 + (N-1) × 5765
Part N payload start  = sub_blob_start + 27
```

Per-Part rel-offsets är **identiska över alla 16 parts** inom samma engine. Offsets nedan är abs för Part 1 (sub_blob_start = 6701).

## 5.1 Part Common Single-fields (Part 1, abs) ★★★★★

| abs | rel_part | Fält | Encoding | Default | Status | Testfil |
|---|---|---|---|---|---|---|
| 6731 | 30 | **partMode** | enum 0=Internal, 1=External | 0 | ★★★★★ | `Test-AWM2_PartMode_External` |
| 6732 | 31 | partKbdCtrlOn | bool | 1=ON | ★★★★★ | |
| 6733 | 32 | **partMute** | bool | 0=unmuted | ★★★★★ | `TEST5R3-T5i-Part1-Mute-ON` |
| 6734 | 33 | **Insertion FX A Switch** | bool | 1=ON | ★★★★★ | `TEST5R3-T1a-AudioInsA-OFF` |
| 6735 | 34 | **Insertion FX B Switch** | bool | 1=ON | ★★★★★ | `TEST5R3-T1b-AudioInsB-OFF` |
| 6737 | 36 | Motion Seq Part Switch | bool | 1 | ★★★★★ | `MSMaster_verify` |
| 6740 | 39 | partPortamentoOn | bool | 1=ON | ★★★★★ | |
| 6743..6770 | 43..70 | **Receive Switches** (26 st) | bool block | mest 1=ON | ★★★★★ | Se sektion 6 (AWM2-) |
| 6775 | 74 | **partPgmChangeSw** (ext-only) | bool | 1=ON | ★★★★★ | `Test-AWM2_PgmChange-toggle_Off` |
| 6776 | 75 | **partBankSelectSw** (ext-only) | bool | 1=ON | ★★★★★ | `Test-AWM2_BankSelect-toogle_Off` |
| 6790 | 89 | **partPanSw** (ext-only) | bool | 1=ON | ★★★★★ | `Test-AWM2_Pan-toggle_Off` |
| 6791 | 90 | **partVolExpSw** (ext-only) | bool | 1=ON | ★★★★★ | `Test-AWM2_VolExp-toggle_Off` |
| 6801 | 100 | **partArpMasterOn** | bool | 1=ON | ★★★★★ | Måste bevaras/sättas korrekt för User-Arp playback |
| 6802 | 101 | **partArpPlayOnly** | bool | 0 | ★★★★★ | Ska inte användas som ersättning för Arp Master |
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
| **6984** | **283** | **partInsA_SubType** | u8 | 0 | ★★★★★ | (samma) |
| **6987..7015** | **286..314** | **partInsA_Param1..15** | u8 stride 2 | 0 (set by Type) | ★★★★★ | (Insertion-tester) |
| 7273 | 572 | partTxRxChannel | enum 0=Ch1...15=Ch16, 127=OFF | 0 | ★★★★★ | |
| **7287** | **586** | **partMidiVolume** (ext-only) | u8 direct | 100 | ★★★★★ | `Test-AWM2_MidiVolume_50` |
| **7289** | **588** | **partMidiPan** (ext-only) | u8 c64 | 64 | ★★★★★ | `Test-AWM2_MidiPan_R6` |
| **7295** | **594** | **partMidiPgmNum** (ext-only) | u8 direct | 0 | ★★★★★ | `Test-AWM2_MidiPgmNum_030` |

**UI-aliasing:** `blob[+6831]` är **Part 1 Volume** i Mixing-vyn (samt
Part Edit-vyn) och **EF Part 1 Output** i EF-vyn. Samma fysiska byte.
Bekräftat: `AWM2_00_Init_Part1_Volume_127.Y2L` (100→127),
`EnvelopeFollowerOutput_70.Y2L` (100→70) och
`TEST5R3-T2a-Mixing-Part1-Vol80.Y2L` (100→80) ändrar exakt samma offset.

**Per-Part Mixer-block:** Bytes 6831/6833/6835/6837/6839 (stride 2) bildar
Performance Mixing-vyns 5 fält per Part: Volume / Pan / RevSend / VarSend / DryLevel.

**Audio In Insertion-aliasing:** `abs 48, 49` (Common-area) ändras av
"Common / Audio Routing"-UI-vyn (Performance-level), medan `blob[+6734, +6735]`
(Part Common) ändras av "Common / Audio / Insertion A/B toggle"-vyn (per-Part).
UI har **två paths** för samma logiska funktion. Editor måste hantera båda.

**Part Mute/Solo:** Part Mute @ abs 6733 är persisterad (TEST5R3-T5i),
medan Part Solo är **UI-only state** och persisteras INTE i blob
(TEST5R3-T5j gav 0 signal-diffs).

**User-Arp-säkerhetsregel:** `partMute` vid rel +32, `partArpMasterOn` vid rel +100 och `partArpPlayOnly` vid rel +101 är separata persisterade tillstånd. En korrekt Y2L-export kan aktivera Arp Master när en Part har aktiva User-Arp scene-referenser, men får inte sätta Part Mute och får inte behandla Arp Play Only som likvärdigt med Arp Master.

**Part Mode (rel +30) ★★★★★:** `partMode` = 0 (Internal, default) eller 1 (External).
När External är aktiverat skickar Part:n MIDI till externa enheter och följande
fält blir relevanta (märkta "ext-only" i tabellen):
- `partPgmChangeSw` (rel 74), `partBankSelectSw` (rel 75)
- `partPanSw` (rel 89), `partVolExpSw` (rel 90)
- `partMidiVolume` (rel 586), `partMidiPan` (rel 588), `partMidiPgmNum` (rel 594)

Dessa fält finns i blob även när Part Mode = Internal (defaults bibehålls),
men UI visar dem bara när External är aktiverat.

**Per-Part Insertion FX struktur (rel +282..+314) ★★★★★:**

InsA/InsB är **PART-NIVÅ** (inte per-element). Element ROUTAS till InsA/InsB
via element-fältet `elem_connect` (rel +81 i element). Strukturen är **samma
över alla engine-typer** (AWM2/AN-X/FM-X verifierade).

Layout per Part:
- rel +282 = InsA Type (u8 enum; 0=Thru default, 18=SPXRoom, 48=Symphonic,
  32=CompDistorsion, 68=MultiFX, 80=GatedReverb, ...)
- rel +283 = InsA Sub-type/Variation
- rel +286, +288, +290, +292, +294, +296, +298, +300, +302, +304, +306, +308,
  +310, +312, +314 = InsA Param 1-15 (stride 2)

**Param-betydelser varierar med InsA Type** — en Reverb-effekt har andra
parameter-namn än en Distorsion-effekt. Editor måste hålla en separat
mapping `(InsA_Type, param_idx) → param_name`.

**InsB:** Strukturen ligger direkt efter InsA med 56 bytes mellanrum:
- InsA Type @ rel +282 (abs 6983)
- InsB Type @ rel +338 (abs 7039) ★★★★★ Verifierat med `Test-AWM2_InsertionB-Type-Reverb_SPXRoom`
- InsB Sub-type @ rel +339
- InsB Param 1-15 @ rel +342, +344, +346, ..., +370 (stride 2)

Båda har identisk struktur (Type/Sub-type/Params 1-15). Totalt 56 bytes per Insertion-block.

**Ej persisterad:** `ModControl Display Filter` (UI-vyn för att filtrera Control Assign-listan
per Source = ModWheel/CC#16/etc.) är UI-only state och persisteras INTE i blob — verifierat
med `Test-AWM2_ModControl-DisplayFilter_ModWheel.Y2L` som var byte-för-byte identisk med
`Test-AWM2_InsertionB-Type-Reverb_SPXRoom.Y2L` förutom save counter.

**Per-Part Mod Source-tabell (rel +600..+663) ★★★★★:**

UI: **Edit / Part / Mod/Control / Control Assign** — låter användaren routea
Source (Aftertouch, CC, etc.) till parametrar på Part-nivå.

Position: `Part rel +600..+663` = **4 slots × 16 bytes** (64 bytes).

```python
PER_PART_MOD_SOURCE_REL_BASE = 600   # rel inom Part sub-blob (abs 7301 för Part 1)
PER_PART_MOD_SOURCE_STRIDE = 16
PER_PART_MOD_SOURCE_COUNT = 4
```

**Slot-struktur (16 bytes, rel 0..15):**

| Rel | Fält | Encoding | Default | Test-värde |
|----:|---|---|---:|---|
| 0 | source_set | u8 bool | 0 | 0→1 (Source aktiverad) |
| 2 | signature | u8 | 1 | 1→2 (AT som source) |
| 6 | param2 | u8 | 0 | 0→3 (test param2=3) |
| 8 | param1 | u8 | 5 | 5→4 (test param1=4) |
| 10 | curve_type | u8 enum | 0 | 0→3 (Bell) |
| 12 | polarity | u8 enum | 0 | 0=Uni, 1=Bi |
| 14 | endmark | u8 const | 192 (0xC0) | always |

**OBS — UI-only fält:** Element-Switch (AllElement / Element1 / Element2 / Element3
för en AT-assign) persisteras INTE i blob.: 4 olika filer
med olika Element-switch gav IDENTISKA byte-diffs.

**Olika struktur än Common ControlAssign:**
- Common ControlAssign har stride 22 bytes och 32 slots
- Per-Part Mod Source har stride 16 bytes och 4 slots
- Endast 4 source-slots per Part räcker eftersom Common-nivån har de 32 slots

```python
PART_COMMON_REL = dict(
    partMode_rel     = 30,    # ★★★★★ (0=Internal, 1=External)
    kbdCtrlOn_rel    = 31,
    partMute_rel     = 32,    # ★★★★★ (Part Solo är UI-only, ej i blob)
    audioInInsASw_rel = 33,
    audioInInsBSw_rel = 34,
    msPartSwitch_rel = 36,
    portamentoOn_rel = 39,
    # rel +43..+70: Receive Switches (26 st) — se sektion 6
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

## 5.2 Part LFO (alla motorer) ★★★★★

Part-LFO:n ligger i Part Common och har samma adresser för AWM2, FM-X, AN-X och Drum.

| abs (Part 1) | rel | Byte | Fält (ESP-namn) | Visning | Kodning |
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

Destinationer (rel +516 … +526, inte ESP-parametrar): destination n på rel `+516 + 4·(n−1)`, djup på `+518 + 4·(n−1)`. FM-X-specifika destinationer: 70 = Pan, 72 = Filter Cutoff, 74 = Feedback, 75 = Op Freq, 77 = Op Detune, 78 = Op Level.

## 5.3 Part envelope follower och mixer ★★★★★

| abs (Part 1) | rel | Byte | Fält (ESP-namn) | Visning | Kodning |
|---|---|---|---|---|---|
| 6831 | 130 | 1 | Volume | 0 … 127 | raw = v |
| 6833 | 132 | 1 | Pan | L63 … R63 | raw = v +64 |
| 6835 | 134 | 1 | Reverb Send | 0 … 127 | raw = v |
| 6837 | 136 | 1 | Variation Send | 0 … 127 | raw = v |
| 6839 | 138 | 1 | Dry Level | 0 … 127 | raw = v |
| 6841 | 140 | 1 | Envelope Follower Gain | -24.0dB … 24.0dB | raw = 2·v +64 |
| 6843 | 142 | 1 | Envelope Follower Attack | 1ms … 40ms | ESP-tabell |
| 6845 | 144 | 1 | Envelope Follower Release | 10ms … 680ms | ESP-tabell |

## 5.4 Part Motion Sequencer och Assignable Knobs ★★★★★

| abs (Part 1) | rel | Byte | Fält (ESP-namn) | Visning | Kodning |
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

## 5.5 Part AEG / FEG / filter-offsets (alla motorer) ★★★★★

| abs (Part 1) | rel | Byte | Fält (ESP-namn) | Visning | Kodning |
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

Motorspecifika envelopes och filter ligger i motorblocket (§10–13).

## 5.6 Part Pitch Bend / Detune / Note Shift ★★★★★

| abs (Part 1) | rel | Byte | Fält (ESP-namn) | Visning | Kodning |
|---|---|---|---|---|---|
| 6917 | 216 | 1 | Detune | -12.8Hz … +12.7Hz | raw = 10·v +128 |
| 6919 | 218 | 1 | Note Shift | -48 … +48 | raw = v +64 |
| 6913 | 212 | 1 | Pitch Bend Range Upper (inte ESP-parameter) | | raw = halvtoner + 64 |
| 6915 | 214 | 1 | Pitch Bend Range Lower (inte ESP-parameter) | | raw = halvtoner + 64 |

## 5.7 Part 3-band EQ ★★★★★

| abs (Part 1) | rel | Byte | Fält (ESP-namn) | Visning | Kodning |
|---|---|---|---|---|---|
| 6939 | 238 | 1 | 3-band EQ Low Frequency | 50.1Hz … 2.00kHz | ESP-tabell |
| 6941 | 240 | 1 | 3-band EQ Low Gain | -12.00dB … +12.00dB | raw = 2.6667·v +64 |
| 6943 | 242 | 1 | 3-band EQ Mid Frequency | 139.7Hz … 10.1kHz | ESP-tabell |
| 6945 | 244 | 1 | 3-band EQ Mid Gain | -12.00dB … +12.00dB | raw = 2.6667·v +64 |
| 6947 | 246 | 1 | 3-band EQ Mid Q | 0.7 … 10.3 | raw = 3.2218·v -2.2502 |
| 6949 | 248 | 1 | 3-band EQ High Frequency | 503.8Hz … 14.0kHz | ESP-tabell |
| 6951 | 250 | 1 | 3-band EQ High Gain | -12.00dB … +12.00dB | raw = 2.6667·v +64 |

## 5.8 Part 2-band EQ, legato och insertion-routing ★★★★★

| abs (Part 1) | rel | Byte | Fält (ESP-namn) | Visning | Kodning |
|---|---|---|---|---|---|
| 6931 | 230 | 1 | Legato Slope | 0 … 7 | 0=0, 1=1, 2=2, 3=3, 4=4, 5=5, 6=6, 7=7 |
| 6935 | 234 | 1 | Ins to Reverb Send Level | 0 … 127 | raw = v |
| 6937 | 236 | 1 | Ins to Variation Send Level | 0 … 127 | raw = v |
| 6953 | 252 | 1 | 2-band EQ 1 Type | Thru … Peak/Dip | 0=Thru, 1=LPF, 2=HPF, 3=Low Shelf, 4=Hi Shelf, 5=Peak/Dip |
| 6955 | 254 | 1 | 2-band EQ 1 Frequency | 63.0Hz … 18.0kHz | ESP-tabell |
| 6957 | 256 | 1 | 2-band EQ 1 Gain | -12.0dB … +12.0dB | raw = 2·v +64 |
| 6959 | 258 | 1 | 2-band EQ 1 Q | 0.1 … 12.0 | raw = 10·v |
| 6961 | 260 | 1 | 2-band EQ 2 Type | Thru … Peak/Dip | 0=Thru, 1=LPF, 2=HPF, 3=Low Shelf, 4=Hi Shelf, 5=Peak/Dip |
| 6963 | 262 | 1 | 2-band EQ 2 Frequency | 63.0Hz … 18.0kHz | ESP-tabell |
| 6965 | 264 | 1 | 2-band EQ 2 Gain | -12.0dB … +12.0dB | raw = 2·v +64 |
| 6967 | 266 | 1 | 2-band EQ 2 Q | 0.1 … 12.0 | raw = 10·v |
| 6969 | 268 | 1 | 2-band EQ Output Level | -12.0dB … +12.0dB | raw = 2·v +64 |
| 6971 | 270 | 1 | Insertion-A Side Chain Part | Part 1 … Off | enum 0=Part 1 … 127=Off |
| 6973 | 272 | 1 | Insertion-B Side Chain Part | Part 1 … Off | enum 0=Part 1 … 127=Off |

## 5.9 Arp Common ★★★★★

Område `blob[6802:7165]`.

| abs (Part 1) | Fält | Encoding | Default |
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
| 7127 | arpTriggerMode | u8 (0=normal, 1=Toggle) | 0 |
| 7129 | arpVelocityOffset | c64 | 64 |
| 7131 | arpIndividualVelocity (Arp1) | u8 (0x80+n) | 128 |
| 7133 | arpIndividualGateTime (Arp1) | u8 (0x80+n) | 128 |
| 7163 | arp1Name typeId | u8 arpeggio bank/type index | 79 |
| 7164 | arp1Name patternId | u8 pattern within type | 25 |

## 5.10 Region [7094:7165] — Arp Individual data [STRUKT]

71 bytes. Innehåller per-arp-step velocity/gate-array (u16le-array, mest c64=64 / 0x80=128). Verifierat fält: abs 7131 = velocity.

```
ARP_INDIVIDUAL_BASE = 7094
ARP_INDIVIDUAL_SIZE = 71
ARP_INDIVIDUAL_VELOCITY_PART1 = 7131
```

## 5.11 Part Assign Names ★★★★★

Område `blob[8049:8217]` (8 strängar × 21 bytes = 168 bytes).

```
PART_ASSIGN_NAMES_BASE   = 8048
PART_ASSIGN_NAMES_STRIDE = 21
PART_ASSIGN_NAMES_LEN    = 16
```

Default: "Assign 1", "Assign 2", ..., "Assign 8".

## 5.12 CA_PART (Per-Part Common Assigns) ★★★★★

Se sektion 7 — identisk struktur som CA_PERF.

## 5.13 AWM2 Control Source-block ★★★★☆

Område `blob[7300:7372]` i Part Common (relativt sub-blob 2 start = +599..+671).
**4 slots × 18 bytes** = 72 bytes. Hanterar AWM2 PolyAT/AT/Velocity-mapping
för Part (skilt från CA_PART som är generell CA-struktur).

```
AWM2_CONTROL_SOURCE_BASE        = 7300   # Part 1, abs
AWM2_CONTROL_SOURCE_STRIDE      = 18     # bytes per slot
AWM2_CONTROL_SOURCE_SLOT_COUNT  = 4
```

**Per-slot layout (relativt slot-bas):**

| Rel | Fält | Encoding | Bevis |
|---|---|---|---|
| +1 | Control Source Switch | bool | `Control_Source_PolyAT_*` |
| +3 | Control Destination ID | u8 enum (1=Resonance, 9=Filter, 10=Cutoff) | ★★★★☆ |
| +5 | Control Source Type | u8 (PolyAT/AT/MW source-id) | ★★★☆☆ |
| +7 | Control Depth | u8 direct | ★★★★☆ |
| +9 | Control Curve | u8 enum 0..5 | ★★★★☆ |
| +11 | Control Param 1 | u8 direct | ★★★★☆ |
| +13 | Control Param 2 | u8 direct | ★★★★☆ |

Adressering: `slot_addr = AWM2_CONTROL_SOURCE_BASE + slot_idx * 18`.
Övriga bytes inom slot (+0, +2, +4, +6, ...) är padding eller okända.

Verifieringsbas: tester `Control_Source_PolyAT_Destination1_*`.

---

# 6. Receive Switch per Part ★★★★★

## 6.1 Block-arkitektur

Varje Part har ett 28-byte Receive Switch-block:

```
RCV_SWITCH_REL_OFFSET = 43   # relativt sub-blob start
RCV_SWITCH_BLOCK_SIZE = 28   # 26 switchar + 2 byte block-end markörer
RCV_SWITCH_COUNT      = 26
```

**Adress för Part N's RcvSw:** `sub_blob_start(N) + 43`

**Engine-agnostiskt:** Strukturen är **identisk för AWM2, AN-X, FM-X och Drum**
(verifierat med `Test_AWM2_Part1_RcvSw_BankSelect_OFF` @ Pos 1 = abs 6745
och `Test_AWM2_Part1_RcvSw_FC1_Off` @ Pos 11 = abs 6755).

## 6.2 RcvSw-positioner (26/26 mappade)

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
| 22 | [INTERN] reserved | 1 | [INTERN] (default 1, ej UI-exponerat) |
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

## 6.4 RcvSw — EJ I BLOB ★★★★★

Hardware events lagras inte i performance-blob (hanteras på MODX-instrument-nivå):

- **Pitch Bend**
- **Ch.After Touch**
- **Poly.After Touch**

---

# 7. Common Assigns (CA-strukturer) ★★★★★

Två identiska 32-slot-strukturer: en Performance-nivå (CA_PERF), en Part-nivå (CA_PART).

## 7.1 CA-konstanter

```
CA_STRIDE        = 22       # bytes per slot
CA_SLOT_COUNT    = 32       # totalt slots per struktur
CA_TRAILER_SIZE  = 24       # block-end signature
CA_TOTAL_SIZE    = 728      # 32×22 + 24

CA_PERF_BASE     = 2451     # → slutar @ 3179
CA_PART_BASE     = 8220     # → slutar @ 8948
CA_PERF_TRAILER  = 3155     # = CA_PERF_BASE + 32*22
CA_PART_TRAILER  = 8924     # = CA_PART_BASE + 32*22
```

Slot N abs offset: `CA_BASE + N × 22` (N = 0..31).

**Slots 17–32** är bit-för-bit identiska med slots 1–16 i Init Voice — i UI exponeras typiskt bara 16, men formatet reserverar 32.

## 7.2 CA-slot layout (22 bytes per slot) ★★★★★

| Relativ | Fält | Encoding | Default |
|---|---|---|---|
| +0 | header | u8 | 18 |
| +1 | sw | bool | 0=Off |
| +3 | source | enum (CA_SOURCE) | 1=ModWheel |
| +5 | destination | enum (CA_DESTINATION) | 1=Volume |
| +9 | curveType | enum (Standard=0, Harmonic=18) | 0 |
| +11 | param1 | direct | 5 |
| +13 | param2 | direct | 0 |
| +15 | polarity | bool 0=UNI, 1=BI | 0 |
| +17 | depth — [INTERN] | u8, MODX-internal | 192 (0xC0) |

⚠️ **+17 (depth) är MODX-internt** — uppdateras automatiskt av MODX vid varje Store (som timestamp-bytes). Ignoreras vid patch-editing, ska inte skrivas.

## 7.3 Skillnad CA_PERF vs CA_PART

Byte +3 (scope-flagga) skiljer sig:
- **CA_PERF:** byte +3 = 8 i alla 32 slots (default)
- **CA_PART:** byte +3 = 1 i alla 32 slots (default)

## 7.4 CA Source enum

| Värde | Source | Status |
|---|---|---|
| 0 | PitchBend | ★★★★★ |
| 1 | ModWheel (default) | ★★★★★ |
| 2 | AfterTouch | ej verifierad |
| 3 | FootCtrl | ej verifierad |
| 4 | FootSw | ej verifierad |
| 5 | Breath | ej verifierad |
| 6, 7 | (CC-värden) | ej verifierade |
| 8 | Knob1 | ★★★★★ |
| 9 | Knob2 | ★★★★★ |
| 10 | Knob3 | ★★★★★ |
| 11..15 | Knob4..Knob8 | ej verifierade |

## 7.5 CA Destination enum (verifierad subset)

InsA Param-serien är linjär: raw = param_nr (1..24). InsB använder fast raw=25 med param# i CA+11.

### Encoding (kritiskt)

Destination består av **två bytes** i slot-strukturen: `destination_lo` (slot rel +4) och `destination_hi` (slot rel +5). Tillsammans utgör de ett index i den auktoritativa 414-entries-listan `CONTROLLER_DESTINATIONS` (`ysfc_enums/controllers.py`):

```
CONTROLLER_DESTINATIONS_idx = destination_lo + destination_hi * 256
```

- För destinationer med index **0..255**: `destination_lo` = idx, `destination_hi = 0`
- För destinationer med index **256..511** (Per-Part Assign Knobs, Performance, Arp, Motion Seq): `destination_lo = idx - 256`, `destination_hi = 1`

I tabellen nedan har "Värde"-kolumnen historiskt skrivit `lo`-byten och underförstått `hi=1` för värden 100, 105, 118 — dessa är egentligen `idx=356, 361, 374` i den fulla listan.

| Lo | Hi | Idx | Destination | Status |
|---:|---:|---:|---|---|
| 1 | 0 | 1 | Volume (default) / InsA Param 1 | ★★★★★ |
| 2..24 | 0 | 2..24 | InsA Param 2..24 | ★★★★★ (linjärt) |
| 25 | 0 | 25 | InsB Param | ★★★★★ (fast raw, param# i CA+11) |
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

## 7.6 CA CurveType enum (verifierad subset)

| Värde | Curve |
|---|---|
| 0 | Standard (default) |
| 1 | Sigmoid |
| 2 | Threshold |
| 18 | Harmonic |
| 19 | Steps |

## 7.7 Block-end signature (trailer)

24 byte trailer efter alla 32 slots:

```
04 00 00 00 04 00 01 00 01 00 00 00 14 00 00 3f 00 03 00 00 00 01 00 7f
```

Identisk i både CA_PERF och CA_PART. Samma signatur används också som "block-end marker" i region [788:840].

## 7.8 AWM2 AfterTouch Register ★★★★★

Separat från CA-blocket — eget litet AT-register med egen destination-encoding.

| abs (Part 1) | Fält | Encoding | Default |
|---|---|---|---|
| 7293 (= PART+593) | atSwitch | bool | 0=Off |
| 7295 (= PART+595) | atDestination | enum | 1=Pitch |

**AT Destination enum:**
- 1 = Pitch (default) ★★★★★
- 9 = FilterCutoff ★★★★★

---

## 7.9 Control Assign-strukturer ★★★★★

tre relaterade Control Assign-strukturer, totalt **944 bytes**.

### Common Control Assign — abs 2452..3155 (704 bytes)

**32 slots × 22 bytes stride** vid abs 2452.

Detta motsvarar `[COMMON] Control > Control Assign` i ESP-plugins UI (bild 30/31).
Strukturen är "global routing": Source = AsgnKnob/CC/AT etc., Destination =
en specifik parameter i en Part.

Standard-baseline (Init Normal AWM2):
```
[0, 0, 8, 0, 1, 0, 0, 0, 0, 0, 5, 0, 0, 0, 0, 0, 192, 0, 0, 0, 0, 18]
 |     |     |                       |                            |
 |     |     |                       |                            +-- trailer (18, kanske curve+polarity packat)
 |     |     |                       +-- endmark (192 = 0xC0)
 |     |     +-- source_id (default 1 = AsgnKnob1)
 |     +-- destination_lo (default 8 = ?)
 +-- enabled flag (0=inactive)
```

**Per-slot fält (relativa offset):**
| +rel | Fält | Encoding | Default |
|---:|---|---|---:|
| +0 | enabled | u8 bool | 0 |
| +2 | destination_lo | u8 enum | 8 |
| +4 | source_id | u8 | 1 |
| +10 | param_a | u8 | 5 |
| +16 | endmark | u8 const | 192 (0xC0) |
| +21 | trailer | u8 | 18 |

**Verifierat med tester:**
- Test-AMW2_Part_ControlAssign_destination1-8: slot 1..8 aktiverades med
  destinations 8/9/10/11/12/13/14/15 (verifiering att slots har 22-byte stride).
- Test-AMW2_Part_AfterTouch_destination1-4: samma struktur men sources 226-233
  (AT-relaterade source-värden).

### Part After Touch — Part rel +600..+663 (64 bytes)

**4 slots × 16 bytes stride** vid Part rel +600.

Detta motsvarar `[PART] Mod/Control > After Touch` i ESP-plugins UI (bild 17).
Per-part AT-mappning: 4 destination-slots där varje slot specificerar var
Aftertouch ska routea (default Source: Poly AT, Destination: Pitch).

Standard-baseline:
```
[0, 0, 1, 0, 0, 0, 0, 0, 5, 0, 0, 0, 0, 0, 192, 0]
 |     |                 |                |
 |     |                 |                +-- endmark
 |     |                 +-- param_a
 |     +-- destination enum (1=Pitch default)
 +-- enabled flag
```

| +rel | Fält | Encoding | Default |
|---:|---|---|---:|
| +0 | enabled | u8 bool | 0 |
| +2 | destination | u8 enum | 1 (Pitch) |
| +6 | param2 | u8 | 0 |
| +8 | param1 | u8 | 5 |
| +10 | curve_type | u8 enum | 0 (3=Bell) |
| +12 | polarity | u8 enum | 0 (Uni=0, Bi=1) |
| +14 | endmark | u8 const | 192 |

### Part Control Assign — Part rel +1520..+1695 (176 bytes) — VERIFIERAT MED 35 BEFINTLIGA TESTER

**8 slots × 22 bytes stride** vid Part rel +1520.

Detta motsvarar `[PART] Mod/Control > Part Control Assign` i ESP-plugin (bild 18).
Per-part Control Assign-mappning: 8 slots med samma 22-byte struktur som
Common Control Assign.

Standard-baseline (Init Normal AWM2):
```
[0, 0, 1, 0, 1, 0, 0, 0, 0, 0, 5, 0, 0, 0, 0, 0, 192, 0, 0, 0, 0, 18]
```

**Slot-relativa fält (verifierat från 35 AWM2_00_Init_CA_*-tester):**

| +rel | Fält | Encoding | Default | Notering |
|---:|---|---|---:|---|
| +0 | enabled | u8 bool | 0 | 0→1 vid edit |
| +2 | dest_category | u8 | 1 | → 8 vid alla edits (valid flag) |
| +3 | dest_category_hi | u8 | 0 | |
| +4 | destination_lo | u8 enum | 1 | Faktisk destination |
| +5 | destination_hi | u8 | 0 | 1 för värden >127 |
| +8 | param2_or_curve_aux | u8 | 0 | Param2 / Steps-count / Threshold-aux |
| +10 | param1_or_curve_pri | u8 | 5 | Param1 OCH curve primary (delas) |
| +12 | curve_secondary | u8 | 0 | Sigmoid→3, Threshold→1 |
| +14 | polarity | u8 enum | 0 | Uni=0, Bi=1 |
| +16 | endmark | u8 const | 192 | 0xC0 |
| +21 | trailer | u8 | 18 | |

**Destination enum (slot +4) — verifierade värden:**

| Enum | Destination |
|---:|---|
| 1 | InsA Param1 (default) |
| 50 | Rev Send |
| 60 | Element Level |
| 61 | Element Pan |
| 87 | HPF Cutoff |
| 100 | Part Pan |
| 118 | MS Length |

(Värden >127 sätter destination_hi=1.)

**Curve Type-system (komplext, fält +10 + +12 + +8):**

| Curve | +8 | +10 | +12 | Notering |
|---|---:|---:|---:|---|
| Standard | 0 | 5 | 0 | Default (ingen ändring vid edit) |
| Sigmoid | 0 | 2 | 3 | |
| Steps | 19 | 2 | 0 | 3-byte konfiguration |
| Threshold | 2 | 0 | 1 | 3-byte konfiguration |

**OBS: Param1 OCH Curve Type delar byte +10.** När man väljer en non-Standard
kurva används +10 för "curve primary code", medan i Standard-läge är +10 = Param1.
Detta är ett polyvalent fält där tolkningen beror på curve_secondary (+12).

Verifierat från: AWM2_00_Init_CA_Source_AsgnKnob1..8, CA_CurveType_Sigmoid/Standard/Steps/Threshold,
CA_Polarity_Bi/Uni, CA_Param1_8, CA_Param2_3, CA_Source_AsgnKnob1_Destination1_*

### Hur strukturerna samarbetar

När man editerar `AsgnKnob 1 → Part 1 Assign 1` i UI (bild 31):
- **Common Control Assign slot N** sätter Source + global Destination.
- **Part 1 Control Assign slot M** specificerar per-Part destination-detaljer.
- Båda skrivs samtidigt när routing skapas i UI.

Detta är ett **double-layer routing-system**: Common är globalt, Part är
specifikt. Strukturerna är **identiska** (22 bytes stride), bara olika basadresser.

---

# 8. Scene Structures ★★★★★

Två separata strukturer: Scene Struct 1 (perf-globala flaggor) och Scene Struct 2 (per-Part Lane snapshots).

## 8.1 Scene Struct 1 — perf-globala ★★★★★

```
SCENE_STRUCT1_BASE   = 1710
SCENE_STRUCT1_STRIDE = 71
SCENE_COUNT          = 8
```

**Område:** `blob[1710:2278]` = 568 bytes (8 scener × 71 bytes).

**Per-scen fält (9 fält inom 71-byte record):**

| Relativ | Fält | Encoding | Default |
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

**Per-scene SuperKnob value mirror:** `blob[+1710 + N*71 + 25..26]` (u16le, samma data som per-scene SK-array vid abs 184).

```python
def scene_struct1_abs(field_name, scene_idx):
    """scene_idx: 0..7"""
    return 1710 + scene_idx * 71 + SCENE_STRUCT1_FIELDS[field_name]
```

**Cross-scene-verifiering:**
- Scene 4 SuperKnob @ 1925 = 1710 + 3×71 + 2 ✓
- Scene 8 ArpMsFx @ 2212 = 1710 + 7×71 + 5 ✓
- Scene 8 SuperKnob @ 2209 = 1710 + 7×71 + 2 ✓

## 8.2 Scene Struct 2 — per-part Lane ★★★★★

```
SCENE_STRUCT2_BASE   = 7421
SCENE_STRUCT2_STRIDE = 84
```

**Område:** `blob[7421:8093]` = 672 bytes (8 scener × 84 bytes).

**Per-scen fält (11 fält):**

| Relativ | Fält | Live mirror abs | Encoding |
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

**Notering:** KbdCtrl och NoteLimit per-part-toggles ligger i **Struct 1** (rel 15, 16), inte i Struct 2. UI-listan är förvirrande på den punkten.

**Hypotes (ej verifierad):** Scene Struct 2 är troligen aktiv-part-baserad (84 bytes räcker inte för 16 parts × 11 fält).

## 8.3 Sidoeffekter vid scen-redigering

- `blob[+32]` ändras vid Scene Common Offset toggle (perf-nivå master switch)
- `blob[+7417]` ändras vid Scene1 AEG Offset Off (160→115, mekanism okänd)
- `blob[+7419]` ändras vid varje per-part scen-redigering (modified-flagga, +1)

---

# 9. MS Sequencer ★★★★★

Område: `blob[8929:12404]` (i Part Common). Stride **884 bytes per lane** × 4 lanes.

**Lane-baser (Part 1):**

| Lane | Bas (abs) |
|---|---|
| Lane 1 | 8929 |
| Lane 2 | 9813 |
| Lane 3 | 10697 |
| Lane 4 | 11581 |

(Differens 884 ✓ verifierat över alla 4 lanes.)

## 9.1 Per-lane offsets (relativ från lane-bas) ★★★★★

| Rel | Fält | Encoding | Default |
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

Sex Performance Common-fält som styr Motion Seq globalt för hela
Performance. Verifierat med dedikerade testfiler (`Sequencer_Lane1_Common_*`)
samt TEST5R3-T4b/c/d (Lane 2/3/4 Swing-test → samma byte 100).

**UI-namn vs intern terminologi:** I UI-vyn "Motion Seq > Common / Lane"
heter sektionen "Common". Testfilernas namn (`Lane1_Common_*`) är
missvisande — fälten är **inte per-Lane**, de gäller alla Lanes och alla
Parts. Korrekt namn är "Common Motion Seq" eller "Performance MS".

| abs | Fält | Encoding | Default | Bevis |
|---|---|---|---|---|
| 100..101 | Common MS Swing | u16le c128 | 128 | `Lane1_Common_Swing_50` |
| 102 | Common MS Unit | u8 enum (3=1/16, 0=50%) | 3 | `Lane1_Common_Unit_50%` |
| 358 | ArpSelect | u8 0-indexerat | 0 (=Arp1) | (multi-test) |
| 360 | SyncQuantize | u8 | 0 (=OFF) | `Arp_Common_SyncQuantize_120` |
| 654 | MSSelect | u8 0-indexerat | 0 (=MS1) — OBS: kollision med side-effect-flagga (sektion 17) | |
| 656..657 | Common MS Amplitude | u16le c128 | 128 | `Lane1_Common_Amplitude_50` |
| 658..659 | Common MS Shape | u16le c64 | 64 | `Lane1_Common_Shape_50` |
| 660..661 | Common MS Smooth | u16le c128 | 128 | `Lane1_Common_Smooth_50` |
| 662..663 | Common MS Random | u16le c128 | 128 | `Lane1_Common_Random_50` |

## 9.3 Part Motion Sequencer (Part Common) ★★★★★

Sex Part Common-fält som styr Motion Seq för hela Part (alla 4 Lanes
i parten). I UI-vyn syns dessa under "Part"-sektionen, distinkt från
"Common"-sektionen ovan.

**Verifierat** testfiler (`Lane1_Part_*`) samt TEST5R3-T4b-ViewLane2-Swing50
(View Lane 2 + Part Swing 50 → samma byte 6887 som med View Lane 1).
View Lane-dropdown påverkar **inte** dessa bytes — den styr endast
Edit Part Sequencer-vyns visning.

| abs (Part 1) | Rel (sub-blob +N) | Fält | Encoding | Default |
|---:|---:|---|---|---:|
| 6887..6888 | +186 | Part MS Swing | u16le c128 | 128 |
| 6889..6890 | +188 | Part MS Amplitude | u16le c128 | 128 |
| 6891..6892 | +190 | Part MS Shape | u16le c64 | 64 |
| 6893..6894 | +192 | Part MS Smooth | u16le c128 | 128 |
| 6895 | +194 | Part MS Random | u8 direct 0..100 | 0 |
| 7097 | +396 | Part MS Unit | u8 enum (3=1/16, 0=50%) | 3 |

**Stride:** 5765 bytes mellan parts (Part 2 Swing @ 12652 = 6887 + 5765).

**Shared offsets:** `abs 6887` delas med "Arp Swing" (samma byte används
för båda funktionerna). `abs 7097` delas med "Arp Unit".

## 9.4 Per-lane data (Lane-block) ★★★★★

| abs | Fält | Encoding | Default |
|---|---|---|---|
| 12753 | Part seq-field | u8 (3=default, 4=seq-sync) | 3 |
| 13116 | Part arp-field | u8 (0=default, 9=arp-aktiv) | 0 |

---

# 10. Engine-data: AN-X ★★★★★

Uppmätt i ESP (`ESP_ENGINE_REFERENCE_sv.md` §6). Block 689 byte, magic 110. abs-värdena gäller Part 1 i en enparts-performance (ESP-rel 0 = 12465); andra parter: `esp_layout.field_offset()`.

```
u32 110 | 110 B pre-oscillator                                       rel 0–109
u32 3   | 3 × oscillator: u32 39 | 39 flags | u32 78 | 78 B data      O1 data rel 161 (abs 12626), stride 125
u32 2   | 2 × filter:     u32 39 | 39 flags | u32 30 | 30 B data      F1 data rel 540 (abs 13005), stride 77
u32 34  | 34 B modifier                                                 data rel 651–684 (abs 13116)
```

## 10.1 Oscillator (OSC1; OSCn = + 125·(n−1)) ★★★★★

| abs (Part 1) | rel | Byte | Fält (ESP-namn) | Visning | Kodning |
|---|---|---|---|---|---|
| 12626 | 0 | 1 | Oscillator Wave | Saw1 … Sine | 0=Saw1, 1=Saw2, 2=Square, 3=Triangle, 4=Sine |
| 12628 | 2 | 1 | Oscillator Octave | 64' … 1' | 0=64', 1=32', 2=16', 3=8', 4=4', 5=2', 6=1' |
| 12630 | 4 | 2 | Oscillator Pitch | -1200cent … +1200cent | ESP-tabell |
| 12632 | 6 | 2 | Oscillator Pitch EG Depth | -4800cent … +4800cent | ESP-tabell |
| 12634 | 8 | 2 | PEG Depth / Vel Sensitivity | -255 … +255 | raw = v +256 |
| 12636 | 10 | 2 | Oscillator Pitch LFO Depth | -4800cent … +4800cent | ESP-tabell |
| 12638 | 12 | 1 | Oscillator Self Sync Pitch | 0cent … 4800cent | raw = 0.04·v |
| 12640 | 14 | 2 | Sync Pitch Vel Sensitivity | -255 … +255 | raw = v +256 |
| 12642 | 16 | 2 | Osc Self Sync EG Depth | -4800cent … +4800cent | raw = 0.04·v +256 |
| 12644 | 18 | 2 | Osc Self Sync LFO Depth | -4800cent … +4800cent | raw = 0.04·v +256 |
| 12646 | 20 | 1 | Oscillator Pulse Width | 1.0% … 99.0% | ESP-tabell |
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

| abs (Part 1) | rel | Byte | Fält (ESP-namn) | Visning | Kodning |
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

| abs (Part 1) | rel | Byte | Fält (ESP-namn) | Visning | Kodning |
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

## 10.4 Pre-oscillator-området ★★★★★

| abs (Part 1) | rel | Byte | Fält (ESP-namn) | Visning | Kodning |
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

Part Common-AEG-offseten (6849–6855) och Amplitude EG ovan (12553–12561) är separata kontroller.

## 10.5 Enhetsflaggor

Varje oscillator och filter börjar med `u32 39` och 39 on/off-flaggor (default 1): OSC1 12579–12621, OSC2 12704–12746, OSC3 12829–12871, F1 12958–13000, F2 13035–13077. ESP exponerar dem inte; behåll dem oförändrade. De är *Controller Box Switch*-blocken i MODX M Data List.

## 10.6 Part-LFO-destinationer för AN-X ★★★★★

Part-LFO:ns destinationsrader är Part Common-fält (rel +516/+518, +520/+522, +524/+526; §5.2) med samma adresser för alla motorer. AN-X-destinationer omfattar Osc Level = 83 och InsA Param 3/5/7 = 3/5/6. Djupkvoter per oscillator är inte identifierade i ESP; OSC rel +67/+69/+71 är höga byten i Oscillator LFO Phase/Delay/Fade In.

## 10.9 AWM2 Element Count ★★★★★

En AWM2-part rymmer 8, 16, 32, 64 eller 128 element-platser. Antalet lagras i Part Common rel +196 (abs 6897) och som AWM2-blockets magic (u32 på blockstart + 1, låg byte abs 12464 för Part 1). Varje plats är 313 byte; blocket är 4 + 313·n byte och alla efterföljande byte flyttas (n − 8)·313. Element n:s data = blockstart + 9 + (n − 1)·313 (Part 1: 12469 + (n − 1)·313).

---

# 11. Engine-data: AWM2 ★★★★★

Block 4 + 313·n byte, magic = element-platser n. Uppmätt i ESP med bytesvep (`ESP_ENGINE_REFERENCE_sv.md` §8).

```
u32 n (element slots)
n × element (313 B):
   u32 43  | 43 B   rel 0–42:    switches (rel 0, 1, 2, 6) + 39 flags (rel 3–5, 7–42)
   u32 40  | 40 B   rel 47–86:   group, waveform, pan, XA, limits, connect, key on delay
   u32 54  | 54 B   rel 91–144:  amplitude, AEG, level scaling
   u32 48  | 48 B   rel 149–196: pitch, PEG
   u32 108 | 108 B  rel 201–308: filter, FEG, filter scaling, element EQ, element LFO
```

Delblockslängderna ligger på rel 43–46, 87–90, 145–148 och 197–200; rel 309–312 är nästa elements `u32 43`. Fälten i delblock 2–5 är u16 LE; skriv hög byte som 0 utom för waveform (0–29), cutoff och HPF (0–3).

## 11.1 Elementfält ★★★★★

| rel | Byte | Fält | Kodning / intervall | Status | Anmärkning |
|---|---|---|---|---|---|
| 0 | 1 | Element Switch | 0/1 | ESP hörbar |  |
| 1 | 1 | Key On Delay Tempo Sync | 0/1 | ESP hörbar |  |
| 2 | 1 | Half Damper Switch | 0/1 | ESP offset |  |
| 6 | 1 | Extended LFO Switch | 0/1 | ESP offset | väljer LFO-speed rel 289 (normal) eller rel 307 (extended) |
| 49 | 2 | Element Group | 0–7 | ESP intervall |  |
| 51 | 2 | Waveform Number | u16, high byte 0–29 | ESP hörbar | hög byte används |
| 59 | 2 | Pan | raw = v + 64 | ESP hörbar |  |
| 61 | 2 | Random Pan | 0–127 | ESP offset |  |
| 63 | 2 | Alternate Pan | raw = v + 64 | ESP hörbar |  |
| 65 | 2 | Scaling Pan | raw = v + 64 | ESP hörbar |  |
| 67 | 2 | XA Control | 0–7 | ESP hörbar |  |
| 69 | 2 | Note Limit Low | note 0–127 | ESP hörbar |  |
| 71 | 2 | Note Limit High | note 0–127 | ESP hörbar |  |
| 73 | 2 | Velocity Limit Low | 1–127 | ESP hörbar |  |
| 75 | 2 | Velocity Limit High | 1–127 | ESP hörbar |  |
| 77 | 2 | Velocity Cross Fade | 0–127 | ESP offset |  |
| 79 | 2 | Key On Delay Time Length | 0–127 | ESP hörbar |  |
| 81 | 2 | Element Connect | 0 Thru, 1 InsA, 2 InsB | ESP intervall |  |
| 85 | 2 | Key On Delay Note Length | 5–21 | ESP intervall |  |
| 91 | 2 | Element Level | 0–127 | ESP hörbar |  |
| 93 | 2 | Level Velocity Sensitivity | raw = v + 64 | ESP hörbar | kraftig verkan: < 64 dämpar höga velocities, > 64 låga |
| 95 | 2 | AEG Offset |  | ESP offset |  |
| 97 | 2 | Level Velocity Curve | 0–4 | ESP intervall |  |
| 99 | 2 | AEG Attack Time | 0–127 | ESP hörbar |  |
| 101 | 2 | AEG Decay 1 Time | 0–127 | ESP hörbar |  |
| 103 | 2 | AEG Decay 2 Time | 0–127 | ESP hörbar |  |
| 105 | 2 | AEG Half Damper Time | 0–127 | ESP offset |  |
| 107 | 2 | AEG Release Time | 0–127 | ESP hörbar |  |
| 109 | 2 | AEG Initial Level | 0–127 | ESP hörbar |  |
| 111 | 2 | AEG Attack Level | 0–127 | ESP hörbar |  |
| 113 | 2 | AEG Decay 1 Level | 0–127 | ESP hörbar |  |
| 115 | 2 | AEG Decay 2 Level | 0–127 | ESP hörbar |  |
| 117 | 2 | AEG Time Velocity Segment | 0–4 | ESP intervall |  |
| 119 | 2 | AEG Time Velocity Sensitivity | raw = v + 64 | ESP hörbar |  |
| 121 | 2 | AEG Time Key Follow | raw = v + 64 | ESP hörbar |  |
| 123 | 2 | Amp Scaling Center Key | note | ESP offset |  |
| 125 | 2 | Amp Scaling Break Point 1 | note | ESP offset |  |
| 127 | 2 | Amp Scaling Break Point 2 | note | ESP hörbar |  |
| 129 | 2 | Amp Scaling Break Point 3 | note | ESP offset |  |
| 131 | 2 | Amp Scaling Break Point 4 | note | ESP offset |  |
| 133 | 2 | Amp Scaling Offset 1 | raw = v + 128 | ESP offset |  |
| 135 | 2 | Amp Scaling Offset 2 | raw = v + 128 | ESP offset |  |
| 137 | 2 | Amp Scaling Offset 3 | raw = v + 128 | ESP hörbar |  |
| 139 | 2 | Amp Scaling Offset 4 | raw = v + 128 | ESP hörbar |  |
| 141 | 2 | Level Key Follow | raw = v + 64 | ESP hörbar |  |
| 143 | 2 | AEG Release Adjustment | raw = v + 64 | ESP offset |  |
| 149 | 2 | Coarse Tune | raw = v + 64, 16–112 (±48) | ESP hörbar |  |
| 151 | 2 | Fine Tune | raw = v + 64 | ESP hörbar |  |
| 153 | 2 | Pitch Velocity Sensitivity | raw = v + 64 | ESP hörbar |  |
| 155 | 2 | Random Pitch Depth | 0–127 | ESP hörbar |  |
| 157 | 2 | Pitch Key Follow | raw 64 = 0 % | ESP hörbar |  |
| 159 | 2 | Pitch Key Follow Center Key | note | ESP offset |  |
| 161 | 2 | Fine Scaling Sensitivity | raw = v + 64 | ESP offset |  |
| 163 | 2 | PEG Hold Time | 0–127 | ESP hörbar |  |
| 165 | 2 | PEG Attack Time | 0–127 | ESP hörbar |  |
| 167 | 2 | PEG Decay 1 Time | 0–127 | ESP hörbar |  |
| 169 | 2 | PEG Decay 2 Time | 0–127 | ESP hörbar |  |
| 171 | 2 | PEG Release Time | 0–127 | ESP offset |  |
| 173 | 2 | PEG Hold Level | raw = v + 128 | ESP offset |  |
| 175 | 2 | PEG Attack Level | raw = v + 128 | ESP hörbar |  |
| 177 | 2 | PEG Decay 1 Level | raw = v + 128 | ESP hörbar |  |
| 179 | 2 | PEG Decay 2 Level | raw = v + 128 | ESP hörbar |  |
| 181 | 2 | PEG Release Level | raw = v + 128 | ESP offset |  |
| 183 | 2 | PEG Depth | raw = v + 64 | ESP hörbar |  |
| 185 | 2 | PEG Time Velocity Segment | 0–4 | ESP intervall |  |
| 187 | 2 | PEG Time Velocity Sensitivity | raw = v + 64 | ESP hörbar |  |
| 189 | 2 | PEG Depth Velocity Sensitivity | raw = v + 64 | ESP hörbar |  |
| 191 | 2 | PEG Depth Velocity Curve | 0–4 | ESP hörbar |  |
| 193 | 2 | PEG Time Key Follow | raw = v + 64 | ESP hörbar |  |
| 195 | 2 | (unnamed field) | ESP saves ≥ 124 | ESP offset | visas inte i ESP |
| 201 | 2 | Filter Type | enum as FM-X Filter Type (0 LPF24D … 21 Thru) | ESP hörbar | lista enligt Yamahas MODX M Data List; ett skrivet värde 20 sparades som 15 |
| 203 | 2 | Filter Cutoff | u16 0–1023 (high byte 0–3) | ESP hörbar | hög byte används |
| 205 | 2 | Filter Cutoff Velocity Sensitivity | raw = v + 64 | ESP hörbar |  |
| 207 | 2 | Filter Resonance | 0–127 | ESP hörbar |  |
| 209 | 2 | Filter Resonance Velocity Sensitivity | raw = v + 64 | ESP hörbar |  |
| 211 | 2 | HPF Cutoff | u16 0–1023 (high byte 0–3) | ESP hörbar | hög byte används |
| 213 | 2 | Filter Distance | raw = v + 128 | ESP offset |  |
| 215 | 2 | Filter Gain | u16, 0.375 dB/step, 230 ≈ 0 dB | ESP hörbar | 96 → −51 dB, 192 → −15 dB, 255 → +9 dB; 1–64 tyst |
| 217 | 2 | FEG Hold Time | 0–127 | ESP hörbar |  |
| 219 | 2 | FEG Attack Time | 0–127 | ESP hörbar |  |
| 221 | 2 | FEG Decay 1 Time | 0–127 | ESP offset |  |
| 223 | 2 | FEG Decay 2 Time | 0–127 | ESP hörbar |  |
| 225 | 2 | FEG Release Time | 0–127 | ESP offset |  |
| 227 | 2 | FEG Hold Level | raw = v + 128 | ESP offset |  |
| 229 | 2 | FEG Attack Level | raw = v + 128 | ESP hörbar |  |
| 231 | 2 | FEG Decay 1 Level | raw = v + 128 | ESP hörbar |  |
| 233 | 2 | FEG Decay 2 Level | raw = v + 128 | ESP hörbar |  |
| 235 | 2 | FEG Release Level | raw = v + 128 | ESP offset |  |
| 237 | 2 | FEG Depth | raw = v + 64 | ESP hörbar |  |
| 239 | 2 | FEG Time Velocity Segment | 0–4 | ESP intervall |  |
| 241 | 2 | FEG Time Velocity Sensitivity | raw = v + 64 | ESP hörbar |  |
| 243 | 2 | FEG Depth Velocity Sensitivity | raw = v + 64 | ESP hörbar |  |
| 245 | 2 | FEG Depth Velocity Curve | 0–4 | ESP intervall |  |
| 247 | 2 | FEG Time Key Follow | raw = v + 64 | ESP hörbar |  |
| 249 | 2 | Filter Scaling Center Key | note | ESP offset |  |
| 251 | 2 | Filter Scaling Break Point 1 | note | ESP offset |  |
| 253 | 2 | Filter Scaling Break Point 2 | note | ESP hörbar |  |
| 255 | 2 | Filter Scaling Break Point 3 | note | ESP offset |  |
| 257 | 2 | Filter Scaling Break Point 4 | note | ESP offset |  |
| 259 | 2 | Filter Scaling Cutoff Offset 1 | raw = v + 128 | ESP offset |  |
| 261 | 2 | Filter Scaling Cutoff Offset 2 | raw = v + 128 | ESP offset |  |
| 263 | 2 | Filter Scaling Cutoff Offset 3 | raw = v + 128 | ESP hörbar |  |
| 265 | 2 | Filter Scaling Cutoff Offset 4 | raw = v + 128 | ESP hörbar |  |
| 267 | 2 | Filter Cutoff Key Follow |  | ESP hörbar |  |
| 269 | 2 | HPF Cutoff Key Follow | raw = v + 64 | ESP hörbar |  |
| 271 | 2 | Element EQ Type | 0–5 | ESP hörbar |  |
| 273 | 2 | Element EQ Q | 0–31 | ESP intervall |  |
| 275 | 2 | Element EQ Low Frequency |  | ESP hörbar |  |
| 277 | 2 | Element EQ Low Gain | 32–96 (±12 dB, 2.667 raw/dB) | ESP hörbar |  |
| 279 | 2 | Element EQ High Frequency | 131–241 | ESP hörbar |  |
| 281 | 2 | Element EQ High Gain | 32–96 (±12 dB, 2.667 raw/dB) | ESP hörbar |  |
| 283 | 2 | Element LFO Wave | 0 Saw, 1 Triangle, 2 Square | ESP hörbar |  |
| 285 | 2 | Element LFO Key On Reset | 0/1 | ESP offset |  |
| 287 | 2 | Element LFO Delay | 0–127 | ESP hörbar |  |
| 289 | 2 | Element LFO Speed (normal) | 0–63 | ESP offset |  |
| 291 | 2 | Element LFO Amp Mod Depth | 0–127 | ESP hörbar |  |
| 293 | 2 | Element LFO Pitch Mod Depth | 0–127 | ESP hörbar |  |
| 295 | 2 | Element LFO Filter Mod Depth | 0–127 | ESP hörbar |  |
| 297 | 2 | Element LFO Fade In Time | 0–127 | ESP hörbar |  |
| 299 | 2 | Element LFO Phase Offset | 0–5 | ESP intervall |  |
| 301 | 2 | Element LFO Destination 1 Depth Ratio | 0–127 | ESP offset |  |
| 303 | 2 | Element LFO Destination 2 Depth Ratio | 0–127 | ESP offset |  |
| 305 | 2 | Element LFO Destination 3 Depth Ratio | 0–127 | ESP offset |  |
| 307 | 2 | Element LFO Speed (extended) | 0–127 | ESP hörbar | 0 = stilla, 127 = mycket snabb |

---

# 12. Engine-data: FM-X ★★★★★

Block 1148 byte, magic 82. ESP-rel 0 = 12465 (Part 1). Uppmätt i ESP (`ESP_ENGINE_REFERENCE_sv.md` §7).

```
u32 82  | 82 B pre-operator                                        rel 0–81
u32 70  | 70 B filter + FEG                                         data rel 86–155
u32 8   | 8 × operator: u32 39 | 39 flags | u32 76 | 76 B data    O1 data rel 207 (abs 12672), stride 123
```

## 12.1 Pre-operator-området, filter och FEG ★★★★★

| abs (Part 1) | rel | Byte | Fält (ESP-namn) | Visning | Kodning |
|---|---|---|---|---|---|
| 12465 | 0 | 1 | Random Pan Depth | 0 … 127 | raw = v |
| 12467 | 2 | 1 | Alternate Pan Depth | L64 … R63 | raw = v +64 |
| 12469 | 4 | 1 | Scaling Pan Depth | -64 … +63 | raw = v +64 |
| 12471 | 6 | 1 | Key On Delay Time Length | 0 … 127 | raw = v |
| 12473 | 8 | 1 | Key On Delay Tempo Sync Switch | OFF … ON | 0=OFF, 1=ON |
| 12475 | 10 | 1 | Key On Delay Note Length | 1/16 … 1/4 x 8 | enum 5=1/16 … 21=1/4 x 8 |
| 12477 | 12 | 1 | Pitch Velocity Sensitivity | -64 … +63 | raw = v +64 |
| 12479 | 14 | 1 | Random Pitch Depth | 0 … 127 | raw = v |
| 12481 | 16 | 1 | Pitch Key Follow Sensitivity | -200% … +200% | ESP-tabell |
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
| 12601 | 136 | 1 | Filter Cutoff Key Follow | -200% … +200% | ESP-tabell |
| 12619 | 154 | 1 | HPF Cutoff Key Follow | -200% … +200% | ESP-tabell |

## 12.2 Operator (OP1; OPn = + 123·(n−1)) ★★★★★

Coarse/Fine ligger på operator-rel 4/6 (abs 12676/12678); de är inte ESP-parametrar.

| abs (Part 1) | rel | Byte | Fält (ESP-namn) | Visning | Kodning |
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

# 13. Engine-data: Drum ★★★★★

Block 4968 byte = 00 + u32 73 + 73 × (u32 64 + 64 B). Key k:s data = blockstart + 9 + (k−1)·68 (Part 1: `12469 + (k−1)·68`); key k spelar MIDI-not 23 + k (key 1 = not 24 = C0 med C3 = 60). Drum-parter använder den gemensamma Part Common-layouten. Alla key-fält är u16 LE.

## 13.1 Drum key-fält ★★★★★

| rel | Byte | Fält | Kodning / intervall | Status | Anmärkning |
|---|---|---|---|---|---|
| 0 | 2 | Drum Key Switch | 0/1 | ESP hörbar |  |
| 2 | 2 | (reserved, must be 0) | 0 | ESP hörbar | värde ≠ 0 tystar keyn; ESP sparar 0 |
| 4 | 2 | Receive Note Off | 0/1 | ESP offset |  |
| 6 | 2 | Key Assign Mode | 0 Single, 1 Multi | ESP offset |  |
| 8 | 2 | Alternate Group |  | ESP offset | ESP sparar värdet utan begränsning |
| 10 | 2 | Waveform Number | u16, high byte 0–29 | ESP hörbar | hög byte används |
| 12 | 2 | Pan | raw = v + 64 | ESP hörbar |  |
| 14 | 2 | Random Pan | 0–127 | ESP hörbar |  |
| 16 | 2 | Alternate Pan | raw = v + 64 | ESP hörbar |  |
| 18 | 2 | (unnamed field) | 0–127 | ESP offset |  |
| 20 | 2 | (unnamed field) | default 64 | ESP offset |  |
| 22 | 2 | Drum Key Connect | 0 Thru, 1 InsA, 2 InsB | ESP hörbar |  |
| 24 | 2 | (unnamed field) | default 64 | ESP offset |  |
| 26 | 2 | Level | 0–127 | ESP hörbar |  |
| 28 | 2 | Level Velocity Sensitivity | raw = v + 64 | ESP hörbar | kraftig verkan, som element rel 93 |
| 30 | 2 | AEG Attack Time | 0–127 | ESP hörbar |  |
| 32 | 2 | AEG Decay 1 Time | 0–127 | ESP hörbar |  |
| 34 | 2 | AEG Decay 2 Time | 0–127 | ESP hörbar |  |
| 36 | 2 | AEG Decay 1 Level | 0–127 | ESP hörbar |  |
| 38 | 2 | Coarse Tune | raw = v + 64, 16–112 (±48) | ESP hörbar |  |
| 40 | 2 | Fine Tune | raw = v + 64 | ESP hörbar |  |
| 42 | 2 | Pitch Velocity Sensitivity | raw = v + 64 | ESP hörbar |  |
| 44 | 2 | Filter Cutoff | u16 0–1023 (high byte 0–3) | ESP hörbar | hög byte används |
| 46 | 2 | Filter Cutoff Velocity Sensitivity | raw = v + 64 | ESP hörbar |  |
| 48 | 2 | Filter Resonance | 0–127 | ESP hörbar |  |
| 50 | 2 | HPF Cutoff | u16 0–1023 (high byte 0–3) | ESP hörbar | hög byte används |
| 52 | 2 | EQ Type | 0–5 | ESP hörbar |  |
| 54 | 2 | EQ Q | 0–31 | ESP intervall | samma intervall som elementets EQ Q |
| 56 | 2 | EQ Low Frequency |  | ESP hörbar |  |
| 58 | 2 | EQ Low Gain | 32–96 (±12 dB, 2.667 raw/dB) | ESP hörbar |  |
| 60 | 2 | EQ High Frequency | 131–241 | ESP hörbar |  |
| 62 | 2 | EQ High Gain | 32–96 (±12 dB, 2.667 raw/dB) | ESP hörbar |  |

---

# 14. Insertion FX — KOMPLETT (57 typer) ★★★★★ / ★★★★☆

Insertion FX (InsA och InsB) gäller engine-oberoende.

## 14.1 Encoding

```
fxA: abs = PART + 275 (InsA), PART + 332 (InsB)
fxA[0] = lo-byte av 7-bit type index
fxA[1] = hi-byte av 7-bit type index
TypeIndex = hi * 128 + lo
```

## 14.2 FX_TYPE_INDEX (komplett tabell)

★★★★★ = binärverifierat med testfil
★★★★☆ = härlett från Effect Type List + MSB/LSB-formel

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
ANALOG DELAY MODERN  = 360    ★★★★☆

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
    """Returnerar (lo, hi) för ett InsertionFX-namn."""
    idx = FX_TYPE_INDEX.get(name.upper(), 0)
    return (idx & 0x7F, (idx >> 7) & 0x7F)

def fx_name_from_bytes(lo, hi):
    """Returnerar FX-namn från (lo, hi) bytes."""
    return FX_INDEX_TO_NAME.get(hi * 128 + lo, f'UNKNOWN({hi*128+lo})')
```

## 14.3 LFO Speed encoding (alla FX) ★★★★★

`raw = round(Hz × 23.7045)`

Datapunkter: 0.46 Hz→11, 0.80→19, 1.09→26, 1.30→31, 1.60→38, 1.98→47.

## 14.4 Symphonic + Classic Flanger parametrar (specifika)

**SYMPHONIC (12/12 ★★★★★):**

| fxA+ | Fält | Encoding | Default |
|---|---|---|---|
| 4 | LFO Speed | raw=round(Hz×23.7) | 11 (=0.46 Hz) |
| 6 | LFO Depth | direct | 25 |
| 8 | Delay Offset | tabellindex | 1 (≈0 ms) |
| 14 | EQ Low Freq | tabellindex | 22 |
| 16 | EQ Low Gain | c64 | 64 |
| 18 | EQ High Freq | tabellindex | 48 |
| 20 | EQ High Gain | c64 | 64 |
| 22 | Dry/Wet | direct | 64 |
| 24 | EQ Mid Freq | tabellindex | 38 |
| 26 | EQ Mid Gain | c64 | 64 |
| 28 | EQ Mid Width | tabellindex | 7 |

**CLASSIC FLANGER (16/16 ★★★★★):**

Som Symphonic + tre specifika fält:

| fxA+ | Fält | Encoding | Default |
|---|---|---|---|
| 10 | Delay Offset | tabellindex | 24 (=0.65 ms) |
| 12 | Feedback | raw = percent+100 | 151 (=51%) |
| 30 | Mod Phase | raw = phase_idx × 2 | (180°=16) |
| 32 | FB High Damp | raw = value × 10 | 9 (=0.9) |
| 34 | Analog Feel | direct | 0 |

(Övriga 49 FX-typer använder samma 22-param-mall som Reverb/Variation FX i Common-area med olika tolkningar per Type.)

---

# 15. Smart Morph ★★★★★

Smart Morph är inte en parameter utan en komplett filformat-utbyggnad.

## 15.1 Detektion ★★★★★

Två separata indikatorer (ger samma svar):

```python
def is_smart_morph(blob, file_data):
    # Indikator 1: byte i performance blob
    if blob[56] == 1:
        return True
    # Indikator 2: DSOM-chunk i container
    return b'DSOM' in file_data[64:200]  # i directory
```

**Verifiering:** `TEST-FMX-NORMAL.Y2L` har `blob[+56] = 0`, `TEST-FMX-SMARTMORPH.Y2L` har `blob[+56] = 1`. Clean direkt-diff över 1081 bytes (multiple side effects), men den isolerade nyckelbyten är just `+56`.

## 15.2 Container-utbyggnad

Smart Morph lägger till **4 chunks** i Y2L-filen:

| Chunk | Storlek (typisk) | Funktion |
|---|---|---|
| ESPG | 71 b | Edit Smart Performance Group (header) |
| ESOM | 71 b | Edit Smart Morph (metadata) |
| DSPG | 794 b | Data Smart Performance Group |
| **DSOM** | **~900 KB** | Data Smart Morph — embeddad YAMAHA-SOM-fil |

## 15.3 Performance-blob-ändringar vid Smart Morph

Förutom `blob[+56] = 1`:

| abs | NORMAL | SmartMorph | Tolkning |
|---|---|---|---|
| +56 | 0 | 1 | Smart Morph enable ★★★★★ |
| +66 | 0 | 16 | Side-effect (korrelerar med SM-aktivering) ★★★★★ |
| +728..+735 | 0 | u16le-array | Index/pekare till morph-keyframes ★★★★☆ |

## 15.4 DSOM-payload-struktur

```
DSOM-chunk-payload:
  +0    u32be: count = 1
  +4    'Data' (4 bytes)
  +8    u32be: inner_size
  +12   embeddat YAMAHA-SOM-fil
```

## 15.5 Embeddat YAMAHA-SOM-format ★★★☆☆

Eget format, inte standard YSFC:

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

**Inte mappat ännu.** Eget reverse-engineering-projekt.

## 15.6 Editor-strategi (Opaque-blob)

1. Detektera Smart Morph vid load
2. Visa varning: "Smart Morph data preserverad — engine-parametrar redigerbara, men inte morph-keyframes"
3. Tillåt redigering av reguljära parametrar (Performance/Part-fält)
4. Vid save: kopiera DSOM/ESPG/ESOM/DSPG **verbatim**, modifiera bara performance-blobben

Stänger inte dörren för full Smart Morph-stöd senare när YAMAHA-SOM reverse-engineeras.

---

# 16. UI-element EJ I BLOB ★★★★★

Följande UI-element existerar men sparas INTE i performance-blob:

## 16.1 Hardware Events (RcvSw)

- **Pitch Bend** — hardware-globalt
- **Ch.After Touch** — hardware-globalt
- **Poly.After Touch** — hardware-globalt

## 16.2 UI-state

- **Performance Favorite (Star)** — separat lagrad
- **MS Sequencer Lane Select** — UI-state, ej sparad
- **OP Mute / OP Solo** (FM-X) — real-time state

## 16.3 Hardware-globala settings

- **Global Tuning**
- **MC Flag**
- **System FX**
- **Transmit Switch**

## 16.4 Hard-coded i firmware

- Scene CC (= 92)
- Super Knob CC (= 95)
- Footswitch Assign (= Arp Sw)

---

# 17. Modified / Noise flaggor ★★★★★

Bytes som ändras vid spar utan att representera parameterdata. **Filtreras vid diff. Måste bevaras vid skriv.**

| Position | Funktion |
|---|---|
| `file[63]` | Save counter (yttre container) |
| `file[399]` | Save counter (kopia inuti EPFM) |
| `blob[+22]` | Sub-blob 1 edit-state (del av timestamp) |
| `blob[+23]`, `blob[+24]` | Sub-blob 1 (Common) timestamp/edit-state |
| `blob[+66]` | Common-area side-effect-flagga |
| `blob[+232]`, `blob[+234]` | Common-area edit-flags (parallella, 1→0) |
| `blob[+358]` | Arp/FX edit-counter (2→0 i 25+ tester) |
| `blob[+376]` | Reverb edit-state-flag (samexisterar med Reverb Category) |
| `blob[+654]` | Multi-trigger side-effect (9+ orelaterade tester) |
| `blob[+6724]`, `blob[+6725]` | Sub-blob 2 (Part 1) timestamp |
| `blob[+7167]`, `blob[+7168]` | Arp-relaterade edit-flags (250→0 / 10→0) |
| `blob[+7419]` | Scene edit-counter (per-Scene edit triggar 0→1) |
| Sub-blob N: +23, +24 | Per-part-edit-state (mönstret upprepas) |
| **CA+17** | MODX-internal byte i varje CA-slot |
| **Drum [6715, 6716, 6721]** | Drum-key kollaterala bytes |

```python
NOISE_BLOB = {
    22, 23, 24, 66,            # Sub-blob 1 timestamp + edit flags
    232, 234, 358, 376, 654,   # Common-area side-effect flags
    6724, 6725,                # Sub-blob 2 timestamp
    7167, 7168, 7419,          # Arp/Scene edit-counters
}
NOISE_FILE = {63, 399}
DRUM_COLLATERAL = {6715, 6716, 6721}
```

⚠️ **OBS:** Vissa NOISE-offsets samexisterar med riktiga parametrar:
- `blob[+376]` = Reverb Category (verklig param) MEN triggas också som side-effect
- `blob[+7419]` = per-Scene edit-counter

Editor: skriv korrekt UI-värde — MODX hanterar edit-flag-uppdateringar automatiskt.

---

# 18. Kvarvarande okartlagda regioner

~50 bytes nz är "riktigt okänt" (efter denna analys). Övriga ~201 nz bytes
är bekräftat OPAQUE — firmware-konstant data som inte exponeras i UI.

## 18.1 OPAQUE internal regions (~201 nz bytes)

**Definitionsegenskaper:**
- 0 testfiler i 1626-fils-korpus modifierar dessa bytes
- Bit-för-bit identiska över alla 4 engines (AWM2/Drum/FMX/ANX)
- Innehåller upprepande block-strukturer (CA-trailers, u16le-mönster)

| Region | Storlek | nz | Engine-agnostisk |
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

**Praktisk konsekvens:** Editor MÅSTE preserva dessa byte-för-byte. Försök
INTE att tolka eller modifiera dem — det är Yamaha-internal firmware-data.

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

Distinkt från Groups 1-4: **uppdateras automatiskt vid multi-part-skrivning**.
Specifikt `blob[+6695]` (max active part) ligger i Group 5.

Övriga bytes i Group 5 reflekterar internal state av part-arrangement och
ska kopieras verbatim utan tolkning.

## 18.3 Riktigt okänt (~50 nz bytes)

Bytes som varken är mappade UI-fält eller bekräftade OPAQUE — potentiella
framtida UI-fält som behöver dedikerade tester:

| Region | nz | Plats |
|---|---:|---|
| `[70:104]` återstående | ~14 | Perf-level toggles (3 av 17 mappade) |
| `[130:153]` (utöver 152=Ribbon CC) | 8 | Mellan Common toggles och Hardware Ribbon |
| `[232:246]` | 4 | Liten Common-region |
| `[357:377]` (utöver NOISE 358, 376) | 4 | Mellan Master FX och Reverb FX |
| `[4043:4063]` (utöver 4044) | 7 | Mellan Stride-106 grupper |
| `[12453:12466]` (utöver 12464-65) | 1 | Pre-engine padding |
| Spridda enstaka bytes | ~12 | Mellan kända fält |

## 18.4 Okartlagda toggle-bytes

abs **32, 36** — 2 toggles där UI-funktion ej är slutgiltigt identifierad.

## 18.5 Sammanfattning byte-täckning

```
Total bytes (ANX Init Base):     13150
Non-zero bytes:                   3766
UI-mappat (★★★★★/★★★★☆):       ~2523     (67.0% av nz)
Strukturellt mappat:             ~1041     (27.7% av nz)
OPAQUE (firmware-konstant):       ~201     ( 5.3% av nz)
Riktigt okänt:                    ~50      ( 1.3% av nz)
```

**Praktisk implikation:** ~98,7% non-zero coverage uppnådd. Återstående 1,3%
preserveras verbatim — ingen funktionalitetsförlust för editor.

## 18.6 Konsoliderad verifierad teknisk täckning ★★★★★

Detta avsnitt bevarar aktuella tekniska slutsatser som ursprungligen togs fram under fokuserade analys-pass. Det är inte en changelog; det är aktuell implementation-/referenskunskap som inte får tappas bort när äldre utforskande anteckningar tas bort.

### AN-X engine-täckning

AN-X engine-poolen betraktas som fullständigt mappad för kända användarredigerbara fält. Den aktuella modellen är:

| Kategori | Aktuell tolkning |
|---|---|
| UI-mappade fält | 171 fält, inklusive oscillator-, noise-, filter-, WaveFolder-, Mod LFO-destination- och EG-relaterade fält |
| Interna bytes | 458 firmware-/internbytes som kopieras eller seedas från verifierad baseline |
| Kvarvarande varierande omappade bytes | 0 kända |

Viktiga AN-X-fält som måste finnas kvar i referensen/serializern:

- Noise: `noise_tone`, `noise_connect`, `noise_unknown`
- Amp AEG: `amp_aeg_release`, `amp_aeg_time_vel`, `amp_aeg_sustain_hi`, `amp_aeg_time_vel_marker`
- OSC1/2/3: waveform, octave, pitch, PEG depth markers, pitch LFO depth, sync pitch, pulse width, shaper, connect och velocity-relaterade fält
- OSC EG per oscillator: attack, decay, sustain, release där de finns
- Filter / WaveFolder: `filter2_type`, `wavefolder_eg_depth`, `wavefolder_texture`
- Mod LFO matrix-trailers: OSC1/OSC2/OSC3/filter destination-trailers med default 127

Den explicita flat-mappningen av OSC-fält är säkrare än att anta perfekt uniform stride för alla OSC-fält. Serializern ska bevara kända AN-X interna/routing-konstanter byte-för-byte eller seeda dem från verifierad baseline.

### AWM2 element-täckning

AWM2 element-strukturen betraktas som fullständigt mappad för kända användarredigerbara fält. Återstående icke-UI-bytes är firmware-/internkonstanter eller padding som ska bevaras/stängas, inte exponeras som redigerbara parametrar.

Kritiska AWM2-slutsatser:

| Rel | Fält | Encoding / status |
|---:|---|---|
| +159 | `pegKFCenterNote` | MIDI-note; UI-bekräftad Pitch EG Center Key |
| +237 | `feg_depth` | verifierad FEG Depth |
| +239 | `feg_segment` | verifierad FEG Segment |
| +241 | `feg_time_vel` | verifierad FEG Time/Vel |
| +243 | `feg_depth_vel` | c64, binärverifierad med dedikerad single-edit-test |
| +245 | `feg_curve` / `filter_curve` | verifierad FEG Curve |
| +247 | `feg_time_key` / `filter_time_key` | verifierad FEG Time/Key |
| +249 | `feg_center_key` / `filter_scaling_center_key` | verifierad FEG Center Key |
| +289 | `lfoSpeed` | normal LFO speed när Extended LFO är av |

Konflikten kring rel `+243` är löst: fältet är `feg_depth_vel`, inte en orelaterad okänd byte. PEG/FEG-symmetrin är `FEG = PEG + 54` för motsvarande Segment, Time/Vel, Depth/Vel, Curve, Time/Key och Center Key.

AWM2 internkonstanter som ska vara stängda inkluderar rel `+46`, `+90`, `+148`, `+200`, padding vid `+309..+311` samt relaterade routing-/trailer-bytes. Extended LFO-default är `1` (ON), inte `0`.

Adresskonventionerna får inte blandas ihop:

| Konvention | Element 1 base | Användning |
|---|---:|---|
| audit abs | 12469 | dokumentation och binära testoffsets |
| `AWM2_ELEM_LAYOUT`, `AWM2_ELEMENT_FIELDS`, `AWM2_ELEM1_BASE` | 12469 | elementdatans start (serializer) |


### FM-X engine-täckning

FM-X betraktas som fullständigt mappad för aktuell användarredigerbar täckning. Den aktuella modellen är:

| Kategori | Aktuell tolkning |
|---|---|
| UI-mappade fält | 141 fält |
| Interna bytes | firmware-/internbytes (OP +62..+70 excluded; these are now mapped UI/modulation fields) |
| Kvarvarande varierande omappade bytes | 0 kända |

Viktiga FM-X-fält som måste finnas kvar i referensen/serializern:

- PEG: `fmx_peg_center_key`, `fmx_peg_level_decay2`, `fmx_peg_level_release`, `fmx_peg_time_attack`, `fmx_peg_time_decay1`, `fmx_peg_time_release`, `fmx_peg_depth`
- 2nd LFO / algorithm: `fmx_2nd_lfo_phase`, `fmx_2nd_lfo_delay`, `fmx_algorithm`, `fmx_feedback`
- Part Filter / FEG: resonance velocity, hold/release time, hold/attack/decay/sustain/release levels, depth, segment, time velocity, depth velocity, curve, time key och center key
- Filter Scaling: fyra breakpoints och fyra cutoff offsets
- Per-OP-fält: key-on reset, frequency mode, fixed-mode pitch key/velocity, AEG levels, level velocity, per-OP 2nd LFO pitch/amp mod destinations

FM-X OP-stride är 123 bytes. Per-OP-tilläggen är:

| Rel inom OP | Fält | Status |
|---:|---|---|
| +58 | `op_2nd_lfo_pitch_mod_dest` | UI-fält |
| +60 | `op_2nd_lfo_amp_mod_dest` | UI-fält |
| +62 | `op_pitch_controller_sensitivity` | UI/control field; neutral 0 |
| +64 | `op_level_controller_sensitivity` | UI/control field; neutral 0 |
| +66 | `op_1st_lfo_dest1_depth_ratio` | UI/modulation field; default 127 |
| +68 | `op_1st_lfo_dest2_depth_ratio` | UI/modulation field; default 127 |
| +70 | `op_1st_lfo_dest3_depth_ratio` | UI/modulation field; default 127 |

För OP1..OP8 upprepas positionerna med stride 123. Dessa +62..+70-fält är verifierade användar-/modulationsparametrar och ska inte klassas som interna trailerbytes.

### Drum engine-täckning

Drum använder annan offsetkonvention och annan Part Common-tolkning än AWM2/FM-X/AN-X. Drum key-mappningen och Drum Part Common-fälten betraktas som fullständigt mappade för aktuell UI-täckning.

| Område | Aktuell status |
|---|---|
| DRUM_KEY, 73 keys | 27 UI-fält per key, binärverifierade |
| DRUM_KEY internbytes | cirka 38 internbytes per key |
| DRUM_PART_COMMON | 27 UI-fält, binärverifierade |
| Insertion FX | delad Part-level InsA/InsB-struktur |

Filoffset beror på filen: filoffset = blob-offset + start på DPFM `Data`-payloaden (t.ex. 687 i AWM2/AN-X/FM-X-baselines och 669 i Drum-baselinen som användes vid testerna).

Drum key-zonen använder 73 keys med 68-byte stride. Key-mönstret `01 00 00 00 00 00 01 00` identifierar SW=1 och AssignMode=1. Kända key-positioner inkluderar Key 1 vid filoffset 13138, Key 36 vid 15518 och Key 73 vid 18034 i verifierad baseline-konvention.

Drum-key interna icke-noll-konstanter:

| Rel | Värde | Status |
|---:|---:|---|
| +18 | 90 | [INTERN], konstant |
| +67 | 64 | [INTERN], konstant |

Drum Part Common-fält som måste finnas kvar:

| Abs | Fält | Encoding / default |
|---:|---|---|
| 6815 | `drumPartMainCategory` | enum, default 16 |
| 6849 | `drumPartFilterAegAttack` | c64, default 64 |
| 6851 | `drumPartFilterAegDecay` | c64, default 64 |
| 6853 | `drumPartFilterAegSustain` | c64, default 64 |
| 6855 | `drumPartFilterAegRelease` | c64, default 64 |
| 6903 | `drumPartControlGroup` | enum, default 0 |

Drum delar inte det universella AEG-offset-blocket på samma sätt som AWM2/FM-X/AN-X. För Drum gäller rel `+126..+132` som Drum AEG, och rel `+144/+146` som Drum filter cutoff/resonance. Tolkningen av Part Common rel `+126..+158` är därför engine-specifik.

### Återstående testtäckningsnotering

Den aktuella referensen behandlar Stride-106 och opaque/preserved regions som icke-användarredigerbara tills ett framtida kontrollerat single-edit-test visar något annat. Ingen aktuell exportväg ska modifiera dessa regioner annat än genom att kopiera dem från källan eller från verifierad baseline.

# 19. Helper-funktioner (serializer-API)

## 19.1 Adress-beräkning ★★★★★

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

## 19.2 Engine-pool ★★★★★

`serializer/esp_layout.py` innehåller den ESP-verifierade strukturen och fälttabellerna:

```python
from esp_layout import walk_engine_blocks, field_offset, get_value, set_value
blocks = walk_engine_blocks(blob)            # part, engine, start, size, magic, rel0
off, size = field_offset(blob, 'ANX_FILTER', 'filter_cutoff', part=2, unit=1)
engine_pool_start(P) = 6701 + P*5765 - 6
engine_block_size('AWM2', n) = 4 + 313*n; 'AN-X' 689; 'FM-X' 1148; 'Drum' 4968
```

## 19.3 AWM2 Element ★★★★★

```python
AWM2_ELEM1_BASE     = 12469   # element 1:s data, Part 1
AWM2_ELEMENT_STRIDE = 313
awm2_element_base(block_start, n) = block_start + 9 + (n-1)*313
```

## 19.4 FM-X OP ★★★★★

```python
FMX_OP1_BASE  = 12672   # operator 1:s data, Part 1 (ESP-rel 207)
FMX_OP_STRIDE = 123
```

## 19.5 AN-X OSC ★★★★★

```python
ANX_OSC1_BASE   = 12626  # oscillator 1:s data, Part 1 (ESP-rel 161), stride 125
ANX_FILTER_BASE = 13005  # filter 1:s data (ESP-rel 540), stride 77
```

## 19.6 Drum-key ★★★★★

```python
DRUM_KEY1_BASE  = 12469   # key 1:s data, Part 1
DRUM_KEY_STRIDE = 68
DRUM_KEY_COUNT  = 73      # key k = MIDI-not 23 + k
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

## 19.8 CA strukturer ★★★★★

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

## 19.11 FX-utilities ★★★★★

```python
def fx_type_bytes(name):
    idx = FX_TYPE_INDEX.get(name.upper(), 0)
    return (idx & 0x7F, (idx >> 7) & 0x7F)

def fx_name_from_bytes(lo, hi):
    return FX_INDEX_TO_NAME.get(hi * 128 + lo, f'UNKNOWN({hi*128+lo})')
```

## 19.12 Strukturella metadata-bytes ★★★★★

Vid både read och write av performance måste dessa bytes vara korrekta.

```python
ENGINE_TYPE_BYTE = 6700  # 0=AWM2, 1=Drum, 2=FMX, 3=ANX
ENGINE_TYPE_VALUES = {0: 'AWM2', 1: 'Drum', 2: 'FMX', 3: 'ANX'}
ENGINE_TYPE_BY_NAME = {v: k for k, v in ENGINE_TYPE_VALUES.items()}

MAX_ACTIVE_PART_BYTE = 6695  # 1..16, högsta aktiva part-nummer

def get_engine_type_byte(blob):
    return ENGINE_TYPE_VALUES.get(blob[ENGINE_TYPE_BYTE], 'Unknown')

def get_max_active_part(blob):
    return blob[MAX_ACTIVE_PART_BYTE]

def set_engine_type_byte(blob, engine_name):
    """engine_name: 'AWM2' | 'Drum' | 'FMX' | 'ANX'"""
    blob[ENGINE_TYPE_BYTE] = ENGINE_TYPE_BY_NAME[engine_name]

def set_max_active_part(blob, max_part_idx):
    """max_part_idx: 1..16 (HÖGSTA part-nummer som är aktivt)"""
    blob[MAX_ACTIVE_PART_BYTE] = max_part_idx

def validate_engine_consistency(blob):
    """Verifiera att engine-byte matchar sub-blob 2 name suffix."""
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
    """slot_idx: 0..3, field_rel: rel-offset från slot-bas."""
    part_offset = sub_blob_start - 6701
    slot_base = AWM2_CONTROL_SOURCE_BASE + slot_idx * AWM2_CONTROL_SOURCE_STRIDE
    return slot_base + field_rel + part_offset
```

## 19.14 Motion Sequencer fält ★★★★★

UI-vy "Motion Seq > Common / Lane" har TVÅ sektioner med 6 fält vardera:

**"Common" (Performance Common-area, gäller alla parts):**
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

**"Part" (Part Common-area, gäller alla 4 Lanes i denna Part):**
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
    """Returnerar abs address för Part N:s Motion Seq Part-fält."""
    sub_blob_start = 6701 + (part_idx - 1) * 5765
    return sub_blob_start + PART_MOTION_SEQ_REL[f'{field}_rel']
```

**View Lane-dropdown (1-4)** i UI styr endast vilken Lane som visas i
Edit Part Sequencer-vyn — den ändrar **INTE** vilka bytes som påverkas
av Common/Part-fälten ovan. Båda sektionerna är Part-level (eller
Performance-level för Common), inte per-Lane.

Verifierat: TEST5R3-T4b-ViewLane2-Swing50 — ändring av "View Lane: 2"
+ Part Swing påverkar samma byte (6887) som med View Lane 1.

**Per-Lane data** (Lane Switch, Lane Velocity Limits, MS Grid, Pulse A/B m.fl.)
ligger i sub-blob 2 Lane-data-area [8929+, stride 884 per Lane]:
- Lane 1 LaneSwitch @ blob[+8929]
- Lane 2 LaneSwitch @ blob[+9813]
- Lane 3 LaneSwitch @ blob[+10697]
- Lane 4 LaneSwitch @ blob[+11581]

**Bakåtkompatibilitet:** `LANE1_COMMON` är alias för `COMMON_MOTION_SEQ`.

## 19.15 Multi-part pointer API ★★★★★

```python
SUBBLOB_POINTER_REL = (5763, 5764)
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
    """OBS: part1_engine_name = första engine i pool (= Part 1:s engine)."""
    pos0, pos1 = get_subblob_pointer_pos(part_idx)
    blob[pos0] = ENGINE_MAGIC_BYTES[part1_engine_name]
    blob[pos1] = 0

def get_entr_bitmask(max_active_part):
    """(1 << N) - 1 där N = max_active_part."""
    return (1 << max_active_part) - 1
```

## 19.16 Opaque-regions registry ★★★★★

```python
# Regioner som MÅSTE preserveras byte-för-byte. 0 testfiler modifierar dem.
OPAQUE_INTERNAL_REGIONS = [
    (487, 525),    # 38 b
    (732, 766),    # 34 b — 14 × u16le firmware-konstant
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
    """Returnerar True om offset är i en opaque-region."""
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
FILE_SAVE_COUNTER_POS = 60         # u32be, ökar +1 per spar
FILE_INNER_SAVE_COUNTER_POS = 396  # u32be, = file[60:64] - 1
CHUNK_CATALOG_POS = 64             # 6 × 8 bytes
CHUNK_NAMES = ['EPFM', 'ESYS', 'EFVT', 'DPFM', 'DSYS', 'DFVT']

def read_save_counter(file_data):
    """Returnerar u32be save counter från file[60:64]."""
    import struct
    return struct.unpack('>I', file_data[60:64])[0]

def write_save_counter(file_data, value):
    """Skriv save counter till file[60:64] OCH inner counter file[396:400]=value-1."""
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

# 20. Verifieringsstatus och testfil-register

## 20.1 Sammanfattning per engine

| Engine / Sektion | Status | Verifierat |
|---|---|---|
| Container (EPFM/DPFM/ESYS/EFVT/DSYS/DFVT) | KOMPLETT | ★★★★★ |
| Sub-blob universella modellen | KOMPLETT | ★★★★★ (alla 16 parts × alla 4 engines) |
| Engine-pool struktur | KOMPLETT | ★★★★★ |
| Performance Common (~30 fält) | KOMPLETT | ★★★★★ |
| Part Common (~25 fält) | KOMPLETT | ★★★★★ |
| Receive Switch (26/26) | KOMPLETT | ★★★★★ (utom pos 22 = INTERN) |
| Common Assigns (CA_PERF + CA_PART, 32 slots) | KOMPLETT | ★★★★★ |
| Scene Struct 1 (9 fält × 8 scener) | KOMPLETT | ★★★★★ |
| Scene Struct 2 (11 fält × 8 scener) | KOMPLETT | ★★★★★ (hypotes: aktiv-part) |
| Master EQ (15 fält) | KOMPLETT | 13 × ★★★★★ + 2 × ★★★★☆ (LoMid/HiMid Freq) |
| Reverb FX (26 fält) | KOMPLETT | ★★★★★ |
| Variation FX (28 fält) | KOMPLETT | ★★★★★ |
| Master FX (26 fält) | KOMPLETT | ★★★★★ |
| Common CC + Hardware Ribbon | KOMPLETT | ★★★★★ |
| Audio In + Envelope Follower | KOMPLETT | ★★★★★ |
| Per-Part 3-band EQ (7 fält) | KOMPLETT | ★★★★★ |
| Per-Part 2-band EQ (9 fält) | KOMPLETT | ★★★★★ |
| AN-X engine (684 b) | KOMPLETT | ★★★★★ OSC1 verifierad, OSC2/3 stride-bekräftade |
| AWM2 engine (2503 b) | KOMPLETT | ★★★★★ Element 1 verifierad, 8 elements verifierade |
| FM-X engine (1143 b) | KOMPLETT | ★★★★★ 8 OPs × 21 fält + LFO matriser |
| Drum engine (4963 b) | KOMPLETT | ★★★★★ 73 keys × 27 fält + 21 Part Common |
| Insertion FX (57 typer) | KOMPLETT | 12 × ★★★★★ + 45 × ★★★★☆ |
| Smart Morph | DETEKTION KLAR | ★★★★★ (DSOM-payload ej kartlagd) |
| MS Sequencer (4 lanes) | KOMPLETT | ★★★★★ Lane-bas + 29 fält/lane |

## 20.2 Lista över fält påstådda klara men utan test-referens

Områden som är dokumenterade men där vi inte hittade en clean testfil i korpusen. Kandidater för framtida verifiering:

- **Master EQ Lo Mid Freq (570)** — predikterat från stride
- **Master EQ Hi Mid Freq (582)** — predikterat från stride
- **FS Assign destination encoding (abs 164)** — ★★★☆☆
- **AN-X OSC2 / OSC3 EG-fält** — stride-extrapolerade från OSC1, ej direkt testade per-fält
- **AN-X Filter 2 fält** — stride-extrapolerade från Filter 1
- **FMX LFO Destinations 71, 73, 76** — UI-deduced från enum-position
- **CA Sources 2-7, 11-15** — endast PB/MW/Knob1-3 binärverifierade
- **AWM2 Element 2-8** — stride-verifierade men inte per-fält per element

Praktisk konsekvens: dessa fält följer etablerade mönster och kan användas i editor men ska markeras ★★★★☆ tills explicit verifierat.

## 20.3 Statistik från testkorpus

```
Total Y2L-testfiler analyserade:     1626
Clean 1-byte diff tester:             385
2-byte (u16le) diff tester:           293
Multi-byte diff tester (parametrar + side-effects):  ~700
Tomma/identiska tester:               ~248

Unika offsets binärverifierade med ≥1 clean test:  ~200 (u8) + ~21 (u16le) = 221
Unika offsets verifierade med ≥3 oberoende tester:  ~25
Offsets med max test-count (Detune):  37 oberoende tester
```

## 20.4 Patch Editor — implementation status

Rekommenderad arkitektur:

1. **Läs performance** från Y2L → parse via EPFM directory → DPFM → blob
2. **Decode parametrar** via offset-tabeller + encoding-funktioner
3. **UI-lager** per engine/sektion (FM-X OP, AWM2 Elem, AN-X OSC, Drum-key)
4. **Encode + skriv** ändrade bytes tillbaka till blob
5. **Exportera** ny Y2L via `buildYSFC`-funktion

**Editor read-path behöver:**
- Detektera antal sub-blobs (söka efter `00 00 00 15 "Init …"` headers)
- För Part N ≥ 2: använd `part_field_abs(N-1, payload_offset)`
- Engine-data ligger alltid i sista sub-blobben (solo) eller i engine-pool (multi-part)

**Editor write-path behöver:**
- Vid redigering av Part N: säkerställ att sub-blob N existerar
- Skapa tomma sub-blob-platshållare för alla parts upp till N
- Engine-data flyttas till sista sub-blobben / engine-pool

**Bevarad data (preserve verbatim):**
- ESYS/DSYS/EFVT/DFVT chunks (engine-oberoende)
- Smart Morph chunks (ESPG/ESOM/DSPG/DSOM)
- Stride-106 Zone/Control-blocks (Common region)
- Region [732:766] (14 × u16le)
- Region [788:840], [5843:5893], [7300:7419] (ej UI-mappade)
- Modified-flag-bytes (kopieras från source vid merge)
- CA+17 byte i varje CA-slot (MODX-internt)
- Drum kollaterala bytes [6715, 6716, 6721]

---

# 21. Lärdomar och process

## 21.1 UI-aliasing (en byte → flera UI-labels)

Vissa bytes har två UI-labels beroende på UI-vy:

| Byte | UI Label 1 | UI Label 2 |
|---|---|---|
| `blob[+68]` | Performance Volume | EF Master Output |
| `blob[+6831]` | Part Volume | EF Part Output |
| `blob[+766]` | Audio In Volume | EF AD Output Level |

Editor måste presentera båda labels i sina respektive UI-sektioner men förstå att de skriver samma fysiska byte.

## 21.2 Side-effect-flaggor

Vissa bytes ändras av många orelaterade UI-operationer:

| Byte | Beteende |
|---|---|
| `blob[+66]` | Common-area side-effect-flag — ändras vid många Common-edits |
| `blob[+654]` | Multi-trigger — minst 9 olika edit-typer ändrar denna |
| `blob[+23/24]`, sub-blob `+23/24` per N | Timestamp/edit-counter |

Dessa ÄR NOISE — ska filtreras vid diff-analys, men måste skrivas korrekt vid round-trip.

## 21.3 Verifieringsmetodik

Kontrollerat test (ändra X i UI, exportera, diff) är guldstandard. Minst 3-4 datapunkter behövs för encoding-säkerhet (center=64 vs center=128 vs direct osv). Statistisk korrelation över korpus utan riktade tester kan ge falska positiva.

Stjärnbetyg sätts först när bevis finns:
- **★★★★★** = binärverifierat med specifik testfil (lista i sektion 20)
- **★★★★☆** = härlett från officiell källdata eller etablerat mönster
- **★★★☆☆** = predikterat utan empirisk bekräftelse

---

**Slutet på YSFC Forge Full Context.**

