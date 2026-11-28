# SysEx Forge — Teknisk referens / Master Byte Map

**Omfattning:** Yamaha Soundmondo/WebMIDI SysEx → normalized bridge → MODX M / MONTAGE M Y2L  
**Primärt verifieringsmål:** MODX M / MODX M ESP  

> Detta dokument är den kompakta **parameter-för-parameter recovery-kartan**. Den dokumenterar både Soundmondo/WebMIDI source-koordinater och Y2L target-koordinater där projektet har explicit evidens. Ett streck (`—`) betyder att recovery-underlaget inte stöder en exakt koordinat; den får inte gissas.

## Koordinatsystem

- **Soundmondo source**: Yamaha bulk block address plus byte offset inside that block, e.g. `3p 00 00 00 +0x0C`.
- **Y2L blob**: offset inside the DPFM Performance blob.
- **Part rel**: offset i Part Common; Part N börjar på blob `6701 + (N-1)*5765`.
- **Engine rel** (avsnitt 6): offset från motorblockets start + 6 (= ESP-rel + 1).
- **ESP-rel** (avsnitt 7–9): offset från motorblockets start + 5, som i `docs/ESP_ENGINE_REFERENCE_sv.md`.
- **Element/Operator/Key rel**: offset relative to a repeated engine record; base + stride formulas are shown.
- **File abs**: evidence-only coordinate for one exact test container. Never hard-code it in production.

## Evidensregel

`ESP_VERIFIED` > controlled binary verification > Yamaha-documented source > current mapped implementation > inferred.  
**Fail closed:** absence of a coordinate is not permission to invent one.


## 1. Cross-generation normaliserad Performance/Part-map

| Scope | Field | Legacy Soundmondo | M-generation Soundmondo | Status |
| --- | --- | --- | --- | --- |
| Performance | arp_master_on | `30 47 00 +0x03` / 1B / `bool` | `06 00 01 00 +0x09` / 1B / `bool` | Parser normalized map |
| Performance | main_category | — | `06 00 02 00 +0x00` / 2B / `u14` | Parser normalized map |
| Performance | motion_seq_master_on | `30 48 00 +0x00` / 1B / `bool` | `06 00 01 00 +0x0A` / 1B / `bool` | Parser normalized map |
| Performance | name | `30 40 00 +0x00` / 20B / `ascii` | `06 00 00 00 +0x00` / 20B / `ascii` | Parser normalized map |
| Performance | pan | `30 40 00 +0x1F` / 1B / `pan_l63_r63` | `06 00 02 00 +0x08` / 2B / `pan_u14_l63_r63` | Parser normalized map |
| Performance | sub_category | — | `06 00 02 00 +0x02` / 2B / `u14` | Parser normalized map |
| Performance | tempo | `30 40 00 +0x2C` / 2B / `u14` | `06 00 02 00 +0x1E` / 2B / `u14` | Parser normalized map |
| Performance | volume | `30 40 00 +0x38` / 1B / `u7` | `06 00 02 00 +0x06` / 2B / `u14` | Parser normalized map |
| Part | enabled | `31 0p 00 +0x16` / 1B / `bool` | `1p 00 01 00 +0x00` / 1B / `bool` | Parser normalized map |
| Part | keyboard_control | `31 0p 00 +0x17` / 1B / `bool` | `1p 00 01 00 +0x02` / 1B / `bool` | Parser normalized map |
| Part | main_category | `31 0p 00 +0x14` / 1B / `u7` | `1p 00 02 00 +0x00` / 2B / `u14` | Parser normalized map |
| Part | mode | — | `1p 00 01 00 +0x01` / 1B / `part_mode` | Parser normalized map |
| Part | mute | `31 0p 00 +0x18` / 1B / `bool` | `1p 00 01 00 +0x03` / 1B / `bool` | Parser normalized map |
| Part | name | `31 0p 00 +0x00` / 20B / `ascii` | `1p 00 00 00 +0x00` / 20B / `ascii` | Parser normalized map |
| Part | note_high | `31 0p 00 +0x1F` / 1B / `note` | `1p 00 02 00 +0x0A` / 2B / `note_u14` | Parser normalized map |
| Part | note_low | `31 0p 00 +0x1E` / 1B / `note` | `1p 00 02 00 +0x08` / 2B / `note_u14` | Parser normalized map |
| Part | pan | `31 0p 00 +0x25` / 1B / `pan_l63_r63` | `1p 00 02 00 +0x12` / 2B / `pan_u14_l63_r63` | Parser normalized map |
| Part | sub_category | `31 0p 00 +0x15` / 1B / `u7` | `1p 00 02 00 +0x02` / 2B / `u14` | Parser normalized map |
| Part | velocity_high | `31 0p 00 +0x1D` / 1B / `u7` | `1p 00 02 00 +0x06` / 2B / `u14` | Parser normalized map |
| Part | velocity_low | `31 0p 00 +0x1C` / 1B / `u7` | `1p 00 02 00 +0x04` / 2B / `u14` | Parser normalized map |
| Part | volume | `31 0p 00 +0x24` / 1B / `u7` | `1p 00 02 00 +0x10` / 2B / `u14` | Parser normalized map |

---

## 2. Ytterligare explicita Soundmondo/WebMIDI source-offsets

Detta är source-koordinater som explicit avkodas av aktuell parser/recovery. De är inte konstruerade från target-offsets.

| Area | Parameter | Source coordinate | Generation | Encoding |
| --- | --- | --- | --- | --- |
| AWM2 Element | Enable | `41 ep 00 +0x00` | legacy | 1B bool |
| AWM2 Element | Wave bank | `41 ep 00 +0x01` | legacy | 1B u7 |
| AWM2 Element | Element group | `41 ep 00 +0x02` | legacy | 1B u7 |
| AWM2 Element | Wave number | `41 ep 00 +0x03` | legacy | 2B u14 |
| AWM2 Element | Pan | `41 ep 00 +0x08` | legacy | 1B pan |
| AWM2 Element | Random Pan | `41 ep 00 +0x09` | legacy | 1B u7 |
| AWM2 Element | Alternate Pan | `41 ep 00 +0x0A` | legacy | 1B center64 |
| AWM2 Element | Scaling Pan | `41 ep 00 +0x0B` | legacy | 1B center64 |
| AWM2 Element | XA Control | `41 ep 00 +0x0C` | legacy | 1B enum |
| AWM2 Element | Note Low | `41 ep 00 +0x0D` | legacy | 1B note |
| AWM2 Element | Note High | `41 ep 00 +0x0E` | legacy | 1B note |
| AWM2 Element | Velocity Low | `41 ep 00 +0x0F` | legacy | 1B u7 |
| AWM2 Element | Velocity High | `41 ep 00 +0x10` | legacy | 1B u7 |
| AWM2 Element | Velocity XFade | `41 ep 00 +0x11` | legacy | 1B u7 |
| AWM2 Element | Connection | `41 ep 00 +0x17` | legacy | 1B enum |
| AWM2 Element | Level | `41 ep 00 +0x28` | legacy | 1B u7 |
| AWM2 Element | Coarse Tune | `41 ep 00 +0x49` | legacy | 1B center64 |
| AWM2 Element | Fine Tune | `41 ep 00 +0x4A` | legacy | 1B center64 |
| AWM2 Filter | Filter Type | `42 ep 00 +0x00` | legacy | 1B enum |
| AWM2 Filter | Cutoff | `42 ep 00 +0x01` | legacy | 2B u14 |
| AWM2 Filter | Resonance | `42 ep 00 +0x05` | legacy | 1B u7 |
| AWM2 Filter | HPF Cutoff | `42 ep 00 +0x07` | legacy | 2B u14 |
| AWM2 Filter | FEG Depth | `42 ep 00 +0x1D` | legacy | 1B center64 |
| AWM2 LFO | Wave | `42 ep 00 +0x3A` | legacy | 1B enum |
| AWM2 LFO | Speed | `42 ep 00 +0x3D` | legacy | 1B u7 |
| AWM2 LFO | Amplitude Depth | `42 ep 00 +0x3E` | legacy | 1B u7 |
| AWM2 LFO | Pitch Depth | `42 ep 00 +0x3F` | legacy | 1B u7 |
| AWM2 LFO | Filter Depth | `42 ep 00 +0x40` | legacy | 1B u7 |
| AWM2 Element | Level | `2p 02 ee 00 +0x00` | M-gen | 2B u14 |
| AWM2 Element | Coarse Tune | `2p 03 ee 00 +0x00` | M-gen | 2B center64 |
| AWM2 Element | Fine Tune | `2p 03 ee 00 +0x02` | M-gen | 2B center64 |
| AN-X Oscillator | Wave | `4p 02 0o 00 +0x00` | M-gen | 2B u14 enum |
| AN-X Oscillator | Octave | `4p 02 0o 00 +0x02` | M-gen | 2B u14 enum |
| AN-X Oscillator | Pitch raw | `4p 02 0o 00 +0x04` | M-gen | 2B u14 |
| AN-X Oscillator | Out Level | `4p 02 0o 00 +0x30` | M-gen | 2B u14 |
| Insertion A | Sidechain source | `31 2p 00 +0x43` | legacy | 1B raw source code |
| Insertion B | Sidechain source | `31 3p 00 +0x43` | legacy | 1B raw source code |
| Insertion A | Sidechain source | `1p 00 03 00 +0x3A` | M-gen | 2B u14 |
| Insertion B | Sidechain source | `1p 00 03 00 +0x3C` | M-gen | 2B u14 |
| Insertion Routing | Connection | `31 0p 00 +0x3B` | legacy | 1B enum |
| Insertion Routing | Connection | `1p 00 03 00 +0x14` | M-gen | 2B u14 enum |
| Arpeggio | Slot 1 number | `31 6p 00 +0x45` | legacy | 2B u14 |
| Arpeggio | Slot 1 number | `1p 00 06 00 +0x44` | M-gen | 2B u14 |
| Arpeggio | Slot 1 extra bank | `1p 00 06 00 +0x54` | M-gen | 2B u14 |
| Arpeggio | Slot 2 number | `31 6p 00 +0x48` | legacy | 2B u14 |
| Arpeggio | Slot 2 number | `1p 00 06 00 +0x46` | M-gen | 2B u14 |
| Arpeggio | Slot 2 extra bank | `1p 00 06 00 +0x56` | M-gen | 2B u14 |
| Arpeggio | Slot 3 number | `31 6p 00 +0x4B` | legacy | 2B u14 |
| Arpeggio | Slot 3 number | `1p 00 06 00 +0x48` | M-gen | 2B u14 |
| Arpeggio | Slot 3 extra bank | `1p 00 06 00 +0x58` | M-gen | 2B u14 |
| Arpeggio | Slot 4 number | `31 6p 00 +0x4E` | legacy | 2B u14 |
| Arpeggio | Slot 4 number | `1p 00 06 00 +0x4A` | M-gen | 2B u14 |
| Arpeggio | Slot 4 extra bank | `1p 00 06 00 +0x5A` | M-gen | 2B u14 |
| Arpeggio | Slot 5 number | `31 6p 00 +0x51` | legacy | 2B u14 |
| Arpeggio | Slot 5 number | `1p 00 06 00 +0x4C` | M-gen | 2B u14 |
| Arpeggio | Slot 5 extra bank | `1p 00 06 00 +0x5C` | M-gen | 2B u14 |
| Arpeggio | Slot 6 number | `31 6p 00 +0x54` | legacy | 2B u14 |
| Arpeggio | Slot 6 number | `1p 00 06 00 +0x4E` | M-gen | 2B u14 |
| Arpeggio | Slot 6 extra bank | `1p 00 06 00 +0x5E` | M-gen | 2B u14 |
| Arpeggio | Slot 7 number | `31 6p 00 +0x57` | legacy | 2B u14 |
| Arpeggio | Slot 7 number | `1p 00 06 00 +0x50` | M-gen | 2B u14 |
| Arpeggio | Slot 7 extra bank | `1p 00 06 00 +0x60` | M-gen | 2B u14 |
| Arpeggio | Slot 8 number | `31 6p 00 +0x5A` | legacy | 2B u14 |
| Arpeggio | Slot 8 number | `1p 00 06 00 +0x52` | M-gen | 2B u14 |
| Arpeggio | Slot 8 extra bank | `1p 00 06 00 +0x62` | M-gen | 2B u14 |

---

## 3. Control Assign target-record

Array base in the clean single-Performance evidence blob: **8220 (`0x201C`)**, stride **22**, **32 active records demonstrated**. File absolute `0x22CB` applies only to that exact evidence file.

