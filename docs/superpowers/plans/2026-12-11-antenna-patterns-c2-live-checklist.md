# Antenna Patterns C2 - live checks in FlightGear

Run with FlightGear started from FlightCore, a scenario open, the SUT airborne. Checks 1 to 4 and 7 use the 1 Hz line-of-sight tick, so give each change a few seconds before reading the table. Read results in the Emitters dock; the new columns **Gain to target** and **Painted** are at the right-hand end.

1. **Rotating radar paints per sweep.**
   - Setup: insert a Facility about 20 km from the SUT, on open ground with a clear line of sight. Attach a radar to it with **Insert Default** (it now embeds a 3° x 3° Gaussian beam rotating clockwise every 10 s at 9500 MHz). Fly the SUT straight and level, not changing range.
   - Action: watch the Facility's radar row for about 40 seconds.
   - Expected: its Detection % changes only about once every 10 s, not every second; **Painted** counts up from 0 to 9 s and resets at each pass; SUT RWR stays Yes (a beam passing over the SUT is heard at full range and held for 11 s); on the 2D map the radar's faint circle and sweep line are drawn, and the line passes over the SUT's position when the value refreshes. Pausing the scenario stops the line and freezes the numbers.
2. **Narrow fixed beam.**
   - Setup: as check 1, then open the radar's Properties > Antenna and set Pointing to **Fixed**, azimuth toward the bearing of the SUT's path (3° x 3° Gaussian is fine).
   - Action: fly the SUT across the beam and out of it.
   - Expected: while the SUT is in the beam, Gain to target reads about 0 dB "main lobe" and Detection % is high; once the SUT is out of the beam it reads a large negative number "sidelobe" and Detection % falls toward 0. **Painted** is blank for a fixed beam. The map wedge is a narrow wedge pointing along the set azimuth.
3. **Sector scan.**
   - Setup: set the same radar's Pointing to **Sector scan**, centre pointing away from the SUT (for example 180° from the SUT's bearing), width 30°, period 6 s.
   - Action: wait 20 seconds, then change the centre to the SUT's bearing.
   - Expected: while the sector faces away, the row reads "not painted" with Detection 0% (after two periods plus 2 s, 14 s); once centred on the SUT, Detection % returns to normal values that refresh every 6 s, and **Painted** counts 0 to 5 s.
4. **Linked antenna.**
   - Setup: on a Facility insert an **Antenna** (Insert > Antenna..., Insert Default), then two radars; on each radar's Antenna page choose **Linked to <the antenna>**.
   - Action 1: open the antenna's Properties and change its beamwidth (set it to Gaussian, 10° x 10°), press Apply.
   - Expected 1: both radars' **Gain to target** values change together; the radars' Performance pages show the new range at Pd.
   - Action 2: rename the antenna (Object Browser > Rename...).
   - Expected 2: both radar rows show the new name ("Radar 1 → <new name>").
   - Action 3: delete the antenna.
   - Expected 3: both radars keep working with embedded copies of its last settings (their Antenna page now reads Embedded); no error in the status bar.
5. **Pattern import.**
   - Setup: a real MSI Planet file from an antenna datasheet and a small CSV (a header line `az_deg,el_deg,gain_dbi`, then a grid), plus a copy of the MSI file with one angle line deleted.
   - Action: in an Antenna's Properties choose **File (MSI/CSV)** and click **Import pattern...** with each file in turn.
   - Expected: the MSI and CSV files load; the pattern plot shows the azimuth and elevation cuts with the main beam at 0° and the summary shows the peak gain (MSI GAIN in dBd shows 2.15 higher as dBi). The broken MSI file is refused with a message that names a line ("Line N: ...") and the previous pattern is kept.
6. **Scenario round trip.**
   - Setup: a scenario with two radars linked to one Antenna, one radar with an embedded antenna, and one Track antenna aimed at a platform.
   - Action: **Scenario > Save**, close, reopen. Then open a scenario saved by C1 (version 2) from before this work.
   - Expected: after reopening, links, antennas, scan settings and track targets are all kept, and the Detection % values match what they were. The C1 scenario opens; its radars show a Sector (legacy) antenna with the same facing and sector, and the Detection % values are the same as before C2.
7. **SUT tracking radar.**
   - Setup: give the SUT a radar (SUT Properties > Attachments) with an antenna whose Pointing is **Track** and whose target is a Facility within range (a Gaussian 5° x 5° is fine).
   - Action: fly around; watch the Facility's row.
   - Expected: the Facility's **SUT detects** cell reads Yes while it is within range and not terrain-blocked; the SUT radar's map wedge points at the Facility and follows it as the SUT turns. A tracking phased array keeps its face fixed while its wedge steers toward the target up to the steering limit.
