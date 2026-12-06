**What this is:** a reference parts list for one AlgaLife PBR: a 5 L bench reactor with an ESP32 logger, an optical-density sensor, a temperature probe, and a pH probe.
**Who it is for:** anyone planning a build, checking a shopping list, or reviewing what the design needs. It is not a kit, and nothing here has been bought or built.
**Status:** design reference only. No physical AlgaLife PBR has been built or tested.

# Bill of materials

This page lists the parts for one 5 L bench reactor. It is a **reference parts list**, not a kit. There is no bag of parts, no printed circuit board, and no promise that every part fits together out of the box. The build is described in [assembly.md](assembly.md), and the connections are in [wiring.md](wiring.md).

Prices are rough retail guesses for Indonesia in 2026, in Indonesian rupiah (IDR). Every parts price column is headed **estimate, check locally** because shop prices, shipping, and the exchange rate change. **These are not quotes.** Check with a local shop before you plan a budget.

No parts have been ordered, no reactor has been built, and no price has been checked with a seller. The totals below are arithmetic on estimates, not receipts.
Prices are for the quantity shown, not per piece.

Part names are the pin-compatible parts used in the reference design. Substitutes are fine if the electrical ratings and pinout match. Many parts can be salvaged or borrowed; see [Salvage and borrowed parts](#salvage-and-borrowed-parts).

## Required electronics

These parts are enough for one logger: ESP32, optical-density circuit, temperature probe, and pH input. The enclosure and power parts are included here because the electronics need them.

| Part | Quantity | Approx. price (IDR) — estimate, check locally | Notes |
| --- | --- | --- | --- |
| ESP32 DevKit V1, 30-pin | 1 | 75,000 | 3.3 V logic. USB powered. Any board with the same 30-pin layout should work; check the pin labels. |
| 750 nm LED, 5 mm | 1 pack of 5 | 5,000 | Near-infrared. Do not stare into it. The pack gives spares. |
| BPW34 photodiode | 2 | 30,000 | One spare. Wide acceptance angle, so the holder must be light-tight. |
| MCP6002 dual op-amp | 1 | 12,000 | One half is used for the photodiode amplifier. 3.3 V supply. |
| 2N2222 NPN transistor | 2 | 4,000 | Low-side switch for the LED. One spare. |
| Resistor set: 1 kΩ, 4.7 kΩ, 10 kΩ, 1 MΩ | 1 set | 10,000 | Transistor base, LED current limit (10 kΩ), DS18B20 pull-up, amplifier feedback, and the pH divider. Two 10 kΩ in series make the 20 kΩ for the divider. |
| Capacitor set: 10 pF, 100 nF | 1 set | 5,000 | 10 pF across the 1 MΩ feedback. 100 nF for the pH divider and op-amp supply decoupling. |
| DS18B20 waterproof temperature probe | 1 | 22,000 | 1-Wire data on GPIO4, with a 4.7 kΩ pull-up to 3.3 V. |
| Analog pH probe with PH-4502C board | 1 set | 180,000 | Board needs 5 V. Its output must go through a divider before the ESP32. Two-point calibration is required. |
| Breadboard or perfboard | 1 | 25,000 | For building and checking the circuits. Perfboard is more durable for the final build. |
| Dupont wires | 1 set | 20,000 | For breadboard tests. |
| Enclosure, about 15 × 10 × 6 cm | 1 | 45,000 | Splash-resistant, not submersible. Must fit the board, the pH board, and the glands. |
| PG7 cable glands | 3 | 15,000 | For the USB cable, the temperature probe cable, and the pH cable. |
| 5 V 2 A USB power adapter and cable | 1 | 45,000 | Powers the ESP32. The pH board also needs 5 V. |
| Sealant, heat-shrink, zip ties | 1 set | 30,000 | For strain relief and splash protection. |
| 1 cm optical sample holder | 1 | 20,000 | A cuvette holder (plus a 1 cm cuvette if it needs one), a 3D-printed block, or a small box with slots. The 1.0 cm light path must be fixed. |
| Black paint or black tape | 1 | 10,000 | Matte black inside the holder and lid. |
| **Subtotal, required electronics** | | **about 550,000** | Rounded. The sum of the rows above is about 553,000 IDR. Check locally. |

## Optional CO2 sensor

The CO2 sensor is optional. Without it, the firmware logs an error for CO2 and keeps publishing the other readings.

| Part | Quantity | Approx. price (IDR) — estimate, check locally | Notes |
| --- | --- | --- | --- |
| Sensirion SCD40 or SCD41 breakout | 1 | 450,000 | 3.3 V, I2C address 0x62, SDA on GPIO21, SCL on GPIO22. Keep it dry; it is not waterproof. |
| **Subtotal, optional CO2** | | **about 450,000** | One breakout, usually with headers and pull-ups fitted. Check the board. |

## Vessel and air

This is the reactor itself. Use what you already have where you can. If the algae is for eating, choose a container intended for food contact and clean it properly; see [the safety page](../docs/safety.md).

| Part | Quantity | Approx. price (IDR) — estimate, check locally | Notes |
| --- | --- | --- | --- |
| 5 L clear container | 1 | 40,000 | Wide-mouth jar, carboy, or food-grade bucket. Clear so light reaches the culture. Must allow sampling and cleaning. |
| Small aquarium air pump | 1 | 45,000 | For mixing and a little CO2 from the air. This is not a CO2 enrichment system. |
| Air stone | 1 | 10,000 | Fine bubbles mix the culture. |
| Air tubing | 1 | 10,000 | Silicone or aquarium air line, long enough to reach the vessel. |
| Check valve | 1 | 10,000 | Optional; included in the subtotal below. Stops water siphoning back into the pump when the pump stops. |
| **Subtotal, vessel and air** | | **about 115,000** | Only if you do not already have a jar, pump, and tubing. |

## Calibration consumables

These are used up during calibration. They are separate from the electronics total. The procedure is in [the calibration protocol](../docs/calibration-protocol.md).

| Part | Quantity | Approx. price (IDR) — estimate, check locally | Notes |
| --- | --- | --- | --- |
| pH 4.00 buffer | 1 bottle | 25,000 | Low buffer. Pair with pH 7 for a neutral culture; use it as the third check for Spirulina. |
| pH 7.00 buffer | 1 bottle | 25,000 | Middle buffer. Use it in either pair. |
| pH 10.00 buffer | 1 bottle | 30,000 | High buffer. Pair with pH 7 for Spirulina; use it as the third check for a neutral culture. |
| Distilled water | 1 bottle | 10,000 | Rinsing the probe and glassware between buffers and samples. |
| GF/C glass-fibre filters | 1 pack | 150,000 | For the dry-weight dilution series. |
| Filter funnel and flask | 1 set | 100,000 | For filtering the samples before drying. |
| **Subtotal, calibration consumables** | | **about 340,000** | Enough for one calibration round. Buffers and filters get used up. |

## Lab equipment, borrow if possible

Dry weight needs a balance and a drying oven. These are usually borrowed from a school or lab. They are **not** in any total on this page.

| Part | Quantity | Approx. price (IDR) — estimate, check locally | Notes |
| --- | --- | --- | --- |
| Balance, 0.001 g resolution or better | 1 | not counted — borrow or ask for a quote | Needed for dry weight. The calibration protocol assumes a 0.1 mg balance; a 0.001 g (1 mg) balance is the least precise acceptable, and it adds uncertainty. If you buy one, get a local quote; prices vary widely. |
| Drying oven | 1 | not counted — borrow or ask for a quote | Temperature and time are set by the calibration protocol. If you buy one, get a local quote. |

## Tools not counted

These are not in the BOM total. A multimeter is needed for the first power-up checks.

| Part | Quantity | Approx. price (IDR) — estimate, check locally | Notes |
| --- | --- | --- | --- |
| Digital multimeter | 1 | not counted | Measures voltage, resistance, and continuity. Required before connecting the ESP32. |
| Soldering iron and solder | 1 | not counted | For headers and perfboard joints. |
| Drill and bits | 1 | not counted | For the PG7 gland holes. |
| Screwdrivers, pliers, wire strippers | 1 set | not counted | General assembly. |

## Rough totals

The headline figure is about **Rp 550,000** for the required electronics. The optional parts are separate.

| Group | Rough total (IDR) | Notes |
| --- | --- | --- |
| Required electronics | about 550,000 | Includes the enclosure, glands, and power adapter. |
| Optional CO2 sensor | about 450,000 | Only if you want CO2 logging. |
| Optional vessel and air | about 115,000 | Only if you do not already have them. |
| Calibration consumables | about 340,000 | Used up during calibration; not part of the electronics total. |
| Balance and drying oven | not counted | Borrow from a lab, or ask for a quote. |
| Tools | not counted | Multimeter, soldering iron, drill, and hand tools. |

Adding the optional CO2 sensor and the vessel and air parts brings the hardware to roughly **Rp 1,100,000** before calibration consumables, shipping, tools, and lab equipment. Calibration consumables add roughly **Rp 340,000** when you are ready to calibrate. These are rough sums of rough estimates, not quotes.

The hardware totals exclude:

- shipping, import duty, and taxes;
- tools and test gear;
- calibration consumables;
- the balance, drying oven, and other lab equipment;
- culture, medium, water, and consumables for growing algae;
- spare parts beyond the ones listed.

## Salvage and borrowed parts

Many parts do not need to be new. A USB adapter, a clear jar, an aquarium pump, an enclosure, and a multimeter are often already in a workshop or can be borrowed. Check that salvaged parts meet the ratings: 5 V at 2 A for the adapter, 3.3 V logic for the ESP32, and the right resistor values for the analog circuits.

Borrowing the balance and drying oven is better than buying them for one calibration. Ask a school, university, or lab. This list is a starting point, not a rule.

## Before you buy

- Read [wiring.md](wiring.md) and [assembly.md](assembly.md) so you know what each part is for.
- Check the pH board's output voltage with a multimeter before connecting it to the ESP32. Some boards behave differently from the description.
- Buy two BPW34 photodiodes. They are easy to damage while bending the leads.
- The LED is near-infrared. It may look dim, but do not stare into it. See [the safety page](../docs/safety.md).
- Confirm the ESP32 board is a 30-pin DevKit V1, or check the pin labels against [wiring.md](wiring.md).
- Prices vary by shop, shipping, and currency. Treat every number on this page as an estimate, not a quote.