| Field | Record rel | Y2L target | Encoding/value | Status |
| --- | --- | --- | --- | --- |
| Enable | +1 | `8220 + n*22 +1` | boolean | verified clean tests |
| Source | +3 | `8220 + n*22 +3` | MW=1; Aftertouch=2; FootCtrl1=3 | ESP_VERIFIED |
| Destination | +5 | `8220 + n*22 +5` | Rev Send=50; Pitch=54; Volume=55 | ESP_VERIFIED |
| Unknown/reserved | +7 | `8220 + n*22 +7` | no UI meaning assigned | UNKNOWN/RESERVED |
| CURVE TYPE | +9 | `8220 + n*22 +9` | Standard=0; Bell=3; FM=5; Square=11; Harmonics=18 | ESP_VERIFIED |
| Param1 | +11 | `8220 + n*22 +11` | raw | mapped field |
| Param2 | +13 | `8220 + n*22 +13` | raw | mapped field |
| Polarity | +15 | `8220 + n*22 +15` | UNI=0; BI=1 | ESP_VERIFIED |
| Depth | +17 | `8220 + n*22 +17` | raw = UI + 128; +55→183; -55→73 | ESP_VERIFIED |

---

## 4. Insertion sidechain target

| Parameter | Part-relative | Blob evidence | File evidence | Verified values | Status |
| --- | --- | --- | --- | --- | --- |
| Insertion A Side Chain Source | Part rel `+270` | test blob rel `6971` | file abs `0x1DEA` | 127=Off; 0=Part1; 1=Part2 | ESP_VERIFIED |
| Insertion B Side Chain Source | Part rel `+272` | test blob rel `6973` | file abs `0x1DEC` | 127=Off; 0=Part1; 1=Part2 | ESP_VERIFIED |

Övriga råa sidechain-koder måste bevaras tills de klassificerats; anta inte att varje kod är ett Part-nummer.

---

## 5. AWM2 modern Y2L Element-map

Element n:s data = AWM2-blockets start + 9 + (n-1)*313; för part 1 i en enparts-performance `E(n) = 12469 + (n-1)*313`. Delblock 2–5 innehåller u16 LE-fält (offset = låg byte; skriv hög byte som 0 utom för waveform, cutoff och HPF). Status: `ESP_VERIFIED` = hörbar effekt uppmätt i ESP, `ESP_RANGE` = intervall bekräftat av ESP, `ESP_OFFSET` = offset känd utan hörbar bekräftelse. Källa: `docs/ESP_ENGINE_REFERENCE_sv.md` §8.

| Parameter | Target-formel | E1-koordinat | Kodning / intervall | Status |
| --- | --- | --- | --- | --- |
| element_switch | `E(n) = 12469 + (n-1)*313 + 0` | E1 `12469` / rel `+0` | 0/1 | ESP_VERIFIED |
| key_on_delay_tempo_sync | `E(n) = 12469 + (n-1)*313 + 1` | E1 `12470` / rel `+1` | 0/1 | ESP_VERIFIED |
| half_damper_switch | `E(n) = 12469 + (n-1)*313 + 2` | E1 `12471` / rel `+2` | 0/1 | ESP_OFFSET |
| extended_lfo_switch | `E(n) = 12469 + (n-1)*313 + 6` | E1 `12475` / rel `+6` | 0/1 | ESP_OFFSET |
| element_group | `E(n) = 12469 + (n-1)*313 + 49` | E1 `12518` / rel `+49` | 0–7 | ESP_RANGE |
| waveform_number | `E(n) = 12469 + (n-1)*313 + 51` | E1 `12520` / rel `+51` | u16, high byte 0–29 | ESP_VERIFIED |
| pan | `E(n) = 12469 + (n-1)*313 + 59` | E1 `12528` / rel `+59` | raw = v + 64 | ESP_VERIFIED |
| random_pan | `E(n) = 12469 + (n-1)*313 + 61` | E1 `12530` / rel `+61` | 0–127 | ESP_OFFSET |
| alternate_pan | `E(n) = 12469 + (n-1)*313 + 63` | E1 `12532` / rel `+63` | raw = v + 64 | ESP_VERIFIED |
| scaling_pan | `E(n) = 12469 + (n-1)*313 + 65` | E1 `12534` / rel `+65` | raw = v + 64 | ESP_VERIFIED |
| xa_control | `E(n) = 12469 + (n-1)*313 + 67` | E1 `12536` / rel `+67` | 0–7 | ESP_VERIFIED |
| note_limit_low | `E(n) = 12469 + (n-1)*313 + 69` | E1 `12538` / rel `+69` | note 0–127 | ESP_VERIFIED |
| note_limit_high | `E(n) = 12469 + (n-1)*313 + 71` | E1 `12540` / rel `+71` | note 0–127 | ESP_VERIFIED |
| velocity_limit_low | `E(n) = 12469 + (n-1)*313 + 73` | E1 `12542` / rel `+73` | 1–127 | ESP_VERIFIED |
| velocity_limit_high | `E(n) = 12469 + (n-1)*313 + 75` | E1 `12544` / rel `+75` | 1–127 | ESP_VERIFIED |
| velocity_cross_fade | `E(n) = 12469 + (n-1)*313 + 77` | E1 `12546` / rel `+77` | 0–127 | ESP_OFFSET |
| key_on_delay_time_length | `E(n) = 12469 + (n-1)*313 + 79` | E1 `12548` / rel `+79` | 0–127 | ESP_VERIFIED |
| element_connect | `E(n) = 12469 + (n-1)*313 + 81` | E1 `12550` / rel `+81` | 0 Thru, 1 InsA, 2 InsB | ESP_RANGE |
| key_on_delay_note_length | `E(n) = 12469 + (n-1)*313 + 85` | E1 `12554` / rel `+85` | 5–21 | ESP_RANGE |
| element_level | `E(n) = 12469 + (n-1)*313 + 91` | E1 `12560` / rel `+91` | 0–127 | ESP_VERIFIED |
| level_velocity_sensitivity | `E(n) = 12469 + (n-1)*313 + 93` | E1 `12562` / rel `+93` | raw = v + 64 | ESP_VERIFIED |
| aeg_offset | `E(n) = 12469 + (n-1)*313 + 95` | E1 `12564` / rel `+95` |  | ESP_OFFSET |
| level_velocity_curve | `E(n) = 12469 + (n-1)*313 + 97` | E1 `12566` / rel `+97` | 0–4 | ESP_RANGE |
| aeg_attack_time | `E(n) = 12469 + (n-1)*313 + 99` | E1 `12568` / rel `+99` | 0–127 | ESP_VERIFIED |
| aeg_decay_1_time | `E(n) = 12469 + (n-1)*313 + 101` | E1 `12570` / rel `+101` | 0–127 | ESP_VERIFIED |
| aeg_decay_2_time | `E(n) = 12469 + (n-1)*313 + 103` | E1 `12572` / rel `+103` | 0–127 | ESP_VERIFIED |
| aeg_half_damper_time | `E(n) = 12469 + (n-1)*313 + 105` | E1 `12574` / rel `+105` | 0–127 | ESP_OFFSET |
| aeg_release_time | `E(n) = 12469 + (n-1)*313 + 107` | E1 `12576` / rel `+107` | 0–127 | ESP_VERIFIED |
| aeg_initial_level | `E(n) = 12469 + (n-1)*313 + 109` | E1 `12578` / rel `+109` | 0–127 | ESP_VERIFIED |
| aeg_attack_level | `E(n) = 12469 + (n-1)*313 + 111` | E1 `12580` / rel `+111` | 0–127 | ESP_VERIFIED |
| aeg_decay_1_level | `E(n) = 12469 + (n-1)*313 + 113` | E1 `12582` / rel `+113` | 0–127 | ESP_VERIFIED |
| aeg_decay_2_level | `E(n) = 12469 + (n-1)*313 + 115` | E1 `12584` / rel `+115` | 0–127 | ESP_VERIFIED |
| aeg_time_velocity_segment | `E(n) = 12469 + (n-1)*313 + 117` | E1 `12586` / rel `+117` | 0–4 | ESP_RANGE |
| aeg_time_velocity_sensitivity | `E(n) = 12469 + (n-1)*313 + 119` | E1 `12588` / rel `+119` | raw = v + 64 | ESP_VERIFIED |
| aeg_time_key_follow | `E(n) = 12469 + (n-1)*313 + 121` | E1 `12590` / rel `+121` | raw = v + 64 | ESP_VERIFIED |
| amp_scaling_center_key | `E(n) = 12469 + (n-1)*313 + 123` | E1 `12592` / rel `+123` | note | ESP_OFFSET |
| amp_scaling_break_point_1 | `E(n) = 12469 + (n-1)*313 + 125` | E1 `12594` / rel `+125` | note | ESP_OFFSET |
| amp_scaling_break_point_2 | `E(n) = 12469 + (n-1)*313 + 127` | E1 `12596` / rel `+127` | note | ESP_VERIFIED |
| amp_scaling_break_point_3 | `E(n) = 12469 + (n-1)*313 + 129` | E1 `12598` / rel `+129` | note | ESP_OFFSET |
| amp_scaling_break_point_4 | `E(n) = 12469 + (n-1)*313 + 131` | E1 `12600` / rel `+131` | note | ESP_OFFSET |
| amp_scaling_offset_1 | `E(n) = 12469 + (n-1)*313 + 133` | E1 `12602` / rel `+133` | raw = v + 128 | ESP_OFFSET |
| amp_scaling_offset_2 | `E(n) = 12469 + (n-1)*313 + 135` | E1 `12604` / rel `+135` | raw = v + 128 | ESP_OFFSET |
| amp_scaling_offset_3 | `E(n) = 12469 + (n-1)*313 + 137` | E1 `12606` / rel `+137` | raw = v + 128 | ESP_VERIFIED |
| amp_scaling_offset_4 | `E(n) = 12469 + (n-1)*313 + 139` | E1 `12608` / rel `+139` | raw = v + 128 | ESP_VERIFIED |
| level_key_follow | `E(n) = 12469 + (n-1)*313 + 141` | E1 `12610` / rel `+141` | raw = v + 64 | ESP_VERIFIED |
| aeg_release_adjustment | `E(n) = 12469 + (n-1)*313 + 143` | E1 `12612` / rel `+143` | raw = v + 64 | ESP_OFFSET |
| coarse_tune | `E(n) = 12469 + (n-1)*313 + 149` | E1 `12618` / rel `+149` | raw = v + 64, 16–112 (±48) | ESP_VERIFIED |
| fine_tune | `E(n) = 12469 + (n-1)*313 + 151` | E1 `12620` / rel `+151` | raw = v + 64 | ESP_VERIFIED |
| pitch_velocity_sensitivity | `E(n) = 12469 + (n-1)*313 + 153` | E1 `12622` / rel `+153` | raw = v + 64 | ESP_VERIFIED |
| random_pitch_depth | `E(n) = 12469 + (n-1)*313 + 155` | E1 `12624` / rel `+155` | 0–127 | ESP_VERIFIED |
| pitch_key_follow | `E(n) = 12469 + (n-1)*313 + 157` | E1 `12626` / rel `+157` | raw 64 = 0 % | ESP_VERIFIED |
| pitch_key_follow_center_key | `E(n) = 12469 + (n-1)*313 + 159` | E1 `12628` / rel `+159` | note | ESP_OFFSET |
| fine_scaling_sensitivity | `E(n) = 12469 + (n-1)*313 + 161` | E1 `12630` / rel `+161` | raw = v + 64 | ESP_OFFSET |
| peg_hold_time | `E(n) = 12469 + (n-1)*313 + 163` | E1 `12632` / rel `+163` | 0–127 | ESP_VERIFIED |
| peg_attack_time | `E(n) = 12469 + (n-1)*313 + 165` | E1 `12634` / rel `+165` | 0–127 | ESP_VERIFIED |
| peg_decay_1_time | `E(n) = 12469 + (n-1)*313 + 167` | E1 `12636` / rel `+167` | 0–127 | ESP_VERIFIED |
| peg_decay_2_time | `E(n) = 12469 + (n-1)*313 + 169` | E1 `12638` / rel `+169` | 0–127 | ESP_VERIFIED |
| peg_release_time | `E(n) = 12469 + (n-1)*313 + 171` | E1 `12640` / rel `+171` | 0–127 | ESP_OFFSET |
| peg_hold_level | `E(n) = 12469 + (n-1)*313 + 173` | E1 `12642` / rel `+173` | raw = v + 128 | ESP_OFFSET |
| peg_attack_level | `E(n) = 12469 + (n-1)*313 + 175` | E1 `12644` / rel `+175` | raw = v + 128 | ESP_VERIFIED |
| peg_decay_1_level | `E(n) = 12469 + (n-1)*313 + 177` | E1 `12646` / rel `+177` | raw = v + 128 | ESP_VERIFIED |
| peg_decay_2_level | `E(n) = 12469 + (n-1)*313 + 179` | E1 `12648` / rel `+179` | raw = v + 128 | ESP_VERIFIED |
| peg_release_level | `E(n) = 12469 + (n-1)*313 + 181` | E1 `12650` / rel `+181` | raw = v + 128 | ESP_OFFSET |
| peg_depth | `E(n) = 12469 + (n-1)*313 + 183` | E1 `12652` / rel `+183` | raw = v + 64 | ESP_VERIFIED |
| peg_time_velocity_segment | `E(n) = 12469 + (n-1)*313 + 185` | E1 `12654` / rel `+185` | 0–4 | ESP_RANGE |
| peg_time_velocity_sensitivity | `E(n) = 12469 + (n-1)*313 + 187` | E1 `12656` / rel `+187` | raw = v + 64 | ESP_VERIFIED |
| peg_depth_velocity_sensitivity | `E(n) = 12469 + (n-1)*313 + 189` | E1 `12658` / rel `+189` | raw = v + 64 | ESP_VERIFIED |
| peg_depth_velocity_curve | `E(n) = 12469 + (n-1)*313 + 191` | E1 `12660` / rel `+191` | 0–4 | ESP_VERIFIED |
| peg_time_key_follow | `E(n) = 12469 + (n-1)*313 + 193` | E1 `12662` / rel `+193` | raw = v + 64 | ESP_VERIFIED |
| unnamed_field | `E(n) = 12469 + (n-1)*313 + 195` | E1 `12664` / rel `+195` | ESP saves ≥ 124 | ESP_OFFSET |
| filter_type | `E(n) = 12469 + (n-1)*313 + 201` | E1 `12670` / rel `+201` | enum as FM-X Filter Type (0 LPF24D … 21 Thru) | ESP_VERIFIED |
| filter_cutoff | `E(n) = 12469 + (n-1)*313 + 203` | E1 `12672` / rel `+203` | u16 0–1023 (high byte 0–3) | ESP_VERIFIED |
| filter_cutoff_velocity_sensitivity | `E(n) = 12469 + (n-1)*313 + 205` | E1 `12674` / rel `+205` | raw = v + 64 | ESP_VERIFIED |
| filter_resonance | `E(n) = 12469 + (n-1)*313 + 207` | E1 `12676` / rel `+207` | 0–127 | ESP_VERIFIED |
| filter_resonance_velocity_sensitivity | `E(n) = 12469 + (n-1)*313 + 209` | E1 `12678` / rel `+209` | raw = v + 64 | ESP_VERIFIED |
| hpf_cutoff | `E(n) = 12469 + (n-1)*313 + 211` | E1 `12680` / rel `+211` | u16 0–1023 (high byte 0–3) | ESP_VERIFIED |
| filter_distance | `E(n) = 12469 + (n-1)*313 + 213` | E1 `12682` / rel `+213` | raw = v + 128 | ESP_OFFSET |
| filter_gain | `E(n) = 12469 + (n-1)*313 + 215` | E1 `12684` / rel `+215` | u16, 0.375 dB/step, 230 ≈ 0 dB | ESP_VERIFIED |
| feg_hold_time | `E(n) = 12469 + (n-1)*313 + 217` | E1 `12686` / rel `+217` | 0–127 | ESP_VERIFIED |
| feg_attack_time | `E(n) = 12469 + (n-1)*313 + 219` | E1 `12688` / rel `+219` | 0–127 | ESP_VERIFIED |
| feg_decay_1_time | `E(n) = 12469 + (n-1)*313 + 221` | E1 `12690` / rel `+221` | 0–127 | ESP_OFFSET |
| feg_decay_2_time | `E(n) = 12469 + (n-1)*313 + 223` | E1 `12692` / rel `+223` | 0–127 | ESP_VERIFIED |
| feg_release_time | `E(n) = 12469 + (n-1)*313 + 225` | E1 `12694` / rel `+225` | 0–127 | ESP_OFFSET |
| feg_hold_level | `E(n) = 12469 + (n-1)*313 + 227` | E1 `12696` / rel `+227` | raw = v + 128 | ESP_OFFSET |
| feg_attack_level | `E(n) = 12469 + (n-1)*313 + 229` | E1 `12698` / rel `+229` | raw = v + 128 | ESP_VERIFIED |
| feg_decay_1_level | `E(n) = 12469 + (n-1)*313 + 231` | E1 `12700` / rel `+231` | raw = v + 128 | ESP_VERIFIED |
| feg_decay_2_level | `E(n) = 12469 + (n-1)*313 + 233` | E1 `12702` / rel `+233` | raw = v + 128 | ESP_VERIFIED |
| feg_release_level | `E(n) = 12469 + (n-1)*313 + 235` | E1 `12704` / rel `+235` | raw = v + 128 | ESP_OFFSET |
| feg_depth | `E(n) = 12469 + (n-1)*313 + 237` | E1 `12706` / rel `+237` | raw = v + 64 | ESP_VERIFIED |
| feg_time_velocity_segment | `E(n) = 12469 + (n-1)*313 + 239` | E1 `12708` / rel `+239` | 0–4 | ESP_RANGE |
| feg_time_velocity_sensitivity | `E(n) = 12469 + (n-1)*313 + 241` | E1 `12710` / rel `+241` | raw = v + 64 | ESP_VERIFIED |
| feg_depth_velocity_sensitivity | `E(n) = 12469 + (n-1)*313 + 243` | E1 `12712` / rel `+243` | raw = v + 64 | ESP_VERIFIED |
| feg_depth_velocity_curve | `E(n) = 12469 + (n-1)*313 + 245` | E1 `12714` / rel `+245` | 0–4 | ESP_RANGE |
| feg_time_key_follow | `E(n) = 12469 + (n-1)*313 + 247` | E1 `12716` / rel `+247` | raw = v + 64 | ESP_VERIFIED |
| filter_scaling_center_key | `E(n) = 12469 + (n-1)*313 + 249` | E1 `12718` / rel `+249` | note | ESP_OFFSET |
| filter_scaling_break_point_1 | `E(n) = 12469 + (n-1)*313 + 251` | E1 `12720` / rel `+251` | note | ESP_OFFSET |
| filter_scaling_break_point_2 | `E(n) = 12469 + (n-1)*313 + 253` | E1 `12722` / rel `+253` | note | ESP_VERIFIED |
| filter_scaling_break_point_3 | `E(n) = 12469 + (n-1)*313 + 255` | E1 `12724` / rel `+255` | note | ESP_OFFSET |
| filter_scaling_break_point_4 | `E(n) = 12469 + (n-1)*313 + 257` | E1 `12726` / rel `+257` | note | ESP_OFFSET |
| filter_scaling_cutoff_offset_1 | `E(n) = 12469 + (n-1)*313 + 259` | E1 `12728` / rel `+259` | raw = v + 128 | ESP_OFFSET |
| filter_scaling_cutoff_offset_2 | `E(n) = 12469 + (n-1)*313 + 261` | E1 `12730` / rel `+261` | raw = v + 128 | ESP_OFFSET |
| filter_scaling_cutoff_offset_3 | `E(n) = 12469 + (n-1)*313 + 263` | E1 `12732` / rel `+263` | raw = v + 128 | ESP_VERIFIED |
| filter_scaling_cutoff_offset_4 | `E(n) = 12469 + (n-1)*313 + 265` | E1 `12734` / rel `+265` | raw = v + 128 | ESP_VERIFIED |
| filter_cutoff_key_follow | `E(n) = 12469 + (n-1)*313 + 267` | E1 `12736` / rel `+267` |  | ESP_VERIFIED |
| hpf_cutoff_key_follow | `E(n) = 12469 + (n-1)*313 + 269` | E1 `12738` / rel `+269` | raw = v + 64 | ESP_VERIFIED |
| element_eq_type | `E(n) = 12469 + (n-1)*313 + 271` | E1 `12740` / rel `+271` | 0–5 | ESP_VERIFIED |
| element_eq_q | `E(n) = 12469 + (n-1)*313 + 273` | E1 `12742` / rel `+273` | 0–31 | ESP_RANGE |
| element_eq_low_frequency | `E(n) = 12469 + (n-1)*313 + 275` | E1 `12744` / rel `+275` |  | ESP_VERIFIED |
| element_eq_low_gain | `E(n) = 12469 + (n-1)*313 + 277` | E1 `12746` / rel `+277` | 32–96 (±12 dB, 2.667 raw/dB) | ESP_VERIFIED |
| element_eq_high_frequency | `E(n) = 12469 + (n-1)*313 + 279` | E1 `12748` / rel `+279` | 131–241 | ESP_VERIFIED |
| element_eq_high_gain | `E(n) = 12469 + (n-1)*313 + 281` | E1 `12750` / rel `+281` | 32–96 (±12 dB, 2.667 raw/dB) | ESP_VERIFIED |
| element_lfo_wave | `E(n) = 12469 + (n-1)*313 + 283` | E1 `12752` / rel `+283` | 0 Saw, 1 Triangle, 2 Square | ESP_VERIFIED |
| element_lfo_key_on_reset | `E(n) = 12469 + (n-1)*313 + 285` | E1 `12754` / rel `+285` | 0/1 | ESP_OFFSET |
| element_lfo_delay | `E(n) = 12469 + (n-1)*313 + 287` | E1 `12756` / rel `+287` | 0–127 | ESP_VERIFIED |
| element_lfo_speed_normal | `E(n) = 12469 + (n-1)*313 + 289` | E1 `12758` / rel `+289` | 0–63 | ESP_OFFSET |
| element_lfo_amp_mod_depth | `E(n) = 12469 + (n-1)*313 + 291` | E1 `12760` / rel `+291` | 0–127 | ESP_VERIFIED |
| element_lfo_pitch_mod_depth | `E(n) = 12469 + (n-1)*313 + 293` | E1 `12762` / rel `+293` | 0–127 | ESP_VERIFIED |
| element_lfo_filter_mod_depth | `E(n) = 12469 + (n-1)*313 + 295` | E1 `12764` / rel `+295` | 0–127 | ESP_VERIFIED |
| element_lfo_fade_in_time | `E(n) = 12469 + (n-1)*313 + 297` | E1 `12766` / rel `+297` | 0–127 | ESP_VERIFIED |
| element_lfo_phase_offset | `E(n) = 12469 + (n-1)*313 + 299` | E1 `12768` / rel `+299` | 0–5 | ESP_RANGE |
| element_lfo_destination_1_depth_ratio | `E(n) = 12469 + (n-1)*313 + 301` | E1 `12770` / rel `+301` | 0–127 | ESP_OFFSET |
| element_lfo_destination_2_depth_ratio | `E(n) = 12469 + (n-1)*313 + 303` | E1 `12772` / rel `+303` | 0–127 | ESP_OFFSET |
| element_lfo_destination_3_depth_ratio | `E(n) = 12469 + (n-1)*313 + 305` | E1 `12774` / rel `+305` | 0–127 | ESP_OFFSET |
| element_lfo_speed_extended | `E(n) = 12469 + (n-1)*313 + 307` | E1 `12776` / rel `+307` | 0–127 | ESP_VERIFIED |

