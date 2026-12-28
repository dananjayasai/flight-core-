// Builds FlightCore_Engineering_Overview.pptx for engineers: how FlightCore
// works, what it is built on, its pros and cons. Numbers come from facts.json
// (written by gather.py from the repo). Usage: node build_deck.js <out.pptx>
const pptxgen = require("pptxgenjs");
const path = require("path");
const fs = require("fs");
const { applyTheme } = require("C:/Users/drrad/.claude/plugins/cache/anthropic-agent-skills/document-skills/c82f95bc9d46/skills/pptx/scripts/apply_theme.js");

const out = process.argv[2];
const facts = JSON.parse(fs.readFileSync(path.join(__dirname, "facts.json"), "utf8"));
const fmt = (n) => n.toLocaleString("en-US");

const THEME = {
  name: "FlightCore Radar",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1A1F24", lt1: "FFFFFF", dk2: "0E2A3B", lt2: "EEF3F6",
    accent1: "2E9E6B", accent2: "E39B2D", accent3: "3A7CA5", accent4: "C0504D",
    accent5: "7A8B99", accent6: "5BC0BE", hlink: "3A7CA5", folHlink: "7A8B99",
  },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "FlightCore engineering overview";
pres.author = "FlightCore team";
const C = pres.SchemeColor;
const W = 13.333;

// ---- Layouts -------------------------------------------------------------
pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 2.3, w: 11.7, h: 1.3, fontSize: 54, bold: true, color: C.background1, valign: "bottom", align: "left" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.75, w: 11.7, h: 1.4, fontSize: 22, color: C.background2, valign: "top" }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: C.background1 },
  margin: [0.5, 0.6, 0.7, 0.6],
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 0.9, fontSize: 32, bold: true, color: C.text2, valign: "middle", align: "left" }, text: "" } },
    { text: { text: "FlightCore engineering overview", options: { x: 0.6, y: 7.0, w: 6, h: 0.3, fontSize: 10, color: C.accent5 } } },
  ],
  slideNumber: { x: 12.2, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: C.accent5, align: "right" },
});

// ---- Helpers ---------------------------------------------------------------
// A tinted rounded card with a bold heading and body text.
function card(slide, x, y, w, h, head, body, accent, name, size = 14) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: C.background2 }, line: { color: C.background2 }, objectName: name + " card" });
  slide.addText(head, { x: x + 0.2, y: y + 0.15, w: w - 0.4, h: 0.45, fontSize: 17, bold: true, color: accent, margin: 0, isTextBox: true, objectName: name + " heading" });
  slide.addText(body, { x: x + 0.2, y: y + 0.65, w: w - 0.4, h: h - 0.8, fontSize: size, color: C.text1, valign: "top", margin: 0, isTextBox: true, objectName: name + " body", paraSpaceAfter: 4 });
}
// The deck's motif: a filled "radar dot" circle holding a number or letter.
function dot(slide, x, y, d, label, fill, name) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill }, objectName: name });
  slide.addText(label, { x, y, w: d, h: d, fontSize: d >= 0.6 ? 20 : 14, bold: true, color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: name + " label" });
}
function bullets(items, size = 15) {
  return items.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < items.length - 1, fontSize: size, paraSpaceAfter: 8 } }));
}
// A labelled box for the architecture diagram.
function box(slide, x, y, w, h, head, sub, fill, name) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.1, fill: { color: fill }, line: { color: fill }, objectName: name });
  slide.addText([{ text: head, options: { bold: true, fontSize: 16, breakLine: true } }, { text: sub, options: { fontSize: 12 } }],
    { x: x + 0.1, y: y + 0.05, w: w - 0.2, h: h - 0.1, color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: name + " text" });
}
function arrow(slide, x, y, w, h, label, lx, ly, lw, name, flipH = false) {
  slide.addShape(pres.shapes.LINE, { x, y, w, h, flipH, line: { color: C.accent5, width: 2, endArrowType: "triangle" }, objectName: name });
  if (label) slide.addText(label, { x: lx, y: ly, w: lw, h: 0.3, fontSize: 11, color: C.text1, align: "center", margin: 0, isTextBox: true, objectName: name + " label" });
}
const content = (section) => pres.addSlide({ masterName: "CONTENT", sectionTitle: section });

// ---- 1. Title ----------------------------------------------------------------
pres.addSection({ title: "Overview" });
let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Overview" });
s.addText("FlightCore", { placeholder: "title" });
s.addText("How it works: architecture, models and trade-offs\nEngineering overview, 28 December 2026", { placeholder: "body" });
dot(s, 0.8, 1.2, 0.5, "", C.accent1, "Title dot 1");
dot(s, 1.45, 1.2, 0.5, "", C.accent2, "Title dot 2");
dot(s, 2.1, 1.2, 0.5, "", C.accent3, "Title dot 3");
s.addNotes("FlightCore is an in-house desktop tool for RF and electronic-warfare scenario work. This deck is for engineers who will build on or maintain it: how the parts fit, which models it uses, what it is built on, and where its limits are. The companion workbook FlightCore_Data.xlsx holds the detailed tables (features, tech stack, every module, every check, presets, a sample PDW list).");

