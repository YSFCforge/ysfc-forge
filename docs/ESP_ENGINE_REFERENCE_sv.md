# ESP-motorreferens – performancedata för MODX M / MONTAGE M

Referens för YSFC Forge. Inget är härlett från andra format.

**Omfattning:** ESP, MODX M och MONTAGE M (M-generationen: performance-blobbar i Y2L/Y2A/Y2B). Legacy-formaten (MODX, MODX+, MONTAGE classic: X7L/X8L/X7A/X8A …) har en annan, kortare layout och **omfattas inte** av detta dokument.

Samma data finns maskinläsbart i `ESP_VERIFIED_BYTE_MAP.csv` (denna mapp) och som Python-tabeller i `serializer/esp_layout.py`.

## Innehåll

1. Metod och konventioner
2. Blobstruktur, parter och motorpool
3. Motorblockens struktur
4. Performance Common
5. Part Common (alla motorer)
6. AN-X-motorn
7. FM-X-motorn
8. AWM2-motorn (element)
9. Drum-motorn (keys)
10. Regler för skrivare
11. Ej verifierat / öppna punkter

## 1. Metod och konventioner

- **Abs (1 part)** = offset i en performance med en part (Part Common på 6701, motorns ESP-rel 0 på 12465). Andra parter och motorer: avsnitt 2.
- **Rel** = offset i Part Common (5765 byte) eller i motorblocket (ESP-rel 0 = blockstart + 5).
- **Visning** = ESP-gränssnittets text vid min/max. `v` i en kodning är det numeriska visningsvärdet. 2-bytefält är u16 little-endian.
- **Kodning**: *linjär* (raw = a·v + b), *enum* (text = raw; "urval" = inte alla värden uppmätta), *tabell* (olinjär, visning → raw; interpolera mellan punkterna).

## 2. Blobstruktur, parter och motorpool

Uppmätta states: 8 × AN-X, 8 × FM-X, 8 × AWM2, 8 × Drum, en blandad 16-part-performance (AWM2, FM-X, AN-X, Drum, FM-X, Drum, AN-X, AWM2, AWM2, Drum, 6 × AWM2), en blandad 3-part-performance (Drum, AN-X, FM-X) och en AWM2-part med 8 resp. 128 element-platser.

```
0 … 6700                     Performance Common
6695                         P = antal parter (1–16)
6701 + (N−1)·5765            Part Common för part N (5765 byte)
S = 6701 + P·5765 − 6        motorpoolen börjar (första blocket)
block N börjar på            S + Σ storlek(block 1 … N−1)
ESP-rel 0 i block N          blockstart + 5
```

Varje block börjar med en `00`-byte (avslutningen av föregående struktur) följd av ett **u32 big-endian** antal/längd, som är motorns "magic"-värde:

| Motor | Motorkod (länk) | Magic (u32 på blockstart + 1) | Blockstorlek |
|---|---:|---:|---:|
| AWM2 | 0 | Element Count (1–128) | 4 + 313 · element (8 → 2508, 128 → 40068) |
| Drum | 1 | 73 (antal keys) | 4968 |
| FM-X | 2 | 82 (längd på pre-operator-blocket) | 1148 |
| AN-X | 3 | 110 (längd på pre-oscillator-blocket) | 689 |

**Länkmarkörer** i Part Common rel 5763/5764: part 1 … P−1 har `(1, motorkod för nästa part)`. Sista parten har `(magic för part 1:s motor, 0)`; dessa två byte sammanfaller med sista byten i första blockets u32 och första databyten. Motorordningen kan alltså läsas ur filen.

**AWM2 Element Count:** AWM2-magic är Element Count (1–128; ESP:s *Element Count* under Part Settings, lagras även i Part Common rel 200). Drum (73 tangenter), FM-X (8 operatorer) och AN-X (3 oscillatorer) har fasta blockstorlekar. Värdena 73, 82 och 110 är också giltiga AWM2-elementantal, så en läsare tar motorn för part N ≥ 2 från länkmarkören i part N−1 och, för part 1, jämför magic med Part Common rel 200; kedjan av blockstorlekar måste sluta exakt vid sista `00`. `esp_layout.walk_engine_blocks()` gör detta.

**Blobbens slut:** efter sista blocket följer en `00`.
- **Y2L-fil:** performancedatat slutar direkt efter denna `00` (t.ex. 13150 byte för en AN-X-part).
- **ESP-state:** efter `00` följer utfyllnad till nästa 4-bytegräns (0–3 byte, innehållet varierar) och sedan `00 00 00 00 01 00 00 00`. State-blobbens längd är alltid delbar med 4. **ESP hänger sig om utfyllnaden saknas.**

**Verifiering**

| State | Kontrollerat | Stämmer | Avvikelser |
|---|---|---:|---:|
| 8 × AN-X | alla AN-X- och part-parametrar P1–P8 | 3 432 | 0 |
| 8 × FM-X | alla FM-X- och part-parametrar P1–P8 | 4 464 | 0 |
| 8 × AWM2 | alla part-parametrar P1–P8 | 1 808 | 0 |
| 8 × Drum | alla part-parametrar P1–P8 | 1 808 | 0 |
| blandad 16-part | ankarparametrar P1–P8; en parameter för en annan motor ger ingen effekt | 72 | 0 |
| blandad 3-part | som ovan; P4–P8 finns inte och ger ingen effekt | 72 | 0 |
| alla | blockgränser och magic för samtliga 16 resp. 3 block, blobstorlek | ja | 0 |

- Part Common har **samma offset, storlek och kodning för alla fyra motorerna** (226 parametrar).
- ESP exponerar parametrar bara för P1–P8. P9–P16 är verifierade strukturellt (länkmarkörer och blockgränser).

**Exempel** – blandad 3-part (Drum, AN-X, FM-X):
`S = 6701 + 3·5765 − 6 = 23990` → Drum 23990, AN-X 28958, FM-X 29647, slut 30795, Y2L-blobbens storlek 30796.
AN-X Filter Cutoff (rel 542) = 28958 + 5 + 542 = 29505.

## 3. Motorblockens struktur

Varje motorblock är en kedja av **längdprefixade delblock**. Prefixet är ett **u32 big-endian** som anger antingen antal byte eller antal enheter (oscillatorer, operatorer, element, keys). Fälten i datadelarna är **u16 little-endian** (avsnitt 10).

Varje enhet (AN-X-oscillator, AN-X-filter, FM-X-operator, AWM2-element) börjar med **39 on/off-flaggor** (default 1) i ett eget delblock. Yamahas MODX M Data List kallar dessa block *Controller Box Switch* (AN-X Oscillator/Filter och FM-X: 39 värden vardera; för AWM2 ingår de i *Element 1byte*). ESP exponerar dem inte och att stänga av dem gav ingen hörbar effekt med en ensam ton. Skrivare behåller dem oförändrade.

Layout per motor (rel 0 = första databyten efter blockets u32):

**AN-X (689 byte)**
```
u32 110 | 110 B pre-oscillator (pan, unison, pitch-EG/LFO, noise, FEG, amp, AEG, LFO:er)   rel   0–109
u32 3   | 3 × oscillator (125 B): u32 39 | 39 flaggor | u32 78 | 78 B data           O1-data rel 161, O2 286, O3 411
u32 2   | 2 × filter (77 B):      u32 39 | 39 flaggor | u32 30 | 30 B data           F1-data rel 540, F2 617
u32 34  | 34 B modifier (wave folder, modifier-EG/LFO)                                 data rel 651–684
```

**FM-X (1148 byte)**
```
u32 82  | 82 B pre-operator (pan, key on delay, pitch/PEG, 2nd LFO, algoritm, FM Color)  rel 0–81
u32 70  | 70 B filter + FEG                                                             data rel 86–155
u32 8   | 8 × operator (123 B): u32 39 | 39 flaggor | u32 76 | 76 B data              O1-data rel 207, On = +123·(n−1)
```

**AWM2 (4 + 313·n byte)**
```
u32 n (Element Count, 1…128)
n × element (313 B):
   u32 43  | 43 B: element switch, key on delay sync, half damper, extended LFO + 39 flaggor
   u32 40  | 40 B: group, waveform, pan, XA, note-/velocity-gränser, connect, key on delay
   u32 54  | 54 B: amplitud, AEG, level scaling
   u32 48  | 48 B: pitch, PEG
   u32 108 | 108 B: filter, FEG, filter scaling, element-EQ, element-LFO
```
Element 1:s data = AWM2-blockets start + 9; element n = element 1 + 313·(n−1). U32-fältet för element n+1:s första delblock är de sista 4 byten i element n:s plats, så sista elementet är 309 byte följt av blockets avslutning.

**Drum (4968 byte)**
```
u32 73 (keys) | 73 × key (68 B): u32 64 | 64 B key-data
```
Key 1:s data = Drum-blockets start + 9; key k = key 1 + 68·(k−1). **Key k spelar MIDI-not 23 + k** (key 1 = not 24 = C0 med C3 = 60, key 73 = not 96).

Ett svep av alla byte i AN-X-blocket (279 byte) och FM-X-blocket (128 byte t.o.m. operator 1) som ESP inte exponerar hittade **inga dolda parametrar**: alla effekter kom från längd-/antalsfälten (ESP hänger sig eller tystnar) eller från de 39 flaggorna (ingen effekt).

## 4. Performance Common

Absoluta offsets 0–6700, oberoende av antal parter och motorer.

> Kodningar märkta *linjär (2 punkter)* bygger bara på min/max och antas linjära. Offset och storlek är säkra.

