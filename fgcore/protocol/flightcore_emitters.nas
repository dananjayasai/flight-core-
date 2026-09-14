# FlightCore airborne emitter control script.
#
# Install: copy this file into FlightGear's per-user settings directory,
# in a "Nasal" subfolder:
#   %APPDATA%\flightgear.org\Nasal\flightcore_emitters.nas
# (that directory is FlightGear's own $FG_HOME - confirmed via
# Nasal/globals.nas in FlightGear's own shipped data: it loads and runs
# every .nas file under $FG_HOME/Nasal/ automatically, on every startup,
# for any aircraft, with no launch flag and no change to FG_ROOT or any
# aircraft file needed). See certification/requirements/
# BASELINE_REQUIREMENTS.md's REQ-EM-100..130 for the full requirement.
#
# What this does: creates FLIGHTCORE_EMITTER_SLOT_COUNT pre-allocated
# "airborne emitter" slots. Each slot is a /models/model[n] entry whose
# position/orientation properties are pointed (via the model's
# *-deg-prop indirection, same technique FlightGear's own aerial-
# refueling tankers use - see FlightGear's shipped Nasal/tanker.nas) at
# this script's own /ai/models/flightcore-emitter[N]/... properties.
# Nothing else in FlightGear writes to those properties, so external
# telnet `set` calls against them are the sole authority over each
# slot's position - exactly what FlightCore's autopilot controller does
# for its own commands already, just for a model instead of the
# player's own aircraft.
#
# Each slot starts inactive at 0,0 (mid-ocean, effectively invisible -
# the model's own range animation hides it past 15km) until FlightCore
# writes real coordinates to it.
#
# Property-tree/model-link layer verified live 2026-08-05 (session 12).
# Visual rendering tested live 2026-08-14 (session 13) and found NOT
# working - see the "load" node comment below for the real bug found and
# fixed. The fix itself was installed and run against real FlightGear, but
# a clean screenshot confirming the model is now visible wasn't obtained
# before that session's testing time ran out.
#
# Session 15: while chasing the still-open visibility confirmation, found
# the model itself was also a poor pick even once the "load" fix landed -
# Models/Maritime/Misc/MarkerBuoy.xml is a small ocean marker buoy, not an
# aircraft silhouette, so even a working render would have looked like an
# unfamiliar dot rather than something recognizable as "the airborne
# emitter (aircraft)" that the app's own naming and this file's own header
# call it. Swapped to Models/Aircraft/F-15-lowpoly.xml - also stock
# FlightGear data (so it's just as portable across installs as the buoy
# was, no aircraft add-on dependency), but an actual low-poly aircraft
# shape built for exactly this kind of use (distant/AI traffic). Its own
# animations (elevator/aileron rotation, gear select) reference properties
# relative to this model's own node (e.g. surface-positions/elevator-pos-
# norm) that this script never sets - they simply stay at their default of
# 0, which reads as neutral control surfaces and gear retracted, both
# reasonable for something meant to look like it's cruising.
#
# Session 22: user report, live - emitter motion "going like a slideshow",
# should be smooth "like how our sut will fly". Root cause: FlightCore can
# only push a fresh authoritative position over telnet a few times a
# second at best (each round trip against real FlightGear costs several
# hundred ms - see fgcore/network/telnet_client.py and
# AutopilotController._submit's own docstring for the measured numbers),
# and this model's *-deg-prop indirection used to point straight at the
# raw position/*-deg properties FlightCore writes - so the model held
# perfectly still between updates, then teleported the instant a new one
# landed. The model manager itself has no interpolation of its own for a
# plain scenery placement like this (that's a real AIBase-object feature
# this lightweight approach deliberately doesn't use - see this file's own
# header comment on why: a plain property-bag model, portable across any
# install, not a full AI traffic object).
#
# Fixed by adding a per-frame interpolation layer entirely inside this
# script: position/*-deg (written by FlightCore, unchanged - no wire
# protocol change needed) is now the interpolation TARGET, and a new
# interp/display-*-deg sub-tree (which the model's *-deg-prop indirection
# now points to instead) eases smoothly toward that target every rendered
# frame, over FLIGHTCORE_EMITTER_INTERP_DURATION_SEC. Whenever FlightCore
# pushes a genuinely new target, the interpolation restarts from wherever
# the model is CURRENTLY displayed (not the old target) - so back-to-back
# updates never produce a visible discontinuity even if one arrives before
# the previous leg finished easing in.
#
# REAL BUG, found live (session 23, same day): the first version of this
# per-frame loop re-resolved every slot's properties by NAME every single
# frame - props.globals.getNode("ai/models",1).getChild("flightcore-
# emitter", i, 1), 32 times a frame. That lookup's cost scales with how
# many *other* children /ai/models has too (real AI/multiplayer traffic
# spawning over the course of a session, not just this script's own 32) -
# fine right after a restart when that list is still short, progressively
# more expensive the longer the session ran and the more traffic
# accumulated, until FlightGear's own frame time collapsed entirely
# (confirmed live: the embedded view visibly froze mid-runway, telnet
# round trips that used to take ~0.3s took 60+ seconds). Fixed by
# resolving every property node exactly ONCE, in flightcore_init_emitters,
# and caching the resulting props.Node references in
# flightcore_emitter_slots - the per-frame tick below now does pure
# getValue()/setDoubleValue() calls on already-resolved handles, no name
# or index lookups anywhere in the hot path, the same "cache the node,
# don't re-look-it-up" pattern FlightGear's own per-frame instrument/
# animation Nasal code uses throughout stock fgdata.
#
# REAL BUG, found live (session 59, user report: "turn radius isnt fixed
# at all... make the emitter work like the real aircraft does" - closed-
# loop simulation confirmed the underlying turn-radius NUMBER is exact to
# 6 decimal places, so the problem had to be here instead): this was
# tuned to 0.4s back when FlightCore could only realistically push a new
# authoritative position every few seconds at best (telnet, before
# session 56/57's fixes). Once positions arrive reliably every ~250ms
# (the airborne-emitter tick interval - both the fast UDP feed and the
# now-batched telnet path settle close to this), a 0.4s ease is LONGER
# than the gap between updates - every new target lands before the
# previous ease ever finishes, restarting it again and again (see this
# file's own "restarts from wherever the model is CURRENTLY displayed"
# comment above) so the displayed position/bank NEVER actually catches up
# to the true target, perpetually trailing behind by a chunk of the ease
# window instead of just smoothing between infrequent updates the way it
# was designed to. On a turn, lagging behind the true position like that
# visibly cuts inside the configured radius, and lagging behind the true
# bank angle means the model never actually shows the correct bank either
# - exactly the "doesn't fly like a real aircraft would for this turn"
# symptom, despite the underlying math driving it being exact. Shortened
# to comfortably clear the ~250ms update interval instead of exceeding
# it, so the ease actually completes and settles between updates again,
# same as it did when 0.4s was still shorter than the real gap between
# them.
#
# Session 63, user ask: "see how sut is giving data i want it to be
# realistic like that for emitters" - session 62 gave AutopilotController.
# set_airborne_emitter_position a genuinely-derived climb/descent pitch
# angle to push (fgcore.mapping.emitters.compute_pitch_deg), instead of
# emitters always flying dead level with no pitch concept at all. Added a
# full pitch-deg-prop indirection here mirroring roll-deg-prop exactly
# (target/display/from/last-target nodes, the same plain-lerp easing, the
# same *-deg-prop pointer on the model) - EXPERIMENTAL like the roll
# addition once was: pitch-deg-prop is a standard FGAIModel/model-
# placement property (mirroring heading-deg-prop/roll-deg-prop, both
# already live-confirmed - session 12/13/33), but this specific one
# hasn't been independently re-confirmed against a live FlightGear render
# yet. Until then, an emitter's altitude genuinely changes during a climb/
# descent (already sent via the existing altitude property, unaffected by
# this change) even if the model doesn't yet visibly tilt nose-up/down
# doing it.
var FLIGHTCORE_EMITTER_INTERP_DURATION_SEC = 0.15;

