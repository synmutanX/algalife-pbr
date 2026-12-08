# Optical density (OD)

**What this is:** how the AlgaLife PBR OD method turns two light-sensor readings
into an optical density number, and what that number can and cannot tell you.
**Who it is for:** anyone building or checking the OD sensor, and anyone reading the data.

## The measurement principle

In the sensor design, a known LED shines through the culture onto a photodiode. Two
readings are needed, taken with the same LED, wavelength, and light path:

- **I0 (blank):** the detector reading through medium only, with no algae.
- **I (sample):** the detector reading through the culture.

Beer–Lambert says the optical density is

```
OD = log10(I0 / I)
```

So `I = I0` gives OD 0, `I = I0 / 10` gives OD 1.0, and `I = I0 / 100` gives OD 2.0.
OD750 is common because it avoids chlorophyll absorption; OD680 is also used.

`pbr.od.optical_density(I0, I)` computes these values and returns an `OpticalDensity`
result. Zero, negative, NaN, and infinite intensities are rejected with `ValueError`,
because the logarithm is undefined there. If the sample reads brighter than the blank
(possible through sensor noise), the result has `value=0.0` and `below_detection=True`
instead of a negative OD.

## Linear range

Beer–Lambert is only linear over a limited range: roughly OD 1 or less for a 1 cm light path.
Above that, too little light reaches the detector, and stray light or detector noise
makes the reading unreliable. Every result carries an `in_linear_range` flag, controlled
by `linear_limit` (default 1.0, adjustable per device). A reading outside the range should
be diluted and measured again; multiply the diluted result by the dilution factor when
reporting biomass.

## Blank averaging

Blank readings drift with LED age, temperature, and detector gain. `pbr.od.average_blank`
averages several blank readings into one I0. Use three or more readings, retake the blank
whenever the LED, detector, or light path changes, and never average a blank taken with
algae present.

## Why the v0 formula in `legacy/OD/` was wrong

The November 2024 sketch in `legacy/OD/microalgae_photobioreactor_iot.py` computed

```
OD = 2 - (I0 / I)
```

with a fixed I0 of 500 and random sample readings between 100 and 500. That is not
Beer–Lambert in any base:

- At `I = I0` it returns 1, not 0: a blank would look like a dense culture.
- It turns negative as soon as `I < I0 / 2` — the lower part of the simulated range.
  This is why `legacy/OD/od_data.csv` contains values such as -2.5.
- As `I` approaches 0 the true OD rises towards infinity, but this formula falls towards
  minus infinity, so it inverts the response.
- No calibration factor or dilution can repair it: scaling and offsetting cannot turn a
  reciprocal into a logarithm.

`pbr/od.py` replaces it. The `legacy/OD/` folder is kept unchanged as historical v0 and is not
used by the current code.
