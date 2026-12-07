**What this is:** a practical safety guide for building, wiring, siting, and looking after the AlgaLife PBR reference design at home, in a school, or at a small cooperative.
**Who it is for:** the adults who build and supervise the reactor, including teachers, technicians, and cooperative members who may not have an electronics background.
**Status:** design reference only. No physical AlgaLife PBR has been built or tested.

# Safety guide

This is practical advice, not legal advice. It does not replace your local electrical code, your school's safety rules, or a qualified electrician. Following this guide does not make the device certified, food-safe, or safe for unattended operation. If this guide and a local rule or a professional's advice disagree, follow the stricter one and stop until the question is settled.

The reactor is a reference design. You are the builder. You are responsible for the installation you put together.

## 1. Scope and who must supervise

- **Adults only for mains wiring.** A young person may help with safe, low-voltage tasks only under direct adult supervision.
- **Use a qualified electrician for any 220 V work.** This includes mains sockets, switches, breakers, permanent wiring, and any pump or heater that runs from mains.
- **Do not work alone** on a rooftop, with mains electricity, or with chemicals. Have a second adult present who can call for help.
- **Schools and clubs:** follow the institution's risk assessment and technician sign-off. A teacher or technician should check the complete build before it is powered.
- **If you are unsure, stop.** A paused build is cheaper than an injury.

## 2. Electricity and water

The ESP32 and the sensor boards run at 5 V and 3.3 V. That is low voltage, but it is not risk-free, and the pump or a heater may run from 220 V mains. Water and mains electricity in the same place demand care.

- **Keep the electronics enclosure dry and above the water line.** The enclosure is designed to be splash-resistant, not submersible. Do not put it in the water, on the floor of a wet area, or where it can sit in a puddle.
- **Use cable glands, drip loops, and strain relief.** A drip loop makes water run off the cable before it reaches the enclosure. A gland seals the entry point. Strain relief stops a pulled cable from tearing out a connector. See [wiring](../hardware/wiring.md) for the connector layout.
- **Unplug the reactor before cleaning, moving, refilling, or reaching into the vessel.** Switch off and unplug at the wall, not only in software.
- **Use a 30 mA RCD/GFCI on any mains circuit that feeds the reactor.** An RCD/GFCI is a safety switch that cuts power when current leaks to earth. Press its test button before the first use and at regular intervals. If it trips during use, find the fault. Do not keep resetting it.
- **Never touch a powered circuit with wet hands.** Dry your hands, and dry the work area, before touching a plug or switch.
- **No exposed mains terminals.** Use insulated connectors, terminal covers, and a closed enclosure. Earth any metal part that could become live.
- **Use IP-rated equipment in wet areas.** An IP rating shows how well a case keeps out water and dust; IP65 or better is a sensible minimum near splashing water. A plain indoor socket or adapter is not acceptable. Keep mains adapters and sockets high, dry, and away from the vessel.
- **Do not use damaged cables.** Replace a cable with a cut, crack, exposed conductor, or scorched plug. Do not tape over mains damage as a permanent fix.
- **Keep water and power leads physically separated.** Route power cables above and away from water lines. Do not let a mains cord lie in a puddle or cross the rim of the vessel.
- **The USB adapter is still a mains device.** The 5 V output is low voltage, but the adapter itself plugs into 220 V. A faulty or wet adapter can put dangerous voltage on its output. Treat it with the same care as any mains equipment.

## 3. Low-voltage wiring checks

Do these checks before you connect a new board and before you power up a changed circuit.

