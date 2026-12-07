**What this is:** the intended build and first-run order for the AlgaLife PBR, from parts on the table to a first calibrated reading.
**Who it is for:** anyone building the reference design for the first time, and anyone reviewing the build process.
**Status:** design reference only. No physical AlgaLife PBR has been built or tested.

# Assembly and first run

These stages are the intended order of work. **None of them has been performed on a physical AlgaLife PBR.** They are a plan and a set of checkpoints, not a report of a build. If a checkpoint fails, stop and fix it before moving on.

Two rules apply to every stage:

> **Do not power the electronics while they are wet.**
>
> **Unplug the USB adapter before cleaning, moving, or rewiring the reactor.**

Read [the safety page](../docs/safety.md) before you start. It covers electricity and water, eye safety, and food-grade use. The parts are in [BOM.md](BOM.md), and the connections are in [wiring.md](wiring.md).

## Stage 0 — Read, check parts, set up

1. Read [the safety page](../docs/safety.md), [wiring.md](wiring.md), and [BOM.md](BOM.md).
2. Lay out the parts and check them against the BOM. Count the resistors and capacitors; small parts are easy to lose.
3. Check that you have a multimeter, a soldering iron, a drill with bits for the PG7 glands, and basic hand tools.
4. Choose a dry, well-ventilated workspace. Keep water, drinks, and the reactor vessel away from the electronics bench.
5. Label the sensor cables at both ends, for example `temperature`, `pH`, and `USB`. This saves time when the enclosure is closed.

**Checkpoint:** every required part is present, the tools work, and you can measure voltage and resistance with the multimeter. You know which physical pin on your board is GPIO25, GPIO34, GPIO4, and GPIO35.

## Stage 1 — Build and check the analog circuits

Build the analog circuits on a breadboard or perfboard. **Check them with a multimeter before connecting the ESP32 GPIOs.** You may power the LED driver and the amplifier from the ESP32's 3.3 V and GND pins, or from a 3.3 V bench supply, with the signal pins still disconnected. The pH board needs its 5 V supply for the divider check below.

### LED driver

1. Wire GPIO25 through 1 kΩ to the 2N2222 base. Emitter to GND. Collector to the LED cathode. LED anode through 10 kΩ to 3.3 V.
2. Leave GPIO25 disconnected for now. Tie the free end of the 1 kΩ resistor to 3.3 V to turn the LED on.
3. Measure the voltage across the 10 kΩ resistor. It should read about 1.4–1.7 V, corresponding to roughly 0.15 mA. That dim drive is intentional: it keeps the 1 MΩ amplifier out of saturation. If it reads 0 V, the LED or transistor is not conducting; check the LED polarity and the transistor pinout. If it reads close to 3.3 V, the LED may be shorted or the transistor may be wired incorrectly; stop and check.
4. Disconnect the temporary base connection.

### Photodiode amplifier

1. Wire the BPW34 anode to GND and the cathode to MCP6002 pin 2.
2. Tie MCP6002 pin 3 to GND. This is the 0 V reference for the amplifier. Do not fit a voltage divider on pin 3; it would waste half the ADC range.
3. Fit the 1 MΩ feedback resistor and the 10 pF capacitor from pin 1 to pin 2.
4. Connect MCP6002 pin 8 to 3.3 V and pin 4 to GND. Leave pin 1 disconnected from GPIO34 for now.
5. Power the circuit. Measure pin 3: it should be 0 V. Measure pin 1 with the photodiode covered and the LED off: it should be near 0 V.
6. Turn the LED on again and shine it at the photodiode. The output should rise toward 3.3 V, not stay at 0 V and not exceed 3.3 V.

**Checkpoint:** the LED switches on and off cleanly, pin 3 is at 0 V, and the amplifier output rises from near 0 V when light reaches the photodiode. Only now connect GPIO25 and GPIO34 to the ESP32. If anything is wrong, fix it before the ESP32 is connected.

### pH input divider

Build this divider before the PH-4502C output is connected to the ESP32, and leave GPIO35 disconnected until you have measured it.

1. Wire the PH-4502C output through 33 kΩ to the GPIO35 node.
2. Wire 27 kΩ from the GPIO35 node to GND, and 100 nF from the node to GND.
3. Power the PH-4502C board from 5 V and measure the node with a multimeter. With a 5.0 V board output it should read about 2.25 V. If the board output is 5.25 V, it should read about 2.36 V.
4. Stop if the reading is above 3.0 V. Check the resistor values, the board supply, and the wiring before connecting GPIO35. The pin must never exceed 3.3 V.

**Checkpoint:** the divider output is at or below 3.0 V. Only then connect it to GPIO35.

