# zx66 KiCad hardware

| folder | what it is |
|---|---|
| `original/` | Faithful KiCad port of the EasyEDA Pro project `Hardware/JiLiChuang_ZX66_2026-02-28.epro2` (core-nrf52, left, right). Unchanged design (MX hot-swap, TRRS jack). |
| `choc-v2/` | Low-profile key boards: Kailh Choc v2, Y moved to the right half, spacebar fixed, stabilizer cut-outs. |
| `core-nrf52-usbc/` | Core board **rev B**: the TRRS jack is replaced by a protected USB-C "link" port for the wired split. Same board for both halves. |
| `choc-v2-integrated/` | **Integrated halves**: the core rev B circuit as a reusable **top bar** on each Choc v2 half – no core board, no ribbon cable. Split edges on the half-pitch line so the halves rejoin into a one-piece board. One panel for both halves. |

A complete build = `choc-v2/left` + `choc-v2/right` + 2 × `core-nrf52-usbc` (or 2 × `original/core-nrf52` if you want to keep TRRS), **or** `choc-v2-integrated/left` + `choc-v2-integrated/right` (ordered as `choc-v2-integrated/panel`).

Open any `*.kicad_pro` with KiCad 10. Every project carries its own `fp-lib-table` / `sym-lib-table` / 3D models, so nothing has to be installed.

## Verification summary (kicad-cli 10.0.8)

| board | DRC errors | unconnected | sch↔pcb parity | ERC errors | notes |
|---|---|---|---|---|---|
| original/core-nrf52 | 2* | 0 | 0 | 0 | *vendor USB-C land pattern (as in the EasyEDA original) |
| original/left, right | 0 | 0 | 0 | 0 | original rules (6 mil copper-to-edge) |
| choc-v2/left, right | 0 | 0 | 0 | 0 | 0.15 mm clearance, **0.3 mm** copper-to-edge |
| core-nrf52-usbc | 0 | 0 | 0 | 0 | 0.3 mm copper-to-edge; USB-C outer GND pads trimmed to keep 0.25 mm from the locating posts |
| choc-v2-integrated/core-bar, left, right | 0 | 0 | 0 | 0 | 0.15 mm clearance, 0.3 mm copper-to-edge; `review_integrated.py` 0 issues |
| choc-v2-integrated/panel | 0 | 0 | – | – | no schematic (assembly of the two halves) |

Extra checks that were run: the ported schematics were compared pin-for-pin with the EasyEDA PCB netlist; an electrical review script (`tools/zx66gen/review_electrical.py`) checks matrix uniqueness, the LED chain, diode direction, decoupling, FPC pin-outs against the original and every net of the USB-C link circuit (0 issues). Ten review passes were done (scripted electrical check, independent electrical review, mechanical/DFM review, electrical datasheet check, assembly/manufacturing, system/firmware, the review-7 fixes, a second independent electrical review, layout/DFM and production-output passes), followed by the owner's assessment (review 11); their findings are listed under "Review fixes", "Review passes 4–6", "Review 7", "Review passes 8–10" and "Review 11" below. The review script also checks the crystal traces (length, layer, vias), the LDO capacitors and the plug-in capacitance.

### PCBWay standard capabilities