---

## 6. FM-X verifierad source → target-täckning (komplett v1.0.77-matris)

Detta avsnitt innehåller avsiktligt hela recovery coverage-matrisen i stället för en sammanfattning. Den innehåller **153 spårade parameterpunkter**.

| Area | Parameter | Soundmondo source | Y2L destination | Status | Evidence note |
| --- | --- | --- | --- | --- | --- |
| FM-X Part Common prefix | Random Pan Depth | `3p 00 00 00 +0x00` | `FM-X engine -1` | ESP_VERIFIED | v1.0.75 common-prefix geometry; Smart Brass value unchanged; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X Part Common prefix | Alternate Pan Depth | `3p 00 00 00 +0x02` | `FM-X engine +1` | ESP_VERIFIED | v1.0.75 common-prefix geometry; Smart Brass value unchanged; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X Part Common prefix | Scaling Pan Depth | `3p 00 00 00 +0x04` | `FM-X engine +3` | ESP_VERIFIED | v1.0.75 common-prefix geometry; Smart Brass value unchanged; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X Part Common prefix | Key On Delay Time | `3p 00 00 00 +0x06` | `FM-X engine +5` | ESP_VERIFIED | v1.0.75 common-prefix geometry; Smart Brass value unchanged; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X Part Common prefix | Key On Delay Tempo Sync | `3p 00 00 00 +0x08` | `FM-X engine +7` | ESP_VERIFIED | v1.0.75 common-prefix geometry; Smart Brass value unchanged; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X Part Common prefix | Key On Delay Note Length | `3p 00 00 00 +0x0A` | `FM-X engine +9` | ESP_VERIFIED | Source code 11 → Y2L code 14 established from historical FM-X Init default pattern; Parts 9/10 patched in v1.0.75; ESP-verified by Johan on 2026-08-11 in MODX M ESP (v1.0.75/v1.0.76 lineage). |
| FM-X Part PEG | Pitch Velocity Sensitivity | `3p 00 00 00 +0x0C` | `FM-X engine +11` | ESP_VERIFIED | v1.0.57/v1.0.70 lineage |
| FM-X Part PEG | Random Pitch Depth | `3p 00 00 00 +0x0E` | `FM-X engine +13` | ESP_VERIFIED | v1.0.57/v1.0.70 lineage |
| FM-X Part PEG | Pitch Key Follow | `3p 00 00 00 +0x10` | `FM-X engine +15` | ESP_VERIFIED | v1.0.57/v1.0.70 lineage |
| FM-X Part PEG | Pitch Key Follow Center Note | `3p 00 00 00 +0x12` | `FM-X engine +17` | ESP_VERIFIED | v1.0.57/v1.0.70 lineage |
| FM-X Part PEG | PEG Initial Level | `3p 00 00 00 +0x14` | `FM-X engine +19` | ESP_VERIFIED | v1.0.57/v1.0.70 lineage |
| FM-X Part PEG | PEG Attack Level | `3p 00 00 00 +0x16` | `FM-X engine +21` | ESP_VERIFIED | v1.0.57/v1.0.70 lineage |
| FM-X Part PEG | PEG Decay1 Level | `3p 00 00 00 +0x18` | `FM-X engine +23` | ESP_VERIFIED | v1.0.57/v1.0.70 lineage |
| FM-X Part PEG | PEG Decay2 Level | `3p 00 00 00 +0x1A` | `FM-X engine +25` | ESP_VERIFIED | v1.0.57/v1.0.70 lineage |
| FM-X Part PEG | PEG Release Level | `3p 00 00 00 +0x1C` | `FM-X engine +27` | ESP_VERIFIED | v1.0.57/v1.0.70 lineage |
| FM-X Part PEG | PEG Attack Time | `3p 00 00 00 +0x1E` | `FM-X engine +29` | ESP_VERIFIED | v1.0.57/v1.0.70 lineage |
| FM-X Part PEG | PEG Decay1 Time | `3p 00 00 00 +0x20` | `FM-X engine +31` | ESP_VERIFIED | v1.0.57/v1.0.70 lineage |
| FM-X Part PEG | PEG Decay2 Time | `3p 00 00 00 +0x22` | `FM-X engine +33` | ESP_VERIFIED | v1.0.57/v1.0.70 lineage |
| FM-X Part PEG | PEG Release Time | `3p 00 00 00 +0x24` | `FM-X engine +35` | ESP_VERIFIED | v1.0.57/v1.0.70 lineage |
| FM-X Part PEG | PEG Depth Velocity | `3p 00 00 00 +0x26` | `FM-X engine +37` | ESP_VERIFIED | v1.0.57/v1.0.70 lineage |
| FM-X Part PEG | PEG Depth | `3p 00 00 00 +0x28` | `FM-X engine +39` | ESP_VERIFIED | v1.0.57/v1.0.70 lineage |
| FM-X Part PEG | PEG Time Key Follow | `3p 00 00 00 +0x2A` | `FM-X engine +41` | ESP_VERIFIED | v1.0.57/v1.0.70 lineage |
| FM-X Part Common | 2nd LFO Wave | `3p 00 00 00 +0x2C` | `historically mapped` | ESP_VERIFIED | v1.0.57 |
| FM-X Part Common | 2nd LFO Speed Normal | `3p 00 00 00 +0x2E` | `historically mapped` | ESP_VERIFIED | v1.0.57 |
| FM-X Part Common | 2nd LFO Phase | `3p 00 00 00 +0x30` | `historically mapped` | ESP_VERIFIED | v1.0.57 |
| FM-X Part Common | 2nd LFO Delay | `3p 00 00 00 +0x32` | `historically mapped` | ESP_VERIFIED | v1.0.57 |
| FM-X Part Common | 2nd LFO Key On Reset | `3p 00 00 00 +0x34` | `historically mapped` | ESP_VERIFIED | v1.0.57 |
| FM-X Part Common | 2nd LFO Pitch Mod Depth | `3p 00 00 00 +0x36` | `verified matrix` | ESP_VERIFIED | v1.0.64 |
| FM-X Part Common | 2nd LFO Amplitude Mod Depth | `3p 00 00 00 +0x38` | `verified matrix` | ESP_VERIFIED | v1.0.64 |
| FM-X Part Common | 2nd LFO Filter Mod Depth | `3p 00 00 00 +0x3A` | `verified matrix` | ESP_VERIFIED | v1.0.64 |
| FM-X Part Common | Algorithm | `3p 00 00 00 +0x3C` | `engine +59` | ESP_VERIFIED | v1.0.65 |
| FM-X Part Common | Feedback | `3p 00 00 00 +0x3E` | `engine +61` | ESP_VERIFIED | v1.0.65 |
| FM-X Part Common | 2nd LFO Speed Range | `3p 00 00 00 +0x40` | `historically mapped` | ESP_VERIFIED | v1.0.57 |
| FM-X Part Common | 2nd LFO Extended Speed | `3p 00 00 00 +0x42` | `historically mapped` | ESP_VERIFIED | v1.0.57 |
| FM-X Part Common | FM Color Depth | `3p 00 00 00 +0x44` | `engine +79` | ESP_VERIFIED | v1.0.61 |
| FM-X Part Common | FM Color Harmonics | `3p 00 00 00 +0x46` | `engine +81` | ESP_VERIFIED | v1.0.61 |
| FM-X Part Common | FM Color Attack | `3p 00 00 00 +0x48` | `engine +83` | ESP_VERIFIED | v1.0.61 |
| FM-X Part Common | FM Color Decay | `3p 00 00 00 +0x4A` | `engine +85` | ESP_VERIFIED | v1.0.61 |
| FM-X Part Common | FM Color Sustain | `3p 00 00 00 +0x4C` | `engine +87` | ESP_VERIFIED | v1.0.61 |
| FM-X Part Common | FM Color Release | `3p 00 00 00 +0x4E` | `engine +89` | ESP_VERIFIED | v1.0.61 |
| FM-X Part Common | FM Color Texture | `3p 00 00 00 +0x50` | `engine +91` | ESP_VERIFIED | v1.0.61 |
| FM-X Filter/FEG | Filter Type | `3p 00 01 00 +0x00` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | Cutoff | `3p 00 01 00 +0x02` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | Cutoff Velocity | `3p 00 01 00 +0x04` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | Resonance | `3p 00 01 00 +0x06` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | Resonance Velocity | `3p 00 01 00 +0x08` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | HPF Cutoff | `3p 00 01 00 +0x0A` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | Distance | `3p 00 01 00 +0x0C` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | Gain | `3p 00 01 00 +0x0E` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | FEG Hold Time | `3p 00 01 00 +0x10` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | FEG Attack Time | `3p 00 01 00 +0x12` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | FEG Decay1 Time | `3p 00 01 00 +0x14` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | FEG Decay2 Time | `3p 00 01 00 +0x16` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | FEG Release Time | `3p 00 01 00 +0x18` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | FEG Hold Level | `3p 00 01 00 +0x1A` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | FEG Attack Level | `3p 00 01 00 +0x1C` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | FEG Decay1 Level | `3p 00 01 00 +0x1E` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | FEG Decay2 Level | `3p 00 01 00 +0x20` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | FEG Release Level | `3p 00 01 00 +0x22` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | FEG Depth | `3p 00 01 00 +0x24` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | FEG Time Velocity Segment | `3p 00 01 00 +0x26` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | FEG Time Velocity | `3p 00 01 00 +0x28` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | FEG Depth Velocity | `3p 00 01 00 +0x2A` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | FEG Depth Velocity Curve | `3p 00 01 00 +0x2C` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | FEG Time Key Follow | `3p 00 01 00 +0x2E` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | FEG Time Key Center Note | `3p 00 01 00 +0x30` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | Cutoff Key Follow | `3p 00 01 00 +0x32` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | Scaling BP1 | `3p 00 01 00 +0x34` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | Scaling BP2 | `3p 00 01 00 +0x36` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | Scaling BP3 | `3p 00 01 00 +0x38` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | Scaling BP4 | `3p 00 01 00 +0x3A` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | Scaling Offset1 | `3p 00 01 00 +0x3C` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | Scaling Offset2 | `3p 00 01 00 +0x3E` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | Scaling Offset3 | `3p 00 01 00 +0x40` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | Scaling Offset4 | `3p 00 01 00 +0x42` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Filter/FEG | HPF Cutoff Key Follow | `3p 00 01 00 +0x44` | `verified modern re-anchor` | ESP_VERIFIED | v1.0.62/v1.0.63 |
| FM-X Operator | Key On Reset | `3p 02 0o 00 +0x00` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | Frequency Mode | `3p 02 0o 00 +0x02` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | Tune Coarse | `3p 02 0o 00 +0x04` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | Tune Fine | `3p 02 0o 00 +0x06` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | Detune | `3p 02 0o 00 +0x08` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | Pitch Key | `3p 02 0o 00 +0x0A` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | Pitch Velocity | `3p 02 0o 00 +0x0C` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | Spectral Form | `3p 02 0o 00 +0x0E` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | Spectral Skirt | `3p 02 0o 00 +0x10` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | Spectral Resonance | `3p 02 0o 00 +0x12` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | PEG Initial Level | `3p 02 0o 00 +0x14` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | PEG Attack Level | `3p 02 0o 00 +0x16` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | PEG Attack Time | `3p 02 0o 00 +0x18` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | PEG Decay Time | `3p 02 0o 00 +0x1A` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | AEG Attack Level | `3p 02 0o 00 +0x1C` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | AEG Decay1 Level | `3p 02 0o 00 +0x1E` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | AEG Decay2 Level | `3p 02 0o 00 +0x20` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | AEG Release Level | `3p 02 0o 00 +0x22` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | AEG Attack Time | `3p 02 0o 00 +0x24` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | AEG Decay1 Time | `3p 02 0o 00 +0x26` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | AEG Decay2 Time | `3p 02 0o 00 +0x28` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | AEG Release Time | `3p 02 0o 00 +0x2A` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | AEG Hold Time | `3p 02 0o 00 +0x2C` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | AEG Time Key Follow | `3p 02 0o 00 +0x2E` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | Level | `3p 02 0o 00 +0x30` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | Level Scaling Break Point | `3p 02 0o 00 +0x32` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | Level Scaling Low Depth | `3p 02 0o 00 +0x34` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | Level Scaling High Depth | `3p 02 0o 00 +0x36` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | Level Scaling Low Curve | `3p 02 0o 00 +0x38` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | Level Scaling High Curve | `3p 02 0o 00 +0x3A` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | Level Velocity | `3p 02 0o 00 +0x3C` | `operator record verified; stride 123` | ESP_VERIFIED | v1.0.55-v1.0.69 |
| FM-X Operator | 2nd LFO Pitch Mod Depth | `3p 02 0o 00 +0x3E` | `operator matrix` | ESP_VERIFIED | v1.0.64 |
| FM-X Operator | 2nd LFO Amplitude Mod Depth | `3p 02 0o 00 +0x40` | `operator matrix` | ESP_VERIFIED | v1.0.64 |
| FM-X Operator | Pitch Controller Sensitivity | `3p 02 0o 00 +0x42` | `FM-X operator coarse +62` | ESP_VERIFIED | Source UI 0/code 7; historical FM-X Init destination default 0 at coarse+62; v1.0.75 had 127 in Smart Brass, patched 127→0 for all 32 FM-X operators in v1.0.76; ESP-verified by Johan on 2026-08-11 in MODX M ESP (v1.0.75/v1.0.76 lineage). |
| FM-X Operator | Level Controller Sensitivity | `3p 02 0o 00 +0x44` | `FM-X operator coarse +64` | ESP_VERIFIED | Source UI 0/code 7; historical FM-X Init destination default 0 at coarse+64; v1.0.75 had 127 in Smart Brass, patched 127→0 for all 32 FM-X operators in v1.0.76; ESP-verified by Johan on 2026-08-11 in MODX M ESP (v1.0.75/v1.0.76 lineage). |
| FM-X Operator | 1st LFO Dest1 Depth Ratio | `Yamaha documented +0x46; omitted by Soundmondo 1.0.0` | `operator +66` | ESP_VERIFIED | Default 127 written and ESP verified in v1.0.72; default-derived source omission accepted in final ESP-verified lineage. |
| FM-X Operator | 1st LFO Dest2 Depth Ratio | `Yamaha documented +0x48; omitted by Soundmondo 1.0.0` | `operator +68` | ESP_VERIFIED | Default 127 written and ESP verified in v1.0.72; default-derived source omission accepted in final ESP-verified lineage. |
| FM-X Operator | 1st LFO Dest3 Depth Ratio | `Yamaha documented +0x4A; omitted by Soundmondo 1.0.0` | `operator +70` | ESP_VERIFIED | Default 127 written and ESP verified in v1.0.72; default-derived source omission accepted in final ESP-verified lineage. |
| FM-X 1st LFO | Phase | `1p 00 07 00 / 1p 00 01 00` | `historically absolute-mapped` | ESP_VERIFIED | v1.0.59/v1.0.71 |
| FM-X 1st LFO | Wave | `1p 00 07 00 / 1p 00 01 00` | `historically absolute-mapped` | ESP_VERIFIED | v1.0.59/v1.0.71 |
| FM-X 1st LFO | Speed | `1p 00 07 00 / 1p 00 01 00` | `historically absolute-mapped` | ESP_VERIFIED | v1.0.59/v1.0.71 |
| FM-X 1st LFO | Tempo Note | `1p 00 07 00 / 1p 00 01 00` | `historically absolute-mapped` | ESP_VERIFIED | v1.0.59/v1.0.71 |
| FM-X 1st LFO | Delay | `1p 00 07 00 / 1p 00 01 00` | `historically absolute-mapped` | ESP_VERIFIED | v1.0.59/v1.0.71 |
| FM-X 1st LFO | Fade In | `1p 00 07 00 / 1p 00 01 00` | `historically absolute-mapped` | ESP_VERIFIED | v1.0.59/v1.0.71 |
| FM-X 1st LFO | Hold | `1p 00 07 00 / 1p 00 01 00` | `historically absolute-mapped` | ESP_VERIFIED | v1.0.59/v1.0.71 |
| FM-X 1st LFO | Fade Out | `1p 00 07 00 / 1p 00 01 00` | `historically absolute-mapped` | ESP_VERIFIED | v1.0.59/v1.0.71 |
| FM-X 1st LFO | Key On Reset | `1p 00 07 00 / 1p 00 01 00` | `historically absolute-mapped` | ESP_VERIFIED | v1.0.59/v1.0.71 |
| FM-X 1st LFO | Destination1 | `1p 00 07 00 / 1p 00 01 00` | `historically absolute-mapped` | ESP_VERIFIED | v1.0.59/v1.0.71 |
| FM-X 1st LFO | Destination1 Depth | `1p 00 07 00 / 1p 00 01 00` | `historically absolute-mapped` | ESP_VERIFIED | v1.0.59/v1.0.71 |
| FM-X 1st LFO | Destination2 | `1p 00 07 00 / 1p 00 01 00` | `historically absolute-mapped` | ESP_VERIFIED | v1.0.59/v1.0.71 |
| FM-X 1st LFO | Destination2 Depth | `1p 00 07 00 / 1p 00 01 00` | `historically absolute-mapped` | ESP_VERIFIED | v1.0.59/v1.0.71 |
| FM-X 1st LFO | Destination3 | `1p 00 07 00 / 1p 00 01 00` | `historically absolute-mapped` | ESP_VERIFIED | v1.0.59/v1.0.71 |
| FM-X 1st LFO | Destination3 Depth | `1p 00 07 00 / 1p 00 01 00` | `historically absolute-mapped` | ESP_VERIFIED | v1.0.59/v1.0.71 |
| FM-X 1st LFO | Random Speed | `1p 00 07 00 / 1p 00 01 00` | `historically absolute-mapped` | ESP_VERIFIED | v1.0.59/v1.0.71 |
| FM-X 1st LFO | Tempo Sync | `1p 00 07 00 / 1p 00 01 00` | `historically absolute-mapped` | ESP_VERIFIED | v1.0.59/v1.0.71 |
| FM-X 1st LFO | Loop | `1p 00 07 00 / 1p 00 01 00` | `historically absolute-mapped` | ESP_VERIFIED | v1.0.59/v1.0.71 |
| FM-X 1st LFO User | User Cycle | `1p 00 07 00 +0x1E` | `Part1 blob+7229; +5765*(part-1)` | ESP_VERIFIED | Historical Steg 56 Init base confirms contiguous layout/defaults; v1.0.74 checks source vs current Y2L for Parts 1/9/10/11. Y2L unchanged from ESP-verified v1.0.72/73.; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X 1st LFO User | User Slope | `1p 00 07 00 +0x20` | `Part1 blob+7231; +5765*(part-1)` | ESP_VERIFIED | Historical Steg 56 Init base confirms contiguous layout/defaults; v1.0.74 checks source vs current Y2L for Parts 1/9/10/11. Y2L unchanged from ESP-verified v1.0.72/73.; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X 1st LFO User | User Step 1 | `1p 00 07 00 +0x22` | `Part1 blob+7233; +5765*(part-1)` | ESP_VERIFIED | Historical Steg 56 Init base confirms contiguous layout/defaults; v1.0.74 checks source vs current Y2L for Parts 1/9/10/11. Y2L unchanged from ESP-verified v1.0.72/73.; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X 1st LFO User | User Step 2 | `1p 00 07 00 +0x24` | `Part1 blob+7235; +5765*(part-1)` | ESP_VERIFIED | Historical Steg 56 Init base confirms contiguous layout/defaults; v1.0.74 checks source vs current Y2L for Parts 1/9/10/11. Y2L unchanged from ESP-verified v1.0.72/73.; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X 1st LFO User | User Step 3 | `1p 00 07 00 +0x26` | `Part1 blob+7237; +5765*(part-1)` | ESP_VERIFIED | Historical Steg 56 Init base confirms contiguous layout/defaults; v1.0.74 checks source vs current Y2L for Parts 1/9/10/11. Y2L unchanged from ESP-verified v1.0.72/73.; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X 1st LFO User | User Step 4 | `1p 00 07 00 +0x28` | `Part1 blob+7239; +5765*(part-1)` | ESP_VERIFIED | Historical Steg 56 Init base confirms contiguous layout/defaults; v1.0.74 checks source vs current Y2L for Parts 1/9/10/11. Y2L unchanged from ESP-verified v1.0.72/73.; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X 1st LFO User | User Step 5 | `1p 00 07 00 +0x2A` | `Part1 blob+7241; +5765*(part-1)` | ESP_VERIFIED | Historical Steg 56 Init base confirms contiguous layout/defaults; v1.0.74 checks source vs current Y2L for Parts 1/9/10/11. Y2L unchanged from ESP-verified v1.0.72/73.; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X 1st LFO User | User Step 6 | `1p 00 07 00 +0x2C` | `Part1 blob+7243; +5765*(part-1)` | ESP_VERIFIED | Historical Steg 56 Init base confirms contiguous layout/defaults; v1.0.74 checks source vs current Y2L for Parts 1/9/10/11. Y2L unchanged from ESP-verified v1.0.72/73.; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X 1st LFO User | User Step 7 | `1p 00 07 00 +0x2E` | `Part1 blob+7245; +5765*(part-1)` | ESP_VERIFIED | Historical Steg 56 Init base confirms contiguous layout/defaults; v1.0.74 checks source vs current Y2L for Parts 1/9/10/11. Y2L unchanged from ESP-verified v1.0.72/73.; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X 1st LFO User | User Step 8 | `1p 00 07 00 +0x30` | `Part1 blob+7247; +5765*(part-1)` | ESP_VERIFIED | Historical Steg 56 Init base confirms contiguous layout/defaults; v1.0.74 checks source vs current Y2L for Parts 1/9/10/11. Y2L unchanged from ESP-verified v1.0.72/73.; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X 1st LFO User | User Step 9 | `1p 00 07 00 +0x32` | `Part1 blob+7249; +5765*(part-1)` | ESP_VERIFIED | Historical Steg 56 Init base confirms contiguous layout/defaults; v1.0.74 checks source vs current Y2L for Parts 1/9/10/11. Y2L unchanged from ESP-verified v1.0.72/73.; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X 1st LFO User | User Step 10 | `1p 00 07 00 +0x34` | `Part1 blob+7251; +5765*(part-1)` | ESP_VERIFIED | Historical Steg 56 Init base confirms contiguous layout/defaults; v1.0.74 checks source vs current Y2L for Parts 1/9/10/11. Y2L unchanged from ESP-verified v1.0.72/73.; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X 1st LFO User | User Step 11 | `1p 00 07 00 +0x36` | `Part1 blob+7253; +5765*(part-1)` | ESP_VERIFIED | Historical Steg 56 Init base confirms contiguous layout/defaults; v1.0.74 checks source vs current Y2L for Parts 1/9/10/11. Y2L unchanged from ESP-verified v1.0.72/73.; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X 1st LFO User | User Step 12 | `1p 00 07 00 +0x38` | `Part1 blob+7255; +5765*(part-1)` | ESP_VERIFIED | Historical Steg 56 Init base confirms contiguous layout/defaults; v1.0.74 checks source vs current Y2L for Parts 1/9/10/11. Y2L unchanged from ESP-verified v1.0.72/73.; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X 1st LFO User | User Step 13 | `1p 00 07 00 +0x3A` | `Part1 blob+7257; +5765*(part-1)` | ESP_VERIFIED | Historical Steg 56 Init base confirms contiguous layout/defaults; v1.0.74 checks source vs current Y2L for Parts 1/9/10/11. Y2L unchanged from ESP-verified v1.0.72/73.; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X 1st LFO User | User Step 14 | `1p 00 07 00 +0x3C` | `Part1 blob+7259; +5765*(part-1)` | ESP_VERIFIED | Historical Steg 56 Init base confirms contiguous layout/defaults; v1.0.74 checks source vs current Y2L for Parts 1/9/10/11. Y2L unchanged from ESP-verified v1.0.72/73.; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X 1st LFO User | User Step 15 | `1p 00 07 00 +0x3E` | `Part1 blob+7261; +5765*(part-1)` | ESP_VERIFIED | Historical Steg 56 Init base confirms contiguous layout/defaults; v1.0.74 checks source vs current Y2L for Parts 1/9/10/11. Y2L unchanged from ESP-verified v1.0.72/73.; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| FM-X 1st LFO User | User Step 16 | `1p 00 07 00 +0x40` | `Part1 blob+7263; +5765*(part-1)` | ESP_VERIFIED | Historical Steg 56 Init base confirms contiguous layout/defaults; v1.0.74 checks source vs current Y2L for Parts 1/9/10/11. Y2L unchanged from ESP-verified v1.0.72/73.; inherited into final ESP-verified v1.0.76/v1.0.77 lineage. |
| Part-level FM-X control | FEG Depth Offset | `1p 00 02 00 +0x32` | `Part Common +164` | ESP_VERIFIED | v1.0.60 |
| Part-level FM-X control | Filter Cutoff Offset | `1p 00 02 00 +0x34` | `Part Common +166` | ESP_VERIFIED | v1.0.60 |
| Part-level FM-X control | Resonance Offset | `1p 00 02 00 +0x36` | `Part Common +168` | ESP_VERIFIED | v1.0.60 |

