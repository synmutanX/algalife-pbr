**What this is:** a step-by-step reference protocol for calibrating the AlgaLife PBR optical-density sensor and checking its pH and temperature sensors, including the dry-weight method needed to turn OD750 into biomass.
**Who it is for:** a careful non-specialist at a school, lab, or small cooperative, with access to a lab that has a 0.1 mg balance and a drying oven for the dry-weight part.
**Status:** design reference only. No physical AlgaLife PBR has been built or tested.

# Calibration protocol

> **Honesty note.** This is a reference design. No AlgaLife PBR has been built,
> calibrated, or tested. Every number in the worked example is made up to show the
> arithmetic. It is not a reading from a real reactor and not the result of any test.
> The count ranges and acceptance limits below are starting checks, not
> specifications and not a certification.

## 1. What calibration means here

There are two separate calibrations, plus two sensor checks:

| Item | What it establishes | Why it matters |
| --- | --- | --- |
| **Blank (I0)** | The detector counts through medium only. | I0 is the denominator in `OD = log10(I0 / I)`. If I0 drifts, every OD reading shifts with it. |
| **OD750 to dry weight** | A line: `dry weight [g/L] = slope × OD750 + intercept`. | This is the only way the software can turn an optical reading into biomass and an estimate of CO2 fixed. |
| **pH two-point calibration** | Slope and offset that convert pH-board ADC counts to pH. | The pH probe and board output vary. The firmware deliberately has no pH values until you fill these in. |
| **Temperature check** | How closely the DS18B20 agrees with a reference thermometer. | Growth and CO2 context depend on temperature. A check finds a miswired or inaccurate probe. |

A blank is **not** a biomass calibration. It only sets the reference point for the
light measurement: the blank is treated as 100 % transmission. The OD-to-dry-weight
line is a separate experiment, on the same device, with the same LED, holder, and
1.0 cm path. A perfect blank does not tell you how much algae is in the sample.

The background is in [Optical density](optical-density.md) and
[CO2 fixed: method and assumptions](co2-method.md). Wiring and pin details are in
[the wiring guide](../hardware/wiring.md). Read [Safety](safety.md) before
working with water, mains-powered equipment, or pH chemicals.

## 2. Before you start

### What the dry-weight part needs

The blank, pH, and temperature checks need the reactor, a multimeter, clean glassware,
pH buffers, and a reference thermometer. The OD-to-dry-weight curve also needs a lab or
school with:

- a balance that reads to **0.1 mg** (0.0001 g),
- a drying oven that can hold **80–105 °C**,
- a desiccator with fresh desiccant,
- glass-fibre filters (GF/C grade),
- a filtration funnel and flask, or equivalent,
- a graduated cylinder or volumetric pipette for the filtered volume,
- distilled water,
- tweezers and a safe place to handle dry filters.

If you do not have these, you can do the blank, pH, and temperature checks, but you
cannot produce a defensible OD-to-dry-weight calibration. Do not guess the dry weights.

### Record these fields before touching the sample

Write these down for every session. The same fields belong in the record sheet in
Section 8.

- `device_id` (the name the logger posts, for example `esp32-CHANGE_ME`),
- date and time, with time zone or UTC,
- operator name,
- LED wavelength (the design target is 750 nm),
- light path length (1.0 cm for the reference holder),
- medium and strain (for example, "Chlorella, BG-11" or "Spirulina, Zarrouk"),
- firmware version (the reference firmware starts at `0.1.0-untested`),
- calibration ID, if this session belongs to an existing calibration,
- room and sample temperature,
- any change to the LED, detector, holder, gain, or firmware.

### Practical checks

- **Clean the sample holder.** Rinse it with distilled water and let it dry. Do not
  leave fingerprints, dust, old algae, or dried medium in the light path. Use the same
  holder orientation every time.
- **Use the same optical setup.** Same LED, same wavelength, same detector, same
  1.0 cm path, same holder. A change in any of these makes the old blank and old curve
  invalid.