Checked with `tools/core_usbc/pcbway_check.sh` against [PCBWay's published standard capabilities](https://www.pcbway.com/capabilities.html): trace/space ≥ 0.1 mm, annular ring ≥ 0.15 mm, drill ≥ 0.2 mm (0.15 mm possible at extra cost), silkscreen line ≥ 0.15 mm and text ≥ 0.8 mm. PCBWay does not publish a copper-to-edge value; 0.3 mm was used (other fabs ask for 0.2–0.3 mm).

* `choc-v2/*`: pass.
* `core-nrf52-usbc`: pass. The USB-C vendor land pattern put the outer GND pads (1/12) 0.17 mm from the plastic locating posts; they are now 0.08 mm shorter on the post side (1.10 → 1.02 mm), which gives 0.25 mm (PCBWay minimum 0.2 mm) and leaves the solder tail area unchanged.
* `original/*` (kept as the faithful port): 4 mil track spacing (ok), copper 0.15 mm from the LED cut-outs and small EasyEDA silkscreen labels (< 0.8 mm) – fixed in `choc-v2` / `core-nrf52-usbc`.

## choc-v2 key boards

| item | original | choc-v2 |
|---|---|---|
| switch | MX, Kailh MX hot-swap | **Kailh Choc v2** (PG1353) + Kailh **CPG135001S30** hot-swap on the back |
| per-key LED | combined MX+LED footprint | separate **SK6812MINI-E** reverse mount through a 3.4 × 3.0 mm cut-out (same pads as the original) |
| decoupling | none | 10 µF at the VCC_RGB entry + 1 µF per LED row |
| diode | SOD-123F `SOD4002-SH` (LCSC C154996, now out of stock) | **1N4148W** SOD-123 (LCSC C81598, JLC Basic part), same land pattern, COL2ROW as before |
| mounting holes | M2 | **M2.5** (2.7 mm plated, courtyard for an ISO 7380 button head Ø 4.7 mm), same positions |
| Y key | left, ROW1 / LEFT_COL6 | **right, ROW1 / RIGHT_COL0** (free matrix position) |
| spacebar | 2.75u cap, switch 0.14 mm off centre, PCB 2.7 mm shorter than the cap, no stabilizer | **2.75u at 5.00–7.75u**, PCB covers the cap, **stabilizer cut-outs** |
| keys ≥ 2u | no stabilizers | LShift, Space, Backspace, Enter, MO(2) have stabilizer cut-outs (switch turned 90° so the socket clears them) |
| grid | off by up to 0.13 mm | exact 19.05 mm |
| halves | bottom rows overlapped (7.59u / 7.64u) | meet at 7.75u (bottom row) and 6.5u (Y row) |

Interface to the core board is unchanged (16-pin 0.5 mm FPC AFC01-S16FCA-00, same pin-out, same wire pads RGB/VCC50/VCC33/GND, same hole positions (now M2.5) except as noted below).

### Review fixes (key boards, pass 3 – mechanical/DFM)

* Courtyards added to the diode, FPC, wire-pad and mounting-hole footprints (they had none, so DRC could not see crowding).
* Left spacebar stabilizer turned 180° – its wire slot no longer leaves a 0.5 mm FR4 sliver at the outline step.
* RGB wire pads moved clear of the neighbouring hot-swap sockets.
* Right J1 (FPC) sits between the MO(2) stabilizer and the PgUp socket: only the 0.25 mm courtyard margins overlap (body gaps 0.34–0.9 mm). Accepted by a scoped rule in `right.kicad_dru`.
* Title text moved to the top margin (no longer crosses cut-outs); three fiducials per board (assembly side = back).

Not changed: holes H1/H4 are ~2.1 mm from the nearest keycap edge – an M2.5 button head (Ø 4.7 mm) reaches ~0.25 mm under the keycap outline in plan view; it sits below the keycap skirt, but check in the 3D model or screw from below.

**Moved (case designers note):** left FPC 2.6 mm left, LAlt switch turned 180°, split-edge switches (6, T, G, B) turned 180° so their socket stays on the PCB; right FPC 6.9 mm right, right wire pads 5.3 mm left, right H1 hole 3.2 mm right. The MX case/plate in `3D_Model/` does not fit: Choc needs a 1.2–1.5 mm plate with 13.8 mm cut-outs (drawn on `Eco2.User`, together with the stabilizer plate cut-outs) and a lower case.

## core-nrf52-usbc (rev B)

* **J2** USB-C link port (same receptacle as the main port) – UART over the D+/D- pins, both plug orientations tied. 4.7 kΩ series resistors into P0.22 / P1.00 (the old TRRS pins). TX/RX are swapped in firmware on the peripheral (nRF UARTE pins are remappable), so both halves use identical boards.
* **Input protection (review 11):** each USB-C VBUS goes TVS (SMF5.0A) → **TPS25200 eFuse** (U7 main port, U8 link port; input rated 20 V, output clamped at 5.25–5.55 V, shuts off above 7.6 V, current limit 1.2 A / 0.97 A set by R17 82 kΩ / R18 100 kΩ) → the rest of the board. Nothing rated below 20 V sits on the connector side any more: the nRF VBUS pin (5.8 V max), U3 and U9 (6 V max) only ever see the clamped output. The eFuses also soft-start the downstream capacitance, so only their 100 nF input caps load the port at plug-in.
* **Link power (review 11):** a half with main-USB power feeds the link cable: **U9 TPS2051B** (USB_VBUS → current limit 0.7–1.3 A, EN tied to its input) → Schottky **D62** → link VBUS. The receiving half takes it through its own U8 eFuse and D58 into its VBUS rail (charges its battery, powers its RGB). D62 keeps link-side transients and a peer's 5 V off U9; both halves powered at once is harmless (each D62 blocks the other). CC1/CC2 keep their 5.1 kΩ pull-downs, so a charger or PC plugged into the link port by mistake still only supplies 5 V. USBLC6-2SC6 ESD clamp on the link data pair.
* **Main port:** VBUS passes U7 and then Schottky D59 into the rail (diode-OR with the link port); the nRF VBUS (USB detect) pin only sees the main port (behind U7), so a charger on the link port or link power from the other half never looks like a host. **U6 USBLC6-2P6** (SOT-666, same die and pin-out as U5) clamps D+/D- right behind the connector.
* **Switched LED rail (VCC_RGB):** **U3 TPS2051B** (current-limited high-side switch, 0.6 ms soft start, 0.7–1.3 A short-circuit limit, 500 mA continuous) feeds the key-board LEDs (J3 pin 3) and LED2 from VBUS. EN = P0.03 with R9 100 kΩ pull-down: the LEDs stay off until the firmware turns them on, and their ~16 µF of decoupling no longer loads the USB port at plug-in.
* **Outline:** top 19 mm widened by 13 mm (7 mm in rev B, 6 mm more in review 11 for the eFuses and the link switch): the board is 43 mm wide at the top, 30 mm below it, and the USB-C connectors are 20.2 mm apart (room for cable overmolds). The E73 chip antenna keeps its original board edge and keep-out (L-shaped outline). Top-right hole moved 13 mm right (**case designers note**).
* Power traces stay 0.254 mm like the original design – limit RGB brightness in firmware (see below).
* Two short dangling stubs (old UART track ends) remain as DRC warnings; harmless at UART speeds.

### Review fixes (core rev B)

| finding (pass 2, electrical) | fix |
|---|---|
| no capacitors anywhere in the original design | 4.7 µF VBUS rail (C2, 10 µF until review 7), 10 µF XC6220 in (C3, net `LDO_IN`) and out (C4) – 1 µF until review 8, below the Torex minimum – 1 µF battery (C5) |
| TP4054 PROG 1 kΩ ⇒ ~1 A charge current (part rated 500 mA) | R4 = 5.1 kΩ ⇒ ~200 mA (3.3 kΩ / 300 mA until review 8) |
| a powered half could back-power an unpowered half through the ESD clamp's VBUS pin | USBLC6 VBUS pin left open, UART series resistors 4.7 kΩ |
| Schottky leakage could float USB_VBUS (false USB detect) | 100 kΩ (R15) + 4.7 µF (C1) on USB_VBUS |
| TVS parts carried the key diode's LCSC number | fields fixed (SMF5.0A) |
| key-board LEDs need ≥ 0.7·VDD data level, 3.3 V GPIO is marginal | LED2 (on VCC_RGB) re-drives the data through R16 330 Ω (review 8): wire **TP5 "RGB_OUT"** (core, bottom) to the key board's **RGB** pad. LED2 is now a WS2812B-V6 (V<sub>IH</sub> 0.55·VDD ≈ 2.6 V at 4.7 V), so the 3.3 V GPIO drives it with margin |

Pass 3 (mechanical/DFM): D58/D60 moved 1.5 mm away from the top-right M2 hole (screw head cleared the TVS by < 0.2 mm); D61/C2 placed next to the diode-OR; antenna keep-out also forbids vias; mounting holes excluded from BOM/position files; three fiducials.

BOM review (core): missing part numbers filled in (R1–R3, R5, R7–R10; R5 2.5 kΩ → standard 2.4 kΩ), status LEDs now KT-0603R (LCSC C2286, the original number was invalid), LED2 WS2812E (out of stock) → WS2812B-B-V6 (same 5050 4-pin pin-out), TVS SMF5.0A → Littelfuse C151296, R7 820 kΩ → YAGEO (UNI-ROYAL out of stock). Un-numbered references renamed for the BOM / position files: USB → **J1**, Keyboard → **J3**, BAT → **J4**, ON → **SW1**, VBus_LED → **LED3**. Mounting holes now M2.5; the top-left hole moved 0.5 mm left / 0.5 mm down so the screw head clears the USB-C shell (case designers note).

Known, not changed (inherited): Schottky drop (D57/D59 1N5819W, ~0.4 V at 0.3 A, ~0.6 V at 1 A) leaves ~4.4–4.6 V on the charger input and VCC_RGB from a good 5 V port – fine for charging and the SK6812 (≥ 3.7 V), marginal on weak ports; an ideal-diode IC (e.g. TPS2116/LM66100) would remove it. ROW0/ROW2 sit on P0.10/P0.09 (NFC pins) – firmware must configure them as GPIO (see Firmware impact).

### Review passes 4–6 (core rev B and key boards)

| pass | finding | fix |
|---|---|---|
| 4 electrical | the 32.768 kHz crystal (CL 12.5 pF) had **no load capacitors** (inherited) – LFXO runs ~200 ppm fast and out of spec | **C6/C7 20 pF C0G 0402** (LCSC C1554, Basic) on XL1/XL2, right at the crystal; the crystal traces were re-routed |
| 4 electrical | WS2812B-V6 data threshold | 0.55·VDD – the 3.3 V nRF output is fine (no change) |
| 4 electrical | README said 1 kΩ link series resistors | text fixed (4.7 kΩ) |
| 5 assembly | **SWD header H2 sits under the E73 module** – an assembled header would collide with the module | H2 excluded from BOM / position file (it is a pad set for pogo pins or a header soldered from below); its top side is now tented so no bare copper sits under the module |
| 5 assembly | Reserve_00/01 pin labels (0.8 mm text at 0.635 mm pitch) overlapped each other and the connector | VCC / GND labels kept at the pin-1 / pin-6 ends; the signal list moved to the bottom silkscreen behind each connector |
| 5 assembly | U5 (USBLC6, and U6 since review 7) are the only polarised core parts on KiCad (not EasyEDA/LCSC) footprints – their CPL rotation may differ from JLC's library | check pin 1 in the assembly preview (see open points) |
| 6 system | no firmware pin map, NFC/diode-direction/battery-divider details missing | pin map added under Firmware impact |
| 6 system | link cable carries no power (both halves are sink-only by design) | documented above; see open points for the rev C option |

### Review 7: inherited issues fixed (core rev B)

| finding | fix |
|---|---|
| **Q3 / R9 did nothing** – Q3 (AO3407) switched NRF_VDD to `POWER_OUT`, which went nowhere | Q3 removed. Its place takes **U3 TPS2051BDBVR** (LCSC C24593): VBUS → **VCC_RGB** (key-board LEDs via J3 pin 3, and LED2). EN = P0.03 (was Q3's gate); **R9 = 100 kΩ** EN pull-down (EN leakage is up to 0.5 µA, the old 2 MΩ could reach 1 V). C8 100 nF (C1525, Basic) at the U3 input. Gives firmware RGB power control (ZMK `ext-power`), a hard 0.7–1.3 A ceiling on LED current, and soft start |
| **USB inrush ~30 µF** on VBUS (core + key-board caps) vs the USB 2.0 limit of 10 µF | key-board caps now behind U3 (soft start limits their charge current to ~130 mA when enabled); C2 10 → 4.7 µF. At plug-in VBUS + USB_VBUS carry **C1 4.7 + C2 4.7 + C8 0.1 = 9.5 µF** (C3 – 10 µF since review 8 – sits behind D57 and is already charged from the battery; only a first plug-in with no battery fitted sees it too) |
| **no ESD protection on the main USB data lines** | **U6 USBLC6-2P6** (LCSC C15999) on D+/D-, 4 mm behind J1, VBUS pin open like U5. SOT-666 because no SOT-23-6 fits on the core; the GND pin has its own via under the body |

The key-board connector pin-out is unchanged; pin 3 now carries the switched VCC_RGB instead of raw VBUS (the key boards already call it VCC_RGB).

**LED power budget:** at full white 36 LEDs draw ~1.3 A through one FPC contact (rated 0.5 A) and 0.254 mm traces. **Cap total RGB current at ~250 mA in firmware** (brightness ≈ 20 %): with ~200 mA charging that keeps a half inside a USB 2.0 port's 500 mA (the board cannot read the CC advertisement, so it cannot know a stronger source is attached). **With link power (review 11) one port feeds both halves** (~2 × 450 mA while both charge with RGB on): use a USB 3 (900 mA) or USB-C (1.5 A) port; on a USB 2.0 port (500 mA) the two chargers alone take ~400 mA, so turn RGB off (or ≤ 40 mA per half) while both halves charge. U7 limits the total at ~1.2 A. U3 limits the rail to 0.7–1.3 A (500 mA continuous) as a backstop only – it is above the FPC contact rating.

### Review passes 8–10 (core rev B and key boards)

| pass | finding | fix |
|---|---|---|
| 8 electrical (independent) | **XC6220 caps out of spec** – Torex requires CIN 10 µF + CL 4.7 µF at 3.3 V (or 4.7 µF + 47 µF); the board had 1 µF + 1 µF (from review 2) | **C3/C4 = 10 µF 25 V X5R 0805** (C15850, Basic, same part as the key boards) |
| 8 electrical | **SK6812MINI-E polarity mark on the wrong corner** – the part's chamfer is GND (LCSC pin 1), the footprint's silk mark sat at pad 1 = VDD | silk mark moved to the GND corner on all 66 LEDs (generator, library, boards); pads unchanged |
| 8 electrical | Q2 AO3407 V<sub>GS(th)</sub> up to −3 V – barely on at LiPo voltages, the body diode carries the load | **Q2 = AO3401A** (C15127, Basic; R<sub>DS(on)</sub> specified at −2.5 V), same SOT-23 pin-out |
| 8 electrical | no capacitor on VCC_RGB on the core (TI: 10–100 nF at OUT; LED2 had none) | **C9 100 nF** at LED2 VDD |
| 8 electrical | LED2 DOUT drives the flying wire to the key board with no series resistor | **R16 330 Ω** (C25104, Basic) between LED2 DOUT and TP5 |
| 8 electrical | charging (~300 mA) + RGB (300–400 mA) + MCU exceeds 500 mA; 300 mA is > 1C for small cells | **R4 = 5.1 kΩ ⇒ ~200 mA**, firmware RGB cap 250 mA (power budget above) |
| 8 electrical | README: link RX pull-up back-feeds an unpowered peer and defeats peer detection; 230400 baud is marginal with 9.4 kΩ + clamp capacitance; TPS2051B limit is up to 1.3 A; Schottky drop understated | firmware notes rewritten (below), numbers corrected |
| 8 electrical | E73 module: no source confirms the REG1 DC/DC inductor is fitted | firmware note: keep the DC/DC off (below) |
| 9 layout | **32 kHz crystal trace XL2 (P0.01) was 56 mm long** with 4 vias, looping across the bottom layer (since review 4: C7 sat on the direct path) | C7 moved left of the crystal; **P0.01 3.1 mm, P0.00 1.6 mm, top layer, no vias**; review script now checks it |
| 9 layout | VCC_RGB (LED current pulses) and USB_VBUS ran on the bottom layer directly under the crystal | router no-go for new copper under the crystal and its load caps; checked by the review script |
| 9 layout | polarised parts whose JLC rotation is not guaranteed (their part number differs from the part the footprint came from) | assembly-preview checklist extended (open points) |
| 9 layout | power traces 0.254 mm (VCC_RGB ≈ 0.12 Ω, ~30 mV at 250 mA); vias tented both sides (incl. the GND vias under U5/U6) | no change needed |
| 10 production | Gerber/drill/position export of all three boards: closed outlines, 2 layers, 1.6 mm, drills ≥ 0.3 mm; key boards assembled on the **bottom** only (97 / 115 parts), core on the **top** only (48 parts); BOM ↔ position file match | ordering notes added (open points) |

Not changed (noted): the key boards have 10 µF + 1 µF per row instead of the SK6812 datasheet's 100 nF per LED (66 more parts – add them if LEDs flicker at high brightness). The TVS overshoot margin noted here is fixed in review 11.

### Review 11: owner's assessment (core rev B)

Decisions from the design-review page: 9 accepted as they were, 2 changes, 1 question, and the open link-power decision.

| item | decision | result |
|---|---|---|
| USB-C land pattern outside PCBWay rules (outer GND pads 0.17 mm from the posts) | fix | pads 1/12 of J1/J2 0.08 mm shorter on the post side → 0.25 mm; scoped DRC exception removed; PCBWay check passes |
| TVS clamp (6.4–9.2 V) above U3's 6 V max – and, found while fixing it, above the **nRF VBUS pin's 5.8 V max** | fix | TPS25200 eFuse behind each port (above); no part rated below 20 V on the connector side |
| link cable data-only | carry 5 V | U9 + D62 link source (above); top shoulder 6 mm wider to make room |
| battery size | set it | 502030 (~250 mAh) recommended, R4 unchanged (see open points) |
| FPC cable orientation | note it | kept under open points (pin n ↔ 17−n) |
| hot-swap sockets out of stock – can the switches be soldered to the pads? | question | **no**: the Choc v2 pins go through unplated 3.05 mm holes, and the socket's SMD pads sit 3.5 mm away from them. Soldering switches directly would need plated holes of ~1.2 mm, i.e. a different footprint without sockets. Hand-solder the sockets instead |

The eFuses add U7, U8, R17–R20, C10, C11; the link source adds U9 and D62 (same parts as U3 and D57–D59). One new Extended part (TPS25200, LCSC C128401).

## choc-v2-integrated (core bar on each half)

The core rev B circuit is laid out as a long, thin **core bar** that sits along the top edge of each Choc v2 half. There is no separate core board, no 16-pin FPC and no ribbon cable, and the halves are ordered together as one panel. The schematic, the routed bar and the build scripts are made so that the bar can be dropped into any other key layout.

| folder | content |
|---|---|
| `core-bar/` | the bar on its own (master copy): `core.kicad_sch` (the sheet), `core-bar.kicad_pcb` (22 × 92 mm, routed) |
| `left/`, `right/` | integrated halves: root sheet = `keys.kicad_sch` + `core.kicad_sch`; PCB = key board + bar |
| `panel/` | both halves in one outline for JLC (`zx66-panel.kicad_pcb`) + `fab/` Gerbers, BOM, CPL |
| `lib/` | `zx66` (key-board parts), `zx66core` (bar parts), 3D models, **`zx66.kicad_blocks/core-bar`** (KiCad 10 design block) |

Verification (kicad-cli 10.0.8): DRC 0 errors / 0 unconnected and schematic parity 0 on `core-bar`, `left` and `right`; ERC 0 errors; panel DRC 0 errors / 0 unconnected; PCBWay standard capabilities clean on all four; `tools/corebar/review_integrated.py` 0 issues; BOM review: all lines pass except the hot-swap socket (out of stock, as on the modular boards).

### Core bar

* **22 × 92 mm, every part on the back** (the side the sockets, diodes and LEDs are on: single-sided assembly).
* Left to right: main USB-C (J101) + eFuse U107 / ESD U106 / TVS D105 | link USB-C (J102) + U108 / U105 / D104, link 5 V source U109 + D106 | **E73 module with its antenna on the top edge** (copper keep-out on both layers, as on the core board) | crystal under the module's XL pins, charger U102, LDO U110, LED switch U103, battery connector J103, power switch SW101, reset SW102, status LEDs.
* **SWD:** four test pads on the **top** side above the module (TP101 3.3 V, TP102 SWDIO, TP103 SWCLK, TP104 GND, 2.8 mm pitch, silkscreen labels VDD / SWDIO / SWCLK / GND) – reachable before the plate goes on.
* Changes against core rev B (same circuit otherwise, references +100: U1 → U101, C1 → C101 …):
  * removed: J3 (16-pin FPC), Reserve_00/01 (6-pin FPCs), H2 (SWD header → test pads), TP5 (RGB wire pad), the core's four mounting holes;
  * **LED2 stays a WS2812B-B-V6** (LED102, 5050, on the back, shining into the case): its data input switches at 0.55 × VDD (~2.5 V on VCC_RGB), which the nRF's 3.3 V output meets with margin (VOH ≥ 2.9 V). An SK6812MINI-E here – tried to share the key LEDs' part – needs 0.7 × VDD (~3.2 V) and was a fault; `review_integrated.py` now rejects it. LED102 re-drives the data at VCC_RGB level through R116 to the key LEDs;
  * **U6 USBLC6-2P6 → USBLC6-2SC6** (U106, the same part as U105);
  * **R7 820 kΩ (Extended) → R107 510 kΩ + R106 300 kΩ in series** (both Basic): divider 2 M / 2.81 M = 0.712 instead of 0.709 (+0.35 %, inside the resistor tolerance – no firmware change);
  * **designators:** the bar's references are the core's +100, with the EasyEDA holdovers fixed – U110 is the XC6220 regulator (was Q1/Q101), SW102 the reset button (U4/U104), Y101 the 32.768 kHz crystal (CRYSTAL1), D101–D106 the Schottky/TVS diodes (D57–D62, numbered on from the key diodes), J103 the battery connector and R106 the divider's second resistor (closing the gaps left by removed parts). The modular `core-nrf52-usbc` board keeps its old names;
  * 15 unique JLC Extended parts for a whole half (core rev B alone had 18).
* **Interface** (the bar's contract with a key layout): one via per net 0.8 mm above the bar's bottom edge, y = 21.2 mm from the bar's top edge, x from its left edge:

  | x (mm) | 32.0 | 33.0 | 34.0 | 35.0 | 36.0 | 39.0 | 40.0 | 41.0 | 42.0 | 53.5 | 54.5 | 55.5 | 56.5 | 57.5 | 58.5 | 59.6 | 60.7 | 61.9 |
  |---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
  | net | ROW0 | ROW1 | ROW2 | ROW3 | COL1 | P0.04 | COL7 | P0.08 | COL6 | COL5 | COL4 | COL3 | ROW4 | COL0 | COL2 | VCC33 | RGB_OUT | VCC_RGB (0.8 mm via) |

  GND: the key board's pours. P0.04 / P0.08 are spare GPIOs (encoder, OLED …) and VCC33 the 3.3 V rail; unused on the zx66 halves.
* Reusing the bar in another layout:
  * **script:** `python3.11 tools/corebar/place_bar.py core-bar/core-bar.kicad_pcb YOUR.kicad_pcb X Y` copies footprints (with their schematic links), tracks, vias, the antenna keep-out and silkscreen as one locked group `core-bar`, with the bar's top-left corner at (X, Y) – the top edge of the bar must be the board edge. Add `core.kicad_sch` as a sheet named `core` (sheet pins = the interface nets) and route the key matrix to the interface vias. `tools/corebar/build_halves.sh` is the complete flow used for the zx66 halves.
  * **KiCad GUI:** the design block `lib/zx66.kicad_blocks/core-bar` holds the sheet and the routed layout (no outline, no pours). Add `lib/zx66.kicad_blocks` under *Preferences → Manage Design Block Libraries*. This block was generated by `tools/corebar/make_block.py`; only the scripted path was tested here (no KiCad GUI in this environment).

### Integrated halves

* **Size:** left 152.6 × 123.3 mm, right 166.9 × 123.3 mm (the modular key boards are 105.3 mm tall: +18 mm for the bar). Same key positions as `choc-v2`.
* **Top mounting holes moved up 18 mm** with the top edge (they stay 2.6 mm from it); bottom holes unchanged (**case designers note**).
* **Split edge on the half-pitch line:** every step of the split edge is exactly 9.525 mm from the neighbouring key centres (it was 9.08 mm). Butted together, the halves form a one-piece board with an unbroken 19.05 mm grid – checked row by row by `review_integrated.py` (0.000 mm). The steps also lock the halves against sliding.
* **Bar position:** left half bar at x = 60–152 mm (main USB-C at 48 mm and link USB-C at 64 mm from the board's left edge, antenna 50 mm from the split edge); right half bar at x = 32–124 mm from the split corner (USB-C at 25 / 41 mm from the left edge of the board's bounding box, antenna 43 mm from the split edge). Both USB-C receptacles stand 1.1 mm proud of the top edge.
* **Firmware matrix unchanged:** every key sits at the same (row, column) as on the modular boards (LEFT_COLk / RIGHT_COLk → COLk) and every nRF pin drives the same line as on core rev B (checked by `review_integrated.py`). The LED chain is LED102 on the bar + the key LEDs, as before (31 / 37 pixels).
* **Battery:** under the key board, cable to J103 (2-pin 1.25 mm, bar back side). Slide switch SW101 and reset SW102 are on the bar's back side – give them openings in the bottom case.
* **Battery placement (proposal, see the review page):** a 502030 (5 × 20 × 30 mm, ~250 mAh, protected) on the **top** side of the bar, to the right of the module and at least 5 mm from it (left half x ≈ 96–126 mm, right half x ≈ 73–103 mm from the board's left edge, y within the bar). That side of the bar carries only tracks and vias and sits under the case lid, not the plate, so the cell adds no height under the board. Its lead has to reach J103 on the back; the alternative under review is two plated solder pads (BAT+ / BAT−) in place of J103.

### Panel (`panel/`)

* Left half + right half turned 180°, straight bottom edges facing each other across a 2 mm slot, **three 5 mm breakaway tabs** with 0.5 mm mouse bites set 0.15 mm into each board edge (snapped, the edge is flush or slightly recessed; file the bumps flush). 171.8 × 248.6 mm, 2 layers, 1.6 mm. Not panelled split-edge to split-edge: a milled gap cannot follow the interlocking steps without moving the split edges.
* Right-half references have the suffix `_R`. `fab/zx66-panel-gerbers.zip`, `fab/zx66-panel-bom.csv`, `fab/zx66-panel-cpl.csv` (JLC format; **all 322 placements on the bottom**; SW101 is through-hole). Regenerate with `tools/corebar/jlc_fab.py`. Check every rotation in JLC's preview (same list of polarised parts as the core and key boards below).
* **Order:** 5 panels, assembly of **2 panels** (JLC's minimum – that is two keyboards' worth of electronics). Confirm in the quote how JLC counts the designs: self-made panels with up to 4 designs carry no stencil surcharge, but JLC may add a "different designs" PCB fee.
* **Estimated cost (JLC, without shipping, sockets, batteries, switches, keycaps, case):** parts for 2 panels ~$63 (live JLC prices, sockets excluded), Extended-part fees 15 × $3 = $45, setup + stencil ~$10–20, joints ~$4, 5 bare panels ~$30–50 → **~$155–185 for two keyboards** (modular build: ~$165–190 for one, ~$230–260 for two).

### Rejoining the halves (magnetic, case)

* The PCB edges of the two halves touch along the whole stepped split line. Keep everything on the split side inside the PCB outline: the case wall under the PCB, the plate ending flush with the edge (2.6 mm of plate beside the 13.8 mm switch openings).
* Magnets: e.g. 4 × 6 × 3 mm per half, poles paired, in the walls of the vertical steps (19 mm long faces). Keep them away from the antenna area (top edge around the module, see positions above) and from the slide switch.
* Electrically nothing is needed: each half keeps its battery and the halves talk over BLE (or the link cable).

## 3D models / test-fit prints

`choc-v2/lib/3d` and `core-nrf52-usbc/lib/3d` hold the non-KiCad models; the rest come from KiCad's own library (`${KICAD10_3DMODEL_DIR}`). Ready-made exports (after the final DRC): **`step/zx66-left.step`, `step/zx66-right.step`, `step/zx66-core-nrf52-usbc.step`**; integrated variant: **`step/zx66-integrated-left.step`, `step/zx66-integrated-right.step`, `step/zx66-integrated-core-bar.step`, `step/zx66-integrated-panel.step`**. Re-export with *File → Export → STEP* (or `kicad-cli pcb export step --subst-models`).

* Kailh CPG135001S30 socket: marbastlib (CERN-OHL-P).
* **Switch body: Kailh Choc *V1* model (kiswitch, CC-BY-SA)** – no open Choc v2 model was available. Same 15 mm housing footprint, but the v2 stem/height differ: replace `lib/3d/SW_Kailh_Choc_V1.stp` with Kailh's Choc v2 STEP before final case work. It sits on a board-only `K*` footprint on the front, together with the 13.8 mm plate cut-out.
* E73 module and SS12D07 slide switch: dimensioned STEP blocks (13 × 18 × 2 mm, 8.6 × 3.6 × 3.5 mm, made by `tools/core_usbc/step_box.py`). USB-C, FPC, JST-GH, buttons: closest KiCad library parts (body dimensions close, not the exact LCSC parts).

## Firmware impact

Core pin map (same on both halves; E73 pin → nRF52840 GPIO):

| signal | GPIO | | signal | GPIO |
|---|---|---|---|---|
| COL0 | P1.13 | | ROW0 | **P0.10** (NFC2) |
| COL1 | P1.02 | | ROW1 | P1.06 |
| COL2 | P1.10 | | ROW2 | **P0.09** (NFC1) |
| COL3 | P0.29 | | ROW3 | P1.04 |
| COL4 | P0.31 | | ROW4 | P0.02 |
| COL5 | P0.30 | | RGB data (LED2 DIN) | P0.20 |
| COL6 | P0.05 | | link UART | P0.22 / P1.00 |
| COL7 (right half only) | P1.09 | | battery sense | P0.28 / AIN4 |
| status LED (LED1, active high) | P1.11 | | **RGB power enable** (U3 EN, active high) | P0.03 |
| reset button | P0.18 (nRESET) | | USB detect | VBUS pin |

* Diode direction **COL2ROW** (switch on the column, diode cathode on the row). Left half uses COL0–COL6.
* **P0.09/P0.10 are NFC pins**: enable them as GPIO (ZMK: `&uicr { nfct-pins-as-gpios; };` / older `CONFIG_NFCT_PINS_AS_GPIOS=y`; RMK/embassy: `nfc-pins-as-gpio` feature) or ROW0/ROW2 will not work.
* Battery divider 820 kΩ / 2 MΩ (ratio 0.709, 4.2 V → 2.98 V): ZMK `voltage-divider` with `output-ohms = <2000000>; full-ohms = <2820000>;`. Use a long SAADC acquisition time (≥ 40 µs, the source impedance is ~580 kΩ).
* 32.768 kHz crystal with load caps from this revision: LFXO can be used (ZMK default `CONFIG_CLOCK_CONTROL_NRF_K32SRC_XTAL`). On boards built before C6/C7 were added use the RC oscillator (`..._K32SRC_RC`).
* Reset on P0.18 needs `PSELRESET` set in UICR (the Adafruit nRF52 bootloader and ZMK/RMK board files do this).

* Y moved: left `ROW1, COL6` is empty, right `ROW1, COL0` is Y – update the keymap (RMK `keyboard.toml` / ZMK keymap).
* Rev B link port: wired split over UART on P0.22/P1.00 (central TX=P0.22 RX=P1.00, peripheral swapped). RMK: "Wired split (serial)" with `embassy_nrf` BufferedUarte. **Use 115200 baud** (4.7 kΩ series resistors on each side + clamp capacitance give ~1 µs edges). **RX with a pull-down (not a pull-up)**: a powered peer's idle-high TX pulls it up, no peer reads low – a pull-up would hide the peer and push ~0.15 mA into an unpowered half. Let the central drive TX idle-high (or pulse it) to announce itself; the peripheral enables its TX only after it has seen RX high.
* **Link power (review 11):** whichever half has main USB powers the other over the link cable; no firmware involved. The powered half's RGB rail (U3) still needs P0.03 high. Its 5 V rail sits at ~4.15–4.2 V (two Schottky drops + the switches), so its battery charges to ~4.1 V (~90 %) over the link – plug it in directly for a full charge.
* RGB: data comes from the core's TP5 RGB_OUT pad (LED2 re-drives P0.20 at 5 V level through R16); cap the total RGB current at ~250 mA (see power budget). Chain: LED2 on the core is pixel 0, then 30 (left) / 36 (right) key LEDs – 31 / 37 pixels per half. The right chain starts at LED7 (LED7 → LED1 → LED8 … LED36), so per-key RGB indices do not follow the reference order.
* **Left half: core COL7 (P1.09) is not connected** on the left key board – leave it out of the left matrix (or give it a pull).
* **Keep the nRF52840 REG1 DC/DC disabled** unless you have confirmed that your E73 module has the DC/DC inductor fitted (Ebyte's documents do not say so; DCCH/pin 25 is the unused REG0 output). ZMK: do not set `CONFIG_BOARD_ENABLE_DCDC`, `&reg1 { regulator-initial-mode = <NRF5X_REG_MODE_LDO>; };`. Enabling it without the inductor stops the chip from running.
* **RGB power (rev B, review 7): the LEDs are off until P0.03 goes high.** ZMK: `ext-power { compatible = "zmk,ext-power-generic"; control-gpios = <&gpio0 3 GPIO_ACTIVE_HIGH>; init-delay-ms = <10>; };` (RGB underglow then switches it with the lights); RMK/other: drive P0.03 high before sending LED data. VCC_RGB only exists with USB/charger power on that half. Keep the RGB data line low while the rail is off (an idle SPI/I2S line is low), so P0.20 does not feed LED2 through its data input.

**Integrated halves (`choc-v2-integrated`):** the pin map, matrix and LED chain above are unchanged (LED102, a WS2812B-B-V6 as on core rev B, is pixel 0 in place of LED2). Differences: the battery divider is 2 MΩ / (510 kΩ + 300 kΩ) = 0.712 – `full-ohms = <2810000>` if you want it exact (the old value reads 0.35 % high, well inside the resistor tolerance); SWD is on the top-side test pads TP101–TP104; P0.04 and P0.08 reach the bar's interface vias as spare GPIOs (unconnected on the zx66 halves).

## Open points to check before ordering

* Stabilizers: cut-outs follow marbastlib `STAB_choc_2u` (±12 mm, plate-mount low-profile stabs, e.g. Kailh Choc v2 / Gateron KS-33). Check against the stabilizers you buy.
* **BOM review:** see [`BOM_REVIEW.md`](BOM_REVIEW.md) – every line checked against live JLCPCB/LCSC data (part number exists, MPN, package, value, stock, Basic/Extended) and BOM ↔ position file. All lines pass except the hot-swap socket.
* **Hot-swap socket Kailh CPG135001S30 (LCSC C5333465): 0 in stock at JLCPCB and LCSC** at the time of the review. Options: ask PCBWay to source it (they buy from several distributors), consign sockets you buy (keyboard shops sell them for ~0.10 USD), or assemble without sockets and hand-solder them (large SMD pads, easy).
* Through-hole parts on the core: the slide switch needs hand soldering or THT assembly. The 4-pin SWD pads (H2) sit **under the E73 module** and are not in the BOM: flash the bootloader once with pogo pins or a header soldered from the bottom side.
* **Assembly preview (JLCPCB/PCBWay):** JLC rotates each part to *its* library footprint for that part number, so check pin 1 / polarity of every polarised part whose footprint came from a different part:
  * core: **U3, U9** (TPS2051B on the XC6220's SOT-25), **U7, U8** (TPS25200 on KiCad's WSON-6 2×2 – check pin 1 and the thermal pad), **D62** (1N5819W), **U5** (KiCad SOT-23-6), **U6** (KiCad SOT-666), **D60/D61** (SMF5.0A TVS – reversed, it shorts 5 V), **LED1/LED3** (KT-0603R), **LED2** (WS2812B-V6 on the WS2812E footprint);
  * key boards: the **1N4148W diodes** (on the original SOD4002 footprint), the **SK6812MINI-E LEDs** (chamfer = GND = the silk-marked corner) and the hot-swap sockets – all on the back.
  * D57–D59, Q1, Q2, U2 and the connectors use footprints of their own part (or the same family) and the original design's orientation.
* **Ordering:** 2 layers, 1.6 mm. Key boards: assembly on the **bottom** side only. Core: assembly on the **top** only (SW1 is through-hole – hand solder or THT service). Export the position files with `kicad-cli pcb export pos --format csv --units mm --side both` and check every rotation in the fab's preview.
* **Battery:** use a protected 1S LiPo **502030 (5 × 20 × 30 mm, ~250 mAh)** – it fits under the 37 × 45 mm core, and the ~200 mA charge current set by R4 = 5.1 kΩ is 0.8C. Any protected cell of **≥ 200 mAh** works with R4 unchanged; for a smaller cell (e.g. 301230, 110 mAh) change R4 to 10 kΩ (~100 mA, LCSC C25804). Connector: 2-pin 1.25 mm (J4); check the lead polarity against the **VCC** mark before plugging in, sellers wire them both ways.
* **FPC cable:** the nets only line up if core J3 pin n meets key-board J1 pin 17−n (both connectors turned 180°, core on top, key board on the bottom – as in the original design). Pick the cable contact type (same-side / opposite-side) to match your stack-up before ordering.
* Case: keep metal, the battery and screws away from the E73 antenna end (board edge at the module's chip antenna, marked by the keep-out). Use a LiPo with its own protection circuit (the core has none); the battery + lead goes to the J4 pad marked **VCC**. The battery only charges with the slide switch **on** (SW1 sits between battery and charger).
* Ask for 5 mm rails or a panel (parts sit close to the edges).
* Hand-routed vs generated: the key boards and the rev B additions were routed by `tools/zx66gen/gridroute.py` (A* grid router). They are DRC-clean but not "pretty"; feel free to tidy in KiCad.

## Tools

* `tools/epru2kicad` – EasyEDA Pro v2 (`.epro2`) → KiCad converter and the netlist comparison used to verify the port.
* `tools/zx66gen` – Choc v2 board generator, schematic generator, grid router, finishing scripts, review script.
* `tools/core_usbc` – core rev B build (placement, incremental routing, stitching, schematic edit, PCBWay check).
* `tools/corebar` – integrated variant: core bar sheet (`corebar_sch.py`, `rootsheet.py`), bar placement + routing (`corebar_pcb.py`, `corebar_build.sh`), `place_bar.py` (copy the bar into any board), `make_block.py` (KiCad design block), the integrated halves (`build_halves.sh` with `gen_choc.py`'s integrated mode), `panelize.py`, `jlc_fab.py`, `review_integrated.py`.