| Rel | Abs (1 part) | Byte | Parameter | Visning | Kodning | Detaljer |
|---:|---:|:-:|---|---|---|---|
| 29 | 29 | 1 | Portamento Switch | OFF … ON | enum | OFF=0, ON=1 |
| 33 | 33 | 1 | Ribbon Controller Mode | Hold … Reset | enum | Hold=0, Reset=1 |
| 34 | 34 | 1 | Reverb Switch | OFF … ON | enum | OFF=0, ON=1 |
| 35 | 35 | 1 | Variation Switch | OFF … ON | enum | OFF=0, ON=1 |
| 36 | 36 | 1 | Master EQ Switch | OFF … ON | enum | OFF=0, ON=1 |
| 37 | 37 | 1 | Master Effect Switch | OFF … ON | enum | OFF=0, ON=1 |
| 38 | 38 | 1 | Arpeggio Master Switch | OFF … ON | enum | OFF=0, ON=1 |
| 39 | 39 | 1 | Motion Seq Master Switch | OFF … ON | enum | OFF=0, ON=1 |
| 48 | 48 | 1 | A/D Part Insertion FX A Switch | OFF … ON | enum | OFF=0, ON=1 |
| 49 | 49 | 1 | A/D Part Insertion FX B Switch | OFF … ON | enum | OFF=0, ON=1 |
| 50 | 50 | 1 | A/D Part Motion Seq Part Switch | OFF … ON | enum | OFF=0, ON=1 |
| 51 | 51 | 1 | Super Knob MSEQ Switch | OFF … ON | enum | OFF=0, ON=1 |
| 52 | 52 | 1 | Super Knob MSEQ FX Receive | OFF … ON | enum | OFF=0, ON=1 |
| 53 | 53 | 1 | Super Knob MSEQ Trigger Receive | OFF … ON | enum | OFF=0, ON=1 |
| 56 | 56 | 1 | Smart Morph Super Knob Link | OFF … ON | enum | OFF=0, ON=1 |
| 68 | 68 | 1 | Performance Volume | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 70 | 70 | 1 | Performance Pan | L63 … R63 | linjär (2 punkter) | raw 127 … 127 (raw = v + 64) |
| 72 | 72 | 1 | AEG Attack Time | -64 … +63 | linjär (2 punkter) | raw 0 … 127 (raw = v + 64) |
| 74 | 74 | 1 | AEG Decay Time | -64 … +63 | linjär (2 punkter) | raw 0 … 127 (raw = v + 64) |
| 76 | 76 | 1 | AEG Sustain Level | -64 … +63 | linjär (2 punkter) | raw 0 … 127 (raw = v + 64) |
| 78 | 78 | 1 | AEG Release Time | -64 … +63 | linjär (2 punkter) | raw 0 … 127 (raw = v + 64) |
| 80 | 80 | 1 | FEG Attack Time | -64 … +63 | linjär (2 punkter) | raw 0 … 127 (raw = v + 64) |
| 82 | 82 | 1 | FEG Decay Time | -64 … +63 | linjär (2 punkter) | raw 0 … 127 (raw = v + 64) |
| 84 | 84 | 1 | FEG Release Time | -64 … +63 | linjär (2 punkter) | raw 0 … 127 (raw = v + 64) |
| 86 | 86 | 1 | FEG Depth | -64 … +63 | linjär (2 punkter) | raw 0 … 127 (raw = v + 64) |
| 88 | 88 | 1 | Cutoff Frequency | -64 … +63 | linjär (2 punkter) | raw 0 … 127 (raw = v + 64) |
| 90 | 90 | 1 | Resonance | -64 … +63 | linjär (2 punkter) | raw 0 … 127 (raw = v + 64) |
| 94 | 94 | 1 | Portamento Time | -64 … +63 | linjär (2 punkter) | raw 0 … 127 (raw = v + 64) |
| 96 | 96 | 1 | USB Main Monitor Volume | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 98 | 98 | 1 | USB Assign Monitor Volume | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 100 | 100 | 1 | Swing Offset | -120 … +120 | linjär (2 punkter) | raw 8 … 248 (raw = v + 128) |
| 102 | 102 | 1 | Unit Multiply | 50% … 400% | enum | 50%=0, 66%=1, 75%=2, 100%=3, 133%=4, 150%=5, 200%=6, 266%=7, 300%=8, 400%=9 |
| 112 | 112 | 1 | Reverb Return | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 114 | 114 | 1 | Reverb Pan | L63 … R63 | linjär (2 punkter) | raw 127 … 127 (raw = v + 64) |
| 118 | 118 | 1 | Variation Return | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 120 | 120 | 1 | Variation Pan | L63 … R63 | linjär (2 punkter) | raw 127 … 127 (raw = v + 64) |
| 122 | 122 | 1 | Send Variation To Reverb | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 130 | 130 | 1 | Master Effect Envelope Follower Gain | -24.0dB … 24.0dB | linjär (2 punkter) | raw 16 … 112 (raw = 2·v + 64) |
| 132 | 132 | 1 | Master Effect Envelope Follower Attack | 1ms … 40ms | linjär (2 punkter) | raw 0 … 19 |
| 134 | 134 | 1 | Master Effect Envelope Follower Release | 10ms … 680ms | linjär (2 punkter) | raw 0 … 15 |
| 358 | 358 | 1 | Arpeggio Select | 1 … 8 | enum | 1=0, 2=1, 3=2, 4=3, 5=4, 6=5, 7=6, 8=7 |
| 360 | 360 | 1 | Arp Synchro Quantize Value | Off … 480 | enum | Off=0, 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 362 | 362 | 1 | Quantize Strength Offset | -100 … +100 | linjär (2 punkter) | raw 28 … 228 (raw = v + 128) |
| 364 | 364 | 1 | Arp Gate Time Rate Offset | -100 … +100 | linjär (2 punkter) | raw 28 … 228 (raw = v + 128) |
| 366 | 366 | 1 | Arp Velocity Rate Offset | -100 … +100 | linjär (2 punkter) | raw 28 … 228 (raw = v + 128) |
| 368 | 368 | 1 | Arp Octave Range Offset | -6 … +6 | linjär (2 punkter) | raw 58 … 70 (raw = v + 64) |
| 370 | 370 | 1 | Arp Octave Shift Offset | -20 … +20 | linjär (2 punkter) | raw 44 … 84 (raw = v + 64) |
| 560 | 560 | 1 | Master EQ Low Gain | -12dB … +12dB | linjär (2 punkter) | raw 52 … 76 (raw = v + 64) |
| 562 | 562 | 1 | Master EQ Low Frequency | 32Hz … 2.0kHz | linjär (2 punkter) | raw 4 … 40 |
| 564 | 564 | 1 | Master EQ Low Q | 0.1 … 12.0 | linjär (2 punkter) | raw 1 … 120 (raw = 10·v) |
| 566 | 566 | 1 | Master EQ Low Shape | Shelf … Peak | enum | Shelf=0, Peak=1 |
| 568 | 568 | 1 | Master EQ Low Mid Gain | -12dB … +12dB | linjär (2 punkter) | raw 52 … 76 (raw = v + 64) |
| 570 | 570 | 1 | MEQ Low Mid Frequency | 100Hz … 10kHz | linjär (2 punkter) | raw 14 … 54 |
| 572 | 572 | 1 | Master EQ Low Mid Q | 0.1 … 12.0 | linjär (2 punkter) | raw 1 … 120 (raw = 10·v) |
| 574 | 574 | 1 | Master EQ Mid Gain | -12dB … +12dB | linjär (2 punkter) | raw 52 … 76 (raw = v + 64) |
| 576 | 576 | 1 | Master EQ Mid Frequency | 100Hz … 10kHz | linjär (2 punkter) | raw 14 … 54 |
| 578 | 578 | 1 | Master EQ Mid Q | 0.1 … 12.0 | linjär (2 punkter) | raw 1 … 120 (raw = 10·v) |
| 580 | 580 | 1 | Master EQ High Mid Gain | -12dB … +12dB | linjär (2 punkter) | raw 52 … 76 (raw = v + 64) |
| 582 | 582 | 1 | MEQ High Mid Frequency | 100Hz … 10kHz | linjär (2 punkter) | raw 14 … 54 |
| 584 | 584 | 1 | Master EQ High Mid Q | 0.1 … 12.0 | linjär (2 punkter) | raw 1 … 120 (raw = 10·v) |
| 586 | 586 | 1 | Master EQ High Gain | -12dB … +12dB | linjär (2 punkter) | raw 52 … 76 (raw = v + 64) |
| 588 | 588 | 1 | Master EQ High Frequency | 500Hz … 16kHz | linjär (2 punkter) | raw 28 … 57 |
| 590 | 590 | 1 | Master EQ High Q | 0.1 … 12.0 | linjär (2 punkter) | raw 1 … 120 (raw = 10·v) |
| 592 | 592 | 1 | Master EQ High Shape | Shelf … Peak | enum | Shelf=0, Peak=1 |
| 654 | 654 | 1 | Motion Seq Select | 1 … 8 | enum | 1=0, 2=1, 3=2, 4=3, 5=4, 6=5, 7=6, 8=7 |
| 656 | 656 | 1 | MSEQ Amplitude Perf Offset | -127 … +127 | linjär (2 punkter) | raw 1 … 255 (raw = v + 128) |
| 658 | 658 | 1 | MS Pulse Shape Perf Offset | -100 … +100 | linjär (2 punkter) | raw 14 … 114 (raw = 0.5·v + 64) |
| 660 | 660 | 1 | MSEQ Smooth Perf Offset | -127 … +127 | linjär (2 punkter) | raw 1 … 255 (raw = v + 128) |
| 662 | 662 | 1 | MSEQ Random Perf Offset | -127 … +127 | linjär (2 punkter) | raw 1 … 255 (raw = v + 128) |
| 724 | 724 | 1 | Super Knob MSEQ Random | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 828 | 828 | 1 | S Super Knob MSEQ Sync | Off … Beat | enum | Off=0, Tempo=1, Beat=2 |
| 830 | 830 | 1 | S Super Knob MSEQ Speed | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 832 | 832 | 1 | S Super Knob MSEQ Unit Multiply | 50% … Common | enum (urval) | 50%=0, Common=17 |
| 834 | 834 | 1 | S Super Knob MSEQ Key On Reset | Off … 1st-On | enum | Off=0, Each-On=1, 1st-On=2 |
| 836 | 836 | 1 | S Super Knob MS Vel Limit Low | 1 … 127 | linjär (2 punkter) | raw 1 … 127 (raw = v) |
| 838 | 838 | 1 | S Super Knob MS Vel Limit Hi | 1 … 127 | linjär (2 punkter) | raw 1 … 127 (raw = v) |
| 840 | 840 | 1 | S SK MS Key On Delay Time | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 842 | 842 | 1 | S SK MS Key On Delay Step | 0 … 32 | linjär (2 punkter) | raw 0 … 32 (raw = v) |
| 844 | 844 | 1 | S Super Knob MS Fade In Time | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 846 | 846 | 1 | S Super Knob MS Fade In Step | 0 … 32 | linjär (2 punkter) | raw 0 … 32 (raw = v) |
| 856 | 856 | 1 | S S1 Super Knob MSEQ Amplitude | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 858 | 858 | 1 | S S1 Super Knob MSEQ Smooth | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 860 | 860 | 1 | S S1 Super Knob MSEQ Length | 1 … 16 | linjär (2 punkter) | raw 0 … 15 (raw = v − 1) |
| 864 | 864 | 1 | S S1 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 962 | 962 | 1 | S S2 Super Knob MSEQ Amplitude | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 964 | 964 | 1 | S S2 Super Knob MSEQ Smooth | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 966 | 966 | 1 | S S2 Super Knob MSEQ Length | 1 … 16 | linjär (2 punkter) | raw 0 … 15 (raw = v − 1) |
| 970 | 970 | 1 | S S2 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 1068 | 1068 | 1 | S S3 Super Knob MSEQ Amplitude | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 1070 | 1070 | 1 | S S3 Super Knob MSEQ Smooth | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 1072 | 1072 | 1 | S S3 Super Knob MSEQ Length | 1 … 16 | linjär (2 punkter) | raw 0 … 15 (raw = v − 1) |
| 1076 | 1076 | 1 | S S3 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 1174 | 1174 | 1 | S S4 Super Knob MSEQ Amplitude | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 1176 | 1176 | 1 | S S4 Super Knob MSEQ Smooth | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 1178 | 1178 | 1 | S S4 Super Knob MSEQ Length | 1 … 16 | linjär (2 punkter) | raw 0 … 15 (raw = v − 1) |
| 1182 | 1182 | 1 | S S4 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 1280 | 1280 | 1 | S S5 Super Knob MSEQ Amplitude | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 1282 | 1282 | 1 | S S5 Super Knob MSEQ Smooth | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 1284 | 1284 | 1 | S S5 Super Knob MSEQ Length | 1 … 16 | linjär (2 punkter) | raw 0 … 15 (raw = v − 1) |
| 1288 | 1288 | 1 | S S5 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 1386 | 1386 | 1 | S S6 Super Knob MSEQ Amplitude | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 1388 | 1388 | 1 | S S6 Super Knob MSEQ Smooth | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 1390 | 1390 | 1 | S S6 Super Knob MSEQ Length | 1 … 16 | linjär (2 punkter) | raw 0 … 15 (raw = v − 1) |
| 1394 | 1394 | 1 | S S6 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 1492 | 1492 | 1 | S S7 Super Knob MSEQ Amplitude | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 1494 | 1494 | 1 | S S7 Super Knob MSEQ Smooth | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 1496 | 1496 | 1 | S S7 Super Knob MSEQ Length | 1 … 16 | linjär (2 punkter) | raw 0 … 15 (raw = v − 1) |
| 1500 | 1500 | 1 | S S7 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 1598 | 1598 | 1 | S S8 Super Knob MSEQ Amplitude | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 1600 | 1600 | 1 | S S8 Super Knob MSEQ Smooth | 0 … 127 | linjär (2 punkter) | raw 0 … 127 (raw = v) |
| 1602 | 1602 | 1 | S S8 Super Knob MSEQ Length | 1 … 16 | linjär (2 punkter) | raw 0 … 15 (raw = v − 1) |
| 1606 | 1606 | 1 | S S8 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |

### 4.1 Effektblock (Reverb, Variation, Master Effect, Insertion A/B)

Reverb, Variation, Master Effect och partens Insertion-effekter A/B har samma blocklayout om 56 byte. Uppmätt genom att ändra ett värde i taget i ESP-gränssnittet och jämföra det sparade plugintillståndet (`.vstpreset`, DPFM-chunken).

| Block | Område | Start (rel) | Abs (1 part) |
|---|---|---:|---:|
| Reverb | Performance Common | 376 | 376 |
| Variation | Performance Common | 432 | 432 |
| Master Effect | Performance Common | 598 | 598 |
| Insertion A | Part Common | 282 | 6983 |
| Insertion B | Part Common | 338 | 7039 |

| Blockoffset | Byte | Fält | Kodning |
|---|:-:|---|---|
| +0 | 1 | Effekttyp, lågbyte | typindex = hi·128 + lo |
| +1 | 1 | Effekttyp, högbyte | kategori: 0 Thru, 1 Reverb, 2 Delay, 3 Chorus, … |
| +2 | 2 | okänt | 0 i alla uppmätta tillstånd |
| +4 + 2·(k−1) | 2 | Effektparameter k | u16 little-endian med hela 8-bitarsbyte (Delay Time L 237.9 ms = 2379 → `4B 09`) |

Uppmätta typindex: Thru 0, REV-X Hall 128, SPX Hall 130, Delay LCR 336, G Chorus 384, 2 Modulator 400, Multi Band Comp 1056 (Master Effect i Init). Inom en kategori ökar lågbyten med 16 per typ.

Parameterordningen är fast per effekttyp och följer inte gränssnittets layout. Uppmätta ordningar (k som saknas = inte kartlagt):

| Typ | Parametrar (k: fält, kodning) |
|---|---|
| G Chorus, 2 Modulator | 1 LFO Speed (tabell) · 2 AM Depth · 3 PM Depth · 4 Feedback (v + 64) · 5 Delay Offset (tabell, max 127 = 50.0 ms) · 6 EQ Low Freq · 7 EQ Low Gain (v + 64) · 8 EQ High Freq · 9 EQ High Gain (v + 64) · 10 Dry/Wet (D n>W = 64 − n; bara Insertion, 0 i Variation) · 11 EQ Mid Freq · 12 EQ Mid Gain (v + 64) · 13 EQ Mid Width (10·v) · 15 Input Mode (Mono 0, Stereo 1) |
| Delay LCR | 1 Delay Time L · 2 Delay Time R · 3 Delay Time C (alla 10·ms) · 4 Feedback Time (10·ms) · 5 Feedback (v + 64) · 6 Delay Level C · 7 FB High Damp (10·v) · 10 Dry/Wet (D n>W = 64 − n; bara Insertion) · 13 EQ Low Freq · 14 EQ Low Gain (v + 64) · 15 EQ High Freq · 16 EQ High Gain (v + 64) |
| REV-X Hall | 1 Reverb Time (tabell) · 2 Diffusion · 3 Initial Delay (tabell) · 4 HPF Cutoff · 5 LPF Cutoff · 6 Room Size · 7 High Ratio (10·v) · 8 Low Ratio (10·v) · 9 Decay |
| SPX Hall | 1 Reverb Time (tabell) · 2 Diffusion · 4 HPF Cutoff · 5 LPF Cutoff · 12 Density · 13 ER/Rev Balance (E n>R = 64 − n) · 14 FB High Damp (10·v) · 15 Feedback (v + 64) |
| Multi Band Comp | 8 Mid Gain (+3 dB = 40, +4 dB = 41) |

När en typ väljs i gränssnittet skrivs även parametervärdena för den effektpreset som visas (Basic, Bright …) in i blocket.

### 4.2 Super Knob

Uppmätt via sparningar från gränssnittet (Super Knob-vyn). k = Assign Knob 1–8.