- **Let the LED warm up.** Switch it on and let it run for several minutes before the
  blank. LED output and the amplifier can drift while they warm up.
- **Work at room temperature.** Let samples and buffers reach room temperature before
  reading. Record the actual temperature; do not assume it is 25 °C.
- **Mix the culture gently but thoroughly.** Algae settle. A sample taken without
  mixing is not representative.
- **Take replicates.** At least three blank readings and duplicate sample readings.
  One reading is not enough to see drift or a bubble.
- **Keep electronics out of the water.** The enclosure is splash-resistant, not
  submersible. Route cables through glands with drip loops. See
  [the wiring guide](../hardware/wiring.md) and [Safety](safety.md).
- **Handle samples cleanly.** Take the sample from the reactor, measure it, and return
  it or discard it according to your own protocol. Do not put dirty instrument parts
  back into the culture.

### Reference setup

The calibration must match the actual build. The reference design is:

| Part | Reference design |
| --- | --- |
| MCU | ESP32 DevKit V1 (30-pin), 3.3 V logic, USB 5 V 2 A supply. |
| ADC rule | Use ADC1 only (GPIO 32–39). ADC2 conflicts with WiFi. |
| OD LED | 750 nm 5 mm LED. GPIO25 → 1 kΩ → 2N2222 base; emitter to GND; collector to LED cathode; LED anode → 10 kΩ → 3V3. |
| OD detector | BPW34: anode to GND, cathode to the MCP6002 inverting input. Non-inverting input tied to GND (0 V virtual ground). Feedback 1 MΩ + 10 pF. Op-amp V+ to 3V3, V− to GND. Output to GPIO34 (ADC1_CH6, input-only). Near 0 V in the dark; rises with light. |
| OD holder | Black, light-tight holder with a fixed 1.0 cm path. |
| pH | PH-4502C board on 5 V. 33 kΩ from board output to GPIO35 (ADC1_CH7, input-only); 27 kΩ from GPIO35 to GND; 100 nF from GPIO35 to GND. A 5.0 V board output becomes 2.25 V at the pin. |
| Temperature | Waterproof DS18B20. VDD to 3V3, GND to GND, DQ to GPIO4 with a 4.7 kΩ pull-up to 3V3. |
| Optional CO2 | SCD40/SCD41 breakout on I2C, 3V3, SDA GPIO21, SCL GPIO22, address 0x62. |
| Ground | Common ground star at the ESP32 GND. |
| Enclosure | Electronics outside or above the water; cable glands and drip loops; splash-resistant, not submersible. |

Verify every pin and voltage against [the wiring guide](../hardware/wiring.md) and
your own board before powering up. Pin numbers can differ between boards. Never feed
5 V directly to an ESP32 pin.

## 3. The blank (I0)

The blank is the detector reading with **medium only, no algae**, in the same holder,
with the same LED and path as the samples.

### Procedure

1. Fill the clean holder with blank medium. Use the same medium batch as the culture.
   If the medium contains particles, treat the blank and the samples the same way and
   record what you did.
2. Close the holder so room light cannot leak in. Check that there are no bubbles on
   the windows. Tap the holder gently or refill.
3. Switch on the LED and wait several minutes.
4. Take at least three readings. The counts should be close together; if they drift,
   refill and repeat. Note each raw ADC count; do not average only the final OD values.
5. Average the counts with `pbr.od.average_blank`.
6. Check the counts against the starting window in the table below.
7. Record the individual counts, the average, the date, and the setup.

```python
from pbr.od import average_blank, optical_density

# Raw 12-bit ADC counts from the photodiode, medium only.
# Use at least three readings. These are placeholders, not real readings.
blank_readings = [..., ..., ...]
i0 = average_blank(blank_readings)

# Raw ADC counts through the culture, taken with the same LED and path.
sample_reading = ...
result = optical_density(i0, sample_reading)

print(result.value)            # OD750
print(result.in_linear_range)  # True when OD is within the configured limit
```

