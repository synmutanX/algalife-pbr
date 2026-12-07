**What this is:** the reference wiring for the AlgaLife PBR: which ESP32 pins the sensors use, how to build each small circuit, and how power and ground are shared.
**Who it is for:** anyone wiring the electronics on a breadboard or perfboard, and anyone checking a build against the design.
**Status:** design reference only. No physical AlgaLife PBR has been built or tested.

# Wiring

This page describes the intended wiring for one ESP32 logger. The pin numbers match `firmware/esp32_micropython/main.py`, which is an **untested stub**. Check the pin labels on your own board: some ESP32 DevKit V1 clones print different names.

The logic is **3.3 V**. Only **ADC1** pins (GPIO 32–39) are used for analog reads. ADC2 does not work reliably while WiFi is on.

Nothing on this page has been wired or powered on a real build. The order of work is in [assembly.md](assembly.md), and the parts are in [BOM.md](BOM.md).

## System map

```mermaid
flowchart LR
    USB["USB 5 V 2 A adapter"] --> ESP32["ESP32 DevKit V1<br/>3.3 V logic"]
    ESP32 -->|"GPIO25"| Q["LED driver<br/>2N2222, 1 kOhm base"]
    Q --> LED["750 nm LED"]
    ESP32 -->|"3.3 V rail, 10 kOhm"| LED
    LED --> HOLDER["1 cm sample holder<br/>black, light-tight lid"]
    HOLDER --> PD["BPW34 photodiode"]
    PD --> TIA["photodiode TIA<br/>MCP6002, 1 MOhm, 10 pF<br/>pin 3 at GND"]
    TIA -->|"GPIO34, ADC1"| ESP32
    ESP32 -->|"3.3 V"| TIA
    DS["DS18B20 probe"] -->|"GPIO4, 4.7 kOhm pull-up"| ESP32
    PH["pH probe"] --> PHB["pH conditioner<br/>PH-4502C board, 5 V"]
    PHB --> DIV["divider<br/>33 kOhm series, 27 kOhm to GND"]
    DIV -->|"GPIO35, ADC1"| ESP32
    USB -->|"5 V"| PHB
    SCD["SCD40 or SCD41<br/>optional"] -->|"I2C, GPIO21 and GPIO22"| ESP32
    REACTOR["5 L reactor vessel"] -->|"sample taken by hand"| HOLDER
    HOLDER -->|"sample returned or discarded"| REACTOR
    AIR["air pump and air stone"] --> REACTOR
```

## Pin table

These are the only signal connections to the ESP32. The firmware uses the same constants.

| Signal | ESP32 pin | Direction and notes |
| --- | --- | --- |
| Optical-density LED drive | GPIO25 | Output. HIGH turns the LED on through the 2N2222. |
| Photodiode amplifier output | GPIO34 (ADC1_CH6) | Analog input only. No output driver and no pull-up. Near 0 V in the dark; rises with light. |
| DS18B20 data | GPIO4 | 1-Wire data, bidirectional. 4.7 kΩ pull-up to 3.3 V. |
| pH board output through divider | GPIO35 (ADC1_CH7) | Analog input only. Design maximum 2.25 V at a 5.0 V board output. Never above 3.3 V. |
| CO2 sensor SDA | GPIO21 | I2C data, 3.3 V. Optional sensor. |
| CO2 sensor SCL | GPIO22 | I2C clock, 3.3 V. Optional sensor. |

GPIO34 and GPIO35 are **input-only** pins. Do not configure them as outputs and do not add a pull-up that fights the sensor.

GPIO25 and GPIO4 also happen to be ADC2 pins on the ESP32. They are used as digital pins here, so the ADC2/WiFi conflict does not apply to them. Only GPIO34 and GPIO35 are used as analog inputs, and both are on ADC1.

## Power and ground

### 5 V

- Use one **5 V 2 A USB adapter** and a USB cable to the ESP32.
- The **PH-4502C runs on 5 V**. Take that 5 V from the same USB supply. While the ESP32 is USB-powered, its `5V` or `VIN` pin carries the USB 5 V; measure it with a multimeter, because a diode on the board may drop it slightly below 5 V. A separate 5 V branch from the adapter is also fine.
- Never connect 5 V to any ESP32 signal pin. The ESP32 pins are 3.3 V only.

### 3.3 V

- The ESP32 board's `3V3` pin powers the LED anode resistor, the MCP6002, the DS18B20, and the optional SCD4x.
- The MCP6002 is a 3.3 V part in this design. Do not power it from 5 V.
- The MCP6002 non-inverting input (pin 3) is tied to GND. The amplifier output is near 0 V in the dark.

### Ground

Use a **ground star** at the ESP32 GND pin:

- one wire from the ESP32 GND to the star point;
- one wire each from the TIA ground, DS18B20 ground, pH board ground, and SCD4x ground;
- one wire from the 5 V adapter ground if it is separate from the USB cable.