| Abs | Byte | Fält | Kodning |
|---:|:-:|---|---|
| 40 + (k−1) | 1 | Assign Knob k → Super Knob-länk | Off=0, On=1 (Init 1) |
| 184 + 2·(s−1) | 2 | Super Knob-värde för scen s | u16 little-endian, 0 … 1023; alla scener följer det aktuella värdet så länge deras Super Knob-memory switch är av |
| 670 | 2 | Super Knob-värde | u16 little-endian, 0 … 1023 (Init 512) |
| 674 + 6·(k−1) | 2 | Assign Knob k Left (låg) | u16 little-endian, 0 … 1023 (Init 0) |
| 676 + 6·(k−1) | 2 | Assign Knob k Mid | u16 little-endian (Init 512) |
| 678 + 6·(k−1) | 2 | Assign Knob k Right (hög) | u16 little-endian, 0 … 1023 (Init 1023) |

Parametrar för Super Knob Motion Sequencer: abs 724 … 1606 (tabellen ovan).

## 5. Part Common (alla motorer)

Abs (part N) = 6701 + (N−1)·5765 + rel. Identisk för AWM2, FM-X, AN-X och Drum (mätt i alla fyra). L1–L4 = Motion Sequencer-lanes (lane-stride 884).

| Rel | Abs (1 part) | Byte | Parameter | Visning | Kodning | Detaljer |
|---:|---:|:-:|---|---|---|---|
| 30 | 6731 | 1 | Part Mode | Internal … External | enum | Internal=0, External=1 |
| 31 | 6732 | 1 | Keyboard Control Switch | OFF … ON | enum | OFF=0, ON=1 |
| 32 | 6733 | 1 | Mute Switch | OFF … ON | enum | OFF=0, ON=1 |
| 33 | 6734 | 1 | Insertion FX A Switch | OFF … ON | enum | OFF=0, ON=1 |
| 34 | 6735 | 1 | Insertion FX B Switch | OFF … ON | enum | OFF=0, ON=1 |
| 35 | 6736 | 1 | Element Pan Switch | OFF … ON | enum | OFF=0, ON=1 |
| 36 | 6737 | 1 | Motion Seq Part Switch | OFF … ON | enum | OFF=0, ON=1 |
| 37 | 6738 | 1 | Key Assign Mode | Single … Multi | enum | Single=0, Multi=1 |
| 69 | 6770 | 1 | LFO Tempo Sync | OFF … ON | enum | OFF=0, ON=1 |
| 70 | 6771 | 1 | LFO Loop Switch | Loop on … Loop off | enum | Loop on=0, Loop off=1 |
| 101 | 6802 | 1 | Arp Play Only ¹ | Off … On | enum | Off=0, On=1 |
| 103 | 6804 | 1 | Arp Loop ¹ | Off … On | enum | Off=0, On=1 |
| 130 | 6831 | 1 | Volume | 0 … 127 | linjär | raw = v |
| 132 | 6833 | 1 | Pan | L63 … R63 | linjär | raw = v + 64 |
| 134 | 6835 | 1 | Reverb Send | 0 … 127 | linjär | raw = v |
| 136 | 6837 | 1 | Variation Send | 0 … 127 | linjär | raw = v |
| 138 | 6839 | 1 | Dry Level | 0 … 127 | linjär | raw = v |
| 140 | 6841 | 1 | Envelope Follower Gain | -24.0dB … 24.0dB | linjär | raw = 2·v + 64 |
| 142 | 6843 | 1 | Envelope Follower Attack | 1ms … 40ms | tabell | 1→0; 2→1; 3→2; 4→3; 5→4; 6→5; 7→6; 8→7; 9→8; 10→9; 12→10; 14→11; 16→12; 18→13; 20→14; 23→15; 26→16; 30→17; 35→18; 40→19 |
| 144 | 6845 | 1 | Envelope Follower Release | 10ms … 680ms | tabell | 10→0; 15→1; 25→2; 35→3; 45→4; 55→5; 65→6; 75→7; 85→8; 100→9; 115→10; 140→11; 170→12; 230→13; 340→14; 680→15 |
| 148 | 6849 | 1 | AEG Attack Time | -64 … +63 | linjär | raw = v + 64 |
| 150 | 6851 | 1 | AEG Decay Time | -64 … +63 | linjär | raw = v + 64 |
| 152 | 6853 | 1 | AEG Sustain Level | -64 … +63 | linjär | raw = v + 64 |
| 154 | 6855 | 1 | AEG Release Time | -64 … +63 | linjär | raw = v + 64 |
| 156 | 6857 | 1 | FEG Attack Time | -64 … +63 | linjär | raw = v + 64 |
| 158 | 6859 | 1 | FEG Decay Time | -64 … +63 | linjär | raw = v + 64 |
| 160 | 6861 | 1 | FEG Sustain Level | -64 … +63 | linjär | raw = v + 64 |
| 162 | 6863 | 1 | FEG Release Time | -64 … +63 | linjär | raw = v + 64 |
| 164 | 6865 | 1 | FEG Depth | -64 … +63 | linjär | raw = v + 64 |
| 166 | 6867 | 1 | Filter Cutoff Frequency | -64 … +63 | linjär | raw = v + 64 |
| 168 | 6869 | 1 | Filter Resonance/Width | -64 … +63 | linjär | raw = v + 64 |
| 170 | 6871 | 2 | Assignable Knob 1 Value | 0 … 1023 | linjär | raw = v |
| 172 | 6873 | 2 | Assignable Knob 2 Value | 0 … 1023 | linjär | raw = v |
| 174 | 6875 | 2 | Assignable Knob 3 Value | 0 … 1023 | linjär | raw = v |
| 176 | 6877 | 2 | Assignable Knob 4 Value | 0 … 1023 | linjär | raw = v |
| 178 | 6879 | 2 | Assignable Knob 5 Value | 0 … 1023 | linjär | raw = v |
| 180 | 6881 | 2 | Assignable Knob 6 Value | 0 … 1023 | linjär | raw = v |
| 182 | 6883 | 2 | Assignable Knob 7 Value | 0 … 1023 | linjär | raw = v |
| 184 | 6885 | 2 | Assignable Knob 8 Value | 0 … 1023 | linjär | raw = v |
| 186 | 6887 | 1 | Arp Swing ¹ | | linjär | raw = v + 128 |
| 188 | 6889 | 1 | Motion Seq Amplitude | -127 … +127 | linjär | raw = v + 128 |
| 190 | 6891 | 1 | Motion Seq Pulse Shape | -100 … +100 | linjär | raw = 0.5·v + 64 |
| 192 | 6893 | 1 | Motion Seq Smooth | -127 … +127 | linjär | raw = v + 128 |
| 194 | 6895 | 1 | Motion Seq Random | 0 … 127 | linjär | raw = v |
| 216 | 6917 | 1 | Detune | -12.8Hz … +12.7Hz | linjär | raw = 10·v + 128 |
| 218 | 6919 | 1 | Note Shift | -48 … +48 | linjär | raw = v + 64 |
| 230 | 6931 | 1 | Legato Slope | 0 … 7 | enum | 0=0, 1=1, 2=2, 3=3, 4=4, 5=5, 6=6, 7=7 |
| 234 | 6935 | 1 | Ins to Reverb Send Level | 0 … 127 | linjär | raw = v |
| 236 | 6937 | 1 | Ins to Variation Send Level | 0 … 127 | linjär | raw = v |
| 238 | 6939 | 1 | 3-band EQ Low Frequency | 50.1Hz … 2.00kHz | tabell | 50.1→46; 62.5→54; 81.8→63; 101.1→72; 126.8→80; 161.1→88; 199.6→97; 257→106; 325.6→114; 394.1→122; 503.8→131; 658→140; 795.1→148; 987→156; 1300→165; 1600→174; 2000→182 |
| 240 | 6941 | 1 | 3-band EQ Low Gain | -12.00dB … +12.00dB | linjär | raw = 2.6667·v + 64 |
| 242 | 6943 | 1 | 3-band EQ Mid Frequency | 139.7Hz … 10.1kHz | tabell | 139.7→83; 182.5→93; 231.3→103; 317→113; 402.7→123; 520.9→132; 692.3→142; 863.6→152; 1190→162; 1540→172; 2000→182; 2690→192; 3300→201; 4470→211; 5840→221; 7400→231; 10100→241 |
| 244 | 6945 | 1 | 3-band EQ Mid Gain | -12.00dB … +12.00dB | linjär | raw = 2.6667·v + 64 |
| 246 | 6947 | 1 | 3-band EQ Mid Q | 0.7 … 10.3 | linjär | raw = 3.2218·v − 2.2502 |
| 248 | 6949 | 1 | 3-band EQ High Frequency | 503.8Hz … 14.0kHz | tabell | 503.8→131; 640.9→139; 778→147; 918.5→154; 1190→162; 1470→170; 1710→177; 2210→185; 2760→193; 3300→201; 4190→209; 5150→216; 6250→224; 7680→232; 9600→239; 11800→247; 14000→255 |
| 250 | 6951 | 1 | 3-band EQ High Gain | -12.00dB … +12.00dB | linjär | raw = 2.6667·v + 64 |
| 252 | 6953 | 1 | 2-band EQ 1 Type | Thru … Peak/Dip | enum | Thru=0, LPF=1, HPF=2, Low Shelf=3, Hi Shelf=4, Peak/Dip=5 |
| 254 | 6955 | 1 | 2-band EQ 1 Frequency | 63.0Hz … 18.0kHz | tabell | 63→48; 90→60; 125→72; 183→85; 259→97; 365→109; 530→122; 750→134; 1060→146; 1500→158; 2120→170; 3070→183; 4340→195; 6130→207; 9000→220; 12500→232; 18000→244 |
| 256 | 6957 | 1 | 2-band EQ 1 Gain | -12.0dB … +12.0dB | linjär | raw = 2·v + 64 |
| 258 | 6959 | 1 | 2-band EQ 1 Q | 0.1 … 12.0 | linjär | raw = 10·v |
| 260 | 6961 | 1 | 2-band EQ 2 Type | Thru … Peak/Dip | enum | Thru=0, LPF=1, HPF=2, Low Shelf=3, Hi Shelf=4, Peak/Dip=5 |
| 262 | 6963 | 1 | 2-band EQ 2 Frequency | 63.0Hz … 18.0kHz | tabell | 63→48; 90→60; 125→72; 183→85; 259→97; 365→109; 530→122; 750→134; 1060→146; 1500→158; 2120→170; 3070→183; 4340→195; 6130→207; 9000→220; 12500→232; 18000→244 |
| 264 | 6965 | 1 | 2-band EQ 2 Gain | -12.0dB … +12.0dB | linjär | raw = 2·v + 64 |
| 266 | 6967 | 1 | 2-band EQ 2 Q | 0.1 … 12.0 | linjär | raw = 10·v |
| 268 | 6969 | 1 | 2-band EQ Output Level | -12.0dB … +12.0dB | linjär | raw = 2·v + 64 |
| 270 | 6971 | 1 | Insertion-A Side Chain Part | Part 1 … Off | enum | Part 1=0, Part 2=1, Part 3=2, Part 4=3, Part 5=4, Part 6=5, Part 7=6, Part 8=7, Part 9=8, Part 10=9, Part 11=10, Part 12=11, Part 13=12, Part 14=13, Part 15=14, Part 16=15, A/D=16, Master=17, Off=127 |
| 272 | 6973 | 1 | Insertion-B Side Chain Part | Part 1 … Off | enum | Part 1=0, Part 2=1, Part 3=2, Part 4=3, Part 5=4, Part 6=5, Part 7=6, Part 8=7, Part 9=8, Part 10=9, Part 11=10, Part 12=11, Part 13=12, Part 14=13, Part 15=14, Part 16=15, A/D=16, Master=17, Off=127 |
| 282 / 338 | 6983 / 7039 | 56 | Insertion A / B effektblock | | | avsnitt 4.1 |
| 394 | 7095 | 1 | Arp Hold ¹ | Sync-Off … On | enum | Sync-Off=0, Off=1, On=2 |
| 396 | 7097 | 1 | Arp Unit Multiply ¹ | | enum (urval) | 100%=3, 300%=8 (samma lista som Lane Unit Multiply) |
| 406 | 7107 | 1 | Arp Key Mode ¹ | Sort … Thru+Drct | enum (urval) | Sort=0, Thru+Drct=4 (listordning Sort, Thru, Direct, Sort+Drct, Thru+Drct) |
| 408 | 7109 | 1 | Arp Velocity Mode ¹ | Original … Thru | enum | Original=0, Thru=1 |
| 412 | 7113 | 1 | Arp Quantize Value ¹ | | enum (urval) | 120=3, 480=7 (lista 60, 80, 120, 160, 240, 320, 480) |
| 414 | 7115 | 1 | Arp Quantize Strength ¹ | | linjär | raw = v |
| 416 | 7117 | 1 | Arp Velocity Rate ¹ | | linjär | raw = v (%) |
| 418 | 7119 | 1 | Arp Gate Time Rate ¹ | | linjär | raw = v (%) |
| 420 | 7121 | 1 | Arp Accent Velocity Threshold ¹ | Off … | enum (urval) | Off=0, 1=1 |
| 422 | 7123 | 1 | Arp Octave Range ¹ | | linjär | raw = v + 64 |
| 424 | 7125 | 1 | Arp Octave Shift ¹ | | linjär | raw = v + 64 |
| 426 | 7127 | 1 | Arp Trigger Mode ¹ | Gate … Toggle | enum | Gate=0, Toggle=1 |
| 428 | 7129 | 1 | Arp Random SFX Velocity Offset ¹ | | linjär | raw = v + 64 |
| 430 + 4·(n−1) | 7131 | 1 | Arp n Velocity Rate Offset ² | | linjär | raw = v + 128 |
| 432 + 4·(n−1) | 7133 | 1 | Arp n Gate Time Rate Offset ² | | linjär | raw = v + 128 |
| 462 + 2·(n−1) | 7163 | 2 | Arp n Type ² | off … | u16 little-endian | arp-index, off = 0; MA_70s Rock _N = 1, MC_6/8 Ballad _C = 932, MA_OverdriveGt4 _N = 1034, FC_AlternaRock1 _N = 2802, EA_8Beat Ballad2 _C = 4922, MA_90s Arp 1 = 5662, 1/16 Up/Down B Oct1 = 6479, MA_Rock Loop 10-2 = 6817 |
| 498 | 7199 | 1 | LFO Phase | 0° … 270° | enum | 0°=0, 90°=1, 120°=2, 180°=3, 240°=4, 270°=5 |
| 500 | 7201 | 1 | LFO Wave | Triangle … User | enum | Triangle=0, Triangle+=1, Saw Up=2, Saw Down=3, Squ1/4=4, Squ1/3=5, Square=6, Squ2/3=7, Squ3/4=8, Trapezoid=9, S/H1=10, S/H2=11, User=12 |
| 502 | 7203 | 1 | LFO Speed | 0 … 63 | linjär | raw = v |
| 504 | 7205 | 1 | LFO Tempo Speed | 1/16 … 1/4 x 64 | enum | 1/16=5, 1/8 Tri.=6, 1/16 Dot.=7, 1/8=8, 1/4 Tri.=9, 1/8 Dot.=10, 1/4=11, 1/2 Tri.=12, 1/4 Dot.=13, 1/2=14, Whole Tri.=15, 1/2 Dot.=16, 1/4 x 4=17, 1/4 x 5=18, 1/4 x 6=19, 1/4 x 7=20, 1/4 x 8=21, 1/4 x 16=22, 1/4 x 32=23, 1/4 x 64=24 |
| 506 | 7207 | 1 | LFO Delay Time | 0 … 127 | linjär | raw = v |
| 508 | 7209 | 1 | LFO Fade In Time | 0 … 127 | linjär | raw = v |
| 510 | 7211 | 1 | LFO Hold Time | 0 … Hold | enum (urval) | 0=0, 8=8, 16=16, 24=24, 32=32, 40=40, 48=48, 56=56, 64=64, 71=71, 79=79, 87=87, 95=95, 103=103, 111=111, 119=119, Hold=127 |
| 512 | 7213 | 1 | LFO Fade Out Time | 0 … 127 | linjär | raw = v |
| 514 | 7215 | 1 | LFO Key On Reset | Off … 1st-On | enum | Off=0, Each-On=1, 1st-On=2 |
| 564 | 7265 | 1 | LFO Random Speed Depth | 0 … 127 | linjär | raw = v |
| 2238 | 8939 | 1 | L1 Lane Speed | 0 … 127 | linjär | raw = v |
| 2240 | 8941 | 1 | L1 Lane Unit Multiply | 50% … Arp | enum | 50%=0, 66%=1, 75%=2, 100%=3, 133%=4, 150%=5, 200%=6, 266%=7, 300%=8, 400%=9, 600%=10, 800%=11, 1200%=12, 1600%=13, 2400%=14, 3200%=15, 6400%=16, Common=17, Arp=18 |
| 2248 | 8949 | 1 | L1 Lane Key On Delay Time | 0 … 127 | linjär | raw = v |
| 2250 | 8951 | 1 | L1 Lane Key On Delay Step | 0 … 32 | linjär | raw = v |
| 2252 | 8953 | 1 | L1 Lane Fade In Time Length | 0 … 127 | linjär | raw = v |
| 2254 | 8955 | 1 | L1 Lane Fade In Step Length | 0 … 32 | linjär | raw = v |
| 2264 | 8965 | 1 | L1 S1 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 2266 | 8967 | 1 | L1 S1 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 2268 | 8969 | 1 | L1 S1 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 2272 | 8973 | 1 | L1 S1 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 2370 | 9071 | 1 | L1 S2 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 2372 | 9073 | 1 | L1 S2 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 2374 | 9075 | 1 | L1 S2 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 2378 | 9079 | 1 | L1 S2 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 2476 | 9177 | 1 | L1 S3 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 2478 | 9179 | 1 | L1 S3 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 2480 | 9181 | 1 | L1 S3 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 2484 | 9185 | 1 | L1 S3 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 2582 | 9283 | 1 | L1 S4 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 2584 | 9285 | 1 | L1 S4 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 2586 | 9287 | 1 | L1 S4 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 2590 | 9291 | 1 | L1 S4 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 2688 | 9389 | 1 | L1 S5 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 2690 | 9391 | 1 | L1 S5 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 2692 | 9393 | 1 | L1 S5 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 2696 | 9397 | 1 | L1 S5 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 2794 | 9495 | 1 | L1 S6 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 2796 | 9497 | 1 | L1 S6 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 2798 | 9499 | 1 | L1 S6 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 2802 | 9503 | 1 | L1 S6 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 2900 | 9601 | 1 | L1 S7 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 2902 | 9603 | 1 | L1 S7 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 2904 | 9605 | 1 | L1 S7 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 2908 | 9609 | 1 | L1 S7 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 3006 | 9707 | 1 | L1 S8 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 3008 | 9709 | 1 | L1 S8 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 3010 | 9711 | 1 | L1 S8 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 3014 | 9715 | 1 | L1 S8 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 3122 | 9823 | 1 | L2 Lane Speed | 0 … 127 | linjär | raw = v |
| 3124 | 9825 | 1 | L2 Lane Unit Multiply | 50% … Arp | enum | 50%=0, 66%=1, 75%=2, 100%=3, 133%=4, 150%=5, 200%=6, 266%=7, 300%=8, 400%=9, 600%=10, 800%=11, 1200%=12, 1600%=13, 2400%=14, 3200%=15, 6400%=16, Common=17, Arp=18 |
| 3132 | 9833 | 1 | L2 Lane Key On Delay Time | 0 … 127 | linjär | raw = v |
| 3134 | 9835 | 1 | L2 Lane Key On Delay Step | 0 … 32 | linjär | raw = v |
| 3136 | 9837 | 1 | L2 Lane Fade In Time Length | 0 … 127 | linjär | raw = v |
| 3138 | 9839 | 1 | L2 Lane Fade In Step Length | 0 … 32 | linjär | raw = v |
| 3148 | 9849 | 1 | L2 S1 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 3150 | 9851 | 1 | L2 S1 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 3152 | 9853 | 1 | L2 S1 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 3156 | 9857 | 1 | L2 S1 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 3254 | 9955 | 1 | L2 S2 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 3256 | 9957 | 1 | L2 S2 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 3258 | 9959 | 1 | L2 S2 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 3262 | 9963 | 1 | L2 S2 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 3360 | 10061 | 1 | L2 S3 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 3362 | 10063 | 1 | L2 S3 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 3364 | 10065 | 1 | L2 S3 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 3368 | 10069 | 1 | L2 S3 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 3466 | 10167 | 1 | L2 S4 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 3468 | 10169 | 1 | L2 S4 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 3470 | 10171 | 1 | L2 S4 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 3474 | 10175 | 1 | L2 S4 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 3572 | 10273 | 1 | L2 S5 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 3574 | 10275 | 1 | L2 S5 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 3576 | 10277 | 1 | L2 S5 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 3580 | 10281 | 1 | L2 S5 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 3678 | 10379 | 1 | L2 S6 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 3680 | 10381 | 1 | L2 S6 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 3682 | 10383 | 1 | L2 S6 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 3686 | 10387 | 1 | L2 S6 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 3784 | 10485 | 1 | L2 S7 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 3786 | 10487 | 1 | L2 S7 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 3788 | 10489 | 1 | L2 S7 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 3792 | 10493 | 1 | L2 S7 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 3890 | 10591 | 1 | L2 S8 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 3892 | 10593 | 1 | L2 S8 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 3894 | 10595 | 1 | L2 S8 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 3898 | 10599 | 1 | L2 S8 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 4006 | 10707 | 1 | L3 Lane Speed | 0 … 127 | linjär | raw = v |
| 4008 | 10709 | 1 | L3 Lane Unit Multiply | 50% … Arp | enum | 50%=0, 66%=1, 75%=2, 100%=3, 133%=4, 150%=5, 200%=6, 266%=7, 300%=8, 400%=9, 600%=10, 800%=11, 1200%=12, 1600%=13, 2400%=14, 3200%=15, 6400%=16, Common=17, Arp=18 |
| 4016 | 10717 | 1 | L3 Lane Key On Delay Time | 0 … 127 | linjär | raw = v |
| 4018 | 10719 | 1 | L3 Lane Key On Delay Step | 0 … 32 | linjär | raw = v |
| 4020 | 10721 | 1 | L3 Lane Fade In Time Length | 0 … 127 | linjär | raw = v |
| 4022 | 10723 | 1 | L3 Lane Fade In Step Length | 0 … 32 | linjär | raw = v |
| 4032 | 10733 | 1 | L3 S1 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 4034 | 10735 | 1 | L3 S1 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 4036 | 10737 | 1 | L3 S1 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 4040 | 10741 | 1 | L3 S1 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 4138 | 10839 | 1 | L3 S2 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 4140 | 10841 | 1 | L3 S2 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 4142 | 10843 | 1 | L3 S2 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 4146 | 10847 | 1 | L3 S2 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 4244 | 10945 | 1 | L3 S3 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 4246 | 10947 | 1 | L3 S3 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 4248 | 10949 | 1 | L3 S3 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 4252 | 10953 | 1 | L3 S3 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 4350 | 11051 | 1 | L3 S4 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 4352 | 11053 | 1 | L3 S4 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 4354 | 11055 | 1 | L3 S4 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 4358 | 11059 | 1 | L3 S4 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 4456 | 11157 | 1 | L3 S5 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 4458 | 11159 | 1 | L3 S5 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 4460 | 11161 | 1 | L3 S5 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 4464 | 11165 | 1 | L3 S5 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 4562 | 11263 | 1 | L3 S6 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 4564 | 11265 | 1 | L3 S6 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 4566 | 11267 | 1 | L3 S6 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 4570 | 11271 | 1 | L3 S6 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 4668 | 11369 | 1 | L3 S7 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 4670 | 11371 | 1 | L3 S7 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 4672 | 11373 | 1 | L3 S7 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 4676 | 11377 | 1 | L3 S7 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 4774 | 11475 | 1 | L3 S8 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 4776 | 11477 | 1 | L3 S8 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 4778 | 11479 | 1 | L3 S8 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 4782 | 11483 | 1 | L3 S8 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 4890 | 11591 | 1 | L4 Lane Speed | 0 … 127 | linjär | raw = v |
| 4892 | 11593 | 1 | L4 Lane Unit Multiply | 50% … Arp | enum | 50%=0, 66%=1, 75%=2, 100%=3, 133%=4, 150%=5, 200%=6, 266%=7, 300%=8, 400%=9, 600%=10, 800%=11, 1200%=12, 1600%=13, 2400%=14, 3200%=15, 6400%=16, Common=17, Arp=18 |
| 4900 | 11601 | 1 | L4 Lane Key On Delay Time | 0 … 127 | linjär | raw = v |
| 4902 | 11603 | 1 | L4 Lane Key On Delay Step | 0 … 32 | linjär | raw = v |
| 4904 | 11605 | 1 | L4 Lane Fade In Time Length | 0 … 127 | linjär | raw = v |
| 4906 | 11607 | 1 | L4 Lane Fade In Step Length | 0 … 32 | linjär | raw = v |
| 4916 | 11617 | 1 | L4 S1 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 4918 | 11619 | 1 | L4 S1 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 4920 | 11621 | 1 | L4 S1 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 4924 | 11625 | 1 | L4 S1 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 5022 | 11723 | 1 | L4 S2 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 5024 | 11725 | 1 | L4 S2 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 5026 | 11727 | 1 | L4 S2 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 5030 | 11731 | 1 | L4 S2 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 5128 | 11829 | 1 | L4 S3 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 5130 | 11831 | 1 | L4 S3 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 5132 | 11833 | 1 | L4 S3 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 5136 | 11837 | 1 | L4 S3 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 5234 | 11935 | 1 | L4 S4 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 5236 | 11937 | 1 | L4 S4 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 5238 | 11939 | 1 | L4 S4 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 5242 | 11943 | 1 | L4 S4 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 5340 | 12041 | 1 | L4 S5 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 5342 | 12043 | 1 | L4 S5 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 5344 | 12045 | 1 | L4 S5 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 5348 | 12049 | 1 | L4 S5 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 5446 | 12147 | 1 | L4 S6 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 5448 | 12149 | 1 | L4 S6 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 5450 | 12151 | 1 | L4 S6 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 5454 | 12155 | 1 | L4 S6 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 5552 | 12253 | 1 | L4 S7 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 5554 | 12255 | 1 | L4 S7 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 5556 | 12257 | 1 | L4 S7 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 5560 | 12261 | 1 | L4 S7 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |
| 5658 | 12359 | 1 | L4 S8 MSEQ Amplitude | 0 … 127 | linjär | raw = v |
| 5660 | 12361 | 1 | L4 S8 MSEQ Smoothness | 0 … 127 | linjär | raw = v |
| 5662 | 12363 | 1 | L4 S8 MSEQ Length | 1 … 16 | linjär | raw = v − 1 |
| 5666 | 12367 | 1 | L4 S8 Motion Seq Grid | 60 … 480 | enum | 60=1, 80=2, 120=3, 160=4, 240=5, 320=6, 480=7 |