### Starting checks for the blank counts

The ESP32 ADC is 12-bit, so counts run from 0 to 4095. The photodiode amplifier is
near 0 V in the dark and rises with light. The exact count depends on the LED,
the holder, the photodiode, the 1 MΩ feedback resistor, and the board.

| Blank counts | What it suggests | First action |
| --- | --- | --- |
| 0 or near 0 | No light, no detector signal, or the LED is off. | Check the LED, its resistor, the photodiode polarity, and the GPIO. Do not calibrate. |
| Under about 500 | Too dim. Noise is a large part of the reading. | Check alignment, clean the windows, check the LED and amplifier. Fix the optics before calibrating. |
| About 1500–3500 | Comfortable starting window. | Proceed, but still record the actual counts. |
| Near 4095 | Saturated. The ADC cannot show how much brighter the light is. | Reduce the light or the gain, then take a new blank. Do not use a saturated blank. |

These are **starting checks, not specifications**. A different holder or LED may work
outside this window. What matters is that the blank is repeatable, comfortably below
saturation, and well above the noise floor. If it is not, fix the hardware; do not hide
the problem with a correction factor.

### When to retake the blank

- At the start of **every session**.
- Whenever the LED, detector, gain, holder, firmware ADC setting, or light path changes.
- When a sample reads brighter than the blank. That is unexpected for a culture;
  it usually means the blank is stale, the holder moved, or there is a bubble.
- When repeated blanks drift during a session.

**Never average a blank that contains algae.** A blank with algae is a sample, not a
blank. Do not include it in `average_blank`.

The reference firmware takes one blank when `main()` starts and reuses it until the
logger restarts. Start it with blank medium in the holder, because that is when the
blank is taken. To take a new blank for a session, restart the logger. Its 200 ms LED
settle is a reading delay, not a full optical warm-up: the firmware waits 200 ms
and then averages 16 ADC samples, so take several separate blanks (restarting the
logger each time) and check that they agree, or keep the LED on if your build allows it.

### From counts to OD

The reference formula is:

```
OD750 = log10(I0 / I)
```

where `I0` is the averaged blank count and `I` is the sample count, both with the same
LED and path. The reference path is 1.0 cm. The software's default linear limit is
1.0 for that path; treat readings near or above it as outside the trustworthy range
and dilute the sample. Above that limit, too little light reaches the detector.
`pbr.od.optical_density` returns an `in_linear_range` flag and sets
`below_detection` when the sample is brighter than the blank.

An **arithmetic example only** (not a measurement): if `I0 = 2000` and `I = 200`, then
`OD = log10(2000 / 200) = log10(10) = 1.0`. If `I = 1000`, then
`OD = log10(2) ≈ 0.301`. These numbers show the logarithm; they are not readings from
any device.

If a sample's measured OD is at or above 1.0, dilute it and measure again. Correct the
diluted reading as described in Section 4.4. A corrected value above 1.0 is an
extrapolation; it is only as good as the OD range covered by the calibration standards.

## 4. The OD750 to dry-weight curve

This is the part that needs the 0.1 mg balance and drying oven. The result is a line:

```
dry weight [g/L] = slope [g/L per OD] × OD750 + intercept [g/L]
```

The slope and intercept belong to **one device, one strain, one medium, and one optical
setup**. They do not transfer to another reactor, another strain, or even the same
reactor after a major optical change.

### 4.1 Grow and prepare the culture

1. Grow a dense, well-mixed culture in the same medium and under the same light colour
   as the reactor you are calibrating. A healthy culture in late log phase is a good
   starting point.
2. Gently mix the culture. Take one large, representative sample. Do not use a sample
   that has been sitting and settling.
3. Prepare at least **five concentration levels** in blank medium. The example below
   makes 40 mL of each level. Use clean volumetric glassware and mix each level well.