---

## 7. FM-X target-map

ESP-rel 0 = FM-X-blockets start + 5 (blob `12465` för part 1 i en enparts-performance). Operator n:s data = ESP-rel 207 + (n-1)*123 (`OP(n) = 12672 + (n-1)*123`). Alla rader uppmätta i ESP (`docs/ESP_ENGINE_REFERENCE_sv.md` §7).

### Pre-operator-, filter- och FEG-fält

| Parameter | Blob target | ESP-rel | Byte | Kodning | Status |
| --- | --- | --- | --- | --- | --- |
| random_pan_depth | blob `12465` | `+0` | 1 | raw = v | ESP_VERIFIED |
| alternate_pan_depth | blob `12467` | `+2` | 1 | raw = v +64 | ESP_VERIFIED |
| scaling_pan_depth | blob `12469` | `+4` | 1 | raw = v +64 | ESP_VERIFIED |
| key_on_delay_time_length | blob `12471` | `+6` | 1 | raw = v | ESP_VERIFIED |
| key_on_delay_tempo_sync_switch | blob `12473` | `+8` | 1 | enum OFF=0, ON=1 | ESP_VERIFIED |
| key_on_delay_note_length | blob `12475` | `+10` | 1 | enum 1/16=5 … 1/4 x 8=21 | ESP_VERIFIED |
| pitch_velocity_sensitivity | blob `12477` | `+12` | 1 | raw = v +64 | ESP_VERIFIED |
| random_pitch_depth | blob `12479` | `+14` | 1 | raw = v | ESP_VERIFIED |
| pitch_key_follow_sensitivity | blob `12481` | `+16` | 1 | table | ESP_VERIFIED |
| pitch_key_follow_sensitivity_center_note | blob `12483` | `+18` | 1 | enum C -2=0 … G  8=127 | ESP_VERIFIED |
| peg_initial_level | blob `12485` | `+20` | 1 | raw = v +50 | ESP_VERIFIED |
| peg_attack_level | blob `12487` | `+22` | 1 | raw = v +50 | ESP_VERIFIED |
| peg_decay_1_level | blob `12489` | `+24` | 1 | raw = v +50 | ESP_VERIFIED |
| peg_decay_2_level | blob `12491` | `+26` | 1 | raw = v +50 | ESP_VERIFIED |
| peg_release_level | blob `12493` | `+28` | 1 | raw = v +50 | ESP_VERIFIED |
| peg_attack_time | blob `12495` | `+30` | 1 | raw = v | ESP_VERIFIED |
| peg_decay_1_time | blob `12497` | `+32` | 1 | raw = v | ESP_VERIFIED |
| peg_decay_2_time | blob `12499` | `+34` | 1 | raw = v | ESP_VERIFIED |
| peg_release_time | blob `12501` | `+36` | 1 | raw = v | ESP_VERIFIED |
| peg_depth_vel_sensitivity | blob `12503` | `+38` | 1 | enum 0=0 … 7=7 | ESP_VERIFIED |
| peg_depth | blob `12505` | `+40` | 1 | enum 8 oct=0, 2 oct=1, 1 oct=2, 0.5 oct=3 | ESP_VERIFIED |
| peg_time_key_follow | blob `12507` | `+42` | 1 | enum 0=0 … 7=7 | ESP_VERIFIED |
| 2nd_lfo_wave | blob `12509` | `+44` | 1 | enum Triangle=0, Saw Down=1, Saw Up=2, Square=3, Sine=4, S/H=5 | ESP_VERIFIED |
| 2nd_lfo_speed | blob `12511` | `+46` | 1 | raw = v | ESP_VERIFIED |
| 2nd_lfo_phase | blob `12513` | `+48` | 1 | enum 0°=0, 90°=1, 180°=2, 270°=3 | ESP_VERIFIED |
| 2nd_lfo_delay_time | blob `12515` | `+50` | 1 | raw = v | ESP_VERIFIED |
| 2nd_lfo_key_on_reset | blob `12517` | `+52` | 1 | enum OFF=0, ON=1 | ESP_VERIFIED |
| 2nd_lfo_pitch_mod_depth | blob `12519` | `+54` | 1 | raw = v | ESP_VERIFIED |
| 2nd_lfo_amp_mod_depth | blob `12521` | `+56` | 1 | raw = v | ESP_VERIFIED |
| 2nd_lfo_filter_mod_depth | blob `12523` | `+58` | 1 | raw = v | ESP_VERIFIED |
| algorithm_number | blob `12525` | `+60` | 1 | raw = v -1 | ESP_VERIFIED |
| feedback_level | blob `12527` | `+62` | 1 | enum 0=0 … 7=7 | ESP_VERIFIED |
| lfo_speed_range | blob `12529` | `+64` | 1 | enum Normal=0, Extended=1 | ESP_VERIFIED |
| lfo_extended_speed | blob `12531` | `+66` | 2 | raw = v | ESP_VERIFIED |
| fm_depth | blob `12533` | `+68` | 1 | raw = v +128 | ESP_VERIFIED |
| fm_harmonics | blob `12535` | `+70` | 1 | raw = v +128 | ESP_VERIFIED |
| fm_attack | blob `12537` | `+72` | 1 | raw = v +128 | ESP_VERIFIED |
| fm_decay | blob `12539` | `+74` | 1 | raw = v +128 | ESP_VERIFIED |
| fm_sustain | blob `12541` | `+76` | 1 | raw = v +128 | ESP_VERIFIED |
| fm_release | blob `12543` | `+78` | 1 | raw = v +128 | ESP_VERIFIED |
| fm_texture | blob `12545` | `+80` | 1 | raw = v +128 | ESP_VERIFIED |
| filter_type | blob `12551` | `+86` | 1 | enum LPF24D=0 … Thru=21 | ESP_VERIFIED |
| filter_cutoff_frequency | blob `12553` | `+88` | 2 | raw = v | ESP_VERIFIED |
| filter_cutoff_vel_sensitivity | blob `12555` | `+90` | 1 | raw = v +64 | ESP_VERIFIED |
| filter_resonance_width | blob `12557` | `+92` | 1 | raw = v | ESP_VERIFIED |
| resonance_vel_sensitivity | blob `12559` | `+94` | 1 | raw = v +64 | ESP_VERIFIED |
| hpf_cutoff_frequency | blob `12561` | `+96` | 2 | raw = v | ESP_VERIFIED |
| distance | blob `12563` | `+98` | 1 | raw = v +128 | ESP_VERIFIED |
| filter_gain | blob `12565` | `+100` | 1 | raw = v | ESP_VERIFIED |
| feg_hold_time | blob `12567` | `+102` | 1 | raw = v | ESP_VERIFIED |
| feg_attack_time | blob `12569` | `+104` | 1 | raw = v | ESP_VERIFIED |
| feg_decay_1_time | blob `12571` | `+106` | 1 | raw = v | ESP_VERIFIED |
| feg_decay_2_time | blob `12573` | `+108` | 1 | raw = v | ESP_VERIFIED |
| feg_release_time | blob `12575` | `+110` | 1 | raw = v | ESP_VERIFIED |
| feg_hold_level | blob `12577` | `+112` | 1 | raw = v +128 | ESP_VERIFIED |
| feg_attack_level | blob `12579` | `+114` | 1 | raw = v +128 | ESP_VERIFIED |
| feg_decay_1_level | blob `12581` | `+116` | 1 | raw = v +128 | ESP_VERIFIED |
| feg_decay_2_level | blob `12583` | `+118` | 1 | raw = v +128 | ESP_VERIFIED |
| feg_release_level | blob `12585` | `+120` | 1 | raw = v +128 | ESP_VERIFIED |
| feg_depth | blob `12587` | `+122` | 1 | raw = v +64 | ESP_VERIFIED |
| feg_time_velocity_sensitivity_segment | blob `12589` | `+124` | 1 | enum Attack=0, Atk+Dcy=1, Decay=2, Atk+Rls=3, All=4 | ESP_VERIFIED |
| feg_time_vel_sensitivity | blob `12591` | `+126` | 1 | raw = v +64 | ESP_VERIFIED |
| feg_depth_vel_sensitivity | blob `12593` | `+128` | 1 | raw = v +64 | ESP_VERIFIED |
| feg_depth_vel_curve | blob `12595` | `+130` | 1 | enum 0=0, 1=1, 2=2, 3=3, 4=4 | ESP_VERIFIED |
| feg_time_key_follow | blob `12597` | `+132` | 1 | raw = v +64 | ESP_VERIFIED |
| feg_time_key_follow_sensitivity_center_note | blob `12599` | `+134` | 1 | enum C -2=0 … G  8=127 | ESP_VERIFIED |
| filter_cutoff_key_follow | blob `12601` | `+136` | 1 | table | ESP_VERIFIED |
| hpf_cutoff_key_follow | blob `12619` | `+154` | 1 | table | ESP_VERIFIED |