¹ Inte en ESP-automationsparameter. Uppmätt via sparningar från gränssnittet som i avsnitt 4.1 (sidan Part > Arpeggio > Common).
² Som ¹, sidan Part > Arpeggio > Individual; n = Arp Select 1–8 (Abs-kolumnen: n = 1).

### 5.1 Motion Sequencer – sekvenslayout

Uppmätt via sparningar från gränssnittet (sidan Part > Motion Seq > Sequencer, lane 1, sekvens 1). Sekvens s i lane L börjar på rel 2264 + 884·(L−1) + 106·(s−1); L1 S1 = rel 2264 (abs 8965 för part 1). Lane Switch L1 = rel 2228; övriga lanes enligt lane-steget 884.

| Sekv.-offset | Rel (L1 S1) | Byte | Fält | Kodning |
|---:|---:|:-:|---|---|
| +0 | 2264 | 1 | MSEQ Amplitude | raw = v |
| +2 | 2266 | 1 | MSEQ Smoothness | raw = v |
| +4 | 2268 | 1 | MSEQ Length | raw = v − 1 |
| +6 | 2270 | 1 | Polarity | Unipolar=0, Bipolar=1 |
| +8 | 2272 | 1 | Motion Seq Grid | 60=1 … 480=7 |
| +14 + 2·(k−1) | 2278 | 2 | Steg k värde (k = 1…16) | raw = v (0 … 127; Init 64) |
| +46 + 2·(k−1) | 2310 | 2 | Steg k flaggor | bit 0 = Pulse A/B (A=0, B=1); bit 1 = växling i ikonraden under steget (betydelsen inte bekräftad) |
| +82 | 2346 | 1 | Pulse A Param 1 | raw = v |
| +86 | 2350 | 1 | Pulse A Control | Off=0, On=1 (enligt pulsblockets steg 12) |
| +94 | 2358 | 1 | Pulse B Param 1 | raw = v (enligt pulsblockets steg 12) |
| +98 | 2362 | 1 | Pulse B Control | Off=0, On=1 |