| Level | Culture | Blank medium | Dilution factor for this level |
| --- | --- | --- | --- |
| 1 (undiluted) | 40 mL | 0 mL | 1 |
| 2 | 20 mL | 20 mL | 2 |
| 3 | 10 mL | 30 mL | 4 |
| 4 | 5 mL | 35 mL | 8 |
| 5 | 2.5 mL | 37.5 mL | 16 |

The example series is **undiluted, 1:2, 1:4, 1:8, 1:16**. Any similar series with at
least five levels is acceptable if it covers the OD range you care about. Prepare each
level separately from the well-mixed stock. Serial dilution is also possible, but
separate levels avoid carrying an error from one level into the next.

4. Measure each level's OD in duplicate. **Every measured OD used for the fit must be
   below 1.0.** If the undiluted level is at or above 1.0, either start the series at a
   higher dilution (for example 1:2 through 1:32) or use a less dense culture. Do not
   fit a saturated reading.
5. Between levels, rinse the holder with distilled water and dry it so one level does
   not carry into the next. Keep the levels mixed while you subsample. Algae settle
   within minutes.

### 4.2 Dry-weight reference

The dry weight is the mass of algae collected on a filter, divided by the volume of
sample filtered.

1. **Pre-weigh the filters.** Label each glass-fibre filter (pencil, not ink). Dry it in
   the oven, cool it in the desiccator, and weigh it on the 0.1 mg balance. Handle it
   with tweezers, not fingers. Record the empty-filter mass. Do this for every filter,
   including a process blank.
2. **Filter a known volume.** Use a clean filtration funnel and flask. For dilute
   samples, filter a larger volume, for example **25–100 mL**, so the collected mass is
   comfortably above the balance's reliable range. For dense samples, use a smaller
   volume if the filter clogs. Record the actual volume. A 0.1 mg balance is least
   reliable in its last digit; aim for at least a few milligrams on the filter.
3. **Rinse with distilled water.** Add a small amount of distilled water to rinse medium
   salts from the filter. Be gentle and consistent: a long rinse can lyse fragile cells.
   Record how much you used.
4. **Dry to constant mass.** Dry the loaded filters at **80–105 °C**. Cool them in the
   desiccator and weigh. Repeat the dry–cool–weigh cycle until the mass stops changing;
   two consecutive weights should agree closely. Do not weigh hot filters.
5. **Calculate the concentration.**

   ```
   biomass [g/L] = (loaded filter [g] − blank filter [g]) / filtered volume [L]
   ```

   For example, 50 mL is 0.050 L. If 15.2 mg of dry mass is collected from 50 mL, the
   concentration is 0.0152 g / 0.050 L = 0.304 g/L. That is an arithmetic example, not
   a result.

6. **Do duplicate filters** for each level (two filters per sample). Prepare at least
   one process blank that goes through the same rinse and drying steps. If the duplicate
   filters disagree, find the cause before fitting: a torn filter, a spilled sample, an
   unsteady balance, or incomplete drying can each ruin a point.
7. Record the filtered volume, empty-filter mass, loaded-filter mass, dry mass, and
   calculated concentration for every replicate.

### 4.3 Fit the line

Plot dry weight on the vertical axis and OD750 on the horizontal axis. Fit a straight
line by least squares. A spreadsheet, `numpy.polyfit`, or the formulas below will do:

```
slope     = Σ((OD − mean_OD) × (DW − mean_DW)) / Σ((OD − mean_OD)²)
intercept = mean_DW − slope × mean_OD
```

Use the mean of the duplicate OD readings and the mean of the duplicate dry weights
for each level. Report:

- **slope**, in g/L per OD unit,
- **intercept**, in g/L,
- **R²**,
- **n**, the number of concentration levels (not the number of replicate readings),
- the **valid OD range** covered by the levels,
- the date, device ID, strain, medium, LED wavelength, path length, and operator.

### 4.4 Dilution correction — read this twice