### Operator-record

| Parameter | Target-formel | OP1-koordinat | Byte | Kodning | Status |
| --- | --- | --- | --- | --- | --- |
| oscillator_key_on_reset | `OP(n) = 12672 + (n-1)*123 + 0` | OP1 `12672` / rel `+0` | 1 | enum OFF=0, ON=1 | ESP_VERIFIED |
| oscillator_frequency_mode | `OP(n) = 12672 + (n-1)*123 + 2` | OP1 `12674` / rel `+2` | 1 | enum Ratio=0, Fixed=1 | ESP_VERIFIED |
| coarse | `OP(n) = 12672 + (n-1)*123 + 4` | OP1 `12676` / rel `+4` | 1 | not an ESP parameter | ESP_OFFSET |
| fine | `OP(n) = 12672 + (n-1)*123 + 6` | OP1 `12678` / rel `+6` | 1 | not an ESP parameter | ESP_OFFSET |
| detune | `OP(n) = 12672 + (n-1)*123 + 8` | OP1 `12680` / rel `+8` | 1 | raw = v +15 | ESP_VERIFIED |
| pitch_key_follow_sensitivity | `OP(n) = 12672 + (n-1)*123 + 10` | OP1 `12682` / rel `+10` | 1 | raw = v | ESP_VERIFIED |
| pitch_velocity_sensitivity | `OP(n) = 12672 + (n-1)*123 + 12` | OP1 `12684` / rel `+12` | 1 | raw = v +7 | ESP_VERIFIED |
| spectral_form | `OP(n) = 12672 + (n-1)*123 + 14` | OP1 `12686` / rel `+14` | 1 | enum Sine=0 … Res 2=6 | ESP_VERIFIED |
| spectral_skirt | `OP(n) = 12672 + (n-1)*123 + 16` | OP1 `12688` / rel `+16` | 1 | enum 0=0 … 7=7 | ESP_VERIFIED |
| spectral_resonance | `OP(n) = 12672 + (n-1)*123 + 18` | OP1 `12690` / rel `+18` | 1 | raw = v | ESP_VERIFIED |
| peg_initial_level | `OP(n) = 12672 + (n-1)*123 + 20` | OP1 `12692` / rel `+20` | 1 | raw = v +50 | ESP_VERIFIED |
| peg_attack_level | `OP(n) = 12672 + (n-1)*123 + 22` | OP1 `12694` / rel `+22` | 1 | raw = v +50 | ESP_VERIFIED |
| peg_attack_time | `OP(n) = 12672 + (n-1)*123 + 24` | OP1 `12696` / rel `+24` | 1 | raw = v | ESP_VERIFIED |
| peg_decay_time | `OP(n) = 12672 + (n-1)*123 + 26` | OP1 `12698` / rel `+26` | 1 | raw = v | ESP_VERIFIED |
| aeg_attack_level | `OP(n) = 12672 + (n-1)*123 + 28` | OP1 `12700` / rel `+28` | 1 | raw = v | ESP_VERIFIED |
| aeg_decay_1_level | `OP(n) = 12672 + (n-1)*123 + 30` | OP1 `12702` / rel `+30` | 1 | raw = v | ESP_VERIFIED |
| aeg_decay_2_level | `OP(n) = 12672 + (n-1)*123 + 32` | OP1 `12704` / rel `+32` | 1 | raw = v | ESP_VERIFIED |
| aeg_release_hold_level | `OP(n) = 12672 + (n-1)*123 + 34` | OP1 `12706` / rel `+34` | 1 | raw = v | ESP_VERIFIED |
| aeg_attack_time | `OP(n) = 12672 + (n-1)*123 + 36` | OP1 `12708` / rel `+36` | 1 | raw = v | ESP_VERIFIED |
| aeg_decay_1_time | `OP(n) = 12672 + (n-1)*123 + 38` | OP1 `12710` / rel `+38` | 1 | raw = v | ESP_VERIFIED |
| aeg_decay_2_time | `OP(n) = 12672 + (n-1)*123 + 40` | OP1 `12712` / rel `+40` | 1 | raw = v | ESP_VERIFIED |
| aeg_release_time | `OP(n) = 12672 + (n-1)*123 + 42` | OP1 `12714` / rel `+42` | 1 | raw = v | ESP_VERIFIED |
| aeg_hold_time | `OP(n) = 12672 + (n-1)*123 + 44` | OP1 `12716` / rel `+44` | 1 | raw = v | ESP_VERIFIED |
| aeg_time_key_follow | `OP(n) = 12672 + (n-1)*123 + 46` | OP1 `12718` / rel `+46` | 1 | enum 0=0 … 7=7 | ESP_VERIFIED |
| operator_level | `OP(n) = 12672 + (n-1)*123 + 48` | OP1 `12720` / rel `+48` | 1 | raw = v | ESP_VERIFIED |
| level_scaling_break_point | `OP(n) = 12672 + (n-1)*123 + 50` | OP1 `12722` / rel `+50` | 1 | enum A -1=0 … C  8=99 | ESP_VERIFIED |
| level_scaling_low_depth | `OP(n) = 12672 + (n-1)*123 + 52` | OP1 `12724` / rel `+52` | 1 | raw = v | ESP_VERIFIED |
| level_scaling_high_depth | `OP(n) = 12672 + (n-1)*123 + 54` | OP1 `12726` / rel `+54` | 1 | raw = v | ESP_VERIFIED |
| level_scaling_low_curve | `OP(n) = 12672 + (n-1)*123 + 56` | OP1 `12728` / rel `+56` | 1 | enum -Linear=0, -Exp=1, +Exp=2, +Linear=3 | ESP_VERIFIED |
| level_scaling_high_curve | `OP(n) = 12672 + (n-1)*123 + 58` | OP1 `12730` / rel `+58` | 1 | enum -Linear=0, -Exp=1, +Exp=2, +Linear=3 | ESP_VERIFIED |
| level_velocity_sensitivity | `OP(n) = 12672 + (n-1)*123 + 60` | OP1 `12732` / rel `+60` | 1 | raw = v +7 | ESP_VERIFIED |
| pitch_mod_depth_offset | `OP(n) = 12672 + (n-1)*123 + 62` | OP1 `12734` / rel `+62` | 1 | enum 0=0 … 7=7 | ESP_VERIFIED |
| amp_mod_depth_offset | `OP(n) = 12672 + (n-1)*123 + 64` | OP1 `12736` / rel `+64` | 1 | enum 0=0 … 7=7 | ESP_VERIFIED |
| pitch_controller_sensitivity | `OP(n) = 12672 + (n-1)*123 + 66` | OP1 `12738` / rel `+66` | 1 | raw = v +7 | ESP_VERIFIED |
| level_controller_sensitivity | `OP(n) = 12672 + (n-1)*123 + 68` | OP1 `12740` / rel `+68` | 1 | raw = v +7 | ESP_VERIFIED |