### 5.2 Control Assign

32 slots × 22 byte. Common: abs 2451 + 22·(s−1). Part: Part Common rel 1519 + 22·(s−1) (abs 8220 för part 1, slot 1). Uppmätt via sparningar från gränssnittet (sidan Part > Mod / Control > Control Assign).

| Slotoffset | Byte | Fält | Kodning |
|---:|:-:|---|---|
| +0 | 1 | Slothuvud | alltid 18 |
| +1 | 1 | Aktiv | 0 = tom, 1 = tilldelad |
| +3 | 1 | Source | AsgnKnob 1 = 8 (standard för ny slot) |
| +5 | 2 | Destination 1 | u16 little-endian; InsA LFO Speed = 1 (standard för ny slot) |
| +9 | 1 | Curve Type | Standard=0, Sigmoid=1, Threshold=2, Bell=3, Dogleg=4, FM=5, AM=6, M=7, Discrete Saw=8, Smooth Saw=9, Triangle=10, Square=11, Trapezoid=12, Tilt Sine=13, Bounce=14, Resonance=15, Sequence=16, Hold=17, Harmonic=18, Steps=19 (Preset-banken, gränssnittets listordning) |
| +11 | 1 | Curve Param 1 | raw = v (ny slot 5; Dogleg standard 7) |
| +13 | 1 | Curve Param 2 | raw = v (Dogleg standard 3) |
| +15 | 1 | Polarity | Uni=0, Bi=1 |
| +17 | 2 | Depth | u16 little-endian, raw = v + 128 (ny slot 192 = +64) |

När en kurvtyp väljs skrivs även dess standardparametrar.

### 5.3 Scener

Uppmätt via sparningar från gränssnittet (Scene-vyn). s = scen 1–8.

**Performance Common**

| Abs | Byte | Fält | Kodning |
|---:|:-:|---|---|
| 104 | 1 | Vald scen | scen − 1 (Scene 2 = 1, Scene 3 = 2) |
| 1710 + 71·(s−1) + f | 1 | Scen s Memory Switch f | Off=0, On=1; f: 0 Arp, 1 Motion Seq, 2 Super Knob, 3 Mixing, 4 AEG, 5 Arp/MS FX, 6 Super Knob Link, 15 Kbd Ctrl, 16 Note Limit (f = 1, 5, 15 uppmätta) |

**Part Common** (scenblock s på rel 718 + 84·(s−1); abs 7419 för part 1, scen 1). När en memory switch slås på kopieras partens aktuella värden in i blocket.

| Blockoffset | Rel (s = 1) | Byte | Fält | Kodning |
|---:|---:|:-:|---|---|
| +0 | 718 | 1 | Kbd Ctrl | Off=0, On=1 |
| +2 | 720 | 1 | Arp Swing | raw = v + 128 (som rel 186) |
| +4 | 722 | 1 | Arp Unit Multiply | som rel 396 |
| +6 | 724 | 1 | Arp Gate Time Rate | raw = v (%) (som rel 418) |
| +8 | 726 | 1 | Arp Velocity Rate | raw = v (%) (som rel 416) |
| +10 | 728 | 1 | MS Amplitude | raw = v + 128 |
| +12 | 730 | 1 | MS Pulse Shape | raw = 0.5·v + 64 |
| +14 | 732 | 1 | MS Smooth | raw = v + 128 |
| +16 | 734 | 1 | MS Random | raw = v |
| +22 | 740 | 1 | Note Limit Low | MIDI-not (Init 0) |
| +24 | 742 | 1 | Note Limit High | MIDI-not (Init 127) |
| +26 | 744 | 1 | Note Shift | raw = v + 64 |

Offset +0 och +2 … +8 uppmätta; +10 … +26 enligt fältvärdena i Init och den befintliga serializer-kartan.

## 6. AN-X-motorn

Blockstorlek 689, magic 110, motorkod 3. Abs (1 part) = 12465 + rel.

### 6.1 Pre-oscillator-området

| Rel | Abs (1 part) | Byte | Parameter | Visning | Kodning | Detaljer |
|---:|---:|:-:|---|---|---|---|
| 0 | 12465 | 1 | Random Pan Depth | 0 … 127 | linjär | raw = v |
| 2 | 12467 | 1 | Alternate Pan Depth | L64 … R63 | linjär | raw = v + 64 |
| 4 | 12469 | 1 | Scaling Pan Depth | -64 … +63 | linjär | raw = v + 64 |
| 6 | 12471 | 1 | Key On Delay Time Length | 0 … 127 | linjär | raw = v |
| 8 | 12473 | 1 | Key On Delay Tempo Sync Switch | OFF … ON | enum | OFF=0, ON=1 |
| 10 | 12475 | 1 | Key On Delay Note Length | 1/16 … 1/4 x 8 | enum | 1/16=5, 1/8 Tri.=6, 1/16 Dot.=7, 1/8=8, 1/4 Tri.=9, 1/8 Dot.=10, 1/4=11, 1/2 Tri.=12, 1/4 Dot.=13, 1/2=14, Whole Tri.=15, 1/2 Dot.=16, 1/4 x 4=17, 1/4 x 5=18, 1/4 x 6=19, 1/4 x 7=20, 1/4 x 8=21 |
| 12 | 12477 | 1 | Unison | Off … 4 | enum | Off=0, 2=1, 4=2 |
| 14 | 12479 | 1 | Unison Detune | 0 … 15 | linjär | raw = v |
| 16 | 12481 | 1 | Unison Spread | 0 … 15 | linjär | raw = v |
| 20 | 12485 | 1 | OSC Reset | Off … Full | enum | Off=0, Phase=1, Tune=2, Full=3 |
| 22 | 12487 | 1 | Voltage Drift | 0 … 127 | linjär | raw = v |
| 24 | 12489 | 1 | Ageing | -100 … +100 | linjär | raw = v + 100 |
| 26 | 12491 | 1 | Pitch EG Attack Time | 0 … 255 | linjär | raw = v |
| 28 | 12493 | 1 | Pitch EG Decay Time | 0 … 255 | linjär | raw = v |
| 30 | 12495 | 2 | Pitch EG Sustain Level | 0 … 511 | linjär | raw = v |
| 32 | 12497 | 1 | Pitch EG Release Time | 0 … 255 | linjär | raw = v |
| 34 | 12499 | 2 | PEG Time Vel Sensitivity | -255 … +255 | linjär | raw = v + 256 |
| 36 | 12501 | 1 | Pitch LFO Wave | Saw … Random | enum | Saw=0, Square=1, Triangle=2, Sine=3, Random=4 |
| 38 | 12503 | 2 | Pitch LFO Speed | 0 … 415 | linjär | raw = v |
| 40 | 12505 | 1 | Pitch LFO Key On Reset | OFF … ON | enum | OFF=0, ON=1 |
| 42 | 12507 | 1 | Pitch LFO Phase | 0° … 330° | linjär | raw = 0.0447·v − 0.0397 |
| 44 | 12509 | 1 | Pitch LFO Delay Time | 0 … 127 | linjär | raw = v |
| 46 | 12511 | 1 | Pitch LFO Fade In Time | 0 … 214 | linjär | raw = v |
| 48 | 12513 | 1 | Noise Generator Tone | 0 … 127 | linjär | raw = v |
| 50 | 12515 | 1 | Noise Generator Out Select | Filter … Amp | enum | Filter=0, Amp=1 |
| 52 | 12517 | 2 | Noise Out Level | 0 … 511 | linjär | raw = v |
| 54 | 12519 | 2 | Noise Level Vel Sensitivity | -255 … +255 | linjär | raw = v + 256 |
| 56 | 12521 | 1 | FEG Attack Time | 0 … 255 | linjär | raw = v |
| 58 | 12523 | 1 | FEG Decay Time | 0 … 255 | linjär | raw = v |
| 60 | 12525 | 2 | FEG Sustain Level | 0 … 511 | linjär | raw = v |
| 62 | 12527 | 1 | FEG Release Time | 0 … 255 | linjär | raw = v |
| 64 | 12529 | 2 | FEG Time Vel Sensitivity | -255 … +255 | linjär | raw = v + 256 |
| 66 | 12531 | 1 | Filter LFO Wave | Saw … Random | enum | Saw=0, Square=1, Triangle=2, Sine=3, Random=4 |
| 68 | 12533 | 2 | Filter LFO Speed | 0 … 415 | linjär | raw = v |
| 70 | 12535 | 1 | Filter LFO Key On Reset | OFF … ON | enum | OFF=0, ON=1 |
| 72 | 12537 | 1 | Filter LFO Phase | 0° … 330° | linjär | raw = 0.0447·v − 0.0397 |
| 74 | 12539 | 1 | Filter LFO Delay Time | 0 … 127 | linjär | raw = v |
| 76 | 12541 | 1 | Filter LFO Fade In Time | 0 … 214 | linjär | raw = v |
| 78 | 12543 | 2 | Amplitude Level | 0 … 511 | linjär | raw = v |
| 80 | 12545 | 2 | Amp Level Vel Sensitivity | -255 … +255 | linjär | raw = v + 256 |
| 82 | 12547 | 1 | Amplitude Level LFO Depth | -127 … +127 | linjär | raw = v + 128 |
| 84 | 12549 | 1 | Amplitude Level Key Follow | 0 … 127 | linjär | raw = v |
| 86 | 12551 | 1 | Amplitude Saturator Drive | 0.00dB … 60.00dB | linjär | raw = 1.3333·v |
| 88 | 12553 | 1 | Amplitude EG Attack Time | 0 … 255 | linjär | raw = v |
| 90 | 12555 | 1 | Amplitude EG Decay Time | 0 … 255 | linjär | raw = v |
| 92 | 12557 | 2 | Amplitude EG Sustain Level | 0 … 511 | linjär | raw = v |
| 94 | 12559 | 1 | Amplitude EG Release Time | 0 … 255 | linjär | raw = v |
| 96 | 12561 | 2 | AEG Time Vel Sensitivity | -255 … +255 | linjär | raw = v + 256 |
| 98 | 12563 | 1 | Amplitude LFO Wave | Saw … Random | enum | Saw=0, Square=1, Triangle=2, Sine=3, Random=4 |
| 100 | 12565 | 2 | Amplitude LFO Speed | 0 … 415 | linjär | raw = v |
| 102 | 12567 | 1 | Amplitude LFO Key On Reset | OFF … ON | enum | OFF=0, ON=1 |
| 104 | 12569 | 1 | Amplitude LFO Phase | 0° … 330° | linjär | raw = 0.0447·v − 0.0397 |
| 106 | 12571 | 1 | Amplitude LFO Delay Time | 0 … 127 | linjär | raw = v |
| 108 | 12573 | 1 | Amplitude LFO Fade In Time | 0 … 214 | linjär | raw = v |

### 6.2 Oscillator (O1; On = O1 + 125·(n−1), n = 1…3)