A dilution series and an extra dilution for an over-range reading are not the same
thing.

- The five levels are samples at different biomass concentrations. Measure OD and dry
  weight **on the same level**. The measured OD is already the correct value for that
  level. Do **not** multiply it by the series dilution factor. If you multiply both OD
  and dry weight by the series factor, every point moves back to the original culture
  concentration and the points collapse onto one spot. There is then no line to fit.
- If a level is still too dense for the holder, dilute **that level** further for the
  OD reading only, then multiply that OD by the extra dilution factor to get the
  **undiluted-equivalent OD**. Use the dry weight of the same level, on the same
  concentration basis. Record both the measured OD and the corrected value.
- If the dry weight was measured on an extra dilution, multiply it by that dilution
  factor before fitting as well.

For example, if a sample reads OD 0.20 after an extra 1:4 dilution, its
undiluted-equivalent OD is 0.20 × 4 = 0.80. Use 0.80 only if the dry weight is also on
the undiluted basis. That is an arithmetic example, not a reading from a device.

**Rule: if OD was read on a dilution and the dry weight refers to the undiluted sample,
correct the OD back to undiluted-equivalent (multiply by the dilution factor) before
fitting.** Before fitting, OD and dry weight must always describe the same concentration
basis. Correct one axis only if the other axis is already on that basis.

### 4.5 Acceptance checks

Use these as starting acceptance checks. They are not a standard and they do not
certify the result.

- **Slope > 0.** More algae must give more OD. A zero or negative slope means the data
  or the dilution labels are wrong.
- **R² ≥ 0.95.** This is a minimum for a usable line. A high R² is not enough on its
  own: plot the points and look for curvature or a single point pulling the line.
- **The intercept is physically plausible.** At OD 0, the line should predict about
  0 g/L. A small intercept is normal. A large positive intercept predicts biomass in a
  blank; a large negative intercept predicts negative biomass at low OD. Either is a
  reason to redo the curve.
- **At least five levels** spanning the working range, with all measured OD values
  below 1.0.
- **Duplicates agree.** If one pair is far apart, do not average it into the fit until
  you know why.

Reject and redo the curve if the slope is zero or negative, R² is below 0.95, or the
intercept is not physically plausible. Keep the raw data, including the rejected runs.

`pbr.co2.Calibration` rejects a slope that is not positive, so the software enforces
one of these checks. It does not enforce R² or the intercept; those are your judgement
and your record.

### 4.6 Worked example (illustrative numbers only)

The table below is **completely made up** to show the arithmetic. It is not a result
from any reactor. A real curve will have more scatter and a lower R².

| Level | Illustrative OD750 (mean of duplicates) | Volume filtered (mL) | Illustrative dry mass on filter (mg) | Illustrative dry weight of this sample (g/L) |
| --- | --- | --- | --- | --- |
| Undiluted | 0.812 | 50 | 15.2 | 0.304 |
| 1:2 | 0.401 | 50 | 7.6 | 0.152 |
| 1:4 | 0.198 | 50 | 3.7 | 0.074 |
| 1:8 | 0.099 | 100 | 3.7 | 0.037 |
| 1:16 | 0.049 | 100 | 1.8 | 0.018 |

How the first row is calculated: 15.2 mg = 0.0152 g; 0.0152 g / 0.050 L = 0.304 g/L.
The other rows use the same formula.

Fitting these five illustrative points gives approximately:

```
slope     = 0.375 g/L per OD unit
intercept = 0.00 g/L
R²        = 0.99994
n         = 5 levels (each a mean of duplicate readings)
valid OD  = 0.049 to 0.812
```

The numbers are rounded for reading. The near-perfect R² is an artifact of the made-up
data; do not expect it in a real lab. None of these readings needed an extra dilution,
so no dilution correction was applied. If one had, the OD and dry weight would first be
put on the same concentration basis as described in Section 4.4.

## 5. Entering the result in the software