---

## 8. AN-X modern Y2L target-map

ESP-rel 0 = AN-X-blockets start + 5 (blob `12465` för part 1). Oscillatordata: OSC1 `12626`, OSC2 `12751`, OSC3 `12876` (stride 125). Filterdata: F1 `13005`, F2 `13082` (stride 77). Modifier-data `13116`. Alla rader uppmätta i ESP (`docs/ESP_ENGINE_REFERENCE_sv.md` §6).

| Område | Parameter | Target-koordinat | Byte | Kodning | Status |
| --- | --- | --- | --- | --- | --- |
| Pre-OSC | random_pan_depth | blob `12465` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | alternate_pan_depth | blob `12467` | 1 | raw = v +64 | ESP_VERIFIED |
| Pre-OSC | scaling_pan_depth | blob `12469` | 1 | raw = v +64 | ESP_VERIFIED |
| Pre-OSC | key_on_delay_time_length | blob `12471` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | key_on_delay_tempo_sync_switch | blob `12473` | 1 | enum OFF=0, ON=1 | ESP_VERIFIED |
| Pre-OSC | key_on_delay_note_length | blob `12475` | 1 | enum 1/16=5 … 1/4 x 8=21 | ESP_VERIFIED |
| Pre-OSC | unison | blob `12477` | 1 | enum Off=0, 2=1, 4=2 | ESP_VERIFIED |
| Pre-OSC | unison_detune | blob `12479` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | unison_spread | blob `12481` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | osc_reset | blob `12485` | 1 | enum Off=0, Phase=1, Tune=2, Full=3 | ESP_VERIFIED |
| Pre-OSC | voltage_drift | blob `12487` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | ageing | blob `12489` | 1 | raw = v +100 | ESP_VERIFIED |
| Pre-OSC | pitch_eg_attack_time | blob `12491` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | pitch_eg_decay_time | blob `12493` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | pitch_eg_sustain_level | blob `12495` | 2 | raw = v | ESP_VERIFIED |
| Pre-OSC | pitch_eg_release_time | blob `12497` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | peg_time_vel_sensitivity | blob `12499` | 2 | raw = v +256 | ESP_VERIFIED |
| Pre-OSC | pitch_lfo_wave | blob `12501` | 1 | enum Saw=0, Square=1, Triangle=2, Sine=3, Random=4 | ESP_VERIFIED |
| Pre-OSC | pitch_lfo_speed | blob `12503` | 2 | raw = v | ESP_VERIFIED |
| Pre-OSC | pitch_lfo_key_on_reset | blob `12505` | 1 | enum OFF=0, ON=1 | ESP_VERIFIED |
| Pre-OSC | pitch_lfo_phase | blob `12507` | 1 | raw = 0.0447*v -0.0397 | ESP_VERIFIED |
| Pre-OSC | pitch_lfo_delay_time | blob `12509` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | pitch_lfo_fade_in_time | blob `12511` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | noise_generator_tone | blob `12513` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | noise_generator_out_select | blob `12515` | 1 | enum Filter=0, Amp=1 | ESP_VERIFIED |
| Pre-OSC | noise_out_level | blob `12517` | 2 | raw = v | ESP_VERIFIED |
| Pre-OSC | noise_level_vel_sensitivity | blob `12519` | 2 | raw = v +256 | ESP_VERIFIED |
| Pre-OSC | feg_attack_time | blob `12521` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | feg_decay_time | blob `12523` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | feg_sustain_level | blob `12525` | 2 | raw = v | ESP_VERIFIED |
| Pre-OSC | feg_release_time | blob `12527` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | feg_time_vel_sensitivity | blob `12529` | 2 | raw = v +256 | ESP_VERIFIED |
| Pre-OSC | filter_lfo_wave | blob `12531` | 1 | enum Saw=0, Square=1, Triangle=2, Sine=3, Random=4 | ESP_VERIFIED |
| Pre-OSC | filter_lfo_speed | blob `12533` | 2 | raw = v | ESP_VERIFIED |
| Pre-OSC | filter_lfo_key_on_reset | blob `12535` | 1 | enum OFF=0, ON=1 | ESP_VERIFIED |
| Pre-OSC | filter_lfo_phase | blob `12537` | 1 | raw = 0.0447*v -0.0397 | ESP_VERIFIED |
| Pre-OSC | filter_lfo_delay_time | blob `12539` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | filter_lfo_fade_in_time | blob `12541` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | amplitude_level | blob `12543` | 2 | raw = v | ESP_VERIFIED |
| Pre-OSC | amp_level_vel_sensitivity | blob `12545` | 2 | raw = v +256 | ESP_VERIFIED |
| Pre-OSC | amplitude_level_lfo_depth | blob `12547` | 1 | raw = v +128 | ESP_VERIFIED |
| Pre-OSC | amplitude_level_key_follow | blob `12549` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | amplitude_saturator_drive | blob `12551` | 1 | raw = 1.3333*v | ESP_VERIFIED |
| Pre-OSC | amplitude_eg_attack_time | blob `12553` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | amplitude_eg_decay_time | blob `12555` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | amplitude_eg_sustain_level | blob `12557` | 2 | raw = v | ESP_VERIFIED |
| Pre-OSC | amplitude_eg_release_time | blob `12559` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | aeg_time_vel_sensitivity | blob `12561` | 2 | raw = v +256 | ESP_VERIFIED |
| Pre-OSC | amplitude_lfo_wave | blob `12563` | 1 | enum Saw=0, Square=1, Triangle=2, Sine=3, Random=4 | ESP_VERIFIED |
| Pre-OSC | amplitude_lfo_speed | blob `12565` | 2 | raw = v | ESP_VERIFIED |
| Pre-OSC | amplitude_lfo_key_on_reset | blob `12567` | 1 | enum OFF=0, ON=1 | ESP_VERIFIED |
| Pre-OSC | amplitude_lfo_phase | blob `12569` | 1 | raw = 0.0447*v -0.0397 | ESP_VERIFIED |
| Pre-OSC | amplitude_lfo_delay_time | blob `12571` | 1 | raw = v | ESP_VERIFIED |
| Pre-OSC | amplitude_lfo_fade_in_time | blob `12573` | 1 | raw = v | ESP_VERIFIED |
| Oscillator | oscillator_wave | `OSC(n) base +0` (OSC1 `12626`) | 1 | enum Saw1=0, Saw2=1, Square=2, Triangle=3, Sine=4 | ESP_VERIFIED |
| Oscillator | oscillator_octave | `OSC(n) base +2` (OSC1 `12628`) | 1 | enum 64'=0 … 1'=6 | ESP_VERIFIED |
| Oscillator | oscillator_pitch | `OSC(n) base +4` (OSC1 `12630`) | 2 | table | ESP_VERIFIED |
| Oscillator | oscillator_pitch_eg_depth | `OSC(n) base +6` (OSC1 `12632`) | 2 | table | ESP_VERIFIED |
| Oscillator | peg_depth_vel_sensitivity | `OSC(n) base +8` (OSC1 `12634`) | 2 | raw = v +256 | ESP_VERIFIED |
| Oscillator | oscillator_pitch_lfo_depth | `OSC(n) base +10` (OSC1 `12636`) | 2 | table | ESP_VERIFIED |
| Oscillator | oscillator_self_sync_pitch | `OSC(n) base +12` (OSC1 `12638`) | 1 | raw = 0.04*v | ESP_VERIFIED |
| Oscillator | sync_pitch_vel_sensitivity | `OSC(n) base +14` (OSC1 `12640`) | 2 | raw = v +256 | ESP_VERIFIED |
| Oscillator | osc_self_sync_eg_depth | `OSC(n) base +16` (OSC1 `12642`) | 2 | raw = 0.04*v +256 | ESP_VERIFIED |
| Oscillator | osc_self_sync_lfo_depth | `OSC(n) base +18` (OSC1 `12644`) | 2 | raw = 0.04*v +256 | ESP_VERIFIED |
| Oscillator | oscillator_pulse_width | `OSC(n) base +20` (OSC1 `12646`) | 1 | table | ESP_VERIFIED |
| Oscillator | pulse_width_vel_sensitivity | `OSC(n) base +22` (OSC1 `12648`) | 2 | raw = v +256 | ESP_VERIFIED |
| Oscillator | osc_pulse_width_eg_depth | `OSC(n) base +24` (OSC1 `12650`) | 1 | raw = v +128 | ESP_VERIFIED |
| Oscillator | osc_pulse_width_lfo_depth | `OSC(n) base +26` (OSC1 `12652`) | 1 | raw = v +128 | ESP_VERIFIED |
| Oscillator | oscillator_wave_shaper | `OSC(n) base +28` (OSC1 `12654`) | 1 | raw = v | ESP_VERIFIED |
| Oscillator | wave_shaper_vel_sensitivity | `OSC(n) base +30` (OSC1 `12656`) | 2 | raw = v +256 | ESP_VERIFIED |
| Oscillator | osc_wave_shaper_eg_depth | `OSC(n) base +32` (OSC1 `12658`) | 1 | raw = v +128 | ESP_VERIFIED |
| Oscillator | osc_wave_shaper_lfo_depth | `OSC(n) base +34` (OSC1 `12660`) | 1 | raw = v +128 | ESP_VERIFIED |
| Oscillator | oscillator_fm_level | `OSC(n) base +36` (OSC1 `12662`) | 1 | raw = v | ESP_VERIFIED |
| Oscillator | osc_fm_level_vel_sensitivity | `OSC(n) base +38` (OSC1 `12664`) | 2 | raw = v +256 | ESP_VERIFIED |
| Oscillator | oscillator_ring_level | `OSC(n) base +40` (OSC1 `12666`) | 1 | raw = v | ESP_VERIFIED |
| Oscillator | ring_level_vel_sensitivity | `OSC(n) base +42` (OSC1 `12668`) | 2 | raw = v +256 | ESP_VERIFIED |
| Oscillator | oscillator_out_select | `OSC(n) base +44` (OSC1 `12670`) | 1 | enum Filter=0, Amp=1 | ESP_VERIFIED |
| Oscillator | oscillator_out_invert_enable | `OSC(n) base +46` (OSC1 `12672`) | 1 | enum OFF=0, ON=1 | ESP_VERIFIED |
| Oscillator | oscillator_out_level | `OSC(n) base +48` (OSC1 `12674`) | 2 | raw = v | ESP_VERIFIED |
| Oscillator | osc_out_level_vel_sensitivity | `OSC(n) base +50` (OSC1 `12676`) | 2 | raw = v +256 | ESP_VERIFIED |
| Oscillator | oscillator_eg_attack_time | `OSC(n) base +52` (OSC1 `12678`) | 1 | raw = v | ESP_VERIFIED |
| Oscillator | oscillator_eg_decay_time | `OSC(n) base +54` (OSC1 `12680`) | 1 | raw = v | ESP_VERIFIED |
| Oscillator | oscillator_eg_sustain_level | `OSC(n) base +56` (OSC1 `12682`) | 2 | raw = v | ESP_VERIFIED |
| Oscillator | oscillator_eg_release_time | `OSC(n) base +58` (OSC1 `12684`) | 1 | raw = v | ESP_VERIFIED |
| Oscillator | oscillator_lfo_wave | `OSC(n) base +60` (OSC1 `12686`) | 1 | enum Saw=0, Square=1, Triangle=2, Sine=3, Random=4 | ESP_VERIFIED |
| Oscillator | oscillator_lfo_speed | `OSC(n) base +62` (OSC1 `12688`) | 2 | raw = v | ESP_VERIFIED |
| Oscillator | oscillator_lfo_key_on_reset | `OSC(n) base +64` (OSC1 `12690`) | 1 | enum OFF=0, ON=1 | ESP_VERIFIED |
| Oscillator | oscillator_lfo_phase | `OSC(n) base +66` (OSC1 `12692`) | 1 | raw = 0.0447*v -0.0397 | ESP_VERIFIED |
| Oscillator | oscillator_lfo_delay_time | `OSC(n) base +68` (OSC1 `12694`) | 1 | raw = v | ESP_VERIFIED |
| Oscillator | oscillator_lfo_fade_in_time | `OSC(n) base +70` (OSC1 `12696`) | 1 | raw = v | ESP_VERIFIED |
| Filter | filter_type | `F(n) base +0` (F1 `13005`, F2 `13082`) | 1 | enum Thru=0 … BPF6=10 | ESP_VERIFIED |
| Filter | filter_cutoff | `F(n) base +2` (F1 `13007`, F2 `13084`) | 2 | raw = v | ESP_VERIFIED |
| Filter | filter_cutoff_vel_sensitivity | `F(n) base +4` (F1 `13009`, F2 `13086`) | 2 | raw = v +256 | ESP_VERIFIED |
| Filter | filter_cutoff_eg_depth | `F(n) base +6` (F1 `13011`, F2 `13088`) | 2 | raw = 0.02*v +256 | ESP_VERIFIED |
| Filter | feg_depth_vel_sensitivity | `F(n) base +8` (F1 `13013`, F2 `13090`) | 2 | raw = v +256 | ESP_VERIFIED |
| Filter | filter_cutoff_lfo_depth | `F(n) base +10` (F1 `13015`, F2 `13092`) | 2 | raw = 0.02*v +256 | ESP_VERIFIED |
| Filter | filter_cutoff_key_follow | `F(n) base +12` (F1 `13017`, F2 `13094`) | 1 | enum Off=0, 1/3oct=1, 1/2oct=2, 2/3oct=3, 1oct=4, 2oct=5 | ESP_VERIFIED |
| Filter | filter_resonance | `F(n) base +14` (F1 `13019`, F2 `13096`) | 1 | raw = v | ESP_VERIFIED |
| Filter | resonance_vel_sensitivity | `F(n) base +16` (F1 `13021`, F2 `13098`) | 2 | raw = v +256 | ESP_VERIFIED |
| Filter | filter_saturator_drive | `F(n) base +18` (F1 `13023`, F2 `13100`) | 1 | raw = 1.3333*v | ESP_VERIFIED |
| Filter | drive_vel_sensitivity | `F(n) base +20` (F1 `13025`, F2 `13102`) | 2 | raw = v +256 | ESP_VERIFIED |
| Filter | filter_out_level | `F(n) base +22` (F1 `13027`, F2 `13104`) | 1 | raw = 2.6667*v +64 | ESP_VERIFIED |
| Modifier | modifier_wave_folder | blob `13116` | 1 | raw = v | ESP_VERIFIED |
| Modifier | wave_folder_vel_sensitivity | blob `13118` | 2 | raw = v +256 | ESP_VERIFIED |
| Modifier | wave_folder_eg_depth | blob `13120` | 1 | raw = v +128 | ESP_VERIFIED |
| Modifier | wave_folder_lfo_depth | blob `13122` | 1 | raw = v +128 | ESP_VERIFIED |
| Modifier | wave_folder_texture | blob `13124` | 1 | raw = v | ESP_VERIFIED |
| Modifier | modifier_wave_folder_type | blob `13126` | 1 | enum Soft=0, Hard=1 | ESP_VERIFIED |
| Modifier | modifier_eg_attack_time | blob `13128` | 1 | raw = v | ESP_VERIFIED |
| Modifier | modifier_eg_decay_time | blob `13130` | 1 | raw = v | ESP_VERIFIED |
| Modifier | modifier_eg_sustain_level | blob `13132` | 2 | raw = v | ESP_VERIFIED |
| Modifier | modifier_eg_release_time | blob `13134` | 1 | raw = v | ESP_VERIFIED |
| Modifier | mod_eg_time_vel_sensitivity | blob `13136` | 2 | raw = v +256 | ESP_VERIFIED |
| Modifier | modifier_lfo_wave | blob `13138` | 1 | enum Saw=0, Square=1, Triangle=2, Sine=3, Random=4 | ESP_VERIFIED |
| Modifier | modifier_lfo_speed | blob `13140` | 2 | raw = v | ESP_VERIFIED |
| Modifier | modifier_lfo_key_on_reset | blob `13142` | 1 | enum OFF=0, ON=1 | ESP_VERIFIED |
| Modifier | modifier_lfo_phase | blob `13144` | 1 | raw = 0.0447*v -0.0397 | ESP_VERIFIED |
| Modifier | modifier_lfo_delay_time | blob `13146` | 1 | raw = v | ESP_VERIFIED |
| Modifier | modifier_lfo_fade_in_time | blob `13148` | 1 | raw = v | ESP_VERIFIED |