| Rel | Abs (1 part) | Byte | Parameter | Visning | Kodning | Detaljer |
|---:|---:|:-:|---|---|---|---|
| 161 | 12626 | 1 | Oscillator Wave | Saw1 … Sine | enum | Saw1=0, Saw2=1, Square=2, Triangle=3, Sine=4 |
| 163 | 12628 | 1 | Oscillator Octave | 64' … 1' | enum | 64'=0, 32'=1, 16'=2, 8'=3, 4'=4, 2'=5, 1'=6 |
| 165 | 12630 | 2 | Oscillator Pitch | -1200cent … +1200cent | tabell | -1200→0; -635→63; -368→126; -242→189; -158→252; -95→315; -32→378; -6.3→441; 0→504; 6.3→567; 32→630; 95→693; 158→756; 242→819; 368→882; 635→945; 1200→1008 |
| 167 | 12632 | 2 | Oscillator Pitch EG Depth | -4800cent … +4800cent | tabell | -4800→0; -3250→31; -1700→62; -990→93; -680→124; -380→154; -185→185; -42→216; 0→247; 42→278; 185→309; 380→340; 680→370; 990→401; 1700→432; 3250→463; 4800→494 |
| 169 | 12634 | 2 | PEG Depth / Vel Sensitivity | -255 … +255 | linjär | raw = v + 256 |
| 171 | 12636 | 2 | Oscillator Pitch LFO Depth | -4800cent … +4800cent | tabell | -4800→0; -3250→31; -1700→62; -990→93; -680→124; -380→154; -185→185; -42→216; 0→247; 42→278; 185→309; 380→340; 680→370; 990→401; 1700→432; 3250→463; 4800→494 |
| 173 | 12638 | 1 | Oscillator Self Sync Pitch | 0cent … 4800cent | linjär | raw = 0.04·v |
| 175 | 12640 | 2 | Sync Pitch Vel Sensitivity | -255 … +255 | linjär | raw = v + 256 |
| 177 | 12642 | 2 | Osc Self Sync EG Depth | -4800cent … +4800cent | linjär | raw = 0.04·v + 256 |
| 179 | 12644 | 2 | Osc Self Sync LFO Depth | -4800cent … +4800cent | linjär | raw = 0.04·v + 256 |
| 181 | 12646 | 1 | Oscillator Pulse Width | 1.0% … 99.0% | tabell | 1→0; 7.1→16; 13.3→32; 19.4→48; 25.5→64; 31.6→80; 37.8→96; 43.9→112; 50→128; 55.7→143; 61.9→159; 68→175; 74.1→191; 80.2→207; 86.4→223; 92.5→239; 99→255 |
| 183 | 12648 | 2 | Pulse Width Vel Sensitivity | -255 … +255 | linjär | raw = v + 256 |
| 185 | 12650 | 1 | Osc Pulse Width EG Depth | -127 … +127 | linjär | raw = v + 128 |
| 187 | 12652 | 1 | Osc Pulse Width LFO Depth | -127 … +127 | linjär | raw = v + 128 |
| 189 | 12654 | 1 | Oscillator Wave Shaper | 0 … 255 | linjär | raw = v |
| 191 | 12656 | 2 | Wave Shaper Vel Sensitivity | -255 … +255 | linjär | raw = v + 256 |
| 193 | 12658 | 1 | Osc Wave Shaper EG Depth | -127 … +127 | linjär | raw = v + 128 |
| 195 | 12660 | 1 | Osc Wave Shaper LFO Depth | -127 … +127 | linjär | raw = v + 128 |
| 197 | 12662 | 1 | Oscillator FM Level | 0 … 255 | linjär | raw = v |
| 199 | 12664 | 2 | Osc FM Level Vel Sensitivity | -255 … +255 | linjär | raw = v + 256 |
| 201 | 12666 | 1 | Oscillator Ring Level | 0 … 255 | linjär | raw = v |
| 203 | 12668 | 2 | Ring Level Vel Sensitivity | -255 … +255 | linjär | raw = v + 256 |
| 205 | 12670 | 1 | Oscillator Out Select | Filter … Amp | enum | Filter=0, Amp=1 |
| 207 | 12672 | 1 | Oscillator Out Invert Enable | OFF … ON | enum | OFF=0, ON=1 |
| 209 | 12674 | 2 | Oscillator Out Level | 0 … 511 | linjär | raw = v |
| 211 | 12676 | 2 | Osc Out Level Vel Sensitivity | -255 … +255 | linjär | raw = v + 256 |
| 213 | 12678 | 1 | Oscillator EG Attack Time | 0 … 255 | linjär | raw = v |
| 215 | 12680 | 1 | Oscillator EG Decay Time | 0 … 255 | linjär | raw = v |
| 217 | 12682 | 2 | Oscillator EG Sustain Level | 0 … 511 | linjär | raw = v |
| 219 | 12684 | 1 | Oscillator EG Release Time | 0 … 255 | linjär | raw = v |
| 221 | 12686 | 1 | Oscillator LFO Wave | Saw … Random | enum | Saw=0, Square=1, Triangle=2, Sine=3, Random=4 |
| 223 | 12688 | 2 | Oscillator LFO Speed | 0 … 415 | linjär | raw = v |
| 225 | 12690 | 1 | Oscillator LFO Key On Reset | OFF … ON | enum | OFF=0, ON=1 |
| 227 | 12692 | 1 | Oscillator LFO Phase | 0° … 330° | linjär | raw = 0.0447·v − 0.0397 |
| 229 | 12694 | 1 | Oscillator LFO Delay Time | 0 … 127 | linjär | raw = v |
| 231 | 12696 | 1 | Oscillator LFO Fade In Time | 0 … 214 | linjär | raw = v |

### 6.3 Filter (F1; F2 = F1 + 77)

| Rel | Abs (1 part) | Byte | Parameter | Visning | Kodning | Detaljer |
|---:|---:|:-:|---|---|---|---|
| 540 | 13005 | 1 | Filter Type | Thru … BPF6 | enum | Thru=0, LPF24=1, LPF18=2, LPF12=3, LPF6=4, HPF24=5, HPF18=6, HPF12=7, HPF6=8, BPF12=9, BPF6=10 |
| 542 | 13007 | 2 | Filter Cutoff | 0 … 1023 | linjär | raw = v |
| 544 | 13009 | 2 | Filter Cutoff Vel Sensitivity | -255 … +255 | linjär | raw = v + 256 |
| 546 | 13011 | 2 | Filter Cutoff EG Depth | -9600 … +9600 | linjär | raw = 0.02·v + 256 |
| 548 | 13013 | 2 | FEG Depth Vel Sensitivity | -255 … +255 | linjär | raw = v + 256 |
| 550 | 13015 | 2 | Filter Cutoff LFO Depth | -9600 … +9600 | linjär | raw = 0.02·v + 256 |
| 552 | 13017 | 1 | Filter Cutoff Key Follow | Off … 2oct | enum | Off=0, 1/3oct=1, 1/2oct=2, 2/3oct=3, 1oct=4, 2oct=5 |
| 554 | 13019 | 1 | Filter Resonance | 0 … 255 | linjär | raw = v |
| 556 | 13021 | 2 | Resonance Vel Sensitivity | -255 … +255 | linjär | raw = v + 256 |
| 558 | 13023 | 1 | Filter Saturator Drive | 0.00dB … 60.00dB | linjär | raw = 1.3333·v |
| 560 | 13025 | 2 | Drive Vel Sensitivity | -255 … +255 | linjär | raw = v + 256 |
| 562 | 13027 | 1 | Filter Out Level | -12.000 … +12.000 | linjär | raw = 2.6667·v + 64 |

### 6.4 Modifier

| Rel | Abs (1 part) | Byte | Parameter | Visning | Kodning | Detaljer |
|---:|---:|:-:|---|---|---|---|
| 651 | 13116 | 1 | Modifier Wave Folder | 0 … 255 | linjär | raw = v |
| 653 | 13118 | 2 | Wave Folder Vel Sensitivity | -255 … +255 | linjär | raw = v + 256 |
| 655 | 13120 | 1 | Wave Folder EG Depth | -127 … +127 | linjär | raw = v + 128 |
| 657 | 13122 | 1 | Wave Folder LFO Depth | -127 … +127 | linjär | raw = v + 128 |
| 659 | 13124 | 1 | Wave Folder Texture | 0 … 255 | linjär | raw = v |
| 661 | 13126 | 1 | Modifier Wave Folder Type | Soft … Hard | enum | Soft=0, Hard=1 |
| 663 | 13128 | 1 | Modifier EG Attack Time | 0 … 255 | linjär | raw = v |
| 665 | 13130 | 1 | Modifier EG Decay Time | 0 … 255 | linjär | raw = v |
| 667 | 13132 | 2 | Modifier EG Sustain Level | 0 … 511 | linjär | raw = v |
| 669 | 13134 | 1 | Modifier EG Release Time | 0 … 255 | linjär | raw = v |
| 671 | 13136 | 2 | Mod EG Time Vel Sensitivity | -255 … +255 | linjär | raw = v + 256 |
| 673 | 13138 | 1 | Modifier LFO Wave | Saw … Random | enum | Saw=0, Square=1, Triangle=2, Sine=3, Random=4 |
| 675 | 13140 | 2 | Modifier LFO Speed | 0 … 415 | linjär | raw = v |
| 677 | 13142 | 1 | Modifier LFO Key On Reset | OFF … ON | enum | OFF=0, ON=1 |
| 679 | 13144 | 1 | Modifier LFO Phase | 0° … 330° | linjär | raw = 0.0447·v − 0.0397 |
| 681 | 13146 | 1 | Modifier LFO Delay Time | 0 … 127 | linjär | raw = v |
| 683 | 13148 | 1 | Modifier LFO Fade In Time | 0 … 214 | linjär | raw = v |

## 7. FM-X-motorn

Blockstorlek 1148, magic 82, motorkod 2. Abs (1 part) = 12465 + rel.

### 7.1 Pre-operator-området (pitch/PEG, 2nd LFO, algoritm, FM Color, filter, FEG)

| Rel | Abs (1 part) | Byte | Parameter | Visning | Kodning | Detaljer |
|---:|---:|:-:|---|---|---|---|
| 0 | 12465 | 1 | Random Pan Depth | 0 … 127 | linjär | raw = v |
| 2 | 12467 | 1 | Alternate Pan Depth | L64 … R63 | linjär | raw = v + 64 |
| 4 | 12469 | 1 | Scaling Pan Depth | -64 … +63 | linjär | raw = v + 64 |
| 6 | 12471 | 1 | Key On Delay Time Length | 0 … 127 | linjär | raw = v |
| 8 | 12473 | 1 | Key On Delay Tempo Sync Switch | OFF … ON | enum | OFF=0, ON=1 |
| 10 | 12475 | 1 | Key On Delay Note Length | 1/16 … 1/4 x 8 | enum | 1/16=5, 1/8 Tri.=6, 1/16 Dot.=7, 1/8=8, 1/4 Tri.=9, 1/8 Dot.=10, 1/4=11, 1/2 Tri.=12, 1/4 Dot.=13, 1/2=14, Whole Tri.=15, 1/2 Dot.=16, 1/4 x 4=17, 1/4 x 5=18, 1/4 x 6=19, 1/4 x 7=20, 1/4 x 8=21 |
| 12 | 12477 | 1 | Pitch Velocity Sensitivity | -64 … +63 | linjär | raw = v + 64 |
| 14 | 12479 | 1 | Random Pitch Depth | 0 … 127 | linjär | raw = v |
| 16 | 12481 | 1 | Pitch Key Follow Sensitivity | -200% … +200% | tabell | -200→0; -192→8; -160→16; -120→24; -100→32; -80→40; -40→48; -8→56; 0→64; 7→71; 35→79; 75→87; 99→95; 115→103; 155→111; 192→119; 200→127 |
| 18 | 12483 | 1 | Pitch Key Follow Sensitivity Center Note | C -2 … G  8 | enum (urval) | C -2=0, G#-2=8, E -1=16, C  0=24, G# 0=32, E  1=40, C  2=48, G# 2=56, E  3=64, B  3=71, G  4=79, D# 5=87, B  5=95, G  6=103, D# 7=111, B  7=119, G  8=127 |
| 20 | 12485 | 1 | PEG Initial Level | -50 … +50 | linjär | raw = v + 50 |
| 22 | 12487 | 1 | PEG Attack Level | -50 … +50 | linjär | raw = v + 50 |
| 24 | 12489 | 1 | PEG Decay 1 Level | -50 … +50 | linjär | raw = v + 50 |
| 26 | 12491 | 1 | PEG Decay 2 Level | -50 … +50 | linjär | raw = v + 50 |
| 28 | 12493 | 1 | PEG Release Level | -50 … +50 | linjär | raw = v + 50 |
| 30 | 12495 | 1 | PEG Attack Time | 0 … 99 | linjär | raw = v |
| 32 | 12497 | 1 | PEG Decay 1 Time | 0 … 99 | linjär | raw = v |
| 34 | 12499 | 1 | PEG Decay 2 Time | 0 … 99 | linjär | raw = v |
| 36 | 12501 | 1 | PEG Release Time | 0 … 99 | linjär | raw = v |
| 38 | 12503 | 1 | PEG Depth Vel Sensitivity | 0 … 7 | enum | 0=0, 1=1, 2=2, 3=3, 4=4, 5=5, 6=6, 7=7 |
| 40 | 12505 | 1 | PEG Depth | 8 oct … 0.5 oct | enum | 8 oct=0, 2 oct=1, 1 oct=2, 0.5 oct=3 |
| 42 | 12507 | 1 | PEG Time Key Follow | 0 … 7 | enum | 0=0, 1=1, 2=2, 3=3, 4=4, 5=5, 6=6, 7=7 |
| 44 | 12509 | 1 | 2nd LFO Wave | Triangle … S/H | enum | Triangle=0, Saw Down=1, Saw Up=2, Square=3, Sine=4, S/H=5 |
| 46 | 12511 | 1 | 2nd LFO Speed | 0 … 99 | linjär | raw = v |
| 48 | 12513 | 1 | 2nd LFO Phase | 0° … 270° | enum | 0°=0, 90°=1, 180°=2, 270°=3 |
| 50 | 12515 | 1 | 2nd LFO Delay Time | 0 … 99 | linjär | raw = v |
| 52 | 12517 | 1 | 2nd LFO Key On Reset | OFF … ON | enum | OFF=0, ON=1 |
| 54 | 12519 | 1 | 2nd LFO Pitch Mod Depth | 0 … 99 | linjär | raw = v |
| 56 | 12521 | 1 | 2nd LFO Amp Mod Depth | 0 … 99 | linjär | raw = v |
| 58 | 12523 | 1 | 2nd LFO Filter Mod Depth | 0 … 99 | linjär | raw = v |
| 60 | 12525 | 1 | Algorithm Number | 1 … 88 | linjär | raw = v − 1 |
| 62 | 12527 | 1 | Feedback Level | 0 … 7 | enum | 0=0, 1=1, 2=2, 3=3, 4=4, 5=5, 6=6, 7=7 |
| 64 | 12529 | 1 | LFO Speed Range | Normal … Extended | enum | Normal=0, Extended=1 |
| 66 | 12531 | 2 | LFO Extended Speed | 0 … 415 | linjär | raw = v |
| 68 | 12533 | 1 | FM Depth | -99 … +99 | linjär | raw = v + 128 |
| 70 | 12535 | 1 | FM Harmonics | -99 … +99 | linjär | raw = v + 128 |
| 72 | 12537 | 1 | FM Attack | -99 … +99 | linjär | raw = v + 128 |
| 74 | 12539 | 1 | FM Decay | -99 … +99 | linjär | raw = v + 128 |
| 76 | 12541 | 1 | FM Sustain | -99 … +99 | linjär | raw = v + 128 |
| 78 | 12543 | 1 | FM Release | -99 … +99 | linjär | raw = v + 128 |
| 80 | 12545 | 1 | FM Texture | -99 … +99 | linjär | raw = v + 128 |
| 86 | 12551 | 1 | Filter Type | LPF24D … Thru | enum | LPF24D=0, LPF24A=1, LPF18=2, LPF18s=3, LPF12+HPF12=4, LPF6+HPF12=5, HPF24D=6, HPF12=7, BPF12D=8, BPFw=10, BPF6=11, BEF12=12, BEF6=13, DualLPF=14, DualHPF=15, DualBPF=16, DualBEF=17, LPF12+BPF6=19, Thru=21 |
| 88 | 12553 | 2 | Filter Cutoff Frequency | 0 … 1023 | linjär | raw = v |
| 90 | 12555 | 1 | Filter Cutoff Vel Sensitivity | -64 … +63 | linjär | raw = v + 64 |
| 92 | 12557 | 1 | Filter Resonance/Width | 0 … 127 | linjär | raw = v |
| 94 | 12559 | 1 | Resonance Vel Sensitivity | -64 … +63 | linjär | raw = v + 64 |
| 96 | 12561 | 2 | HPF Cutoff Frequency | 0 … 1023 | linjär | raw = v |
| 98 | 12563 | 1 | Distance | -128 … +127 | linjär | raw = v + 128 |
| 100 | 12565 | 1 | Filter Gain | 0 … 255 | linjär | raw = v |
| 102 | 12567 | 1 | FEG Hold Time | 0 … 127 | linjär | raw = v |
| 104 | 12569 | 1 | FEG Attack Time | 0 … 127 | linjär | raw = v |
| 106 | 12571 | 1 | FEG Decay 1 Time | 0 … 127 | linjär | raw = v |
| 108 | 12573 | 1 | FEG Decay 2 Time | 0 … 127 | linjär | raw = v |
| 110 | 12575 | 1 | FEG Release Time | 0 … 127 | linjär | raw = v |
| 112 | 12577 | 1 | FEG Hold Level | -128 … +127 | linjär | raw = v + 128 |
| 114 | 12579 | 1 | FEG Attack Level | -128 … +127 | linjär | raw = v + 128 |
| 116 | 12581 | 1 | FEG Decay 1 Level | -128 … +127 | linjär | raw = v + 128 |
| 118 | 12583 | 1 | FEG Decay 2 Level | -128 … +127 | linjär | raw = v + 128 |
| 120 | 12585 | 1 | FEG Release Level | -128 … +127 | linjär | raw = v + 128 |
| 122 | 12587 | 1 | FEG Depth | -64 … +63 | linjär | raw = v + 64 |
| 124 | 12589 | 1 | FEG Time Velocity Sensitivity Segment | Attack … All | enum | Attack=0, Atk+Dcy=1, Decay=2, Atk+Rls=3, All=4 |
| 126 | 12591 | 1 | FEG Time Vel Sensitivity | -64 … +63 | linjär | raw = v + 64 |
| 128 | 12593 | 1 | FEG Depth Vel Sensitivity | -64 … +63 | linjär | raw = v + 64 |
| 130 | 12595 | 1 | FEG Depth / Vel Curve | 0 … 4 | enum | 0=0, 1=1, 2=2, 3=3, 4=4 |
| 132 | 12597 | 1 | FEG Time Key Follow | -64 … +63 | linjär | raw = v + 64 |
| 134 | 12599 | 1 | FEG Time Key Follow Sensitivity Center Note | C -2 … G  8 | enum (urval) | C -2=0, G#-2=8, E -1=16, C  0=24, G# 0=32, E  1=40, C  2=48, G# 2=56, E  3=64, B  3=71, G  4=79, D# 5=87, B  5=95, G  6=103, D# 7=111, B  7=119, G  8=127 |
| 136 | 12601 | 1 | Filter Cutoff Key Follow | -200% … +200% | tabell | -200→0; -175→8; -150→16; -125→24; -100→32; -75→40; -50→48; -25→56; 0→64; 22→71; 47→79; 72→87; 97→95; 122→103; 147→111; 172→119; 200→127 |
| 154 | 12619 | 1 | HPF Cutoff Key Follow | -200% … +200% | tabell | -200→0; -175→8; -150→16; -125→24; -100→32; -75→40; -50→48; -25→56; 0→64; 22→71; 47→79; 72→87; 97→95; 122→103; 147→111; 172→119; 200→127 |