// ---- 2. What it is -----------------------------------------------------------
s = content("Overview");
s.addText("Offline STK-style RF scenarios around FlightGear", { placeholder: "title" });
const stats = [
  [fmt(facts.python_lines), "lines of Python", `${facts.python_files} files in fgcore/`, C.accent1],
  [fmt(facts.cpp_lines), "lines of C++", "the fc3d.exe 3D viewer", C.accent3],
  [String(facts.check_count), "automated checks", "plus viewer unit tests and self-test", C.accent2],
  [fmt(facts.commits), "commits", "since " + facts.first_commit, C.accent5],
];
stats.forEach(([big, label, sub, col], i) => {
  const x = 0.6 + i * 3.08;
  s.addText(big, { x, y: 1.55, w: 2.9, h: 1.0, fontSize: 54, bold: true, color: col, margin: 0, isTextBox: true, objectName: "Stat " + label });
  s.addText([{ text: label, options: { bold: true, breakLine: true } }, { text: sub, options: { color: C.accent5 } }],
    { x, y: 2.55, w: 2.9, h: 0.7, fontSize: 14, color: C.text1, margin: 0, isTextBox: true, objectName: "Stat caption " + label });
});
card(s, 0.6, 3.9, 3.85, 2.2, "Fly a real aircraft", "The System Under Test (SUT) is flown in FlightGear, launched straight at the scenario's start point, in the air or on a runway.", C.accent1, "Fly", 16);
card(s, 4.74, 3.9, 3.85, 2.2, "Compute who sees whom", "Radars, sensors, RWRs and comms links on every object. Detection uses real link budgets over DTED terrain, every tick.", C.accent3, "Compute", 16);
card(s, 8.88, 3.9, 3.85, 2.2, "Zero internet", "Map, terrain, 3D globe, installers: every byte is on disk. Built for closed networks.", C.accent2, "Offline", 16);
s.addNotes("The goal set for the project is STK 11 feature parity for the work this team does: place emitters, attach radars and sensors, and see access and detection live. Unlike STK, it flies a real flight-dynamics aircraft (FlightGear) as the SUT, and it runs with no licence server and no internet. Counts on this slide were read from the repository on 28 Dec 2026.");

// ---- 3. Architecture ---------------------------------------------------------
pres.addSection({ title: "Architecture" });
s = content("Architecture");
s.addText("Three processes, one source of truth in FlightCore", { placeholder: "title" });
box(s, 0.6, 2.2, 2.9, 1.7, "FlightGear", "fgfs.exe: flight dynamics, out-the-window view", C.accent5, "Box FlightGear");
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 4.6, y: 1.5, w: 4.2, h: 3.9, rectRadius: 0.1, fill: { color: C.text2 }, line: { color: C.text2 }, objectName: "Box FlightCore" });
s.addText("FlightCore (Python, PySide6)", { x: 4.7, y: 1.6, w: 4.0, h: 0.45, fontSize: 16, bold: true, color: C.background1, align: "center", margin: 0, isTextBox: true, objectName: "FlightCore heading" });
[["GUI, 2D Map, Properties", C.accent3], ["Scenario store (SQLite)", C.accent3], ["RF, LOS and comms engines", C.accent1], ["Flight Log (SQLite)", C.accent3]].forEach(([t, col], i) => {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 4.85, y: 2.15 + i * 0.78, w: 3.7, h: 0.62, rectRadius: 0.06, fill: { color: col }, line: { color: col }, objectName: "Part " + t });
  s.addText(t, { x: 4.85, y: 2.15 + i * 0.78, w: 3.7, h: 0.62, fontSize: 14, color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: "Part label " + t });
});
box(s, 9.9, 2.2, 2.85, 1.7, "3D View", "fc3d.exe: C++ osgEarth, embedded by window handle", C.accent3, "Box fc3d");
box(s, 4.6, 5.85, 4.2, 0.95, "Jaitra RF Studio", "PDW files to the UXG", C.accent2, "Box RF Studio");
arrow(s, 3.5, 2.7, 1.1, 0, "UDP 10 Hz", 3.45, 2.35, 1.2, "Arrow telemetry");
arrow(s, 3.5, 3.4, 1.1, 0, "telnet sets", 3.45, 3.45, 1.2, "Arrow telnet", true);
arrow(s, 8.8, 2.75, 1.1, 0, "JSON lines", 8.75, 2.4, 1.2, "Arrow scene");
arrow(s, 8.8, 3.4, 1.1, 0, "edits, picks", 8.75, 3.45, 1.2, "Arrow edits", true);
arrow(s, 6.7, 5.4, 0, 0.45, "", 0, 0, 0, "Arrow PDW");
s.addText("PDW CSV", { x: 6.85, y: 5.45, w: 1.2, h: 0.3, fontSize: 11, color: C.text1, margin: 0, isTextBox: true, objectName: "PDW label" });
s.addText(bullets(["FlightCore owns all state; the other two only show or fly it", "fc3d connects back to 127.0.0.1 with a one-time token", "Each part can crash or restart without losing the scenario"], 13),
  { x: 9.9, y: 4.3, w: 2.85, h: 2.4, color: C.text1, valign: "top", margin: 0, isTextBox: true, objectName: "Architecture notes" });