## Stage 2 — Build the black 1 cm optical holder

1. Make a holder with a fixed **1.0 cm liquid path**. A cuvette holder, a 3D-printed block, or a small box with slots can work. The liquid path is what matters: if the LED and photodiode sit against windows, the gap between the windows is 1.0 cm.
2. Paint the inside matte black, or line it with black tape. Add a **black baffle** so light can only travel from the LED, through the sample, to the photodiode. No light should go around the sample.
3. Mount the LED and the BPW34 facing each other. Check the BPW34 polarity from its datasheet before soldering.
4. Make a **light-tight lid**. The lid must close the same way every time, so the geometry does not change between the blank and the sample.
5. Test light-tightness. With the lid closed and the LED off, note the amplifier output. Shine a torch at the holder from several angles, or turn the room lights on and off. The output should stay essentially the same. A clear change means light is leaking in; add black foam, tape, or a better lid.
6. Put blank medium in the holder, close the lid, and turn the LED on. The output should rise and stay steady.

Use a cuvette or a sealed sample compartment so the liquid never reaches the LED or the photodiode. Check the holder for leaks before filling it.

**Checkpoint:** the path is 1.0 cm, the inside is black, the lid closes repeatably, and room light does not change the reading with the lid closed.

## Stage 3 — Enclosure, glands, strain relief, drip loop

1. Lay out the ESP32, the TIA board, the pH divider, and the optional CO2 sensor inside the enclosure. Leave room for the USB connector and for the cables to bend without pulling on the board.
2. Drill holes for the three PG7 glands: USB cable, DS18B20 cable, and pH cable. Deburr the holes. If you fit a CO2 sensor, plan its air path; do not seal it in a dead pocket of air.
3. Fit the glands and pass the cables through. Keep the electronics **outside and above the water**, and keep the enclosure above the vessel, not in it.
4. Make a **drip loop**: the cable should dip below the gland before it rises toward the board. Water runs off the loop instead of into the gland.
5. Add strain relief inside the enclosure. A zip tie around the cable and a fixed post stops a tug from pulling on the board.
6. Seal the gland threads with a small amount of sealant if the gland does not have a rubber seal. Do not rely on sealant alone.
7. Keep the pH board and its 5 V wiring away from the photodiode input. The input is high impedance and picks up noise.

The enclosure is **splash-resistant, not submersible**. Do not put it in water and do not jet-wash it.

**Checkpoint:** a gentle tug on each cable does not move the board, the lid closes, and there is no straight path for water to reach the electronics.

## Stage 4 — Flash firmware, configure WiFi, API URL, and device id

1. Install MicroPython on the ESP32. Follow the MicroPython instructions for your board; the exact tool is not important.
2. Copy `firmware/esp32_micropython/main.py` to the board as `main.py`.
3. Edit these constants near the top of the file:
   - `WIFI_SSID` and `WIFI_PASSWORD`: your 2.4 GHz WiFi network. The ESP32 does not use 5 GHz.
   - `API_URL`: the full address of the AlgaLife API, ending in `/readings`, for example `http://192.168.1.20:8000/readings`. Use the LAN address of the computer that runs the API, not `127.0.0.1`.
   - `DEVICE_ID`: a unique name for this reactor, for example `esp32-bench-01`.
   - `CALIBRATION_ID`: leave it as `None` until you have a calibration id.
4. On the computer, start the API so the ESP32 can reach it:

   ```
   python -m pbr serve --host 0.0.0.0 --port 8000
   ```

   The default `127.0.0.1` only accepts connections from the same computer. Run the command in the project folder with the virtual environment active. Allow port 8000 through the firewall if needed.
5. Leave `PH_SLOPE_PH_PER_VOLT` and `PH_OFFSET_PH` as `None` for now. The firmware will skip pH until you fill them in at Stage 5.
6. Open the serial console and reset the board. Watch for the WiFi IP address, the clock message, and any errors.
7. Check that records arrive at the API. They should carry `source="measured"` and the device id you set.

If no CO2 sensor is fitted, an error for `co2_ppm` is expected. The firmware logs it and continues with the other sensors.

**Module note:** Some MicroPython builds do not include `urequests`, `onewire`, or `ds18x20`. If an import fails, install the module with `mip` or use a build that includes it. Read the first error in the serial console before changing the wiring.

**Checkpoint:** WiFi connects, the clock is set, the API receives records, and there is no repeated traceback. Do not put WiFi passwords or API keys in a public repository.