Once the curve passes the acceptance checks, put the fitted values into a
`pbr.co2.Calibration` object:

```python
from pbr.co2 import Calibration, estimate_co2

calibration = Calibration(
    slope_g_per_l_per_od=0.375,       # illustrative only: use your fitted slope
    intercept_g_per_l=0.00,           # illustrative only: use your fitted intercept
    is_placeholder=False,
    calibration_id="your-own-calibration-id",
)

estimate = estimate_co2(
    [0.12, 0.35, 0.61],               # example OD values, not real readings
    calibration=calibration,
    volume_l=5.0,
)

print(estimate.biomass_change_g_per_l)
print(estimate.co2_fixed_g)
```

The field names are exactly:

- `slope_g_per_l_per_od` — the fitted slope, in g/L per OD unit.
- `intercept_g_per_l` — the fitted intercept, in g/L.
- `is_placeholder` — `False` only after the curve has passed the checks.
- `calibration_id` — your own short ID. Use something you can find again, such as a
  date plus device and strain. Do not copy the example string as if it were a real ID.

**Do not set `is_placeholder=False` until you have a real curve.** The shipped
`PLACEHOLDER_CALIBRATION` is marked as a placeholder. While it is in use,
`estimate_co2` emits a `PlaceholderCalibrationWarning`, and the dashboard and report
label the calibration as a placeholder. That label is intentional: the placeholder
slope is not a calibration result, so the CO2 estimate is not meaningful.

`estimate_co2` uses the first and last OD reading in a series to estimate the net
biomass change. It needs at least two readings. If you omit `volume_l`, it returns
per-litre values and leaves the gram values as `None`. See
[CO2 fixed: method and assumptions](co2-method.md) for the full method and its limits.

Record the calibration ID in the session log and in the logger's `CALIBRATION_ID`
constant when you deploy that calibration. The firmware starts with
`CALIBRATION_ID = None`; that is honest, not a bug.

## 6. pH two-point calibration

The pH probe connects to a PH-4502C board. The board runs from 5 V. Its output goes
through a divider (33 kΩ from the board output to GPIO35, 27 kΩ from GPIO35 to ground,
100 nF from GPIO35 to ground). The ratio is 27 / (33 + 27) = 0.45, so a 5.0 V board
output becomes 2.25 V at the pin; a 5.25 V supply gives 2.36 V. That is below the
3.0 V design limit and well below the 3.3 V pin limit, and it keeps the signal out of
the non-linear top of the ESP32 ADC range. **Verify with a multimeter that the divider
output is no more than 3.0 V before connecting it to the ESP32.** If it is higher, stop
and fix the divider. Never feed 5 V directly to an ESP32 pin. Power down before changing
wiring. See [the wiring guide](../hardware/wiring.md).

### Choose the buffers

| Culture / working range | Two calibration buffers | Third check buffer |
| --- | --- | --- |
| Chlorella, neutral work (around pH 7.5) | pH 4.00 and pH 7.00 | pH 10.00 |
| Spirulina (around pH 9.5) | pH 7.00 and pH 10.00 | pH 4.00 |

The third buffer is outside the two-point bracket. It is still a useful check of the
slope over a wider span. If you have a buffer closer to the working range, use it as
the third check instead.

### Procedure

1. Let the buffers and samples reach the **same temperature**. Record it. The probe's
   output changes with temperature; the reference board as wired here has no automatic
   temperature compensation. Do not calibrate with cold buffers and read a warm reactor.
2. Pour a small amount of each buffer into a clean beaker. Do not dip the probe into
   the stock bottle; used buffer must not go back into the bottle. Discard the used
   buffer after the session.
3. Rinse the probe with distilled water, blot it gently (do not wipe the bulb), and
   place it in the first buffer. Stir gently and wait for the reading to stabilise.
4. Record the ADC counts. Take at least three stable counts and use their mean, not a
   single sample. Convert the mean to the PH-4502C output voltage:
   `V = counts × 3.3 / 4095 / 0.45`. Note both the counts and the voltage.
