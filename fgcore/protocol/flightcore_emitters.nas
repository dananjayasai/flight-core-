# FlightCore emitter control script (airborne emitters + placed Static/Marine/Ship objects).
#
# Install: copy this file into FlightGear's per-user settings directory,
# in a "Nasal" subfolder:
#   %APPDATA%\flightgear.org\Nasal\flightcore_emitters.nas
# FlightGear's own Nasal/globals.nas (in FlightGear's shipped data) loads
# and runs every .nas file under $FG_HOME/Nasal/ automatically, on every
# startup, for any aircraft, with no launch flag and no change to FG_ROOT
# or any aircraft file needed. See certification/requirements/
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
# slot's position - the same approach FlightCore's autopilot controller
# uses for the player's own aircraft, applied here to a model instead.
#
# Each slot starts inactive at 0,0 (mid-ocean, effectively invisible -
# the model's own range animation hides it past 15km) until FlightCore
# writes real coordinates to it.
#
# The model file (FLIGHTCORE_EMITTER_MODEL_PATH below) is stock FlightGear
# data - a low-poly aircraft shape built for exactly this kind of use
# (distant/AI traffic), portable across any install with no aircraft
# add-on dependency. Its own animations (elevator/aileron rotation, gear
# select) reference properties relative to this model's own node (e.g.
# surface-positions/elevator-pos-norm) that this script never sets - they
# simply stay at their default of 0, which reads as neutral control
# surfaces and gear retracted, both reasonable for something meant to
# look like it's cruising.
#
# Emitter motion is smoothed with a per-frame interpolation layer rather
# than snapping straight to each new position. FlightCore can only push a
# fresh authoritative position over telnet a few times a second at best
# (each round trip against real FlightGear costs several hundred ms - see
# fgcore/network/telnet_client.py and AutopilotController._submit's own
# docstring for the measured numbers), and FlightGear's model manager has
# no interpolation of its own for a plain scenery placement like this
# (that's a real AIBase-object feature this lightweight approach
# deliberately doesn't use - a plain property-bag model, portable across
# any install, not a full AI traffic object). position/*-deg (written by
# FlightCore) is the interpolation TARGET; a separate interp/display-*-deg
# sub-tree (which the model's *-deg-prop indirection points to instead)
# eases smoothly toward that target every rendered frame, over
# FLIGHTCORE_EMITTER_INTERP_DURATION_SEC. Whenever FlightCore pushes a
# genuinely new target, the interpolation restarts from wherever the
# model is CURRENTLY displayed (not the old target), so back-to-back
# updates never produce a visible discontinuity even if one arrives
# before the previous leg finished easing in.
#
# The per-frame tick resolves every slot's property nodes exactly once,
# in flightcore_init_emitters, and caches the resulting props.Node
# references in flightcore_emitter_slots rather than re-resolving them by
# name/index every frame. Re-resolving by name every frame
# (props.globals.getNode("ai/models",1).getChild("flightcore-emitter", i,
# 1)) scales with how many *other* children /ai/models has, including any
# AI/multiplayer traffic that accumulates over a session, and can
# collapse FlightGear's own frame time as that list grows. Caching the
# resolved handles up front keeps the hot path to pure
# getValue()/setDoubleValue() calls with no name or index lookups
# anywhere - the same "cache the node, don't re-look-it-up" pattern
# FlightGear's own per-frame instrument/animation Nasal code uses
# throughout stock fgdata.
#
# Pitch (orientation/pitch-deg) mirrors roll-deg-prop's indirection
# exactly (target/display/from/last-target nodes, the same plain-lerp
# easing, the same *-deg-prop pointer on the model), driven by a
# genuinely derived climb/descent pitch angle
# (fgcore.mapping.emitters.compute_pitch_deg) so an emitter's model tilts
# nose-up/down instead of always flying dead level. pitch-deg-prop is a
# standard FGAIModel/model-placement property, the same family as
# heading-deg-prop/roll-deg-prop, but is EXPERIMENTAL here pending
# independent confirmation against a live FlightGear render.