s.addNotes("FlightGear runs as its own process. FlightCore reads its Generic Protocol UDP telemetry at 10 Hz on a background thread and writes properties over telnet (position, heading, speed, clock pinned to noon, weather, autopilot). The 3D View is a separate C++ program: FlightCore listens on a localhost port, starts fc3d.exe with that port and a random token, and after a ready message every line is a JSON message both ways. FlightCore sends scene and state messages; the viewer sends picks, edits and camera events back. The viewer's window is embedded in a dockable Qt tab by its HWND. The PDW export writes a CSV that Jaitra RF Studio imports and turns into the UXG's binary PDW format.");

// ---- 4. Tick -----------------------------------------------------------------
s = content("Architecture");
s.addText("Every tick: telemetry in, detections out", { placeholder: "title" });
const steps = [
  ["Receive", "UDP thread parses a Generic Protocol sample into a TelemetrySample"],
  ["Move", "Emitters advance along patterns and routes on the scenario clock"],
  ["Compute", "Terrain masks, radar Pd, EO/IR, RWR, comms links and chains"],
  ["Show", "2D map repaint, 3D scene feed, RWR scope, tables, sweep at 20 Hz"],
  ["Record", "Logger thread writes SUT and emitter samples to SQLite"],
];
steps.forEach(([head, body], i) => {
  const x = 0.6 + i * 2.5;
  dot(s, x + 0.8, 1.7, 0.75, String(i + 1), i === 2 ? C.accent1 : C.accent3, "Step dot " + head);
  if (i < steps.length - 1) arrow(s, x + 1.7, 2.07, 1.5, 0, "", 0, 0, 0, "Step arrow " + i);
  s.addText(head, { x, y: 2.65, w: 2.35, h: 0.45, fontSize: 18, bold: true, color: C.text2, align: "center", margin: 0, isTextBox: true, objectName: "Step " + head });
  s.addText(body, { x: x + 0.05, y: 3.1, w: 2.25, h: 1.4, fontSize: 14, color: C.text1, align: "center", valign: "top", margin: 0, isTextBox: true, objectName: "Step body " + head });
});
card(s, 0.6, 4.9, 12.1, 1.6, "Design rule: maths without Qt",
  "Physics lives in plain-Python modules (fgcore/los, antennas, attachments, comms) that never import Qt. The GUI calls them; each has a runnable check that feeds it numbers and asserts results. The 2D map and the 3D feed read the same computed state, so the two views cannot disagree.", C.accent1, "Rule", 16);
s.addNotes("The heavy LOS work is throttled (terrain masks are built once per ground site and cached; the per-tick cost is an angle lookup). Coverage wedges were moved onto every emitter tick in this round so the radar sweep animates at 20 Hz instead of jumping once a second. Logging runs on its own thread so a slow disk never stalls the GUI.");

// ---- 5. Code map ---------------------------------------------------------------
s = content("Architecture");
s.addText("Most of the code is GUI; the models are compact", { placeholder: "title" });
const pk = Object.entries(facts.packages).sort((a, b) => b[1] - a[1]).slice(0, 10);
s.addChart(pres.charts.BAR, [{ name: "Lines", labels: pk.map(([k]) => k.replace("fgcore/", "")), values: pk.map(([, v]) => v) }], {
  x: 0.6, y: 1.45, w: 7.4, h: 5.3, barDir: "bar", catAxisOrientation: "maxMin",
  chartColors: [THEME.colors.accent3], showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 11, dataLabelColor: THEME.colors.dk1,
  dataLabelFontFace: "+mn-lt", catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", catAxisLabelFontSize: 12, valAxisLabelFontSize: 10,
  catAxisLabelColor: THEME.colors.dk1, valAxisLabelColor: THEME.colors.accent5, valGridLine: { color: THEME.colors.lt2, size: 1 }, catGridLine: { style: "none" },
  showLegend: false, showTitle: true, title: "Python lines per fgcore package", titleFontFace: "+mn-lt", titleFontSize: 14, titleColor: THEME.colors.dk2,
  valAxisLabelFormatCode: "#,##0", dataLabelFormatCode: "#,##0",
});
s.addText(bullets([
  "gui: every form, Properties page and the 2D map painter",
  "los, antennas, attachments, comms: the physics, Qt-free and script-tested",
  "view3d: the Python side of the 3D View link",
  `viewer3d/src: ${fmt(facts.cpp_lines)} C++ lines in ${facts.cpp_files} files`,
  `${facts.walkthrough_docs} DO-178C-style walkthrough records explain each module function by function`,
], 15), { x: 8.4, y: 1.6, w: 4.3, h: 5.1, color: C.text1, valign: "top", margin: 0, isTextBox: true, objectName: "Code map notes" });
s.addNotes("Sheet 'Python modules' in the workbook lists every file with its line count, the first paragraph of its docstring and its walkthrough record. The GUI share is large because STK-style editing means many forms; the models themselves are a few thousand lines each.");