### 7.2 Operator (O1; On = O1 + 123·(n−1), n = 1…8)

ESP exponerar inte Coarse/Fine som parametrar. De ligger på O1 rel 211/213 (abs 12676/12678); Coarse ändras som sidoeffekt när Frequency Mode byts.

| Rel | Abs (1 part) | Byte | Parameter | Visning | Kodning | Detaljer |
|---:|---:|:-:|---|---|---|---|
| 207 | 12672 | 1 | Oscillator Key On Reset | OFF … ON | enum | OFF=0, ON=1 |
| 209 | 12674 | 1 | Oscillator Frequency Mode | Ratio … Fixed | enum | Ratio=0, Fixed=1 |
| 215 | 12680 | 1 | Detune | -15 … +15 | linjär | raw = v + 15 |
| 217 | 12682 | 1 | Pitch Key Follow Sensitivity | 0 … 99 | linjär | raw = v |
| 219 | 12684 | 1 | Pitch Velocity Sensitivity | -7 … +7 | linjär | raw = v + 7 |
| 221 | 12686 | 1 | Spectral Form | Sine … Res 2 | enum | Sine=0, All 1=1, All 2=2, Odd 1=3, Odd 2=4, Res 1=5, Res 2=6 |
| 223 | 12688 | 1 | Spectral Skirt | 0 … 7 | enum | 0=0, 1=1, 2=2, 3=3, 4=4, 5=5, 6=6, 7=7 |
| 225 | 12690 | 1 | Spectral Resonance | 0 … 99 | linjär | raw = v |
| 227 | 12692 | 1 | PEG Initial Level | -50 … +50 | linjär | raw = v + 50 |
| 229 | 12694 | 1 | PEG Attack Level | -50 … +50 | linjär | raw = v + 50 |
| 231 | 12696 | 1 | PEG Attack Time | 0 … 99 | linjär | raw = v |
| 233 | 12698 | 1 | PEG Decay Time | 0 … 99 | linjär | raw = v |
| 235 | 12700 | 1 | AEG Attack Level | 0 … 99 | linjär | raw = v |
| 237 | 12702 | 1 | AEG Decay 1 Level | 0 … 99 | linjär | raw = v |
| 239 | 12704 | 1 | AEG Decay 2 Level | 0 … 99 | linjär | raw = v |
| 241 | 12706 | 1 | AEG Release(Hold) Level | 0 … 99 | linjär | raw = v |
| 243 | 12708 | 1 | AEG Attack Time | 0 … 99 | linjär | raw = v |
| 245 | 12710 | 1 | AEG Decay 1 Time | 0 … 99 | linjär | raw = v |
| 247 | 12712 | 1 | AEG Decay 2 Time | 0 … 99 | linjär | raw = v |
| 249 | 12714 | 1 | AEG Release Time | 0 … 99 | linjär | raw = v |
| 251 | 12716 | 1 | AEG Hold Time | 0 … 99 | linjär | raw = v |
| 253 | 12718 | 1 | AEG Time Key Follow | 0 … 7 | enum | 0=0, 1=1, 2=2, 3=3, 4=4, 5=5, 6=6, 7=7 |
| 255 | 12720 | 1 | Operator Level | 0 … 99 | linjär | raw = v |
| 257 | 12722 | 1 | Level Scaling Break Point | A -1 … C  8 | enum (urval) | A -1=0, D# 0=6, A  0=12, E  1=19, A# 1=25, E  2=31, A# 2=37, E  3=43, B  3=50, F  4=56, B  4=62, F  5=68, B  5=74, F  6=80, C  7=87, F# 7=93, C  8=99 |
| 259 | 12724 | 1 | Level Scaling Low Depth | 0 … 99 | linjär | raw = v |
| 261 | 12726 | 1 | Level Scaling High Depth | 0 … 99 | linjär | raw = v |
| 263 | 12728 | 1 | Level Scaling Low Curve | -Linear … +Linear | enum | -Linear=0, -Exp=1, +Exp=2, +Linear=3 |
| 265 | 12730 | 1 | Level Scaling High Curve | -Linear … +Linear | enum | -Linear=0, -Exp=1, +Exp=2, +Linear=3 |
| 267 | 12732 | 1 | Level Velocity Sensitivity | -7 … +7 | linjär | raw = v + 7 |
| 269 | 12734 | 1 | Pitch Mod Depth Offset | 0 … 7 | enum | 0=0, 1=1, 2=2, 3=3, 4=4, 5=5, 6=6, 7=7 |
| 271 | 12736 | 1 | Amp Mod Depth Offset | 0 … 7 | enum | 0=0, 1=1, 2=2, 3=3, 4=4, 5=5, 6=6, 7=7 |
| 273 | 12738 | 1 | Pitch Controller Sensitivity | -7 … +7 | linjär | raw = v + 7 |
| 275 | 12740 | 1 | Level Controller Sensitivity | -7 … +7 | linjär | raw = v + 7 |

## 8. AWM2-motorn – elementfält

Blockstorlek 4 + 313 · Element Count, magic = Element Count (1–128, även Part Common rel 200), motorkod 0. Element 1:s data börjar på blockstart + 9 (abs **12469** med en part); **Rel** nedan räknas därifrån, element n = + 313·(n−1). Fälten i delblock 2–5 är u16 LE; angiven offset är den låga byten. Abs = 12469 + rel för element 1 i en ensam AWM2-part.

Status: **A** = hörbar effekt bekräftad, **R** = värdeintervall bekräftat (ESP begränsar vid sparning), **S** = offset känd, ingen hörbar effekt med testsignalen (inte motsagd, inte bekräftad).