# Tuned to comfortably clear the ~50ms interval FlightCore's airborne-
# emitter tick now pushes fresh positions at over the fast UDP feed (the
# telnet path is slower still, real per-command service delay bottlenecked
# well above this either way, so the same margin holds there too). If the
# ease duration were longer than the gap between updates, each new target
# would land before the previous ease finished, restarting it again and
# again so the displayed position/bank would perpetually trail the true
# target instead of settling between updates - visibly cutting inside the
# configured turn radius and never showing the correct bank angle, even
# though the underlying position/bank math is exact. This exact
# relationship broke once already when the update interval was shortened
# without shortening this to match - kept safely under whichever path's
# update interval is currently shortest, not tied to one specific number.
var FLIGHTCORE_EMITTER_INTERP_DURATION_SEC = 0.03;

# Cached per-slot node handles, built once by flightcore_init_emitters and
# never re-resolved by name/index in the per-frame tick - see the header
# comment above for why that distinction matters for frame time.
var flightcore_emitter_slots = [];

# Must match fgcore/autopilot/controller.py's AIRBORNE_EMITTER_SLOT_COUNT -
# see that constant's comment for why this number, not GPU/CPU power, is
# what actually caps concurrent emitters, and why both need to change
# together.
#
# FlightGear's model manager loads whatever FLIGHTCORE_EMITTER_MODEL_PATH
# points to (relative to FG_ROOT, or an add-on aircraft's own directory)
# ONCE, at flightcore_init_emitters() time - unlike position/heading/roll
# above, it isn't a live-settable property, so changing the model
# requires editing this line (FlightCore's "Install Emitter Control
# Script" step can write a chosen model path in here - see
# MainWindow._on_install_emitter_script_requested) and reinstalling +
# restarting FlightGear, the same one-time-setup flow the script itself
# already needs. It applies to ALL slots uniformly - every emitter placed
# after that looks like this model, not a per-emitter choice, since
# FlightGear doesn't support swapping an already-loaded model's file at
# runtime, only which position/orientation properties drive it.
var FLIGHTCORE_EMITTER_SLOT_COUNT = 32;
var FLIGHTCORE_EMITTER_MODEL_PATH = "Models/Aircraft/F-15-lowpoly.xml";

# Placed objects - fixed-position models for Static/Marine/Ship emitters,
# which (unlike airborne emitters above) never move once placed, so they
# get a much simpler mechanism: no per-frame interpolation, position set
# once over telnet by AutopilotController.set_placed_object, and ground
# elevation resolved here in Nasal (flightcore_placed_ground_tick below)
# since FlightCore itself doesn't know terrain height at every point.
#
# One pool of FLIGHTCORE_PLACED_SLOTS_PER_KIND slots per kind, because a
# /models/model[n] entry's model file is fixed once loaded (same
# constraint as FLIGHTCORE_EMITTER_MODEL_PATH above) - every slot in a
# pool shows that kind's model. An empty path ("") skips creating that
# kind's pool entirely (the kind stays map-only, FlightCore's behavior
# before placed objects existed). All three paths are written in by
# "Install Emitter Control Script" (fgcore/platform_models/
# emitter_script.py's render_emitter_script) from the Platform Library
# dialog's per-kind model choices. FLIGHTCORE_PLACED_SLOTS_PER_KIND must
# match fgcore/autopilot/controller.py's PLACED_OBJECT_SLOTS_PER_KIND.
var FLIGHTCORE_PLACED_SLOTS_PER_KIND = 8;
var FLIGHTCORE_PLACED_MODEL_PATH_STATIC = "";
var FLIGHTCORE_PLACED_MODEL_PATH_MARINE = "";
var FLIGHTCORE_PLACED_MODEL_PATH_SHIP = "";

# Chase view target - see flightcore_emitter_view.xml's own header
# comment for the full picture (view number, config loading, why
# eye=SUT/target=this). /sim/flightcore/chase-target/slot is settable via
# AutopilotController.view_airborne_emitter(); -1 means "nothing
# selected", left at whatever it was (0,0 initially) so the view has no
# meaningful target until a slot is actually chosen. These node handles
# are resolved once in flightcore_init_emitters, same "don't re-lookup in
# the per-frame path" rule as flightcore_emitter_slots itself.
var flightcore_chase_slot_node = nil;
var flightcore_chase_lat_node = nil;
var flightcore_chase_lon_node = nil;
var flightcore_chase_alt_node = nil;