// ---- 6. Scenario objects ------------------------------------------------------
pres.addSection({ title: "Models" });
s = content("Models");
s.addText("Scenario objects behave like STK objects", { placeholder: "title" });
const objs = [
  ["SUT", "Flown in FlightGear. Start point in the air (altitude, speed, heading) or on a runway. Route with per-waypoint altitude and speed.", C.accent1],
  ["Aircraft", "Kinematic emitter on the scenario clock: circle, racetrack, figure-8 or waypoint route. Editable live in 2D and 3D.", C.accent3],
  ["Facility", "Ground site on terrain plus mast height, or a fixed altitude. Facing and sector limits gate detection.", C.accent2],
  ["Ship / Marine", "On the sea surface with a mast height, facing and sector limits.", C.accent5],
];
objs.forEach(([head, body, col], i) => {
  const x = 0.6 + (i % 2) * 6.15, y = 1.5 + Math.floor(i / 2) * 2.15;
  card(s, x, y, 5.95, 1.9, head, body, col, "Object " + head, 17);
});
s.addText("Attachments on any object: radars, EO/IR sensors, transmitters, receivers, ESM receivers, jammers, each with its own antenna and pointing.",
  { x: 0.6, y: 5.95, w: 12.1, h: 0.7, fontSize: 15, italic: true, color: C.text2, margin: 0, isTextBox: true, objectName: "Attachments line" });
s.addNotes("Aircraft emitters are kinematic (FlightCore moves them along the plan and shows them in FlightGear), not full flight-dynamics models. That keeps patterns exact and cheap; the cost is that they do not have real climb or turn limits beyond what the pattern maths enforces. A turn-radius complaint recurred three times with three different causes, documented in the progress log.");

// ---- 7. Radar model -------------------------------------------------------------
s = content("Models");
s.addText("Radar detection: a real link budget into one Pd formula", { placeholder: "title" });
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y: 1.5, w: 7.3, h: 2.2, rectRadius: 0.08, fill: { color: C.text2 }, line: { color: C.text2 }, objectName: "Equation panel" });
s.addText([
  { text: "SNR = Pt + Gt + Gr + 20 log λ + 10 log σ − 30 log 4π − 40 log R − kT₀B − NF − L", options: { breakLine: true } },
  { text: "      + integration gain (N pulses) − polarization loss − rain loss", options: { breakLine: true } },
  { text: "Pd = Pfa ^ (1 / (1 + SNR))", options: { bold: true, fontSize: 24, color: C.accent6 } },
], { x: 0.8, y: 1.6, w: 6.9, h: 2.0, fontSize: 14, color: C.background1, fontFace: "Cambria", valign: "middle", margin: 0, isTextBox: true, objectName: "Equation" });
s.addText(bullets([
  "Per-radar Pt, gain, frequency, PRI, pulse width, bandwidth, noise figure, losses",
  "Pulses: a fixed count, or Auto from beamwidth, scan rate and PRF; coherent or non-coherent",
  "Swerling 0 to 4 targets; Pfa editable",
  "Polarization: linear (tilt) or circular, with a cross-pol floor",
  "Rain: ITU-R P.838 coefficients on disk; clutter: constant-gamma by ground type",
], 14), { x: 0.6, y: 3.95, w: 7.3, h: 2.8, color: C.text1, valign: "top", margin: 0, isTextBox: true, objectName: "Radar inputs" });
card(s, 8.3, 1.5, 4.4, 2.4, "Why this form", "Closed form, exact for a Swerling 1 single pulse, cheap enough for every radar-target pair every tick. Old abstract presets still work through the same formula.", C.accent1, "Why");
card(s, 8.3, 4.2, 4.4, 2.55, "Limits", "No multipath or ducting. Clutter is one gamma per ground type, not a terrain-cell clutter map. Real spec-sheet ranges need the pulse count set, or results come out shorter.", C.accent4, "Limits");
s.addNotes("Detection probability uses Pd = Pfa^(1/(1+SNR)), the exact Swerling 1 single-pulse result; it was chosen over Shnidman's approximation. Group C added the waveform (PRF, pulse width or duty factor, number of pulses with integration), polarization, extra gains and losses with a back-lobe floor, scenario rain, and per-radar clutter. A real bug found in group C: the pulse-count Auto mode was fixed before merge.");