---

## 9. Drum modern Y2L target-map

Key k:s data = Drum-blockets start + 9 + (k-1)*68 (`KEY(k) = 12469 + (k-1)*68` för part 1); key k spelar MIDI-not 23 + k. Alla key-fält är u16 LE. Drum-parter använder den gemensamma Part Common-layouten (`docs/ESP_ENGINE_REFERENCE_sv.md` §5). Status som i §5.

| Parameter | Target-formel | Key1-koordinat | Kodning / intervall | Status |
| --- | --- | --- | --- | --- |
| drum_key_switch | `KEY(k) = 12469 + (k-1)*68 + 0` | Key1 `12469` / rel `+0` | 0/1 | ESP_VERIFIED |
| reserved_must_be_0 | `KEY(k) = 12469 + (k-1)*68 + 2` | Key1 `12471` / rel `+2` | 0 | ESP_VERIFIED |
| receive_note_off | `KEY(k) = 12469 + (k-1)*68 + 4` | Key1 `12473` / rel `+4` | 0/1 | ESP_OFFSET |
| key_assign_mode | `KEY(k) = 12469 + (k-1)*68 + 6` | Key1 `12475` / rel `+6` | 0 Single, 1 Multi | ESP_OFFSET |
| alternate_group | `KEY(k) = 12469 + (k-1)*68 + 8` | Key1 `12477` / rel `+8` |  | ESP_OFFSET |
| waveform_number | `KEY(k) = 12469 + (k-1)*68 + 10` | Key1 `12479` / rel `+10` | u16, high byte 0–29 | ESP_VERIFIED |
| pan | `KEY(k) = 12469 + (k-1)*68 + 12` | Key1 `12481` / rel `+12` | raw = v + 64 | ESP_VERIFIED |
| random_pan | `KEY(k) = 12469 + (k-1)*68 + 14` | Key1 `12483` / rel `+14` | 0–127 | ESP_VERIFIED |
| alternate_pan | `KEY(k) = 12469 + (k-1)*68 + 16` | Key1 `12485` / rel `+16` | raw = v + 64 | ESP_VERIFIED |
| unnamed_field | `KEY(k) = 12469 + (k-1)*68 + 18` | Key1 `12487` / rel `+18` | 0–127 | ESP_OFFSET |
| unnamed_field | `KEY(k) = 12469 + (k-1)*68 + 20` | Key1 `12489` / rel `+20` | default 64 | ESP_OFFSET |
| drum_key_connect | `KEY(k) = 12469 + (k-1)*68 + 22` | Key1 `12491` / rel `+22` | 0 Thru, 1 InsA, 2 InsB | ESP_VERIFIED |
| unnamed_field | `KEY(k) = 12469 + (k-1)*68 + 24` | Key1 `12493` / rel `+24` | default 64 | ESP_OFFSET |
| level | `KEY(k) = 12469 + (k-1)*68 + 26` | Key1 `12495` / rel `+26` | 0–127 | ESP_VERIFIED |
| level_velocity_sensitivity | `KEY(k) = 12469 + (k-1)*68 + 28` | Key1 `12497` / rel `+28` | raw = v + 64 | ESP_VERIFIED |
| aeg_attack_time | `KEY(k) = 12469 + (k-1)*68 + 30` | Key1 `12499` / rel `+30` | 0–127 | ESP_VERIFIED |
| aeg_decay_1_time | `KEY(k) = 12469 + (k-1)*68 + 32` | Key1 `12501` / rel `+32` | 0–127 | ESP_VERIFIED |
| aeg_decay_2_time | `KEY(k) = 12469 + (k-1)*68 + 34` | Key1 `12503` / rel `+34` | 0–127 | ESP_VERIFIED |
| aeg_decay_1_level | `KEY(k) = 12469 + (k-1)*68 + 36` | Key1 `12505` / rel `+36` | 0–127 | ESP_VERIFIED |
| coarse_tune | `KEY(k) = 12469 + (k-1)*68 + 38` | Key1 `12507` / rel `+38` | raw = v + 64, 16–112 (±48) | ESP_VERIFIED |
| fine_tune | `KEY(k) = 12469 + (k-1)*68 + 40` | Key1 `12509` / rel `+40` | raw = v + 64 | ESP_VERIFIED |
| pitch_velocity_sensitivity | `KEY(k) = 12469 + (k-1)*68 + 42` | Key1 `12511` / rel `+42` | raw = v + 64 | ESP_VERIFIED |
| filter_cutoff | `KEY(k) = 12469 + (k-1)*68 + 44` | Key1 `12513` / rel `+44` | u16 0–1023 (high byte 0–3) | ESP_VERIFIED |
| filter_cutoff_velocity_sensitivity | `KEY(k) = 12469 + (k-1)*68 + 46` | Key1 `12515` / rel `+46` | raw = v + 64 | ESP_VERIFIED |
| filter_resonance | `KEY(k) = 12469 + (k-1)*68 + 48` | Key1 `12517` / rel `+48` | 0–127 | ESP_VERIFIED |
| hpf_cutoff | `KEY(k) = 12469 + (k-1)*68 + 50` | Key1 `12519` / rel `+50` | u16 0–1023 (high byte 0–3) | ESP_VERIFIED |
| eq_type | `KEY(k) = 12469 + (k-1)*68 + 52` | Key1 `12521` / rel `+52` | 0–5 | ESP_VERIFIED |
| eq_q | `KEY(k) = 12469 + (k-1)*68 + 54` | Key1 `12523` / rel `+54` | 0–31 | ESP_RANGE |
| eq_low_frequency | `KEY(k) = 12469 + (k-1)*68 + 56` | Key1 `12525` / rel `+56` |  | ESP_VERIFIED |
| eq_low_gain | `KEY(k) = 12469 + (k-1)*68 + 58` | Key1 `12527` / rel `+58` | 32–96 (±12 dB, 2.667 raw/dB) | ESP_VERIFIED |
| eq_high_frequency | `KEY(k) = 12469 + (k-1)*68 + 60` | Key1 `12529` / rel `+60` | 131–241 | ESP_VERIFIED |
| eq_high_gain | `KEY(k) = 12469 + (k-1)*68 + 62` | Key1 `12531` / rel `+62` | 32–96 (±12 dB, 2.667 raw/dB) | ESP_VERIFIED |