Do not daisy-chain the LED current return through the sensor grounds. The LED switches on and off, and its current pulse can appear as noise in the photodiode reading. Keep the LED loop short: 3.3 V → 10 kΩ → LED → transistor → GND.

### Decoupling

- 100 nF across the op-amp supply pins, close to the chip, is good practice. The capacitor pack has spares.
- Keep the photodiode input node short. It is a high-impedance node, and a finger or a smear of flux can change the reading.

## Circuit notes

### LED driver

The LED is switched on the low side:

```
GPIO25 ── 1 kΩ ── 2N2222 base
2N2222 emitter ── GND
2N2222 collector ── LED cathode
LED anode ── 10 kΩ ── 3.3 V
```

- GPIO25 HIGH turns the LED on. The firmware sets the pin high, waits 200 ms, averages 16 ADC samples, and turns the LED off.
- The 10 kΩ resistor sets the LED current. With a typical forward voltage near 1.7 V, expect roughly 0.15 mA. This deliberately dim drive keeps the 1 MΩ transimpedance amplifier out of saturation. If the blank is too dim, use a smaller resistor (for example 1 kΩ); if the amplifier saturates, use a larger one. The exact value depends on the LED; check the voltage across the 10 kΩ resistor with a multimeter.
- The 2N2222 pinout depends on the package. Check the datasheet before soldering; a wrong pinout can leave the LED always on or always off.
- The LED is near-infrared at 750 nm. It may look dim red or almost invisible, but it can still be bright. **Do not stare into it.** Do not look down the optical axis. Use the black lid.

### Photodiode amplifier

The photodiode is a BPW34. One half of the MCP6002 is used as a transimpedance amplifier:

**Design correction:** pin 3 is tied to GND. Some earlier notes describe a voltage divider on pin 3; that version wasted half the ADC range. Use the 0 V reference shown here.

| MCP6002 pin | Connection |
| --- | --- |
| 1, output A | Feedback 1 MΩ and 10 pF to pin 2, and wire to GPIO34 |
| 2, inverting input A | BPW34 cathode |
| 3, non-inverting input A | GND |
| 4, V− | GND |
| 8, V+ | 3.3 V |

- **BPW34 anode → GND. BPW34 cathode → pin 2.** Check the datasheet for which lead is the cathode; reversing the diode gives no useful signal. With the anode grounded and the cathode at the 0 V virtual ground, the diode is at zero bias and the output rises with light.
- **Reference:** tie pin 3 to GND. The non-inverting input is the 0 V reference, so the output is near 0 V in the dark.
- **Feedback:** 1 MΩ from pin 1 to pin 2, with 10 pF in parallel. The 10 pF keeps the amplifier stable with the photodiode capacitance.
- **Output:** pin 1 to GPIO34. In the dark the output sits near 0 V. More light pushes it up toward 3.3 V. The expected output is roughly `photocurrent × 1 MΩ`.
- If the output stays at 0 V with light, or sits at 3.3 V, check the supply, the pin 3 ground, the feedback resistor, and the photodiode polarity.
- If the output hits 3.3 V with the blank in place, the amplifier is saturated. Reduce the LED current with a larger series resistor, or reduce the feedback resistor, then retake the blank.

**Range note.** With pin 3 at 0 V, the output is near 0 V in the dark and rises with light, so the ADC can use its full range. A blank around 1500–3500 counts is a sensible target; near 4095 is saturated, so reduce the LED current or the feedback resistor and retake the blank. If the blank is below about 500 counts, the signal is weak: check alignment and the windows first, then raise the LED current or the feedback resistor. A blocked detector reads near 0 counts, so the OD is high or out of range; if the firmware sees exactly 0 counts, it reports an error instead. If the sample reads brighter than the blank, the firmware also reports an error and records no OD. This is a design target; it has not been tested.

### DS18B20 temperature probe

```
DS18B20 VDD ── 3.3 V
DS18B20 GND ── GND
DS18B20 DQ  ── GPIO4
DQ ── 4.7 kΩ ── 3.3 V
```

- The 4.7 kΩ pull-up is required. Without it, the 1-Wire bus stays low and the firmware finds no probe.
- The probe is waterproof, but the cable end and the electronics are not. Keep the ESP32 outside the vessel and above the water line.
- The firmware scans the bus and reads the first probe it finds. Use one probe unless you change the firmware.
- If the probe reads 85 °C, it is usually a power or wiring problem. Check VDD, GND, and the pull-up.

### pH input

The PH-4502C board runs on 5 V, and its output can approach 5 V. The ESP32 pin must never see more than 3.3 V. The ESP32 ADC is also non-linear near the top of its range, so the design keeps the signal well below 3.3 V.

```
PH-4502C output ── 33 kΩ ── GPIO35 node
GPIO35 node ── 27 kΩ ── GND
GPIO35 node ── 100 nF ── GND
PH-4502C VCC ── 5 V
PH-4502C GND ── common ground
```