// ---- 8. Antennas / signatures --------------------------------------------------
s = content("Models");
s.addText("Antennas, signatures and sensors", { placeholder: "title" });
[["Antennas", ["11 STK models: isotropic, Gaussian, parabolic, rectangular, cosine, phased array, dipole, helix, sector, csc², pattern file", "Scan types and beam pointing", "Back-lobe floor", "RWR array: 8 dorsal and ventral octants"], C.accent3],
 ["Radar cross section", [`${facts.presets.RCS.length} aspect-angle RCS curves (0 to 180°)`, `${facts.presets["SUT platform"].length} SUT platform presets pair an RCS with an EO/IR signature`, "Scenario default RCS fills objects with none"], C.accent1],
 ["EO/IR", ["Johnson-criteria detection from target size and radiant intensity", `${facts.presets["EO/IR sensor"].length} sensor and ${facts.presets["EO/IR signature"].length} signature presets`, "Same terrain masks as radar"], C.accent2]]
  .forEach(([head, items, col], i) => {
    const x = 0.6 + i * 4.1;
    dot(s, x, 1.55, 0.6, head[0], col, "Col dot " + head);
    s.addText(head, { x: x + 0.75, y: 1.55, w: 3.1, h: 0.6, fontSize: 20, bold: true, color: C.text2, valign: "middle", margin: 0, isTextBox: true, objectName: "Col head " + head });
    s.addText(bullets(items, 14), { x, y: 2.35, w: 3.8, h: 2.0, color: C.text1, valign: "top", margin: 0, isTextBox: true, objectName: "Col body " + head });
  });
// RCS presets as curves: m² against aspect angle (0 = nose-on), log scale.
const rcsCurves = facts.presets.RCS.map((r) => ({ name: r.id, points: JSON.parse(r.aspect_curve.replace(/\(/g, "[").replace(/\)/g, "]")) }));
s.addChart(pres.charts.LINE, rcsCurves.map((c) => ({ name: c.name, labels: c.points.map(([a]) => a + "°"), values: c.points.map(([, v]) => v) })), {
  x: 0.6, y: 4.4, w: 12.1, h: 2.45, valAxisLogScaleBase: 10, lineSize: 2, lineDataSymbol: "none",
  chartColors: [THEME.colors.accent1, THEME.colors.accent3, THEME.colors.accent2, THEME.colors.accent4, THEME.colors.accent5, THEME.colors.accent6, THEME.colors.dk2],
  showLegend: true, legendPos: "r", legendFontSize: 11, legendFontFace: "+mn-lt", legendColor: THEME.colors.dk1,
  catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", catAxisLabelFontSize: 10, valAxisLabelFontSize: 10,
  catAxisLabelColor: THEME.colors.dk1, valAxisLabelColor: THEME.colors.accent5, valGridLine: { color: THEME.colors.lt2, size: 1 }, catGridLine: { style: "none" },
  showTitle: true, title: "RCS presets: m² by aspect angle (log scale)", titleFontFace: "+mn-lt", titleFontSize: 12, titleColor: THEME.colors.dk2,
  objectName: "RCS chart",
});
s.addNotes("Antenna gain formulas come from Balanis, Skolnik, Stutzman and Thiele, and Kraus; STK's Gaussian relation G·θ² = π² was matched against STK's own numbers (1.59733° gives 41.0376 dB). The EO/IR work caught a broken Johnson formula in early research before it shipped. All preset values are in the workbook's preset sheets.");

// ---- 9. Terrain -------------------------------------------------------------------
s = content("Models");
s.addText("Terrain: read DTED once, look up masks every tick", { placeholder: "title" });
const tsteps = [["DTED on disk", "Level 1/2 tiles, offline"], ["Elevation grid", "numpy, per area"], ["Az-El mask", "per ground site, built once, cached"], ["Tick lookup", "target elevation vs mask"]];
tsteps.forEach(([h, b], i) => {
  const x = 0.6 + i * 3.1;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.6, w: 2.7, h: 1.3, rectRadius: 0.08, fill: { color: i === 3 ? C.accent1 : C.accent3 }, line: { color: i === 3 ? C.accent1 : C.accent3 }, objectName: "Terrain step " + h });
  s.addText([{ text: h, options: { bold: true, fontSize: 17, breakLine: true } }, { text: b, options: { fontSize: 13 } }],
    { x, y: 1.6, w: 2.7, h: 1.3, color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: "Terrain step text " + h });
  if (i < 3) arrow(s, x + 2.72, 2.25, 0.36, 0, "", 0, 0, 0, "Terrain arrow " + i);
});
card(s, 0.6, 3.4, 5.95, 2.9, "Also built on this", "Terrain import (GeoTIFF, DTED) and editing: raise, lower or flatten areas, and every mask and the 3D View follow. Aircraft body masks (top, belly, nose, tail). Viewshed and terrain-mask fans in 3D. Coverage figures of merit and multi-hop Chains reuse the same access test.", C.accent3, "Terrain uses", 16);
card(s, 6.75, 3.4, 5.95, 2.9, "Known limit", "Terrain exists only where DTED is on disk: today 74-79°E, 11-19°N. Outside it the ground is flat at sea level, in both the maths and the 3D View, so a scenario off the west coast shows no terrain. Extending coverage means importing more tiles; no code change.", C.accent4, "Terrain limit", 16);
s.addNotes("This is STK's own technique: sample the terrain around a fixed site once in every direction and store the minimum elevation angle needed to be seen; after that a check is one comparison. A user report this round ('no terrain in the 3D View') was this coverage limit, not a bug: the SUT was at 19.27N 73.0E, west of the DTED on disk.");