---

## 10. Portamento cross-generation map

| Parameter | Legacy source | M-gen source | Y2L target | Encoding | Status |
| --- | --- | --- | --- | --- | --- |
| Performance Portamento Switch | `30 40 00 +0x3A` | `06 00 01 00 +0x00` | Common rel `+29` | 0/1 | verified |
| Performance Portamento Time | `30 40 00 +0x39` | `06 00 02 00 +0x20` | Common rel `+94` | mapped | verified |
| Part Portamento Switch | `31 0p 00 +0x31` | `1p 00 01 00 +0x0A` | Part rel `+39` | 0/1 | verified |
| Part Portamento Time | `31 0p 00 +0x32` | `1p 00 03 00 +0x08` | Part rel `+220` | mapped | verified |
| Part Portamento Mode | `31 0p 00 +0x33` | `1p 00 03 00 +0x0A` | Part rel `+222` | mapped enum | verified |

Common `+41` är Assignable Switch; Performance Portamento Switch är Common `+29`.

---

## 11. Arpeggio slot source-map

| Slot | Legacy number | M-gen number | M-gen extra | Decoder |
| --- | --- | --- | --- | --- |
| Slot 1 | `31 6p 00 +0x45` | `1p 00 06 00 +0x44` | `1p 00 06 00 +0x54` | bank decoder below |
| Slot 2 | `31 6p 00 +0x48` | `1p 00 06 00 +0x46` | `1p 00 06 00 +0x56` | bank decoder below |
| Slot 3 | `31 6p 00 +0x4B` | `1p 00 06 00 +0x48` | `1p 00 06 00 +0x58` | bank decoder below |
| Slot 4 | `31 6p 00 +0x4E` | `1p 00 06 00 +0x4A` | `1p 00 06 00 +0x5A` | bank decoder below |
| Slot 5 | `31 6p 00 +0x51` | `1p 00 06 00 +0x4C` | `1p 00 06 00 +0x5C` | bank decoder below |
| Slot 6 | `31 6p 00 +0x54` | `1p 00 06 00 +0x4E` | `1p 00 06 00 +0x5E` | bank decoder below |
| Slot 7 | `31 6p 00 +0x57` | `1p 00 06 00 +0x50` | `1p 00 06 00 +0x60` | bank decoder below |
| Slot 8 | `31 6p 00 +0x5A` | `1p 00 06 00 +0x52` | `1p 00 06 00 +0x62` | bank decoder below |

Legacy raw-number banks:

```text
0                 Off
1..10239          Preset
10240..10495      User 1..256
10496..12543      Library 1..8, 256 each
```

M-generation decoder:

```text
0                 Off
1..10922          Preset
10923..12031      documented reserved gap
12032..12287      User 1..256
12288..16127      Library 1..15
16128..16382      Library 16, 1..255
16383 + extra=0   Library 16, 256
16383 + extra>0   Library 17+ extended banks
```

---

## 12. Modern EPFM container-fakta

### Performance ID

```text
bank = index // 128
slot = index % 128
ID   = 0x00400000 | (bank << 8) | slot
```

| Index | ID |
| ---: | ---: |
| 0 | `0x00400000` |
| 127 | `0x0040007F` |
| 128 | `0x00400100` |
| 255 | `0x0040017F` |
| 256 | `0x00400200` |
| 383 | `0x0040027F` |
| 384 | `0x00400300` |
| 512 | `0x00400400` |
| 639 | `0x0040047F` |


### Tail

After the first NUL terminator in the modern EPFM name area, tail length must satisfy `tail_len % 4 == 0`. A final 1–3-byte remainder may be trimmed only if every trimmed byte is `00`; otherwise export must fail closed.

---

## 13. Vad denna Reference *inte* påstår

- En target-koordinat från aktuell Editor/serializer bevisar **inte** i sig motsvarande Soundmondo source-koordinat.
- En Yamaha-dokumenterad source-koordinat bevisar **inte** i sig Y2L-encodingen.
- Filabsoluta offsets från kontrollerade tester är evidenskoordinater, inte produktionskonstanter.
- Fields marked only as current implementation/mapped target should be kept distinct from `ESP_VERIFIED` rows.

När ett nytt kontrollerat test identifierar en source- eller target-byte ska den läggas till här som en ny rad i stället för att fylla luckan genom analogi.
