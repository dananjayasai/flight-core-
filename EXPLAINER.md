# FlightCore 3D — Plain-English Explainer

> **REMOVED (session 95):** the Cesium-based 3D battlespace view this
> document explains was deleted from the app - it depended on live
> internet access (a CDN-loaded CesiumJS library plus live satellite
> imagery), which conflicted with this project's offline-first
> requirement. Kept as historical context for the design rationale; see
> `architecture.md`'s own removal notice for the full story.

Written so you can read this once and then explain the 3D-map work to
someone else without needing to look anything up. No code, no jargon
without a definition the first time it shows up.

## The one-sentence version

We're adding a 3D map to FlightCore that shows the aircraft and every
placed threat/emitter as real 3D objects flying over real terrain, and
lets you check whether one can actually see another — the same kind of
analysis a tool called STK does, but live and better-looking.

## What is STK, and why do we keep mentioning it?

**STK (Systems Tool Kit)** is professional software used across defense
and aerospace to answer questions like "can this radar see that
aircraft?" or "when does this satellite pass over this location?". It's
the industry-standard reference point for this kind of analysis — when
we say "as good as STK" or "better than STK," STK is the bar we're
measuring against.

STK's core idea is called **Access**: a computed window of time during
which one thing can see another — a start time and a stop time, not
just "yes it can see it right now." It works this out in two ways for a
fixed, ground-based sensor:

- **Simple mode**: pretend the ground is flat. If the target is above
  the horizon, it's visible. Fast, but ignores mountains/hills.
- **Terrain-aware mode**: STK looks at the real terrain around that
  sensor ONE TIME, in every direction, and writes down "at this compass
  direction, you need to be at least this many degrees above the
  horizon to be seen" (this record is called an **Az-El mask** —
  Azimuth/Elevation mask, azimuth just meaning compass direction).
  After that, checking any new target is instant: look up what angle
  was needed in that direction, compare.

We're copying that second technique for our own ground emitters, because
it's both the historically-proven way to do it AND the fast way — much
cheaper than recalculating the whole terrain profile for every check,
every moment, for every moving aircraft.

STK's own weakness, and our opportunity: its answers usually come back
as a report or a single static line, not a constantly-updating picture.
Our version aims to show this live, as an actual moving picture of who
can see whom, updating in real time — that's the "better than STK" part.

## What is Cesium?

**Cesium** (also called CesiumJS) is the software library that actually
draws the 3D globe you now see in FlightCore's new "3D Map" tab — the
Earth, the camera you can rotate and zoom, the satellite imagery draped
over it. It's free, open, and it's what a lot of professional
mapping/defense-visualization tools are actually built on under the
hood. Think of it as "the engine," the same way a video game has a
graphics engine underneath its actual gameplay.

It runs as a web page (like a browser tab) that we've embedded directly
inside FlightCore's own window — you're not using a separate browser,
it just looks and works like part of the app.

## What is elevation/terrain data, and what is DTED?

Right now Cesium shows the Earth as a smooth ball with a photo draped
over it — flat, no real mountains or valleys you could fly into. To fix
that, Cesium needs an actual **elevation map**: for every point on
Earth, how high above sea level is the ground there?

**DTED (Digital Terrain Elevation Data)** is a military/aerospace
standard FORMAT for that kind of data, in different levels of detail:

- **DTED Level 0**: coarse, about 1km between measurement points.
- **DTED Level 1**: medium, about 90 meters between points.
- **DTED Level 2**: fine, about 30 meters between points.

**SRTM** (Shuttle Radar Topography Mission) is where our actual numbers
come from — a NASA space shuttle mission that measured the elevation of
almost the entire Earth using radar. The genuinely useful fact here:
NASA/USGS distribute this SRTM data **already in DTED format**, for
free, for the whole world. We're not using something DTED-*like* — it's
real DTED-standard data, we just don't need a login or payment to get
it.

## What is a "quantized mesh" and why does it matter?

Cesium doesn't want a giant single elevation map for the whole world —
that would be enormous and slow. Instead, terrain is broken into a huge
number of small square tiles, like puzzle pieces, and Cesium only loads
the tiles the camera can currently see, at a level of detail that
matches how zoomed-in you are (close up = detailed tiles, zoomed out =
coarse tiles covering a huge area each).

**Quantized-mesh** is the specific FILE FORMAT each of those puzzle-piece
tiles is stored in — a fairly exact, well-documented binary layout.
Getting this exactly right mattered a lot: during testing, a single
subtle mismatch in how one tile described its own row-numbering caused
the terrain to silently refuse to load at all, with no visible error —
found and fixed by writing an independent checker that walked through
the file byte by byte and proved the fix actually worked, rather than
just hoping it did.

## Why does generating this terrain data need a "different Python"?

This is a purely practical, boring-but-real detail: the tools that turn
elevation data into Cesium's tile format are themselves built using
other, older tools that don't yet have ready-made versions for the very
newest version of Python this project otherwise uses. Rather than force
a heavyweight compiler installation onto this machine just for that one
step, we set up a second, small, separate copy of Python (version 3.12)
used ONLY to generate terrain tiles — never touched by FlightCore
itself. Once the tiles are generated, that second Python isn't needed
again unless we want to generate MORE tiles later (e.g. covering more of
India, or refreshing the data).

**Important**: anyone just running FlightCore — including on a
completely different, possibly offline computer — never needs this
second Python at all. The generated tile files are just regular files
that get copied along with everything else.

## What are "emitters," and what does "real aircraft" mean for them?

In FlightCore, an **emitter** is a placed object representing a
threat/target — an aircraft, a ground radar, a ship — that moves around
a pattern (a circle, a racetrack, a figure-8, or a custom route) to
simulate a realistic scenario around the aircraft you're actually
testing (called the **SUT**, System Under Test).

Today, an airborne emitter's motion is calculated by FlightCore itself
(a simplified but physically-reasonable flight-path formula) and then
just displayed inside FlightGear. The plan going forward is to make
emitters real **AI aircraft** inside FlightGear itself — using
FlightGear's own built-in system for controlling background aircraft —
so they behave more like a genuine simulated aircraft (realistic
climb/turn limits, etc.) while FlightCore still decides exactly where
they go, so none of the existing custom-pattern behavior is lost.

## Quick glossary

| Term | Plain meaning |
|---|---|
| SUT | The main aircraft being tested/flown — "System Under Test." |
| Emitter | A placed, moving threat/target object (airborne, ground, ship). |
| LOS | Line Of Sight — can point A actually see point B, with nothing (like a mountain) blocking the view. |
| Access | STK's term for a computed time window during which LOS exists. |
| Az-El Mask | A pre-recorded "how high do you need to be, in each direction, to be seen from here" table for one fixed location. |
| DTED | A standard file format for elevation (terrain height) data. |
| SRTM | The NASA mission that measured most of the world's elevation, now freely available in DTED format. |
| Quantized mesh | The specific file format Cesium uses for one terrain tile. |
| glTF | The 3D model file format we'll use for aircraft/ship models (also what Blender exports). |
| FGAIAircraft | FlightGear's own built-in system for background/AI-controlled aircraft. |

## Where to look for more detail

- `PRD.md` — what's being built and why, in product terms.
- `architecture.md` — the full technical design.
- `architecture-essentials.md` — a one-page technical cheat sheet.
- `EMITTER_REALISM_DESIGN.md` — the plan for making emitters real AI aircraft.
- `progress/PROGRESS_LOG.md` — a running, dated log of everything built and every bug found/fixed, in narrative form.