// ---- 10. 3D View --------------------------------------------------------------------
pres.addSection({ title: "Integration" });
s = content("Integration");
s.addText("The 3D View is a separate C++ process", { placeholder: "title" });
s.addText(bullets([
  "osgEarth reads DTED and GeoTIFF offline; it replaced a Cesium view that needed the internet",
  "A viewer crash or driver fault cannot take the scenario down",
  "The Python GUI stays responsive while the globe renders",
  "Self-test renders a scene offscreen and checks objects, models, camera and frame time",
], 15), { x: 0.6, y: 1.55, w: 5.6, h: 5.1, color: C.text1, valign: "top", margin: 0, isTextBox: true, objectName: "3D why" });
s.addTable([
  [{ text: "Problem found", options: { bold: true, color: C.background1, fill: { color: C.text2 } } }, { text: "Fix", options: { bold: true, color: C.background1, fill: { color: C.text2 } } }],
  ["NVIDIA driver crash in terrain pool", "OSGEARTH_REX_NO_POOL set at launch"],
  ["Viewer hung on exit", "Quit message, then TerminateProcess after 3 s"],
  ["Aircraft drawn standing on its tail", ".ac models are Y-up: rotate 90° to Z-up on load"],
  ["Camera stuck following the SUT", "Pan or double-click now breaks the tether"],
  ["Fresh install crashed at start (0xC0000409)", "DLLs' high-entropy flag cleared; ASLR kept on"],
], { x: 6.5, y: 1.55, w: 6.2, colW: [2.9, 3.3], fontSize: 13, color: C.text1, border: { type: "solid", pt: 0.5, color: C.background2 }, fill: { color: C.background1 }, valign: "middle", rowH: 0.62, objectName: "3D fixes table" });
s.addNotes("The last three fixes are from this round (branch fix/3d-model-axes). The start-up crash was a MinGW detail: DLLs reach data in other DLLs through 32-bit offsets, which only work while both sit within 2 GB. MSYS2 marks its DLLs high-entropy, so Windows may scatter them over a wide range and a fresh copy could land two of them too far apart. The bundle step now clears only that flag: Windows still randomises every DLL (ASLR stays on) but packs them in a narrow band.");

// ---- 11. STK groups ------------------------------------------------------------------
s = content("Integration");
s.addText("Everything editable, STK-style: groups A to E", { placeholder: "title" });
const groups = [["A", "Routes and positions", "Position pages (lat/lon, DMS, MGRS), waypoint tables, scenario route"],
  ["B", "Per-object graphics", "Colour, show/hide, labels, range contours, symbols, line widths in 2D and 3D"],
  ["C", "Detailed RF", "Waveform and integration, polarization, gains and losses, rain, clutter"],
  ["D", "Scenario-wide settings", "Units, fonts, 3D global attributes, scenario RF defaults"],
  ["E", "Edit from the 3D View", "Right-click menu, Properties, drag routes, aircraft and heights in 3D"]];
groups.forEach(([g, h, b], i) => {
  const y = 1.45 + i * 0.98;
  dot(s, 0.6, y + 0.1, 0.7, g, [C.accent1, C.accent3, C.accent2, C.accent5, C.accent6][i], "Group dot " + g);
  s.addText(h, { x: 1.55, y, w: 3.6, h: 0.9, fontSize: 18, bold: true, color: C.text2, valign: "middle", margin: 0, isTextBox: true, objectName: "Group head " + g });
  s.addText(b, { x: 5.2, y, w: 7.5, h: 0.9, fontSize: 15, color: C.text1, valign: "middle", margin: 0, isTextBox: true, objectName: "Group body " + g });
});
s.addText("All five merged and on GitHub. Their live checklists with FlightGear running have not been run yet.",
  { x: 0.6, y: 6.45, w: 12.1, h: 0.4, fontSize: 14, italic: true, color: C.accent4, margin: 0, isTextBox: true, objectName: "Groups status" });
