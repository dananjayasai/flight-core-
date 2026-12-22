# STK 11 property pages: reference from the user's screenshots (2026-12-22)

The user shared 20 STK 11 screenshots as the target for "emitter options, aircraft options,
everything should be editable like the STK settings". This file writes down what each one
shows, so the design can be checked against it without the pictures. Every STK property
window is a tree of pages on the left and the selected page on the right, with
OK / Cancel / Apply / Help along the bottom. Number fields carry their unit in the text
("14.5 GHz", "45 deg", "1e-07 sec") with a small unit button beside them.

## Scenario properties (Scenario1)

Tree: Basic (Time, Units, Database, Earth Data, Terrain, Global Attributes, SEET Radiation,
Description); 2D Graphics (Global Attributes, Fonts); 3D Graphics (Global Attributes, Fonts,
SEET Geomagnetic Field); RF (Environment, Radar Cross Section, Radar Clutter); DIS (Input,
Output, Entity Filter, Entity Translation, Network, Parameter); Aviator (Wind/Atmosphere).

- **3D Graphics > Fonts**: Font box with Small / Medium / Large rows, each a font name
  (Lucida Console), a size (12 / 14 / 20) and B / I toggles; Medium is marked
  "(Default Object Font)". Text Outline box: Style (Thick), Color (black). "Sharpen Text" checkbox.
- **Basic > Terrain**: Central Body (Earth). Terrain Server box: "Use terrain server for
  analysis", Server, Tileset, Edit Preferences. Advanced Analysis Operations: Line-Of-Sight
  Terrain Mask, Azimuth/Elevation Mask, Coverage checkboxes. "Custom Analysis Terrain Sources"
  table: Use, File, SW Latitude, SW Longitude, NE Latitude, NE Longitude, Resolution, with
  Add / Remove / Remove All.

## Facility (Facility1)

Tree: Basic (Position, AzElMask, Terrain Slope, Description); 2D Graphics (Attributes, AzElMask,
Range, Display Times, Radar Cross Section); 3D Graphics (Vector, Attitude Sphere, Model, Offsets,
AzElMask, Range, Model Pointing, Data Display, Vapor Trail, Radar Cross Section); Constraints
(Basic, Sun, Temporal, Vector, Special, Search/Track, S/T w/Jamming, S/T OrthoPol,
S/T OrthoPol Jam, ...).

- **Basic > Position**: Type (Geodetic), Latitude (40.0386 deg), Longitude (-75.5966 deg),
  Altitude (0.0759965 km) with "Use terrain data", Altitude Reference (WGS84),
  Height Above Ground (0 km). "Local Time offset from GMT" (-18000 sec).

## Aircraft (Aircraft1)

Tree: Basic (Route, Attitude, Ground Ellipses, Description); 2D Graphics (Attributes, Route,
Contours, Range, Lighting, Swath, Ground Ellipses, Radar Cross Section); 3D Graphics (Route,
Attitude Sphere, Vector, Proximity, Droplines, Covariance, Model, Offsets, Contours, Range,
Model Pointing, Vapor Trail, Data Display, Radar Cross Section); Constraints (Basic, Sun, ...).

- **Basic > Route**: Propagator (GreatArc), Import from File. Start / Stop times.
  "Update Map Graphics". Route Calculation Method (Smooth Rate). Altitude Reference box:
  Reference (WGS84), Granularity, Interp Method (Ellipsoid Height), Terrain Resolution.
  Waypoint table: Latitude, Longitude, Altitude, Speed, Accel, Time, Turn Radius, with
  Insert Point / Delete Point / Copy Point / Set All. "Clicking on map changes current point".
  Arc Granularity (0.572958 deg).

## Sensor

Tree: Basic (Definition, Location, Pointing, Sensor AzEl Mask, Refraction, Resolution,
Description); 2D Graphics (Attributes, Projection, Boresight, Display Times); 3D Graphics
(Attributes, Projection, Pulse, Vertex Offset, Vector, Attitude Sphere, Data Display);
Constraints (Basic, Sun, Temporal, Advanced, Zones, Resolution, Targeting, Vector, Special, Plugins).

- **Basic > Definition**: Sensor Type (Simple Conic); Cone Half Angle (45 deg).

## Antenna