# Cached per-slot node handles, built once by flightcore_init_emitters -
# see the REAL BUG note above for why the per-frame tick must never
# re-resolve these by name/index.
var flightcore_emitter_slots = [];

# Must match fgcore/autopilot/controller.py's AIRBORNE_EMITTER_SLOT_COUNT -
# see that constant's comment for why this number, not GPU/CPU power, is
# what actually caps concurrent emitters, and why both need to change
# together (raised from 8 to 32, session 16).
# Session 33: user ask - "can we use the jaguar model itself or any other
# custom model". FlightGear's model manager loads whatever this path
# points to (relative to FG_ROOT, or an add-on aircraft's own directory)
# ONCE, at flightcore_init_emitters() time - unlike position/heading/roll
# above, it isn't a live-settable property, so changing it means editing
# this line (FlightCore's "Install Emitter Control Script" step now
# offers to write a chosen model path in here for you - see
# MainWindow._on_install_emitter_script_requested) and reinstalling +
# restarting FlightGear, same one-time-setup flow the script itself
# already needs. Applies to ALL 32 slots uniformly - every emitter placed
# after that looks like this model, not a per-emitter choice (a genuinely
# different, larger feature: FlightGear doesn't support swapping an
# already-loaded model's file at runtime, only which position/orientation
# properties drive it).
var FLIGHTCORE_EMITTER_SLOT_COUNT = 32;
var FLIGHTCORE_EMITTER_MODEL_PATH = "Models/Aircraft/F-15-lowpoly.xml";