**Network notes:** The firmware sets its clock over NTP, so the ESP32 needs a route to an NTP server, usually the internet. If the NTP call fails, the firmware stops before logging; fix the network or change the firmware to handle a missing clock. The API has no login; keep it on a trusted LAN and do not expose port 8000 to the internet.

## Stage 5 — Dry electrical checks

Do these with the sensors connected but **no water in the reactor and no water in the enclosure**. The pH probe goes into buffer cups; the pH board and the ESP32 stay dry.

### a. Blank medium gives OD near 0

Put blank medium in the optical holder. Close the lid. Restart the ESP32 so the firmware records the blank. With the same medium still in the holder, the OD reading should be near 0. If it is far from 0, check that the holder did not move, the LED is on, and the lid is closed. If the firmware reports that the sample is brighter than the blank, retake the blank and check for bubbles or a moved holder.

### b. Blocked photodiode gives a high OD or an out-of-range value

Put an opaque card in the light path, or cover the photodiode with a black cap, then close the lid. The detector should read near 0 counts, and the OD should be high or out of range. The firmware turns an exact 0 reading into an error, so a reading that alternates between 0 and low counts is expected when the card is not fully light-tight. See the range note in [wiring.md](wiring.md). If the reading does not change at all, the photodiode may be seeing light around the card, or the reading may be stale.

Remove the card. The OD should return to near 0 with the blank.

### c. Room temperature

Let the DS18B20 sit in the room for a few minutes. Compare it with a second thermometer. The DS18B20 is a digital sensor with a typical accuracy of about ±0.5 °C; it is not a lab reference. A reading of 85 °C usually means a power or wiring problem.

### d. pH buffers

To read the raw counts in the MicroPython console, put the probe in a buffer and run:

```python
from machine import ADC, Pin

adc = ADC(Pin(35))
adc.atten(ADC.ATTN_11DB)
counts = sum(adc.read() for _ in range(16)) / 16
board_v = counts * 3.3 / 4095 / 0.45
print(counts, board_v)
```

The firmware does not print raw counts; it needs the slope and offset before it reports pH. Use this snippet for each buffer as you work through the steps below.

1. Choose two buffers that bracket your working range: pH 4 and pH 7 for a neutral culture, or pH 7 and pH 10 for Spirulina. Add the third buffer as a check.
2. Rinse the probe with distilled water, shake off the drops, and put it in the first buffer. Swirl gently and wait for the reading to settle. Take several stable readings and record their average.
3. Rinse, then put the probe in the second buffer. Take several stable readings and record their average.
4. Fit a straight line through the two points:
   - slope = `(pH_B − pH_A) / (V_B − V_A)`, in pH per volt at the PH-4502C output
   - offset = `pH_A − slope × V_A`
   - The slope may be negative; that is normal. Do not force it positive.
5. Fill `PH_SLOPE_PH_PER_VOLT` and `PH_OFFSET_PH` in the firmware with those values, then copy the file to the board again and reset.
6. Check with the third buffer. A starting acceptance limit is ±0.1 pH; the protocol has the details. If the error is large, clean the probe and repeat.
7. Keep the probe wet between uses, in pH storage solution. Do not store it in distilled water for long periods.

### e. Optional CO2 sensor

With the SCD4x fitted, the first reading should appear after about 5 s. Fresh air is usually a few hundred ppm; your breath is much higher. If the reading stays at 0 or the firmware reports a CRC error, check the 3.3 V supply, SDA/SCL, and the address `0x62`. Do not breathe directly on the sensor; condensation is not good for it.

**Checkpoint:** every fitted sensor produces a plausible value, the serial console shows no repeated errors, and the API receives records with current UTC timestamps.

## Stage 6 — Leak test with water only

Do this **before** adding culture. Use water only.

1. Unplug the USB adapter. Keep the electronics unpowered and away from the water. If you want to test the cable glands, do that with the electronics removed from the enclosure, then refit the electronics and repeat the check.
2. Fill the reactor vessel with clean water to the working level. Fit the lid, the air stone, the tubing, and any probes that will go through the lid. Seal the probe and tubing entries with a stopper or gland, and leave a drip loop outside the lid.
3. Run the air pump. Watch for drips at the lid, the tubing, the probe seals, and the cable glands.
4. Leave it for at least a few hours, ideally overnight. Look for leaks at the seams, at the glands, and on the cable ends. If the electronics stayed in the enclosure, look for condensation and water inside the enclosure.
5. If you find a leak, empty the vessel, dry everything, reseal, and repeat.
6. Empty the vessel and dry it before the wet run.

> **Do not power the electronics while they are wet.** If water gets inside the enclosure, unplug everything, dry it completely, and check for corrosion before trying again.