5. Repeat with the second buffer. Rinse between buffers.
6. Fit the line:

   ```
   slope  = (pH_B − pH_A) / (V_B − V_A)
   offset = pH_A − slope × V_A
   pH     = slope × V + offset
   ```

   The slope is in pH per volt at the PH-4502C output. It may be negative. That is
   normal; it depends on the probe and the board's output direction. Do not force a
   positive slope.
7. Check the third buffer. Convert its counts with the fitted line. **Accept the
   calibration only if the predicted pH is within ±0.1 pH of the buffer label.** If it
   is not, clean the probe, check the divider voltage, use fresh buffers, and redo.
8. Store the slope and offset in the firmware constants `PH_SLOPE_PH_PER_VOLT` and
   `PH_OFFSET_PH` near the top of `firmware/esp32_micropython/main.py`. Until both are
   set, the reference firmware prints a warning and skips pH; it deliberately does not
   invent a value.

### When to recalibrate

- **Monthly**, as a routine.
- After replacing the pH probe.
- After cleaning the probe or changing the board settings.
- If the third-buffer check drifts by more than **0.1 pH**.
- If the reading looks wrong, the probe was stored dry, or the junction is clogged.

### Storage

Keep the probe bulb **wet** in pH storage solution (typically KCl storage solution).
Never store it dry. Do not store it in distilled water for long periods; distilled
water draws ions out of the glass bulb and shortens its life. Rinse with distilled
water before and after use, then return it to storage solution.

## 7. Temperature check

The DS18B20 is a waterproof digital probe. In the reference design, VDD goes to 3V3,
GND to GND, and DQ to GPIO4 with a 4.7 kΩ pull-up to 3V3. The probe is waterproof; the
cable joint and connector are not. See [the wiring guide](../hardware/wiring.md).

### Procedure

1. Make an ice-water bath: crushed ice plus a little water, stirred. The temperature
   should be **0–2 °C**. A slurry is better than ice alone because it makes good
   contact with the probe.
2. Put the sensing tip of the DS18B20 and a **reference thermometer** in the bath.
   Stir gently and wait until both readings are stable. The reference thermometer
   should be more accurate than the check you are making; a trusted lab thermometer is
   suitable.
3. Record the DS18B20 reading and the reference reading at the same time.
4. Repeat in a warm water bath at about **30–35 °C**. Stir and wait for stability.
5. Compare the DS18B20 with the reference at both points. A starting acceptance is
   **±0.5 °C** at each point. This is a starting check, not a claim about the probe's
   accuracy over every temperature.
6. If there is a small, consistent offset, record it and apply it when you analyse the
   readings. The reference firmware has no temperature-offset setting, so the
   correction belongs in your records and analysis, not in a hidden code change.
7. If the offset is large or changes between the two baths, check the wiring, the
   4.7 kΩ pull-up, the probe, and the cable. Replace a damaged probe.
8. **Do not immerse the connector, cable joint, or electronics.** Only the waterproof
   probe and its sealed cable should enter the water. Dry the probe afterwards.

A two-point check does not prove the probe is accurate everywhere. It does show that
it is close at the cold and warm ends of the range a reactor is likely to see.

## 8. Record sheet and calibration schedule

### Session header

| Field | Entry |
| --- | --- |
| Date and time (ISO 8601) | |
| Device ID | |
| Operator | |
| Firmware version | |
| LED wavelength (nm) | |
| Path length (cm) | |
| Medium | |
| Strain | |
| Room / sample temperature (°C) | |
| Calibration ID | |
| Hardware changes this session | |

### Readings

| Time | Step (blank / sample / standard) | Sample ID | Replicate | ADC counts | OD750 or value | Dilution factor | Temperature (°C) | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| | | | | | | | | |
| | | | | | | | | |

### Dilution series and dry weight