- **Disconnect power before changing wiring.** Unplug USB and mains. Wait a few seconds for capacitors to discharge.
- **Verify 3.3 V and 5 V with a multimeter.** Measure each rail at the board where it is used. Do not assume a label or a coloured wire is correct.
- **The pH board output must go through the 33 kOhm / 27 kOhm divider to the 3.3 V ADC (the ESP32's analog input).** The PH-4502C board runs from 5 V. Its output can be close to 5 V. The divider (33 kOhm in series, 27 kOhm to ground, 100 nF to ground) brings 5 V down to 2.25 V at GPIO35, below the 3.0 V design limit. Measure the divider output with a multimeter before you connect it. Never feed 5 V to an ESP32 pin.
- **Use a common ground.** Join the grounds at one star point (one central ground point) at the ESP32 GND. A missing ground makes readings float and can damage boards.
- **Use ADC1 only (GPIO 32–39).** The ESP32 has two analog input groups, and ADC2 conflicts with WiFi. GPIO34 and GPIO35 are input-only.
- **Do not exceed ESP32 pin current.** A GPIO pin is a logic signal, not a power output. The 750 nm LED is switched by a 2N2222 transistor, not driven directly from a pin. Use a fuse or a current-limited supply for the LED.
- **Check polarity before powering.** The BPW34 photodiode, the MCP6002 op-amp, and any electrolytic capacitor must be the right way round. A reversed supply can destroy a board.
- **Keep the photodiode amplifier output within 0–3.3 V.** The design targets about 0 V in the dark and a rise with light. Check the output with the LED covered and with the LED on before connecting it to GPIO34.
- **Do not probe a live circuit with two hands.** If you must measure a live low-voltage circuit, use insulated probes and keep one hand away. For mains, use a qualified electrician.

| Rail | Used by | Check before connecting |
| --- | --- | --- |
| 5 V | USB input, PH-4502C VCC | Measure at the board input. Never connect 5 V to an ESP32 GPIO. |
| 3.3 V | ESP32, MCP6002, DS18B20, SCD4x, LED anode | Measure at the ESP32 3V3 pin. |
| Divided pH signal | PH-4502C output → divider → GPIO35 | Must be 3.0 V or less at GPIO35 by design, and never above 3.3 V. |

The full pin list and the expected readings are in [wiring](../hardware/wiring.md). For the pH two-point procedure and the OD blank procedure, follow [the calibration protocol](calibration-protocol.md). A calibration is not a safety check, but it does force you to confirm the wiring and the signal range.

## 4. Chemicals

pH 4, 7, and 10 buffers are mild irritants. Acids and bases used for cleaning or pH adjustment can be corrosive. Treat every chemical as a hazard until you have read its label.

- **Wear gloves and eye protection.** Use nitrile gloves and goggles when handling buffers, acids, or bases. Do not rub your eyes with gloves on.
- **Work in a ventilated area.** Do not sniff containers to identify them.
- **Label every container.** Keep the original label, or write the name and concentration clearly. Never store a chemical in an unlabelled bottle, drink bottle, or food container.
- **Never taste a chemical.** Do not pipette by mouth. Do not eat or drink in the work area.
- **Store away from children, animals, and food.** Use a locked or high cupboard where possible.
- **Dispose of chemicals as the label and local rules require.** Do not pour them down a drain, into a garden, or into the reactor unless the label and local authority allow it.
- **Do not mix chemicals.** Mixing can produce heat, fumes, or a violent reaction. Add acid slowly to water, never water to concentrated acid.
- **Clean up spills immediately.** Ventilate the area, absorb the spill with inert material, and rinse the surface. Check the safety data sheet (SDS) for the chemical.

## 5. Biological and food safety

This is a design reference, not a food-production system. A green culture is not automatically safe to eat, drink, or feed to animals. Until the checks below are complete, treat the culture as non-food-grade.

- **Do not drink reactor water or eat the biomass** until all of the following have been checked by qualified people:
  - the species identity is confirmed;
  - the culture is confirmed pure;
  - heavy-metal testing has been done;
  - microbiological testing has been done;
  - every material that touches the culture is confirmed food-contact safe.
- **Unverified cultures can contain contaminants.** These include other microorganisms, toxins, and heavy metals from water, vessels, tubing, or pump parts. A clean-looking culture can still be unsafe.
- **Wash your hands** with soap and water after touching the culture, the vessel, or the sample holder. Cover open wounds before working.
- **Keep the reactor away from immunocompromised people** (people with weakened immune systems). Do not let them handle the culture or drink from the vessel. People with allergies or sensitive skin should avoid contact with the culture and aerosols.
- **Clean and disinfect equipment** between batches. Do not use kitchen utensils, sponges, or towels for the reactor.
- **Do not feed biomass to animals** without appropriate testing and veterinary advice.
- **If the culture smells bad, changes colour unexpectedly, or develops a surface film,** stop using it. Discard it according to local rules and clean the vessel.

See [assembly](../hardware/assembly.md) for the vessel and enclosure steps.

## 6. Optical

The optical density sensor uses a 750 nm near-infrared LED and a BPW34 photodiode. The LED in this design is a low-power 5 mm part. Near-infrared light is mostly invisible, and at high power it can injure the eye before you feel pain. Even this low-power LED should never be stared into.

- **Do not stare into the LED** and do not point it at anyone's eyes.
- **Use the light-tight holder.** The 1 cm sample holder in this design is black and should be closed during a reading. This keeps stray light out and keeps the beam contained.
- **Do not substitute a high-power LED or a laser** without redoing the safety review. A different emitter can change the hazard class, the heat load, and the eye risk.
- **Do not disable or bypass the holder.** If the cover does not close, fix it before taking a reading.
- **Keep the LED drive within its design current.** The 10 kOhm resistor and the transistor set the current in this design. Do not increase the supply voltage or remove the resistor to get a brighter signal.

## 7. CO2 and pressure

The optional SCD40/SCD41 sensor is a monitor. It is not a safety device.

- **Do not rely on the CO2 sensor to protect people.** It does not replace ventilation, a calibrated CO2 alarm, or safe working practices. It reports the air at the sensor, not the air everywhere in the room.
- **Do not use a CO2 cylinder without a regulator, ventilation, and leak checks.** A cylinder is high-pressure equipment. Secure it upright, use a CO2-rated regulator and tubing, and check for leaks with soap solution or a leak detector. Never use oil or grease on a CO2 fitting.
- **Ventilate the space.** CO2 is heavier than air and can collect in low areas. A small, closed room is not a safe place to release CO2.
- **Do not pressurize a plastic vessel.** The reference design is a vented, low-pressure vessel. Do not seal it and do not connect it to a pressurised gas line without a proper relief system.
- **Keep the air pump exhaust clear.** Do not block the outlet or put the pump in a closed box. Keep the pump dry and above the water line.
- **Do not seal the vessel airtight.** Gas must be able to escape. If a check valve is used, fit it in the correct direction and check that it does not block the vent.
- **Keep the CO2 sensor dry.** Condensation and splashes can damage it and give false readings.

## 8. Siting and structure

A full 5 L vessel holds about 5 kg of water, plus the vessel itself and any support or spill tray you add. The roof, shelf, or table must carry that load safely, including when the vessel is bumped or the wind pushes on it.

- **Check the roof or shelf load.** If you are not sure it can carry the weight, ask a structural engineer or do not put the reactor there.
- **Plan for wind and UV.** Use a stable frame, UV-resistant ties, and a windbreak if needed. Inspect plastic parts for cracking and fading.
- **Use fall protection.** Do not lean over an edge. Do not climb alone. Use a guard rail or harness where the roof has no edge protection. Use a ladder with a second adult present, and do not carry the vessel up a ladder by yourself.
- **Secure the vessel.** Strap or frame it so it cannot slide, tip, or blow over. Do not rely on friction alone.
- **Use secondary containment.** Put the vessel in a tray or bund (a low-walled spill tray) that can hold the full volume if it leaks. A 5 L spill on a roof or floor is a slip and electrical hazard.
- **Protect from children and animals.** Use a locked room, a high shelf, or a barrier. Do not leave buckets, tubing, or chemicals within reach.
- **Keep power above the water and out of the weather.** The enclosure and all mains connections should be above the highest water level and under cover.
- **Check the mounting and weight regularly.** Look for loose bolts, corrosion, cracked plastic, and sagging shelves.

See [assembly](../hardware/assembly.md) for the vessel and enclosure steps.

## 9. Batteries (only if used)

The reference design uses a USB mains adapter, so batteries are optional. If you add a battery or a battery pack:

- **Use the correct charger** for the battery chemistry and voltage. Do not use a charger of unknown origin.
- **Do not charge damaged, swollen, leaking, or hot cells.** Do not charge unattended. Charge on a non-flammable surface, away from water.
- **Do not short-circuit a battery.** Keep loose cells in a case. Do not carry them with metal tools or keys.
- **Dispose of batteries properly.** Take them to a battery collection point. Do not put them in household waste or fire.

## 10. Emergency

Know where the breaker, the plug, the first-aid kit, and the nearest phone are before you start.

- **Electric shock:** do not touch a person who may still be connected to live wiring. Switch off the breaker with dry hands, using an insulated tool if needed. If you cannot switch off the power, use a dry, non-conductive object to separate the person from the source, but only if it is safe to do so. Call emergency services. Start CPR if you are trained and it is safe. Seek medical help even if the person says they feel fine.
- **Electrical fire:** switch off the power if it is safe. Use a CO2 or dry-powder extinguisher. Never throw water on an electrical fire.
- **Chemical splash on skin or eyes:** rinse with clean, lukewarm water for at least 15 minutes. Remove contaminated clothing. Seek medical help and bring the chemical label or SDS.
- **Chemical spill:** ventilate the area, keep people away, contain the spill, and absorb it with inert material. Do not wash it into a drain unless the label and local rules allow it.
- **After any fault:** unplug the equipment, report the fault, and repair it before reuse. Do not just reset the breaker or restart the firmware and hope the fault has gone.

## 11. Pre-flight checklist

Run through this list before powering the reactor for the first time, after any rewiring, and before a long run.

- [ ] A 30 mA RCD/GFCI protects the mains circuit. Press its test button; the breaker must trip.
- [ ] All cables and plugs are undamaged, with no exposed conductors.
- [ ] The electronics enclosure is closed, glands are tight, drip loops are in place, and the enclosure is above the water line.
- [ ] Use a multimeter to confirm 3.3 V and 5 V at the correct points.
- [ ] Use a multimeter to confirm the pH board output is 3.3 V or less before it is connected to GPIO35.
- [ ] Grounds meet at one star point, and no 5 V wire reaches an ESP32 GPIO.
- [ ] The optical holder closes and is light-tight; the LED is the low-power type and nobody looks into it.
- [ ] The vessel is stable, secured, not sealed airtight, and sits in a spill tray.
- [ ] Chemicals are labelled and stored away, and gloves, goggles, and clean water are available.
- [ ] You know the culture's identity and testing status, and you will not eat or drink it without the checks in section 5.

If you cannot tick every relevant item, do not power the reactor. Fix the item first.

This guide is a starting point, not a certificate. A competent electrician, a qualified microbiology or food-safety professional, and your local authority are the people who can approve an installation for a particular use. Following this guide does not make the device certified, food-safe, or safe for unattended operation.