| Rel | Byte | Fält | Kodning / intervall | Status | Anmärkning |
|---:|:-:|---|---|:-:|---|
| 0 | 1 | Element Switch | 0/1 | A |  |
| 1 | 1 | Key On Delay Tempo Sync | 0/1 | A |  |
| 2 | 1 | Half Damper Switch | 0/1 | S |  |
| 6 | 1 | Extended LFO Switch | 0/1 | S | väljer LFO-speed rel 289 (normal) eller rel 307 (extended) |
| 49 | 2 | Element Group | 0–7 | R |  |
| 51 | 2 | Waveform Number | u16, high byte 0–29 | A | hög byte används |
| 59 | 2 | Pan | raw = v + 64 | A |  |
| 61 | 2 | Random Pan | 0–127 | S |  |
| 63 | 2 | Alternate Pan | raw = v + 64 | A |  |
| 65 | 2 | Scaling Pan | raw = v + 64 | A |  |
| 67 | 2 | XA Control | 0–7 | A |  |
| 69 | 2 | Note Limit Low | note 0–127 | A |  |
| 71 | 2 | Note Limit High | note 0–127 | A |  |
| 73 | 2 | Velocity Limit Low | 1–127 | A |  |
| 75 | 2 | Velocity Limit High | 1–127 | A |  |
| 77 | 2 | Velocity Cross Fade | 0–127 | S |  |
| 79 | 2 | Key On Delay Time Length | 0–127 | A |  |
| 81 | 2 | Element Connect | 0 Thru, 1 InsA, 2 InsB | R |  |
| 85 | 2 | Key On Delay Note Length | 5–21 | R |  |
| 91 | 2 | Element Level | 0–127 | A |  |
| 93 | 2 | Level Velocity Sensitivity | raw = v + 64 | A | kraftig verkan: < 64 dämpar höga velocities, > 64 låga |
| 95 | 2 | AEG Offset |  | S |  |
| 97 | 2 | Level Velocity Curve | 0–4 | R |  |
| 99 | 2 | AEG Attack Time | 0–127 | A |  |
| 101 | 2 | AEG Decay 1 Time | 0–127 | A |  |
| 103 | 2 | AEG Decay 2 Time | 0–127 | A |  |
| 105 | 2 | AEG Half Damper Time | 0–127 | S |  |
| 107 | 2 | AEG Release Time | 0–127 | A |  |
| 109 | 2 | AEG Initial Level | 0–127 | A |  |
| 111 | 2 | AEG Attack Level | 0–127 | A |  |
| 113 | 2 | AEG Decay 1 Level | 0–127 | A |  |
| 115 | 2 | AEG Decay 2 Level | 0–127 | A |  |
| 117 | 2 | AEG Time Velocity Segment | 0–4 | R |  |
| 119 | 2 | AEG Time Velocity Sensitivity | raw = v + 64 | A |  |
| 121 | 2 | AEG Time Key Follow | raw = v + 64 | A |  |
| 123 | 2 | Amp Scaling Center Key | note | S |  |
| 125 | 2 | Amp Scaling Break Point 1 | note | S |  |
| 127 | 2 | Amp Scaling Break Point 2 | note | A |  |
| 129 | 2 | Amp Scaling Break Point 3 | note | S |  |
| 131 | 2 | Amp Scaling Break Point 4 | note | S |  |
| 133 | 2 | Amp Scaling Offset 1 | raw = v + 128 | S |  |
| 135 | 2 | Amp Scaling Offset 2 | raw = v + 128 | S |  |
| 137 | 2 | Amp Scaling Offset 3 | raw = v + 128 | A |  |
| 139 | 2 | Amp Scaling Offset 4 | raw = v + 128 | A |  |
| 141 | 2 | Level Key Follow | raw = v + 64 | A |  |
| 143 | 2 | AEG Release Adjustment | raw = v + 64 | S |  |
| 149 | 2 | Coarse Tune | raw = v + 64, 16–112 (±48) | A |  |
| 151 | 2 | Fine Tune | raw = v + 64 | A |  |
| 153 | 2 | Pitch Velocity Sensitivity | raw = v + 64 | A |  |
| 155 | 2 | Random Pitch Depth | 0–127 | A |  |
| 157 | 2 | Pitch Key Follow | raw 64 = 0 % | A |  |
| 159 | 2 | Pitch Key Follow Center Key | note | S |  |
| 161 | 2 | Fine Scaling Sensitivity | raw = v + 64 | S |  |
| 163 | 2 | PEG Hold Time | 0–127 | A |  |
| 165 | 2 | PEG Attack Time | 0–127 | A |  |
| 167 | 2 | PEG Decay 1 Time | 0–127 | A |  |
| 169 | 2 | PEG Decay 2 Time | 0–127 | A |  |
| 171 | 2 | PEG Release Time | 0–127 | S |  |
| 173 | 2 | PEG Hold Level | raw = v + 128 | S |  |
| 175 | 2 | PEG Attack Level | raw = v + 128 | A |  |
| 177 | 2 | PEG Decay 1 Level | raw = v + 128 | A |  |
| 179 | 2 | PEG Decay 2 Level | raw = v + 128 | A |  |
| 181 | 2 | PEG Release Level | raw = v + 128 | S |  |
| 183 | 2 | PEG Depth | raw = v + 64 | A |  |
| 185 | 2 | PEG Time Velocity Segment | 0–4 | R |  |
| 187 | 2 | PEG Time Velocity Sensitivity | raw = v + 64 | A |  |
| 189 | 2 | PEG Depth Velocity Sensitivity | raw = v + 64 | A |  |
| 191 | 2 | PEG Depth Velocity Curve | 0–4 | A |  |
| 193 | 2 | PEG Time Key Follow | raw = v + 64 | A |  |
| 195 | 2 | (unnamed field) | ESP saves ≥ 124 | S | visas inte i ESP |
| 201 | 2 | Filter Type | enum as FM-X Filter Type (0 LPF24D … 21 Thru) | A | lista enligt Yamahas MODX M Data List; ett skrivet värde 20 sparades som 15 |
| 203 | 2 | Filter Cutoff | u16 0–1023 (high byte 0–3) | A | hög byte används |
| 205 | 2 | Filter Cutoff Velocity Sensitivity | raw = v + 64 | A |  |
| 207 | 2 | Filter Resonance | 0–127 | A |  |
| 209 | 2 | Filter Resonance Velocity Sensitivity | raw = v + 64 | A |  |
| 211 | 2 | HPF Cutoff | u16 0–1023 (high byte 0–3) | A | hög byte används |
| 213 | 2 | Filter Distance | raw = v + 128 | S |  |
| 215 | 2 | Filter Gain | u16, 0.375 dB/step, 230 ≈ 0 dB | A | 96 → −51 dB, 192 → −15 dB, 255 → +9 dB; 1–64 tyst |
| 217 | 2 | FEG Hold Time | 0–127 | A |  |
| 219 | 2 | FEG Attack Time | 0–127 | A |  |
| 221 | 2 | FEG Decay 1 Time | 0–127 | S |  |
| 223 | 2 | FEG Decay 2 Time | 0–127 | A |  |
| 225 | 2 | FEG Release Time | 0–127 | S |  |
| 227 | 2 | FEG Hold Level | raw = v + 128 | S |  |
| 229 | 2 | FEG Attack Level | raw = v + 128 | A |  |
| 231 | 2 | FEG Decay 1 Level | raw = v + 128 | A |  |
| 233 | 2 | FEG Decay 2 Level | raw = v + 128 | A |  |
| 235 | 2 | FEG Release Level | raw = v + 128 | S |  |
| 237 | 2 | FEG Depth | raw = v + 64 | A |  |
| 239 | 2 | FEG Time Velocity Segment | 0–4 | R |  |
| 241 | 2 | FEG Time Velocity Sensitivity | raw = v + 64 | A |  |
| 243 | 2 | FEG Depth Velocity Sensitivity | raw = v + 64 | A |  |
| 245 | 2 | FEG Depth Velocity Curve | 0–4 | R |  |
| 247 | 2 | FEG Time Key Follow | raw = v + 64 | A |  |
| 249 | 2 | Filter Scaling Center Key | note | S |  |
| 251 | 2 | Filter Scaling Break Point 1 | note | S |  |
| 253 | 2 | Filter Scaling Break Point 2 | note | A |  |
| 255 | 2 | Filter Scaling Break Point 3 | note | S |  |
| 257 | 2 | Filter Scaling Break Point 4 | note | S |  |
| 259 | 2 | Filter Scaling Cutoff Offset 1 | raw = v + 128 | S |  |
| 261 | 2 | Filter Scaling Cutoff Offset 2 | raw = v + 128 | S |  |
| 263 | 2 | Filter Scaling Cutoff Offset 3 | raw = v + 128 | A |  |
| 265 | 2 | Filter Scaling Cutoff Offset 4 | raw = v + 128 | A |  |
| 267 | 2 | Filter Cutoff Key Follow |  | A |  |
| 269 | 2 | HPF Cutoff Key Follow | raw = v + 64 | A |  |
| 271 | 2 | Element EQ Type | 0–5 | A |  |
| 273 | 2 | Element EQ Q | 0–31 | R |  |
| 275 | 2 | Element EQ Low Frequency |  | A |  |
| 277 | 2 | Element EQ Low Gain | 32–96 (±12 dB, 2.667 raw/dB) | A |  |
| 279 | 2 | Element EQ High Frequency | 131–241 | A |  |
| 281 | 2 | Element EQ High Gain | 32–96 (±12 dB, 2.667 raw/dB) | A |  |
| 283 | 2 | Element LFO Wave | 0 Saw, 1 Triangle, 2 Square | A |  |
| 285 | 2 | Element LFO Key On Reset | 0/1 | S |  |
| 287 | 2 | Element LFO Delay | 0–127 | A |  |
| 289 | 2 | Element LFO Speed (normal) | 0–63 | S |  |
| 291 | 2 | Element LFO Amp Mod Depth | 0–127 | A |  |
| 293 | 2 | Element LFO Pitch Mod Depth | 0–127 | A |  |
| 295 | 2 | Element LFO Filter Mod Depth | 0–127 | A |  |
| 297 | 2 | Element LFO Fade In Time | 0–127 | A |  |
| 299 | 2 | Element LFO Phase Offset | 0–5 | R |  |
| 301 | 2 | Element LFO Destination 1 Depth Ratio | 0–127 | S |  |
| 303 | 2 | Element LFO Destination 2 Depth Ratio | 0–127 | S |  |
| 305 | 2 | Element LFO Destination 3 Depth Ratio | 0–127 | S |  |
| 307 | 2 | Element LFO Speed (extended) | 0–127 | A | 0 = stilla, 127 = mycket snabb |

## 9. Drum-motorn – key-fält

Blockstorlek 4968, magic 73, motorkod 1. Key 1:s data börjar på blockstart + 9 (abs **12469** med en part); **Rel** nedan räknas därifrån, key k = + 68·(k−1). Alla fält är u16 LE; angiven offset är den låga byten. Key k = MIDI-not 23 + k.

| Rel | Byte | Fält | Kodning / intervall | Status | Anmärkning |
|---:|:-:|---|---|:-:|---|
| 0 | 2 | Drum Key Switch | 0/1 | A |  |
| 2 | 2 | (reserved, must be 0) | 0 | A | värde ≠ 0 tystar keyn; ESP sparar 0 |
| 4 | 2 | Receive Note Off | 0/1 | S |  |
| 6 | 2 | Key Assign Mode | 0 Single, 1 Multi | S |  |
| 8 | 2 | Alternate Group |  | S | ESP sparar värdet utan begränsning |
| 10 | 2 | Waveform Number | u16, high byte 0–29 | A | hög byte används |
| 12 | 2 | Pan | raw = v + 64 | A |  |
| 14 | 2 | Random Pan | 0–127 | A |  |
| 16 | 2 | Alternate Pan | raw = v + 64 | A |  |
| 18 | 2 | (unnamed field) | 0–127 | S |  |
| 20 | 2 | (unnamed field) | default 64 | S |  |
| 22 | 2 | Drum Key Connect | 0 Thru, 1 InsA, 2 InsB | A |  |
| 24 | 2 | (unnamed field) | default 64 | S |  |
| 26 | 2 | Level | 0–127 | A |  |
| 28 | 2 | Level Velocity Sensitivity | raw = v + 64 | A | kraftig verkan, som element rel 93 |
| 30 | 2 | AEG Attack Time | 0–127 | A |  |
| 32 | 2 | AEG Decay 1 Time | 0–127 | A |  |
| 34 | 2 | AEG Decay 2 Time | 0–127 | A |  |
| 36 | 2 | AEG Decay 1 Level | 0–127 | A |  |
| 38 | 2 | Coarse Tune | raw = v + 64, 16–112 (±48) | A |  |
| 40 | 2 | Fine Tune | raw = v + 64 | A |  |
| 42 | 2 | Pitch Velocity Sensitivity | raw = v + 64 | A |  |
| 44 | 2 | Filter Cutoff | u16 0–1023 (high byte 0–3) | A | hög byte används |
| 46 | 2 | Filter Cutoff Velocity Sensitivity | raw = v + 64 | A |  |
| 48 | 2 | Filter Resonance | 0–127 | A |  |
| 50 | 2 | HPF Cutoff | u16 0–1023 (high byte 0–3) | A | hög byte används |
| 52 | 2 | EQ Type | 0–5 | A |  |
| 54 | 2 | EQ Q | 0–31 | R | samma intervall som elementets EQ Q |
| 56 | 2 | EQ Low Frequency |  | A |  |
| 58 | 2 | EQ Low Gain | 32–96 (±12 dB, 2.667 raw/dB) | A |  |
| 60 | 2 | EQ High Frequency | 131–241 | A |  |
| 62 | 2 | EQ High Gain | 32–96 (±12 dB, 2.667 raw/dB) | A |  |

## 10. Regler för skrivare

1. **Ändra aldrig u32-fälten för längd/antal** (blockets magic, AN-X/FM-X-delblockens längder 110/3/2/34 och 82/70/8, enheternas flagg-/datalängder 39/78/30/76, elementets delblockslängder 43/40/54/48/108 och drum-keyns längd 64). ESP hänger sig eller tystnar. Att ändra antalet AWM2-element kräver att blocket byggs om.
2. **Nolla den höga byten i 2-bytefält.** Om den höga byten ≠ 0 använder ESP det stora värdet vid uppspelning (full panorering, maximal attack, tystnad) men skriver 0 när statet sparas. Undantag där den höga byten ingår i värdet: waveform-nummer (0–29), filter cutoff och HPF cutoff (0–3) samt alla AN-X/FM-X-fält som anges med 2 byte i avsnitt 6–7.
3. **Behåll de 39 flaggorna** i varje enhet oförändrade (default 1).
4. **Drum key rel 2** ska vara 0 (värde ≠ 0 tystar keyn).
5. **Bygg om poolen** när antalet parter eller en motor ändras: blockstorlekar, länkmarkörer (Part Common rel 5763/5764), P på 6695 och avslutande `00`. Ett ESP-state behöver dessutom 4-byteutfyllnaden och `00 00 00 00 01 00 00 00`.
6. ESP synkar inte om sina parametervärden efter `load_state`: parametertexterna behåller värdena från pluginstarten. Verifiera ett injicerat state via de bytes ESP sparar tillbaka, ljudet eller avkodning, inte via ESP:s parameterlista.

## 11. Ej verifierat / öppna punkter

- Effektblock (avsnitt 4.1): de två byten på block +2; parameterordningen för effekttyper som inte är listade, däribland övriga Multi Band Comp-parametrar.
- Common abs 66: 16 när ESP-gränssnittet visar Common-redigering, 0 när det visar Part-redigering; troligen gränssnittstillstånd, betydelsen inte bekräftad.
- Part-arpeggiofält som ännu inte är uppmätta: Arp Part Switch, Sync Quantize, Arp Group, Change Timing, Start Quantize, Random SFX Switch, Key On Ctrl, Arp Note/Velocity Limit (troligen rel 398/400 och 402/404, värdena 0/127 och 1/127 i Init); den fullständiga tabellen arp-namn ↔ arp-index.
- Motion Sequencer (avsnitt 5.1): Pulse A/B-typ, betydelsen av stegflaggans bit 1, Lane Switch för lane 2–4 och de övriga sekvensbyten.
- Control Assign (avsnitt 5.2): de fullständiga Source- och Destination-listorna, User-kurvbanken, Destination 2 och byten på +2, +4, +7/+8, +10, +12, +14, +16, +19 … +21.
- Scener (avsnitt 5.3): övriga byte i Common- och Part-scenblocken (mixing, AEG, Motion Seq select, super knob-värden).
- Super Knob (avsnitt 4.2): Mid Position-växeln och stegdata för Super Knob Motion Sequencer.
- Performance Common-kodningar märkta *linjär (2 punkter)*.
- AWM2-element- och Drum-key-fält med status **S** (kräver sustainpedal, controllers eller flera samtidiga toner).
- Part 9–16: strukturellt verifierade; ESP exponerar parametrar bara för P1–P8.
