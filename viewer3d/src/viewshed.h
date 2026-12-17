// The combined terrain-draped viewshed (E3): a shader on osgEarth's terrain surface that tints every
// ground fragment within an emitter's display range by how many of the chosen emitters (up to 16) can
// see a target over it: dark red for none, green for one, yellow for two, cyan for three or more.
//
// How: each chosen emitter's horizon table (masks.h) is uploaded into two GL_R32F texture arrays, one
// layer per emitter: the angles (x = range sample, y = bearing) and the sample ranges (x = range sample).
// A VirtualProgram on the terrain engine's surface stateset passes each vertex's view-space position to
// the fragment stage; there, for each emitter, the fragment is turned into the antenna's East-North-Up
// frame (uniform axes, recomputed every frame from the camera), giving its bearing and range; the
// target's elevation angle from the antenna (4/3 Earth) is compared with the table's required
// elevation for the samples strictly closer than the fragment (binary search in the ranges, linear
// blend between the two neighbouring bearings). Changing the target altitude is a uniform update only.
// Unlike Python's required_elevation_deg, the shader omits the sea-level horizon term for targets beyond
// the table's last sample. That is negligible here: the table already runs out to the radio horizon for a
// 20 km target, and range_m (the display range) is capped at the table's reach, so no tinted fragment
// lies beyond the last sample.
#pragma once
#include <cstddef>
#include <vector>

#include <osg/Camera>
#include <osg/Texture2DArray>
#include <osg/Uniform>
#include <osg/ref_ptr>
#include <osgEarth/MapNode>

#include "masks.h"

namespace fc3d {

// One emitter the viewshed draws. table must stay alive (App keeps the tables) until the next
// setEmitters. agl: height_m is a height above the ground under each fragment; otherwise it is a height
// above MSL, replaced by the SUT's altitude when sutMode. range_m is the display range (ruling 3):
// fragments beyond it are not covered.
struct ViewshedEmitter {
    const HorizonTable* table = nullptr;
    bool agl = false;
    bool sutMode = false;
    double height_m = 0;
    double range_m = 0;
};

class Viewshed {
public:
    // The most emitters the shader takes (its uniform arrays are this long).
    static constexpr size_t kMaxEmitters = 16;

    // Opens the map (so the terrain engine exists), reserves two texture units, loads the two shader
    // functions into the surface stateset's VirtualProgram and adds the uniforms, with count 0 (off).
    explicit Viewshed(osgEarth::MapNode* mapNode);

    // Takes the emitters to draw, in order (the caller cuts the list at kMaxEmitters). The textures are
    // rebuilt only when the list of tables (pointers, in order) changed; the per-emitter numbers are
    // uniforms set at once.
    void setEmitters(const std::vector<ViewshedEmitter>& emitters);

    // Off sets the shader's emitter count to 0, which leaves every fragment's colour unchanged.
    void setEnabled(bool on);

    // Once per frame, with the camera whose view matrix this frame is drawn with: each emitter's
    // antenna origin and East-North-Up axes in view space, and the target height (sutAltM for SUT mode).
    void update(const osg::Camera* camera, double sutAltM);

    // Layers in the texture arrays (the emitters last uploaded).
    size_t layerCount() const { return tables_.size(); }

private:
    void rebuildTextures();
    void applyCount();

    osgEarth::MapNode* mapNode_;
    osg::ref_ptr<osg::StateSet> stateSet_;
    int anglesUnit_ = -1, rangesUnit_ = -1;
    std::vector<ViewshedEmitter> emitters_;
    std::vector<const HorizonTable*> tables_;  // the tables in the textures, in layer order
    bool enabled_ = false;
    osg::ref_ptr<osg::Uniform> count_, origin_, east_, north_, up_, hant_, target_, agl_, nrange_, maxrange_;
};

}  // namespace fc3d
