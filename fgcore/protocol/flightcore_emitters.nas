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
# fixed. The fix itself has been installed and run against real
# FlightGear, but a clean screenshot confirming the model is now visible
# wasn't obtained before that session's testing time ran out - see
# certification/TRACEABILITY.md's REQ-EM-120 note. Next real FlightGear
# session: confirm visually.

var FLIGHTCORE_EMITTER_SLOT_COUNT = 8;
# A small, dependency-free model shipped with stock FlightGear data
# (Models/Maritime/Misc/MarkerBuoy.xml - just a <path> and a <range>
# animation, no external property dependencies to go wrong).
var FLIGHTCORE_EMITTER_MODEL_PATH = "Models/Maritime/Misc/MarkerBuoy.xml";

var flightcore_init_emitters = func {
    for (var i = 0; i < FLIGHTCORE_EMITTER_SLOT_COUNT; i += 1) {
        var ai_node = props.globals.getNode("ai/models", 1).getChild("flightcore-emitter", i, 1);
        ai_node.getNode("active", 1).setBoolValue(0);
        var lat_node = ai_node.getNode("position/latitude-deg", 1);
        var lon_node = ai_node.getNode("position/longitude-deg", 1);
        var alt_node = ai_node.getNode("position/altitude-ft", 1);
        var hdg_node = ai_node.getNode("orientation/true-heading-deg", 1);
        lat_node.setDoubleValue(0);
        lon_node.setDoubleValue(0);
        alt_node.setDoubleValue(0);
        hdg_node.setDoubleValue(0);

        # Find the next free /models/model[n] slot - same
        # search-for-first-free-index pattern tanker.nas uses, so this
        # coexists with whatever else (scenery, other add-ons) also
        # appends to /models/model.
        var models_node = props.globals.getNode("models", 1);
        var n = 0;
        while (models_node.getChild("model", n, 0) != nil) {
            n += 1;
        }
        var model_node = models_node.getChild("model", n, 1);
        model_node.getNode("path", 1).setValue(FLIGHTCORE_EMITTER_MODEL_PATH);
        model_node.getNode("latitude-deg-prop", 1).setValue(lat_node.getPath());
        model_node.getNode("longitude-deg-prop", 1).setValue(lon_node.getPath());
        model_node.getNode("elevation-ft-prop", 1).setValue(alt_node.getPath());
        model_node.getNode("heading-deg-prop", 1).setValue(hdg_node.getPath());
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

flightcore_init_emitters();