| Level | Dilution factor | OD replicate 1 | OD replicate 2 | Mean OD750 | Volume filtered (mL) | Blank filter mass (g) | Loaded filter mass (g) | Dry mass (mg) | Dry weight (g/L) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Undiluted | 1 | | | | | | | | |
| 1:2 | 2 | | | | | | | | |
| 1:4 | 4 | | | | | | | | |
| 1:8 | 8 | | | | | | | | |
| 1:16 | 16 | | | | | | | | |

### pH and temperature checks

| Check | Buffer or reference | ADC counts / probe reading | Reference value | Difference | Pass? |
| --- | --- | --- | --- | --- | --- |
| pH point A | | | | | |
| pH point B | | | | | |
| pH third buffer | | | | | |
| Temperature, ice bath | | | | | |
| Temperature, warm bath | | | | | |

### Calibration schedule

| Activity | Minimum schedule | Also do it when |
| --- | --- | --- |
| Blank (I0) | Every session | LED, detector, gain, holder, or ADC setting changes; blank drift; sample reads brighter than the blank. |
| OD750 to dry-weight curve | Every few months (for example, every 3–6 months) | New strain, medium, LED, detector, holder, or path; unexplained shift in biomass estimates; new culture conditions. |
| pH two-point calibration | Monthly | Probe replacement, probe cleaning, board adjustment, or third-buffer drift greater than 0.1 pH. |
| pH third-buffer check | At every pH calibration, and between calibrations | Reading looks wrong or the probe has been in hard service. |
| Temperature check | Every few months | Probe or cable replacement; readings look wrong. |
| Record review | After every calibration | Before using the calibration for a report or a CO2 estimate. |

## 9. Limitations

- **One calibration does not transfer.** The slope and intercept belong to one device,
  one strain, one medium, and one optical setup. A curve from another reactor, another
  strain, or a different LED or holder is not a substitute. Even the same strain can
  change colour, cell size, or pigment content under different growth conditions.
- **OD is not a direct cell count.** It responds to scattering and absorption. Dead
  cells, debris, and bubbles also scatter light. OD750 reduces pigment absorption, but
  it does not remove every interference.
- **The OD linear range is limited.** The reference limit is OD < 1.0 for a 1.0 cm
  path. A diluted reading can be corrected back, but a corrected value above 1.0 is an
  extrapolation. Keep the measured readings below 1.0, and report the valid range of
  the calibration.
- **Dry weight has real uncertainty.** A 0.1 mg balance, filter handling, static,
  incomplete drying, rinse loss, and volume error all matter. The method here is a
  practical reference method, not an accredited one. A school or lab result is only as
  good as its record keeping and duplicates.
- **pH is a local linear fit.** Two buffers set a straight line. A probe can be
  non-linear far from those buffers, and it drifts with age, temperature, and junction
  condition. The ±0.1 pH third-buffer check is a starting acceptance, not a guarantee.
- **Temperature checks are spot checks.** Two points do not prove accuracy across every
  temperature, and probe placement and response time matter.
- **Calibration is not certification.** A passing calibration does not make the device
  certified, regulatory-compliant, or food-safe. It does not make the CO2 estimate a
  carbon credit. The estimate still inherits the calibration error and the assumptions
  in [CO2 fixed: method and assumptions](co2-method.md).
- **This is a reference design.** No physical AlgaLife PBR has been built or tested.
  Every example in this file is illustrative. A real build must be checked by a
  competent person before it is used with water, mains power, or a culture intended for
  food or feed. See [Safety](safety.md).

## Related documents

- [Optical density](optical-density.md) — the OD formula, blank averaging, and linear range.
- [CO2 fixed: method and assumptions](co2-method.md) — how the calibration feeds the CO2 estimate.
- [Sensors](sensors.md) — the sensor interface and hardware-driver status.
- [Wiring guide](../hardware/wiring.md) — pins, divider, and cable glands.
- [Safety](safety.md) — electricity, water, and food-safety limits.