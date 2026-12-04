# Wired and wireless options for zx66

Assessment, written while designing core board rev B (`Hardware/kicad/core-nrf52-usbc`).

## What the hardware does (rev B)

Each half has its own core board (nRF52840 module E73-2G4M08S1C, battery charger, two USB-C ports):

| port | used for | notes |
|---|---|---|
| **USB** (main) | host connection (USB HID), firmware flashing (UF2 after a one-time SWD bootloader flash), battery charging | the only port the nRF sees as USB |
| **LINK** | wired split between the halves (UART over the D+/D- wires), can also charge | protected against a charger/PC being plugged in by mistake: it only *receives* 5 V (diode-OR, CC pull-downs), ESD + series resistors on the data pins. Neither half sources 5 V, so **the link cable carries data only** |

Charging: both ports charge the battery (TP4054, through the VBUS rail). Flashing: main port only.

## Supported configurations (same PCBs, firmware choice)

| mode | host ↔ keyboard | half ↔ half | firmware (RMK) |
|---|---|---|---|
| fully wired | USB cable to the central half | USB-C link cable (UART); the peripheral runs on its own battery (or its own USB/charger) | "Wired split (serial)" |
| hybrid | USB cable to the central | BLE | BLE split, central on USB |
| fully wireless | BLE to the host | BLE | BLE split |
| wireless with dongle | BLE to a USB dongle | BLE | BLE split + `dongle` feature |

RMK supports all four on nRF52840 (`docs/.../split_keyboard.mdx`, `features/dongle.md`, example `examples/use_rust/nrf_dongle`). ZMK supports the BLE ones and dongles; ZMK's wired split support is newer/limited – check before relying on it.

## Wi-Fi?

Not with this hardware: the nRF52840 has BLE / IEEE 802.15.4 / Nordic proprietary 2.4 GHz radio, no Wi-Fi. Wi-Fi is also a poor fit for keyboards (power, latency, no direct HID path). What keyboards call a "2.4 GHz dongle" is a small USB board that receives BLE or a proprietary 2.4 GHz link.

## Which wireless topology is "the norm"?

Two common patterns:

1. **Central half + peripheral half, host over BLE (or USB).** Default in ZMK/RMK, no extra hardware. The central half does the most radio work, so its battery drains faster (often several times faster than the peripheral).
2. **Dongle as central, both halves peripherals.** The dongle (USB-powered) talks to the host over USB and to both halves over BLE. Both halves then have the same, long battery life; host connection is reliable (BIOS, locked-down PCs, no host Bluetooth). Cost: an extra board, and the keyboard is unusable without the dongle unless you also keep a normal BLE profile. ZMK documents this as "the dongle takes on the role of central"; latency rises by about 1 ms for the former central.

A third variant (RMK's `nrf_dongle` example) keeps a central half and has the dongle relay the central's reports – halves talk BLE to each other, central talks BLE to the dongle, dongle talks USB to the host. Battery life is like pattern 1, but the dongle gives a reliable host link.

**Recommendation for zx66:** BLE split by default (pattern 1) with the USB-C link for wired use; add a dongle (pattern 2 for battery life, or RMK's relay variant) only if host Bluetooth is a problem.

## Dongle hardware

Off-the-shelf nRF52840 USB dongles that run Zephyr/ZMK or embassy/RMK firmware:

* Nordic **nRF52840 Dongle (PCA10059)** – USB-A stick, button + LEDs, built-in USB bootloader.
* **Makerdiary nRF52840 MDK USB Dongle** – USB-A stick, ships with a UF2 bootloader, exposed reset/SWD.
* splitkb **Halcyon dongle**, or any nice!nano-style board on a USB cable.

**Reusing a zx66 core board as the dongle also works**: it already has the nRF52840, USB-C and a bootloader path. Flash dongle firmware, leave the battery and FPC unpopulated (or ignore them). That keeps one board design for everything. A purpose-built USB stick is smaller, but there is no technical reason you need one.

## What other boards do

* nice!nano-based ZMK splits (Corne, Sofle, Lily58 wireless): BLE split, USB-C only for charging/flashing and optional host connection; dongle optional.
* Dygma Defy: halves connected by a cable *or* wireless (RF to a neuron/dongle), USB-C to the host.
* ZSA Moonlander / original Corne / QMK boards: wired only (TRRS or USB-C between halves).
* Glove80: wireless split (BLE), many users add a dongle for battery life.

So one PCB that does "fully wired" and "fully wireless" (with an optional dongle) is a common and reasonable design.