var flightcore_init_emitters = func {
    flightcore_emitter_slots = [];
    # Lets FlightCore's Python side tell "script not installed at all"
    # (get_property on this path fails/errors) apart from "an OLDER copy
    # of this script is installed" (this reports a smaller number than
    # AIRBORNE_EMITTER_SLOT_COUNT expects). Raising
    # FLIGHTCORE_EMITTER_SLOT_COUNT only takes effect once "Install
    # Emitter Control Script" has actually copied the updated file into
    # $FG_HOME/Nasal/ and FlightGear has restarted - that's a manual step
    # nothing forces, so an older install can keep allocating fewer slots
    # than the Python side (which just reads the current controller.py
    # constant) assumes are available. Comparing this property against
    # the expected count lets the app detect that mismatch instead of
    # emitters beyond the old limit silently never appearing.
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
        # roll-deg: AutopilotController.set_airborne_emitter_position
        # pushes a coordinated-turn bank angle here
        # (fgcore.mapping.emitters.compute_bank_deg), 0 while flying
        # straight, so the emitter visibly banks into its turns like a
        # real aircraft.
        var roll_node = ai_node.getNode("orientation/roll-deg", 1);
        # pitch-deg: AutopilotController.set_airborne_emitter_position
        # pushes a genuinely derived climb/descent pitch angle here
        # (fgcore.mapping.emitters.compute_pitch_deg), 0 while flying
        # level - the same "0 for a straight/level leg" pattern roll_node
        # uses.
        var pitch_node = ai_node.getNode("orientation/pitch-deg", 1);
        lat_node.setDoubleValue(0);
        lon_node.setDoubleValue(0);
        alt_node.setDoubleValue(0);
        hdg_node.setDoubleValue(0);
        roll_node.setDoubleValue(0);
        pitch_node.setDoubleValue(0);

        # interp/display-*-deg is what the model actually renders at,
        # eased toward position/*-deg every frame by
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
        # resolved by name/index exactly once - see the header comment
        # above for why the hot path must never repeat this lookup.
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
        # position/*-deg directly - see the header comment above on why.
        model_node.getNode("latitude-deg-prop", 1).setValue(display_lat_node.getPath());
        model_node.getNode("longitude-deg-prop", 1).setValue(display_lon_node.getPath());
        model_node.getNode("elevation-ft-prop", 1).setValue(display_alt_node.getPath());
        model_node.getNode("heading-deg-prop", 1).setValue(display_hdg_node.getPath());
        # Same *-deg-prop indirection as heading above, for the
        # coordinated-turn bank angle AutopilotController pushes (see the
        # roll_node comment above).
        model_node.getNode("roll-deg-prop", 1).setValue(display_roll_node.getPath());
        # Same indirection again, for the genuinely derived climb/descent
        # pitch angle (see the pitch_node comment above). pitch-deg-prop
        # is a standard FGAIModel/model-placement property mirroring
        # heading-deg-prop/roll-deg-prop exactly, but is EXPERIMENTAL here
        # pending independent confirmation against a live FlightGear
        # render.
        model_node.getNode("pitch-deg-prop", 1).setValue(display_pitch_node.getPath());
        # Setting path/*-prop siblings alone does NOT make FlightGear's
        # model manager actually instantiate the model into the 3D scene -
        # the property tree holds correct values but nothing renders.
        # tanker.nas (this script's own stated reference - see the header
        # comment) does one more thing right after setting these same
        # properties: create a "load" child node, then immediately remove
        # it. That create-then-remove is what actually triggers the model
        # manager's listener to notice and load the new /models/model[n]
        # entry - a real FlightGear internal quirk, not obvious from the
        # property schema alone.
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
# at its last real position forever instead of parking it.
#
# Every node this loop touches comes from flightcore_emitter_slots
# (cached once by flightcore_init_emitters) - deliberately no
# props.globals.getNode/getChild calls anywhere in this function, since
# that per-frame cost is what actually matters for frame time (see the
# header comment above).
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
            # Every field is checked individually, not just lat/lon:
            # AutopilotController.set_airborne_emitter_position sends
            # lat/lon/alt/heading/roll as SEPARATE, non-atomic telnet
            # round trips (~0.3-0.4s apart each). If only lat/lon
            # triggered a new ease, a field that changed on a later,
            # separate round trip after the lat/lon-triggered ease had
            # already finished (t reached 1.0) would have nothing to
            # restart its own ease - that display value would freeze at
            # whatever it was and never catch up to the real target.
            # Checking every field means any one of them changing on its
            # own correctly restarts the ease for all of them together.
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
            # Longitude needs the same shortest-path wraparound as heading
            # below, not a naive lerp - e.g. from 179 to -179 is a 2 degree
            # turn through the antimeridian, not a 358 degree turn the
            # other way around the globe. Same "+180 +360, mod 360, -180"
            # idiom as the heading fix below, applied twice: once to get
            # the shortest signed delta, once more to wrap the interpolated
            # result back into longitude's own -180..180 range (heading's
            # own final wrap only needed 0..360, so it uses "+360" alone -
            # see fgcore/mapping/emitters.py's interpolate_recorded_trajectory
            # and angle_diff_deg for the equivalent fix already made on the
            # Python side of this exact problem).
            var lon_diff = math.mod(target_lon - from_lon + 180 + 360, 360) - 180;
            slot.display_lon.setDoubleValue(math.mod(from_lon + lon_diff * t + 180 + 360, 360) - 180);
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

    # Chase view target mirror: copies whichever slot is currently
    # selected's already-eased display position into the small property
    # group flightcore_emitter_view.xml's view targets, so switching
    # /sim/flightcore/chase-target/slot is all a viewer needs to do to
    # retarget - no per-slot views, no property-path changes at runtime.
    # -1 (nothing selected, or an out-of-range value) leaves the target
    # properties untouched rather than indexing invalid.
    var chase_slot = flightcore_chase_slot_node.getValue();
    if (chase_slot != nil and chase_slot >= 0 and chase_slot < size(flightcore_emitter_slots)) {
        var target_slot = flightcore_emitter_slots[chase_slot];
        flightcore_chase_lat_node.setDoubleValue(target_slot.display_lat.getValue());
        flightcore_chase_lon_node.setDoubleValue(target_slot.display_lon.getValue());
        flightcore_chase_alt_node.setDoubleValue(target_slot.display_alt.getValue());
    }

    settimer(flightcore_emitter_interp_tick, 0);
};

