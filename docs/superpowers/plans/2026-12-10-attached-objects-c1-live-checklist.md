# Attached Objects C1 - live checks in FlightGear

Run with FlightGear started from FlightCore, a scenario open, the SUT airborne.

1. **Two radars, two sectors.** Insert a Ship. Attach Radar 1 (facing 0°, sector 120°) and Radar 2 (facing 180°,
   sector 120°). Fly around it at about 15 km. The RWR scope shows two blips labelled "SH1·R1" and "SH1·R2"; each
   appears only while you are inside its sector. The Emitters dock's Ship row expands to two radar rows whose
   SUT RWR cells match the blips.
2. **Emission control.** Right-click Radar 2 in the Object Browser and untick Radiating. Its blip disappears within
   a second; its row reads "Radar 2 (off)"; its wedge leaves the map.
3. **SUT detects.** Insert an Aircraft about 20 km ahead of the SUT. With the SUT's Radar 1 on (SUT Properties >
   Attachments), the Aircraft's "SUT detects" cell reads Yes; switching the SUT radar off makes it "--" or No.
4. **Spinning sensor.** Attach a Sensor to a Facility: Pointing Spinning, 36°/s, cone 10°, maximum range 20 km.
   Its blue wedge turns once every 10 seconds on the 2D map; pausing the scenario stops it.
5. **EOIR on a Facility.** Attach a Sensor with EOIR detection to a Facility near the SUT's track. Its EOIR % cell
   shows a percentage (it showed "--" before C1).
6. **Old scenario.** Open a scenario saved before C1. Every platform keeps its radar and EOIR (now "Radar 1" /
   "Sensor 1"), with the same Detection % as before.
7. **PDW.** Give the Ship's two radars real RF values, then Analysis > Export PDW... with the Ship selected: it asks
   which radar, and the CSV uses that radar's frequency and pulse width.