s.addNotes("The STK 11 property pages were transcribed from 20 screenshots into docs/stk_reference/stk_property_pages.md and used as the spec for these groups. Each group went through a written design, a plan, task-by-task review and a final whole-branch review before merging.");

// ---- 12. PDW --------------------------------------------------------------------------
s = content("Integration");
s.addText("PDW export feeds Jaitra RF Studio with no new encoder", { placeholder: "title" });
const psteps = [["Flight Log", "logged SUT and emitter positions"], ["Power timeline", "one-way received dBm per sample"], ["Resample", "one pulse per PRI, power interpolated"], ["CSV", "TOA, Frequency, PW, Amp"], ["RF Studio", "import_file, then build_file"]];
psteps.forEach(([h, b], i) => {
  const x = 0.6 + i * 2.48;
  const col = i < 4 ? C.accent3 : C.accent2;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.6, w: 2.15, h: 1.45, rectRadius: 0.08, fill: { color: col }, line: { color: col }, objectName: "PDW step " + h });
  s.addText([{ text: h, options: { bold: true, fontSize: 16, breakLine: true } }, { text: b, options: { fontSize: 12 } }],
    { x: x + 0.08, y: 1.6, w: 2.0, h: 1.45, color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: "PDW step text " + h });
  if (i < 4) arrow(s, x + 2.17, 2.32, 0.29, 0, "", 0, 0, 0, "PDW arrow " + i);
});
s.addText("Verified end to end", { x: 0.6, y: 3.4, w: 6, h: 0.45, fontSize: 18, bold: true, color: C.text2, margin: 0, isTextBox: true, objectName: "PDW verified head" });
s.addText(bullets([
  "A FlightCore CSV imports into RF Studio with all 4 columns mapped and no warnings: 2,001 PDWs, a 60,144-byte UXG file, no issues",
  "The workbook's Sample PDW sheet (20,000 pulses, Fire-control radar, a 10 s inbound pass) imports the same way",
  "Header names match RF Studio's aliases, so no manual column mapping",
], 14), { x: 0.6, y: 3.9, w: 7.2, h: 2.8, color: C.text1, valign: "top", margin: 0, isTextBox: true, objectName: "PDW verified" });
card(s, 8.2, 3.4, 4.5, 3.0, "Next: live stream and dump", "RF Studio already streams raw 28-byte PDWs to the N5193A UXG over TCP port 5033, with lead time and drift margins. The next step lets FlightCore feed pulses live while a scenario runs, and write a PDW dump of a whole run. Design to be agreed first.", C.accent2, "PDW next");
s.addNotes("The check tests/check_pdw_uxg_roundtrip.py runs the whole chain against the real RF Studio code on this PC and skips cleanly if that project is not present. Amplitude is the one-way received power at the SUT from the radar's real Pt, gain, frequency and losses; TOA spacing is the radar's PRI.");

// ---- 13. Tech stack ---------------------------------------------------------------------
pres.addSection({ title: "Assessment" });
s = content("Assessment");
s.addText("Tech stack and its trade-offs", { placeholder: "title" });
const hdr = (t) => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.text2 } } });
const stackRows = [
  ["Python 3.14", "Whole app", "Readable, fast to change", "Per-tick maths slower than C++"],
  ["PySide6 6.11 (Qt)", "GUI, map, docks", "Mature docking, QPainter, offscreen tests", "Big install; thread rules"],
  ["numpy 2.5", "Grids and masks", "Vector maths, no SciPy", "Binary wheel to ship"],
  ["SQLite", "Scenarios, logs", "One file, no server", "Single writer"],
  ["FlightGear 2024.1", "SUT flight", "Real FDMs, telnet/UDP access", "Startup quirks need workarounds"],
  ["osgEarth 3.8 + OSG 3.6.5", "3D View", "Offline globe, reads DTED", "~190 DLLs, driver and loader quirks"],
  ["GDAL 3.13 / PROJ 9.9", "Terrain I/O", "Reads every format", "Data folders must ship"],
  ["MSYS2 GCC 16, CMake", "Viewer build", "Prebuilt libraries", "MinGW DLL range rule"],
  ["Inno Setup 7.1", "Installers", "Offline, multi-GB", "6 GB payload"],
];
s.addTable([[hdr("Component"), hdr("Job"), hdr("Pro"), hdr("Con")], ...stackRows],
  { x: 0.6, y: 1.45, w: 12.1, colW: [2.9, 2.2, 3.6, 3.4], fontSize: 13, color: C.text1, rowH: 0.5, valign: "middle",
    border: { type: "solid", pt: 0.5, color: C.background2 }, fill: { color: C.background1 }, objectName: "Stack table" });
s.addNotes("Every library is vendored into the installer: nothing is downloaded at install or run time. Licences are all free for in-house use (PSF, LGPL, BSD, MIT, GPL for FlightGear as a separate program). The workbook's Tech stack sheet has versions, licences, why each was chosen, and fuller pros and cons.");