Tree: Basic (Definition, Orientation, Refraction, Description); 2D Graphics (Contours,
Boresight); 3D Graphics (Attributes, Vector); Constraints (Basic, Sun, Temporal, Zones, Vector,
Special, Plugins).

- **Basic > Definition**: Type (Gaussian, "..." picker). Design Frequency (14.5 GHz).
  Beamwidth (1.59733 deg) / Diameter (1 m) / Main-lobe Gain (41.0376 dB): one of the three is
  the input ("Use Beamwidth" / "Use Diameter" / "Use Main-lobe Gain" radio), the other two are
  derived and greyed. Efficiency (55 %). Back-lobe Gain (-30 dB) with
  "Use as mainlobe attenuation".

## Transmitter

Tree: Basic (Definition, Refraction, Description); 2D Graphics (Contours, Boresight);
3D Graphics (Attributes, Vector); Constraints (Basic, Comm, Interference, RF Environment, Sun,
Temporal, Advanced, Zones, Targeting, Vector, Special, Plugins).

- **Basic > Definition**: Type (Simple Transmitter Model). Tabs: Model Specs, Modulator,
  Filter, Additional Gains and Losses. Model Specs: Frequency (14.5 GHz), EIRP (30 dBW),
  Data Rate (16 Mb/sec). Polarization box: Use; Linear; Reference Axis (X Axis); Tilt Angle (0 deg).

## Receiver

Tree as Transmitter, plus Constraints > Noise.

- **Basic > Definition**: Type (Simple Receiver Model). Tabs: Model Specs, Demodulator, Filter,
  Additional Gains and Losses. Model Specs: Frequency (14.5 GHz, greyed) with "Auto Track";
  G/T (20 dB/K). Polarization box: Use; Linear; Reference Axis; Tilt Angle; Cross-Pol Leakage
  Threshold (-60 dB). Rain Model box: Use; Outage Percent (0.100). Link Margin box: Enable;
  Type (Eb/No); Threshold (0 dB).

## Radar

Tree: Basic (Definition, Refraction, Description); 2D Graphics (Contours, Boresight, Access,
Multipath); 3D Graphics (Attributes, Vector); Constraints (Basic, Search/Track, S/T w/Jamming,
S/T OrthoPol, S/T OrthoPol Jam, SAR, SAR w/Jamming, SAR OrthoPol, SAR OrthoPol Jam, Bistatic,
Noise, RF Environment, Sun, Temporal, Advanced, Zones, Targeting, Vector, Special, Plugins).

- **Basic > Definition**: Type (Monostatic). Tabs: Mode, Antenna, Transmitter, Receiver,
  Jamming, Clutter. Mode: Type (Search Track); sub-tabs Waveform, Doppler Filters.
  Waveform: Fixed PRF; sub-tabs Pulse Definition, Modulator, Probability of Detection,
  Pulse Integration, Specs. Pulse Definition: PRF (0.001 MHz) / Unambiguous Range (149.896 km) /
  Unambiguous Velocity (0.025 km/sec), one chosen by radio, the others derived; Pulse Width
  (1e-07 sec) / Duty Factor (0.0001), one chosen by radio; Number of Pulses (20).

## Other screens

- STK Welcome dialog (Create a Scenario, Open a Scenario, Training and Tutorials, Help, Exit).
- New Scenario Wizard: Name, Description, Location, Start, Stop.
- Insert STK Objects: Scenario Objects (Aircraft, Area Target, Chain, Constellation,
  Coverage Definition, Facility, Ground Vehicle, Missile, Place, Satellite, Ship, Target,
  Volumetric); Attached Objects (Antenna, Figure Of Merit, Radar, Receiver, Sensor,
  Transmitter); methods per object (for example From Transmitter File (.x), Insert Default,
  Define Properties).
- 3D Graphics window with the Globe Manager (Earth imagery, terrain "world", clouds; Moon; Sun).
- 3D views: radomes on terrain with "No Access" / "Search" / "Access" labels and an access
  line; contour rings (range contours with N/E/S/W marks) draped on terrain round Facility1;
  a shaded-relief terrain close-up.
- The STK imagery and terrain converter diagram (imagery .JP2/.TIF/...; terrain
  .DEM/.DT0-5/.HDR/...; converts to .PDTT terrain for the 3D window).