- The divider ratio is `27 / (33 + 27) = 0.45`. With exactly 5.0 V in, the output is 2.25 V. With a 5.25 V supply, 5 % high, it is 2.36 V. Both are below the **3.0 V design limit** and well below the 3.3 V pin limit. This also keeps the pH signal out of the ADC's non-linear top range.
- 33 kΩ and 27 kΩ are standard E12 values, found in most resistor kits. The divider draws about 0.08 mA from the pH board, which is negligible.
- **Measure the divider output with a multimeter before connecting GPIO35.** It must be at or below 3.0 V. Do not connect it if it is above 3.3 V. If the reading is high, check the resistor values, the board supply, and the wiring; do not swap resistors by guesswork.
- **Never feed 5 V directly to an ESP32 pin.**
- The firmware has `PH_SLOPE_PH_PER_VOLT` and `PH_OFFSET_PH` deliberately set to `None`. The calibration is fitted against the PH-4502C output voltage reconstructed from the ADC counts, not against raw counts. Until you fill both in, the firmware prints a warning and skips pH.
- Calibrate with two buffers, for example pH 7 and pH 4. Rinse the probe with distilled water between buffers. A third buffer, such as pH 10, is a useful check. The procedure is in [the calibration protocol](../docs/calibration-protocol.md).
- The trimpots on the PH-4502C board adjust gain and offset. They are not a substitute for buffer calibration; set them as the board instructions say, then calibrate in firmware.

> **Warning:** Build the divider and measure it with a multimeter before you connect GPIO35. A mistake here can destroy the ESP32 pin.

### Optional CO2 sensor

```
SCD40 or SCD41 VCC ── 3.3 V
SCD40 or SCD41 GND ── GND
SDA ── GPIO21
SCL ── GPIO22
I2C address: 0x62
```

- Use 3.3 V, not 5 V, unless your breakout has its own regulator and says so.
- Most breakouts include I2C pull-ups. If yours does not, add 4.7 kΩ or 10 kΩ from SDA and SCL to 3.3 V.
- The firmware stops and restarts periodic measurement, waits about 5 s, sends the read-measurement command, reads 9 bytes, and checks the Sensirion CRC. The sensor needs time to settle; the first reading after power-up is not the most reliable.
- The SCD4x is not waterproof. Keep it dry. If you want to measure reactor headspace, give it a diffusion path to that air. Do not seal it in a pocket of stale air, and do not bubble reactor water through it.
- If no sensor is fitted, the firmware logs a sensor error for CO2 and continues with the other readings.

## Optical path

The optical-density measurement is only as good as the holder.

- The **LED and the BPW34 face each other across a fixed 1.0 cm liquid path**. The sample sits between them.
- The inside of the holder is matte black. A **black baffle** stops light from going from the LED to the photodiode around the sample.
- The **lid closes light-tight**. Room light must not reach the photodiode; even a small leak changes the reading.
- The same holder and the same 1.0 cm path are used for the blank and for the sample.
- Fill the holder gently to avoid bubbles on the windows. Use a cuvette or a sealed sample compartment; the LED and photodiode must stay dry. Wipe the outside dry. Close the lid before reading.
- Clean the windows with distilled water and a soft tissue. Do not scratch them.
- The sample holder is **manual**. Take a sample from the reactor, measure it, then return it or discard it according to your protocol. Do not leave a sample in the holder for hours: it can evaporate, settle, or grow on the windows.

The firmware takes the blank once at startup, from whatever is in the holder:

1. Put blank medium in the holder (medium only, no algae).
2. Close the lid and start or restart the ESP32. The firmware records I0.
3. Swap in the sample without restarting. The OD is calculated against the stored blank.
4. To retake the blank, put blank medium back, restart the ESP32, and repeat.

**Do not start or restart the ESP32 with a culture sample in the holder.** The firmware would record that sample as the blank.

The LED is near-infrared. **Do not stare into it**, even if it looks dim. The eye does not react to it the way it reacts to bright visible light. Keep the lid closed during measurements and do not look along the optical axis.

## Before you power up

Check these before the ESP32 is powered:

- With the USB adapter unplugged, check that 3.3 V and GND are not shorted, and that 5 V and GND are not shorted.
- Power only the PH-4502C board from 5 V, with GPIO35 still disconnected, and check that the divider output is at or below 3.0 V.
- Check that the BPW34 anode goes to GND and the cathode goes to the amplifier input.
- Check that MCP6002 pin 3 is tied to GND, not to a divider.
- Check that the LED anode goes through 10 kΩ to 3.3 V, and the cathode goes to the transistor collector.
- Check that all grounds meet at the ESP32 GND star.
- Check that the 5 V adapter is rated 5 V and at least 2 A.

Then follow the stages in [assembly.md](assembly.md). For the safety rules, read [the safety page](../docs/safety.md). For what the OD number means, read [optical density](../docs/optical-density.md).