// ---- 14. Pros and cons ---------------------------------------------------------------------
s = content("Assessment");
s.addText("Strengths and limits", { placeholder: "title" });
const prosCons = [["Strengths", C.accent1, ["Runs fully offline, installer included", "STK-style editing on every object", "Real RF link budgets, not abstract ranges", "Terrain-aware access from DTED", "No licence fees; open, readable stack", "Scripted checks and walkthrough records"]],
  ["Limits", C.accent4, ["FlightGear quirks: clock, weather, trim, autopilot after reposition", "Python per-tick maths caps object counts", "Two programs and ~190 viewer DLLs to ship", "Terrain only where DTED is on disk", "Emitters are kinematic, not flight models", "Live checks of groups A to E still to run"]]];
prosCons.forEach(([head, col, items], i) => {
  const x = 0.6 + i * 6.15;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.5, w: 5.95, h: 4.7, rectRadius: 0.08, fill: { color: C.background2 }, line: { color: C.background2 }, objectName: head + " panel" });
  dot(s, x + 0.25, 1.7, 0.6, i === 0 ? "+" : "−", col, head + " dot");
  s.addText(head, { x: x + 1.0, y: 1.7, w: 4.5, h: 0.6, fontSize: 22, bold: true, color: col, valign: "middle", margin: 0, isTextBox: true, objectName: head + " heading" });
  s.addText(bullets(items, 17), { x: x + 0.3, y: 2.55, w: 5.4, h: 3.5, color: C.text1, valign: "top", margin: 0, isTextBox: true, objectName: head + " list" });
});
s.addNotes("Known FlightGear issues measured live: the clock resets at startup (FlightCore pins it to noon), weather overwrites, do_simple_trim crashes fgfs, and the KAP140 autopilot will not engage after a reposition (still open). The per-tick cost is fine for tens of objects; hundreds would need the hot loops moved to numpy or C++.");

// ---- 15. Verification --------------------------------------------------------------------
s = content("Assessment");
s.addText("How it is verified", { placeholder: "title" });
[[String(facts.check_count), "check scripts", "Each feeds real inputs and asserts results; GUI checks run Qt offscreen", C.accent1],
 ["doctest", "viewer unit tests", "Geometry, messages and terrain maths, run on every viewer build", C.accent3],
 ["self-test", "fc3d.exe --selftest", "Renders a scene offscreen: objects, models upright, camera, frame time", C.accent2],
 [String(facts.walkthrough_docs), "walkthrough records", "DO-178C Table A-5 style, function by function, with findings", C.accent5]]
  .forEach(([big, label, body, col], i) => {
    const x = 0.6 + i * 3.08;
    s.addText(big, { x, y: 1.55, w: 2.9, h: 0.9, fontSize: big.length > 4 ? 36 : 48, bold: true, color: col, margin: 0, isTextBox: true, objectName: "Verify big " + label });
    s.addText(label, { x, y: 2.45, w: 2.9, h: 0.4, fontSize: 16, bold: true, color: C.text2, margin: 0, isTextBox: true, objectName: "Verify label " + label });
    s.addText(body, { x, y: 2.9, w: 2.8, h: 1.4, fontSize: 14, color: C.text1, valign: "top", margin: 0, isTextBox: true, objectName: "Verify body " + label });
  });
card(s, 0.6, 4.7, 12.1, 1.7, "What the checks do not cover",
  "Anything that needs a person watching FlightGear and the real screen: window chrome, live flight behaviour, driver-specific rendering. Those are listed as live checklists per feature and are tracked in progress/PROGRESS_LOG.md; several are still pending.", C.accent4, "Not covered", 16);
s.addNotes("Checks never touch the real project database (each builds the main window against a temporary database). Never simulating mouse or keyboard on a live desktop is a standing rule; GUI checks drive widgets offscreen through QTest instead.");

// ---- 16. Next steps -------------------------------------------------------------------------
s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Assessment" });
s.addText("Next steps", { placeholder: "title" });
s.addText([
  { text: "1  Run the live checklists for groups A to E and this round's 3D fixes", options: { breakLine: true } },
  { text: "2  Design live PDW streaming and a run-length PDW dump with RF Studio", options: { breakLine: true } },
  { text: "3  Import DTED for the operating areas outside 74-79°E, 11-19°N", options: { breakLine: true } },
  { text: "4  Merge branch fix/3d-model-axes and rebuild the installer" },
], { placeholder: "body" });
s.addNotes("Items 1 and 3 need no new code. Item 2 starts with a design: what FlightCore sends (per-pulse or per-dwell), where (straight to the UXG port RF Studio uses, or through RF Studio), and the dump format (CSV, Excel or RF Studio's binary).");

pres.writeFile({ fileName: out }).then(async () => {
  await applyTheme(out, THEME);
  console.log("wrote", out);
});