# Chase view (session 33/34, user ask: "can we view the airborne emitter
# 3d person view") - see flightcore_emitter_view.xml's own header comment
# for the full picture (view number, --config= loading, why eye=SUT/
# target=this). /sim/flightcore/chase-target/slot is settable via
# AutopilotController.view_airborne_emitter() - -1 means "nothing
# selected", left at whatever it was (0,0 initially) so the view simply
# has no meaningful target until a slot is actually chosen. Cached node
# handles, resolved once in flightcore_init_emitters, same "don't
# re-lookup in the per-frame path" rule as flightcore_emitter_slots
# itself (see the REAL BUG note on that array for why this matters).
var flightcore_chase_slot_node = nil;
var flightcore_chase_lat_node = nil;
var flightcore_chase_lon_node = nil;
var flightcore_chase_alt_node = nil;

var flightcore_init_emitters = func {
    flightcore_emitter_slots = [];
    # Lets FlightCore's Python side tell "script not installed at all"
    # (get_property on this path fails/errors) apart from "an OLDER copy
    # of this script is installed" (this reports a smaller number than
    # AIRBORNE_EMITTER_SLOT_COUNT expects) - session 34, live user report:
    # emitters beyond a certain count ("8") silently never appeared in
    # FlightGear, even though FlightCore itself believed all 32 slots
    # existed. Root cause: FLIGHTCORE_EMITTER_SLOT_COUNT was raised from
    # 8 to 32 back in session 16, but re-running "Install Emitter Control
    # Script" (which is what actually copies a newer copy of this file
    # into $FG_HOME/Nasal/) is a manual step nothing forces - an install
    # from before that session is still sitting there with the OLD value,
    # so this script only ever allocated 8 real slots no matter what the
    # Python side (which reads the current controller.py constant, no
    # install/restart needed) assumes is available.
    props.globals.getNode("sim/flightcore/script-slot-count", 1).setIntValue(FLIGHTCORE_EMITTER_SLOT_COUNT);
    var chase_node = props.globals.getNode("sim/flightcore/chase-target", 1);
    flightcore_chase_slot_node = chase_node.getNode("slot", 1);
    if (flightcore_chase_slot_node.getValue() == nil) flightcore_chase_slot_node.setIntValue(-1);
    flightcore_chase_lat_node = chase_node.getNode("lat-deg", 1);
    flightcore_chase_lon_node = chase_node.getNode("lon-deg", 1);
    flightcore_chase_alt_node = chase_node.getNode("alt-ft", 1);
    for (var i = 0; i < FLIGHTCORE_EMITTER_SLOT_COUNT; i += 1) {
        var ai_node = props.globals.getNode("ai/models", 1).getChild("flightcore-emitter", i, 1);
        ai_node.getNode("active", 1).setBoolValue(0);
        var lat_node = ai_node.getNode("position/latitude-deg", 1);
        var lon_node = ai_node.getNode("position/longitude-deg", 1);
        var alt_node = ai_node.getNode("position/altitude-ft", 1);
        var hdg_node = ai_node.getNode("orientation/true-heading-deg", 1);
        # roll-deg (session 33, user ask: the emitter "should be like real
        # aircraft... how it turns... roll") - AutopilotController.
        # set_airborne_emitter_position now pushes a coordinated-turn bank
        # angle here (fgcore.mapping.emitters.compute_bank_deg), 0 while
        # flying straight.
        var roll_node = ai_node.getNode("orientation/roll-deg", 1);
        # pitch-deg (session 63, user ask: "see how sut is giving data i
        # want it to be realistic like that for emitters" - emitters used
        # to fly at a constant altitude with no climb/descend concept at
        # all, so pitch was always exactly 0, the model's own default
        # already, and this property didn't exist. AutopilotController.
        # set_airborne_emitter_position now pushes a genuinely derived
        # climb/descent pitch angle here (fgcore.mapping.emitters.
        # compute_pitch_deg), 0 while flying level - same "0 for a
        # straight/level leg" pattern roll_node already established.
        var pitch_node = ai_node.getNode("orientation/pitch-deg", 1);
        lat_node.setDoubleValue(0);
        lon_node.setDoubleValue(0);
        alt_node.setDoubleValue(0);
        hdg_node.setDoubleValue(0);
        roll_node.setDoubleValue(0);
        pitch_node.setDoubleValue(0);

        # interp/display-*-deg (session 22) - what the model actually
        # renders at, eased toward position/*-deg every frame by
        # flightcore_emitter_interp_tick below rather than snapping
        # straight to it. Starts equal to the parked position/* above -
        # nothing to ease from yet on the very first frame.
        var interp_node = ai_node.getNode("interp", 1);
        var display_lat_node = interp_node.getNode("display-lat-deg", 1);
        var display_lon_node = interp_node.getNode("display-lon-deg", 1);
        var display_alt_node = interp_node.getNode("display-alt-ft", 1);
        var display_hdg_node = interp_node.getNode("display-heading-deg", 1);
        var display_roll_node = interp_node.getNode("display-roll-deg", 1);
        var display_pitch_node = interp_node.getNode("display-pitch-deg", 1);
        display_lat_node.setDoubleValue(0);
        display_lon_node.setDoubleValue(0);
        display_alt_node.setDoubleValue(0);
        display_hdg_node.setDoubleValue(0);
        display_roll_node.setDoubleValue(0);
        display_pitch_node.setDoubleValue(0);

        # Cache every node this slot's per-frame tick will ever touch,
        # resolved by name/index exactly once - see the REAL BUG note
        # above flightcore_emitter_slots for why this matters.
        append(flightcore_emitter_slots, {
            target_lat: lat_node,
            target_lon: lon_node,
            target_alt: alt_node,
            target_hdg: hdg_node,
            target_roll: roll_node,
            target_pitch: pitch_node,
            display_lat: display_lat_node,
            display_lon: display_lon_node,
            display_alt: display_alt_node,
            display_hdg: display_hdg_node,
            display_roll: display_roll_node,
            display_pitch: display_pitch_node,
            from_lat: interp_node.getNode("from-lat-deg", 1),
            from_lon: interp_node.getNode("from-lon-deg", 1),
            from_alt: interp_node.getNode("from-alt-ft", 1),
            from_hdg: interp_node.getNode("from-heading-deg", 1),
            from_roll: interp_node.getNode("from-roll-deg", 1),
            from_pitch: interp_node.getNode("from-pitch-deg", 1),
            last_target_lat: interp_node.getNode("last-target-lat-deg", 1),
            last_target_lon: interp_node.getNode("last-target-lon-deg", 1),
            last_target_alt: interp_node.getNode("last-target-alt-ft", 1),
            last_target_hdg: interp_node.getNode("last-target-heading-deg", 1),
            last_target_roll: interp_node.getNode("last-target-roll-deg", 1),
            last_target_pitch: interp_node.getNode("last-target-pitch-deg", 1),
            t: interp_node.getNode("t", 1),
        });

        # Find the next free /models/model[n] slot - same
        # search-for-first-free-index pattern tanker.nas uses, so this
        # coexists with whatever else (scenery, other add-ons) also
        # appends to /models/model. Only runs once per slot, at init, not
        # in the per-frame path, so its cost doesn't matter the way the
        # per-frame lookups above did.
        var models_node = props.globals.getNode("models", 1);
        var n = 0;
        while (models_node.getChild("model", n, 0) != nil) {
            n += 1;
        }
        var model_node = models_node.getChild("model", n, 1);
        model_node.getNode("path", 1).setValue(FLIGHTCORE_EMITTER_MODEL_PATH);
        # Points at the smoothed interp/display-*-deg properties, not
        # position/*-deg directly (session 22 - see this file's own header
        # comment on why).
        model_node.getNode("latitude-deg-prop", 1).setValue(display_lat_node.getPath());
        model_node.getNode("longitude-deg-prop", 1).setValue(display_lon_node.getPath());
        model_node.getNode("elevation-ft-prop", 1).setValue(display_alt_node.getPath());
        model_node.getNode("heading-deg-prop", 1).setValue(display_hdg_node.getPath());
        # Session 33 - same *-deg-prop indirection as heading above, for
        # the coordinated-turn bank angle AutopilotController now pushes
        # (see this file's own roll_node comment above).
        model_node.getNode("roll-deg-prop", 1).setValue(display_roll_node.getPath());
        # Session 63 - same indirection again, for the genuinely-derived
        # climb/descent pitch angle (see this file's own pitch_node
        # comment above). EXPERIMENTAL alongside the rest of this session's
        # change: pitch-deg-prop is a standard FGAIModel/model-placement
        # property mirroring heading-deg-prop/roll-deg-prop exactly (both
        # already live-confirmed, session 12/13/33), but this specific one
        # hasn't been independently re-confirmed against a live FlightGear
        # render yet.
        model_node.getNode("pitch-deg-prop", 1).setValue(display_pitch_node.getPath());
        # REAL BUG, found and fixed by live-testing (session 13): setting
        # path/*-prop siblings alone does NOT make FlightGear's model
        # manager actually instantiate the model into the 3D scene -
        # confirmed live, the property tree held correct values the whole
        # time but nothing ever rendered. tanker.nas (this script's own
        # stated reference - see the header comment) does one more thing
        # right after setting these same properties: create a "load" child
        # node, then immediately remove it. That create-then-remove is
        # what actually triggers the model manager's listener to notice
        # and load the new /models/model[n] entry - a real, documented
        # FlightGear internal quirk, not obvious from the property schema
        # alone. Missing this line is why the model was invisible.
        model_node.getNode("load", 1).remove();
    }
};