# Every placed-object slot across all pools, each a hash of the property
# nodes the ground tick reads/writes - cached once here, never re-resolved
# by path later (same frame-time rule as flightcore_emitter_slots above).
var flightcore_placed_slots = [];

# Creates kind_key's pool: FLIGHTCORE_PLACED_SLOTS_PER_KIND slots under
# /ai/models/flightcore-placed-<kind_key>[n], each parked inactive at 0,0
# (mid-ocean) and each driving its own /models/model[m] placement of
# model_path through the same *-deg-prop indirection airborne slots use.
# elevation-ft-prop points at this script's own ground-elevation-ft node
# (filled in by flightcore_placed_ground_tick), not at anything FlightCore
# writes. Does nothing for an empty model_path.
var flightcore_init_placed_pool = func(kind_key, model_path) {
    if (model_path == "") return;
    var models_node = props.globals.getNode("models", 1);
    for (var i = 0; i < FLIGHTCORE_PLACED_SLOTS_PER_KIND; i += 1) {
        var ai_node = props.globals.getNode("ai/models", 1).getChild("flightcore-placed-" ~ kind_key, i, 1);
        ai_node.getNode("active", 1).setBoolValue(0);
        var lat_node = ai_node.getNode("position/latitude-deg", 1);
        var lon_node = ai_node.getNode("position/longitude-deg", 1);
        var elev_node = ai_node.getNode("position/ground-elevation-ft", 1);
        var hdg_node = ai_node.getNode("orientation/true-heading-deg", 1);
        lat_node.setDoubleValue(0);
        lon_node.setDoubleValue(0);
        elev_node.setDoubleValue(0);
        hdg_node.setDoubleValue(0);
        append(flightcore_placed_slots, {
            lat: lat_node,
            lon: lon_node,
            elev: elev_node,
            resolved_lat: nil,
            resolved_lon: nil,
        });

        # Next free /models/model[n] - same search as flightcore_init_emitters.
        var n = 0;
        while (models_node.getChild("model", n, 0) != nil) {
            n += 1;
        }
        var model_node = models_node.getChild("model", n, 1);
        model_node.getNode("path", 1).setValue(model_path);
        model_node.getNode("latitude-deg-prop", 1).setValue(lat_node.getPath());
        model_node.getNode("longitude-deg-prop", 1).setValue(lon_node.getPath());
        model_node.getNode("elevation-ft-prop", 1).setValue(elev_node.getPath());
        model_node.getNode("heading-deg-prop", 1).setValue(hdg_node.getPath());
        # Same create-then-remove "load" trigger flightcore_init_emitters
        # uses - without it FlightGear's model manager never instantiates
        # the model (see that function's own comment).
        model_node.getNode("load", 1).remove();
    }
};

