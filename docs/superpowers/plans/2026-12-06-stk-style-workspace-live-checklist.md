# STK-style workspace - live FlightGear checklist

Run with FlightGear installed and the Emitter Control Script installed
(Scenario Properties > FlightGear). Tick each box, or note what you saw.

- [ ] **Welcome -> New -> workspace.** Create a Scenario with a runway start at
  your usual airport. Expected: the workspace opens, FlightGear (launched or
  connected) puts the aircraft on that airport's active runway, paused, and the
  toolbar clock shows the scenario start time. If the aircraft doesn't move,
  the status bar shows FlightGear's reply (plan ruling 4); use Move SUT Here...
  and report the message.
- [ ] **Clock follows FlightGear.** Press Play; within 2 s the toolbar clock and
  FlightGear's own clock (FlightGear's Environment > Time Settings) agree.
- [ ] **Pause freezes everything.** Pause: FlightGear freezes, the toolbar clock
  stops, airborne emitters stop on the map and in FlightGear's view.
  `/sim/freeze/clock` (Property Tree dock) reads true.
- [ ] **Speed 2x / 4x / 8x.** Each step: FlightGear's `/sim/speed-up` matches, the
  clock runs that much faster, airborne emitters keep pace and stay smooth in
  FlightGear. If 8x makes the flight model unstable, report it: 8x is then
  removed from `SPEED_STEPS` (plan ruling 10).
- [ ] **FlightGear's own keys.** Press P in FlightGear: the toolbar shows Play
  within about a second. Press a/A: the speed readout follows.
- [ ] **FlightGear speed keys past 8x.** Press `a` in FlightGear several times
  past 8x. Expected: the toolbar label shows the real rate (for example
  "16x"), and a later Faster/Slower steps from 8x. A failure (label stuck, or
  Faster/Slower jumping to a strange speed) means the speed snapping is wrong.
- [ ] **FlightGear keyboard focus.** Click into the 3D tile and fly with the
  keyboard. Expected: the keys reach FlightGear (the WM_PARENTNOTIFY fix,
  Task 9). If they don't, the tile isn't handing focus over; say whether it
  happens in the split layout, the 3D-only layout, or both.
- [ ] **Insert a Facility by map click.** Insert > Insert Object..., Facility,
  Click on 2D Map, click the map. Expected: "Facility 1" on the map and in the
  Object Browser, selected, its Properties open; the ground radar model appears
  in FlightGear at that point.
- [ ] **Timeline bars.** Fly toward the Facility. Expected: a red bar grows on its
  row while it detects you, an amber bar while your RWR sees it; both stop
  growing while paused.
- [ ] **Stop time.** Open Scenario Properties, set the stop time a few minutes
  ahead, Apply, play past it. Expected: FlightGear pauses and the "Scenario
  period ended" bar appears; Extend by 1 hour and Keep flying both resume.
- [ ] **Reset to Start.** Expected: aircraft back on the start runway, clock back
  to the start time, airborne emitters back at their route starts, Timeline
  empty, paused.
- [ ] **FlightGear tile resizing.** Drag the splitter between the map and
  FlightGear, and switch View > Layout between all three: FlightGear's picture
  always fills its tile, and nothing draws over it.
- [ ] **Quick Fly.** From the Welcome window: FlightGear unpauses at once, no stop
  time.
- [ ] **An old scenario.** Open a scenario saved before this update: its emitters
  and SUT settings load.
- [ ] **Replay.** File > Open Recorded Flight, pick a session: the toolbar
  switches to Replay (slider, step, reverse), the Timeline shows "not recorded"
  rows, clicking the Timeline seeks, Exit Replay returns to live.
- [ ] **Properties window size.** Open Scenario Properties. Expected: it opens
  wide enough for its widest page (about 1250 px for the Platform Library) and
  is never wider than the screen. Look at the Environment, Platform Library
  and FlightGear pages, and at the SUT Properties Route page: nothing is cut
  off or needs sideways scrolling. A failure means the first-show widening
  misjudged a page.
- [ ] **Route Manager layout.** In SUT Properties > Route the groups are stacked
  (not in one wide row), and a bad airport or cruise value shows its message
  under the field, not in a pop-up box.
- [ ] **Disabled-control tooltips.** Hover a greyed-out button: Play while
  disconnected, Launch FlightGear while FlightGear is running. The tooltip says
  why it is disabled. A blank tooltip means that control was missed.