# Runs every rendered frame (self-rescheduling settimer(..., 0) - the same
# idiom FlightGear's own Nasal/dynamic_view.nas main loop uses) - eases
# each active-or-not slot's displayed position/heading toward whatever
# position/*-deg currently holds. Deliberately does NOT skip inactive
# slots: clear_airborne_emitter (fgcore/autopilot/controller.py) resets a
# removed emitter's position/*-deg back to 0,0 so the model parks back out
# of visual range - skipping inactive slots here would freeze the display
# at its last real position forever instead, silently undoing that fix.
#
# Every node this loop touches comes from flightcore_emitter_slots
# (cached once by flightcore_init_emitters) - deliberately no
# props.globals.getNode/getChild calls anywhere in this function. See the
# REAL BUG note above flightcore_emitter_slots for why that distinction is
# what actually matters here, not just a style preference.
var flightcore_emitter_interp_tick = func {
    var dt = getprop("/sim/time/delta-realtime-sec") or 0;
    # Clamp a huge dt (e.g. after the sim was paused or stalled loading
    # scenery) so a single frame can't visibly teleport the model - it
    # just eases a bit further that frame instead, same as it would across
    # several normal frames.
    if (dt > 0.25) dt = 0.25;
    if (dt < 0) dt = 0;

    foreach (var slot; flightcore_emitter_slots) {
        var target_lat = slot.target_lat.getValue() or 0;
        var target_lon = slot.target_lon.getValue() or 0;
        var target_alt = slot.target_alt.getValue() or 0;
        var target_hdg = slot.target_hdg.getValue() or 0;
        var target_roll = slot.target_roll.getValue() or 0;
        var target_pitch = slot.target_pitch.getValue() or 0;

        var last_target_lat = slot.last_target_lat.getValue();
        var last_target_lon = slot.last_target_lon.getValue();
        var last_target_alt = slot.last_target_alt.getValue();
        var last_target_hdg = slot.last_target_hdg.getValue();
        var last_target_roll = slot.last_target_roll.getValue();
        var last_target_pitch = slot.last_target_pitch.getValue();

        if (last_target_lat == nil) {
            # Never seen this slot before (right after flightcore_init_emitters,
            # or a fresh session) - nothing to ease from yet, snap straight
            # to the target instead of interpolating from an undefined
            # starting point.
            slot.display_lat.setDoubleValue(target_lat);
            slot.display_lon.setDoubleValue(target_lon);
            slot.display_alt.setDoubleValue(target_alt);
            slot.display_hdg.setDoubleValue(target_hdg);
            slot.display_roll.setDoubleValue(target_roll);
            slot.display_pitch.setDoubleValue(target_pitch);
            slot.t.setDoubleValue(1.0);
        } elsif (target_lat != last_target_lat or target_lon != last_target_lon
                 or target_alt != last_target_alt or target_hdg != last_target_hdg
                 or target_roll != last_target_roll or target_pitch != last_target_pitch) {
            # FlightCore pushed a fresh authoritative position/heading/
            # altitude/roll this frame - start a new interpolation leg from
            # wherever the model is CURRENTLY displayed, not from the
            # previous target, so a new update landing before the last leg
            # finished easing in still can't produce a visible
            # discontinuity.
            #
            # REAL BUG, found live (session 23, same day as the caching
            # fix above): this used to only check lat/lon. AutopilotController.
            # set_airborne_emitter_position sends lat/lon/alt/heading(/roll,
            # session 33) as SEPARATE, non-atomic telnet round trips
            # (~0.3-0.4s apart each) - if the lat/lon-triggered ease
            # finished (t already reached 1.0) before a later field's write
            # landed on its own, later frame, there was no trigger to start
            # a new ease for it - that display value just froze at whatever
            # it was, never catching up to the real target at all.
            # Confirmed live (heading, before roll existed): pushed a new
            # lat/lon/heading together, lat/lon eased in and settled
            # correctly, heading never moved from its old value. Checking
            # every field fixes it generically - any one of them changing
            # on its own now correctly restarts the ease for all of them
            # together.
            slot.from_lat.setDoubleValue(slot.display_lat.getValue());
            slot.from_lon.setDoubleValue(slot.display_lon.getValue());
            slot.from_alt.setDoubleValue(slot.display_alt.getValue());
            slot.from_hdg.setDoubleValue(slot.display_hdg.getValue());
            slot.from_roll.setDoubleValue(slot.display_roll.getValue());
            slot.from_pitch.setDoubleValue(slot.display_pitch.getValue());
            slot.t.setDoubleValue(0.0);
        }
        slot.last_target_lat.setDoubleValue(target_lat);
        slot.last_target_lon.setDoubleValue(target_lon);
        slot.last_target_alt.setDoubleValue(target_alt);
        slot.last_target_hdg.setDoubleValue(target_hdg);
        slot.last_target_roll.setDoubleValue(target_roll);
        slot.last_target_pitch.setDoubleValue(target_pitch);

        var t = slot.t.getValue();
        if (t == nil) t = 1.0;
        if (t < 1.0) {
            t += dt / FLIGHTCORE_EMITTER_INTERP_DURATION_SEC;
            if (t > 1.0) t = 1.0;
            slot.t.setDoubleValue(t);

            var from_lat = slot.from_lat.getValue();
            var from_lon = slot.from_lon.getValue();
            var from_alt = slot.from_alt.getValue();
            var from_hdg = slot.from_hdg.getValue();
            var from_roll = slot.from_roll.getValue();
            var from_pitch = slot.from_pitch.getValue();

            slot.display_lat.setDoubleValue(from_lat + (target_lat - from_lat) * t);
            slot.display_lon.setDoubleValue(from_lon + (target_lon - from_lon) * t);
            slot.display_alt.setDoubleValue(from_alt + (target_alt - from_alt) * t);
            # Roll/pitch are a plain lerp, not wraparound like heading below
            # - a coordinated-turn bank angle (compute_bank_deg) and a
            # climb/descent pitch angle (compute_pitch_deg) both stay well
            # within +-90deg in normal flight and never cross the +-180
            # wrap boundary, so there's no shortest-path ambiguity to
            # resolve here the way there is for a heading that can cross
            # 0/360.
            slot.display_roll.setDoubleValue(from_roll + (target_roll - from_roll) * t);
            slot.display_pitch.setDoubleValue(from_pitch + (target_pitch - from_pitch) * t);
            # Heading needs shortest-path wraparound interpolation, not a
            # naive lerp - e.g. 350 -> 10 is a 20 degree turn through
            # 360/0, not a 340 degree turn backwards through 180. Same
            # "+180 +360, mod 360, -180" idiom FlightGear's own
            # Nasal/local_weather/compat_layer.nas uses for the identical
            # problem - the extra +360 keeps math.mod's input safely
            # positive regardless of target_hdg/from_hdg's raw difference
            # (math.mod can return a negative result for a negative input,
            # same as C's fmod - not Python's always-positive %).
            var hdg_diff = math.mod(target_hdg - from_hdg + 180 + 360, 360) - 180;
            slot.display_hdg.setDoubleValue(math.mod(from_hdg + hdg_diff * t + 360, 360));
        }
    }

    # Chase view target mirror (session 33/34) - copies whichever slot is
    # currently selected's already-eased display position into the small
    # property group flightcore_emitter_view.xml's view targets, so
    # switching /sim/flightcore/chase-target/slot is all a viewer needs to
    # do to retarget - no per-slot views, no property-path changes at
    # runtime. -1 (nothing selected, or an out-of-range value) leaves the
    # target properties untouched rather than indexing invalid.
    var chase_slot = flightcore_chase_slot_node.getValue();
    if (chase_slot != nil and chase_slot >= 0 and chase_slot < size(flightcore_emitter_slots)) {
        var target_slot = flightcore_emitter_slots[chase_slot];
        flightcore_chase_lat_node.setDoubleValue(target_slot.display_lat.getValue());
        flightcore_chase_lon_node.setDoubleValue(target_slot.display_lon.getValue());
        flightcore_chase_alt_node.setDoubleValue(target_slot.display_alt.getValue());
    }

    settimer(flightcore_emitter_interp_tick, 0);
};

flightcore_init_emitters();
flightcore_emitter_interp_tick();