**Checkpoint:** no leaks, no condensation inside the enclosure, and all cable ends are dry.

## Stage 7 — Wet run and first readings

1. Clean the vessel and fill it with medium and culture according to your own protocol. Leave headspace for the air stone and for foam.
2. Put the DS18B20 and the pH probe in the culture. Keep the electronics outside and above the vessel.
3. Put blank medium in the optical holder, close the lid, and power up the ESP32. This records the blank.
4. Swap in a sample from the reactor. Do not restart the board; the stored blank stays in use.
5. Record the device id, firmware version, calibration id if one exists, and start time in a notebook or log.
6. Watch the first readings. Check that OD changes when you swap blank for culture, that temperature is plausible, and that pH is plausible. If the culture is dense, dilute the sample; the trustworthy range is roughly OD < 1 for the 1 cm path (see [the calibration protocol](../docs/calibration-protocol.md)).
7. Replace the sample in the holder on your schedule. Do not leave a culture sample in the holder for hours; it can evaporate, settle, or grow on the windows.
8. Check the enclosure for water and condensation after the first day.

The first readings are a smoke test, not a calibration. They are meant to show that every link in the chain responds; they do not make the numbers trustworthy.

**Checkpoint:** readings arrive continuously, the values move in the expected direction, the enclosure stays dry, and there are no leaks.

## Stage 8 — Calibration

Follow [the calibration protocol](../docs/calibration-protocol.md). In short:

1. **Blank:** take a fresh blank with medium only, using the same holder and the same 1.0 cm path.
2. **OD to dry weight:** prepare at least five dilutions across the useful OD range. Filter, dry, and weigh each sample. Fit `dry weight = slope × OD + intercept`. Record the slope, intercept, and a `calibration_id`.
3. **pH:** do the two-point calibration from Stage 5 and fill the firmware values. Check a third buffer.
4. **Temperature:** compare the DS18B20 with a reference thermometer at the temperatures you care about. The firmware has no temperature offset; record any offset in your notes.
5. **CO2:** if fitted, check it against fresh air and a known source if you have one. The sensor is optional.

Do not report biomass or CO2 fixed from the shipped placeholder calibration as if it were measured. Replace the placeholder with your own slope and intercept, and keep the `calibration_id` with the data.

**Checkpoint:** the dilution series has at least five points, the pH buffers read within your chosen tolerance, the calibration id is recorded, and the placeholder calibration is no longer used for real data.

## Stage 9 — Routine maintenance

Unplug the USB adapter before cleaning or moving anything.

- **Every day or two:** check the water level, air flow, temperature, and pH. Look for leaks and condensation.
- **Every week:** clean the optical windows with distilled water and a soft tissue. Retake the blank after cleaning, or after any change to the LED, photodiode, or holder. Check the cable glands and drip loops.
- **pH probe:** keep it wet, clean it as its maker says, and recalibrate on a schedule. A dry probe drifts and can be damaged.
- **Air stone and tubing:** clean or replace the stone when the flow drops. Check the check valve if you fitted one.
- **Data:** check that records still arrive, back up the database, and keep calibration ids with the data.
- **Culture:** harvest or dilute according to your protocol, and clean the vessel between batches.

**Checkpoint:** a maintenance log entry exists for each check, the blank is current, and the calibration is not past its planned replacement date.

## Final checklist

- [ ] Read [the safety page](../docs/safety.md). The workspace is dry, and water is kept away from the electronics.
- [ ] Parts are checked against [BOM.md](BOM.md), and the tools are present.
- [ ] The LED driver and TIA were checked with a multimeter **before** the ESP32 GPIOs were connected.
- [ ] The optical holder has a fixed 1.0 cm path, black walls, a baffle, and a light-tight lid.
- [ ] The enclosure has glands, strain relief, and drip loops. The electronics sit above the water.
- [ ] The firmware is flashed, WiFi and the API URL are set, the device id is unique, and the clock is correct.
- [ ] Dry checks: blank OD near 0; blocked photodiode gives a high OD or an out-of-range value; room temperature is plausible; pH buffers are checked; optional CO2 is checked.
- [ ] The leak test used water only, with the electronics unpowered. There are no leaks.
- [ ] The wet run produced first readings, and the enclosure stayed dry.
- [ ] Calibration follows [the calibration protocol](../docs/calibration-protocol.md); the calibration id is recorded; the placeholder is replaced.
- [ ] A maintenance schedule and log are in place.
- [ ] The USB adapter is unplugged before cleaning, and the electronics are never powered while wet.

No stage on this page has been carried out on a physical AlgaLife PBR. The checkpoints say what a builder should confirm; they are not results.