# Publishes what this installed copy was built with, under /sim/flightcore,
# so FlightCore can tell on connect (MainWindow._on_emitter_script_placed_
# slots_result / _on_emitter_script_placed_path_result) that the script
# predates placed objects (placed-slots-per-kind never appears) or that a
# model changed since the last install (placed-model-path/<key> differs
# from the Platform Profile). Each path is written even when "" so
# "installed with no model" differs from "old script".
var flightcore_report_placed_config = func {
    var flightcore_node = props.globals.getNode("sim/flightcore", 1);
    flightcore_node.getNode("placed-slots-per-kind", 1).setIntValue(FLIGHTCORE_PLACED_SLOTS_PER_KIND);
    flightcore_node.getNode("placed-model-path/static", 1).setValue(FLIGHTCORE_PLACED_MODEL_PATH_STATIC);
    flightcore_node.getNode("placed-model-path/marine", 1).setValue(FLIGHTCORE_PLACED_MODEL_PATH_MARINE);
    flightcore_node.getNode("placed-model-path/ship", 1).setValue(FLIGHTCORE_PLACED_MODEL_PATH_SHIP);
};

# Once a second: for every placed slot whose lat/lon changed since its
# elevation was last resolved, asks FlightGear's own terrain for the
# ground height there (geo.elevation, metres, from the loaded scenery) and
# writes it (in feet) to the node the model's elevation-ft-prop reads - so
# the model sits on the real ground with no terrain data on FlightCore's
# side. geo.elevation returns nil while that area's scenery isn't loaded
# yet; the slot is simply retried on the next tick until it is. A parked
# slot (0,0) is skipped and forgets its resolution, so being re-placed
# later always re-resolves.
var flightcore_placed_ground_tick = func {
    foreach (var slot; flightcore_placed_slots) {
        var lat = slot.lat.getValue() or 0;
        var lon = slot.lon.getValue() or 0;
        if (lat == 0 and lon == 0) {
            slot.resolved_lat = nil;
            slot.resolved_lon = nil;
            continue;
        }
        if (slot.resolved_lat == lat and slot.resolved_lon == lon) continue;
        var elev_m = geo.elevation(lat, lon);
        if (elev_m == nil) continue;
        slot.elev.setDoubleValue(elev_m * M2FT);
        slot.resolved_lat = lat;
        slot.resolved_lon = lon;
    }
    settimer(flightcore_placed_ground_tick, 1.0);
};

flightcore_init_emitters();
flightcore_emitter_interp_tick();
flightcore_report_placed_config();
flightcore_init_placed_pool("static", FLIGHTCORE_PLACED_MODEL_PATH_STATIC);
flightcore_init_placed_pool("marine", FLIGHTCORE_PLACED_MODEL_PATH_MARINE);
flightcore_init_placed_pool("ship", FLIGHTCORE_PLACED_MODEL_PATH_SHIP);
flightcore_placed_ground_tick();
