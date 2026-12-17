// See viewshed.h.
#include "viewshed.h"

#include <algorithm>

#include <osg/Image>
#include <osgEarth/GeoData>
#include <osgEarth/ShaderLoader>
#include <osgEarth/TerrainEngineNode>
#include <osgEarth/TerrainResources>
#include <osgEarth/VirtualProgram>
#include <spdlog/spdlog.h>

namespace fc3d {

namespace {

// Vertex stage (view): passes the view-space position on to the fragment stage.
const char* kVertexShader = R"(
#pragma vp_function fc3d_vs_vertex, vertex_view
out vec3 fc3d_vs_view;
void fc3d_vs_vertex(inout vec4 vertex) { fc3d_vs_view = vertex.xyz; }
)";

// Fragment stage (colouring): counts the emitters that see a target over this fragment and tints it
// (see viewshed.h). Emitters whose display range the fragment is outside of are skipped; a fragment
// outside every emitter's range keeps its colour.
const char* kFragmentShader = R"(
#pragma vp_function fc3d_vs_fragment, fragment_coloring
in vec3 fc3d_vs_view;
uniform int fc3d_vs_count;                 // 0 = viewshed off
uniform vec3 fc3d_vs_origin[16];           // antenna position in view space
uniform vec3 fc3d_vs_east[16];             // the antenna's East, North and Up axes in view space
uniform vec3 fc3d_vs_north[16];
uniform vec3 fc3d_vs_up[16];
uniform float fc3d_vs_hant[16];            // antenna height above MSL
uniform float fc3d_vs_target[16];          // H: MSL height (sut, msl) or height above ground (agl)
uniform int fc3d_vs_agl[16];
uniform int fc3d_vs_nrange[16];
uniform float fc3d_vs_maxrange[16];        // display range (ruling 3)
uniform sampler2DArray fc3d_vs_angles;     // x = range index, y = bearing index, layer = emitter
uniform sampler2DArray fc3d_vs_ranges;     // x = range index, y = 0
const float R = 6371000.0;
const float REFF = R * 4.0 / 3.0;

int fc3d_vs_closer(int layer, int n, float r) {   // samples strictly closer than r (binary search)
    int lo = 0, hi = n;
    while (lo < hi) {
        int mid = (lo + hi) / 2;
        if (texelFetch(fc3d_vs_ranges, ivec3(mid, 0, layer), 0).r < r - 0.001) lo = mid + 1; else hi = mid;
    }
    return lo;
}

void fc3d_vs_fragment(inout vec4 color) {
    if (fc3d_vs_count == 0) return;
    int seen = 0;
    bool inside = false;
    for (int i = 0; i < fc3d_vs_count; ++i) {
        vec3 p = fc3d_vs_view - fc3d_vs_origin[i];
        vec3 d = vec3(dot(p, fc3d_vs_east[i]), dot(p, fc3d_vs_north[i]), dot(p, fc3d_vs_up[i]));
        float r = length(d.xy);
        if (r > fc3d_vs_maxrange[i] || r < 1.0) continue;
        inside = true;
        float az = degrees(atan(d.x, d.y));
        if (az < 0.0) az += 360.0;
        float hfrag = fc3d_vs_hant[i] + d.z + r * r / (2.0 * R);
        float ht = fc3d_vs_agl[i] == 1 ? hfrag + fc3d_vs_target[i] : fc3d_vs_target[i];
        float e = degrees(atan(ht - r * r / (2.0 * REFF) - fc3d_vs_hant[i], r));
        int k = fc3d_vs_closer(i, fc3d_vs_nrange[i], r);
        float need = -90.0;
        if (k > 0) {
            float pos = az / 0.5;
            int i0 = int(floor(pos)) % 720;
            int i1 = (i0 + 1) % 720;
            float t = fract(pos);
            float a0 = texelFetch(fc3d_vs_angles, ivec3(k - 1, i0, i), 0).r;
            float a1 = texelFetch(fc3d_vs_angles, ivec3(k - 1, i1, i), 0).r;
            need = mix(a0, a1, t);
        }
        if (e >= need) ++seen;
    }
    if (!inside) return;
    vec3 tint = seen == 0 ? vec3(0.45, 0.05, 0.05) : seen == 1 ? vec3(0.15, 0.8, 0.25)
              : seen == 2 ? vec3(0.95, 0.85, 0.15) : vec3(0.1, 0.85, 0.9);
    color.rgb = mix(color.rgb, tint, 0.35);
}
)";

// An empty GL_R32F texture array (single-channel float, sampled with texelFetch): nearest filtering,
// no mipmaps, clamped at the edges.
osg::ref_ptr<osg::Texture2DArray> floatArray(int width, int height, int layers) {
    osg::ref_ptr<osg::Texture2DArray> tex = new osg::Texture2DArray();
    tex->setTextureSize(width, height, layers);
    tex->setInternalFormat(GL_R32F);
    tex->setSourceFormat(GL_RED);
    tex->setSourceType(GL_FLOAT);
    tex->setFilter(osg::Texture::MIN_FILTER, osg::Texture::NEAREST);
    tex->setFilter(osg::Texture::MAG_FILTER, osg::Texture::NEAREST);
    tex->setWrap(osg::Texture::WRAP_S, osg::Texture::CLAMP_TO_EDGE);
    tex->setWrap(osg::Texture::WRAP_T, osg::Texture::CLAMP_TO_EDGE);
    tex->setWrap(osg::Texture::WRAP_R, osg::Texture::CLAMP_TO_EDGE);
    tex->setResizeNonPowerOfTwoHint(false);
    tex->setUseHardwareMipMapGeneration(false);
    return tex;
}

// A width x height single-channel float image filled with fill, for one texture-array layer.
osg::ref_ptr<osg::Image> floatImage(int width, int height, float fill) {
    osg::ref_ptr<osg::Image> image = new osg::Image();
    image->allocateImage(width, height, 1, GL_RED, GL_FLOAT);
    image->setInternalTextureFormat(GL_R32F);
    float* data = reinterpret_cast<float*>(image->data());
    std::fill(data, data + size_t(width) * height, fill);
    return image;
}

// A uniform array of kMaxEmitters elements.
osg::ref_ptr<osg::Uniform> arrayUniform(osg::Uniform::Type type, const char* name) {
    return new osg::Uniform(type, name, int(Viewshed::kMaxEmitters));
}

}  // namespace

Viewshed::Viewshed(osgEarth::MapNode* mapNode) : mapNode_(mapNode) {
    mapNode_->open();  // the terrain engine only exists once the map is open
    osgEarth::TerrainEngine* engine = mapNode_->getTerrainEngine();
    stateSet_ = engine->getSurfaceStateSet();
    engine->getResources()->reserveTextureImageUnit(anglesUnit_, "fc3d viewshed angles");
    engine->getResources()->reserveTextureImageUnit(rangesUnit_, "fc3d viewshed ranges");
    osgEarth::VirtualProgram* vp = osgEarth::VirtualProgram::getOrCreate(stateSet_.get());
    if (!osgEarth::ShaderLoader::load(vp, kVertexShader) || !osgEarth::ShaderLoader::load(vp, kFragmentShader)) {
        spdlog::error("viewshed: could not load the terrain shader functions");
    }
    count_ = new osg::Uniform("fc3d_vs_count", 0);
    origin_ = arrayUniform(osg::Uniform::FLOAT_VEC3, "fc3d_vs_origin");
    east_ = arrayUniform(osg::Uniform::FLOAT_VEC3, "fc3d_vs_east");
    north_ = arrayUniform(osg::Uniform::FLOAT_VEC3, "fc3d_vs_north");
    up_ = arrayUniform(osg::Uniform::FLOAT_VEC3, "fc3d_vs_up");
    hant_ = arrayUniform(osg::Uniform::FLOAT, "fc3d_vs_hant");
    target_ = arrayUniform(osg::Uniform::FLOAT, "fc3d_vs_target");
    agl_ = arrayUniform(osg::Uniform::INT, "fc3d_vs_agl");
    nrange_ = arrayUniform(osg::Uniform::INT, "fc3d_vs_nrange");
    maxrange_ = arrayUniform(osg::Uniform::FLOAT, "fc3d_vs_maxrange");
    for (const auto& u : {count_, origin_, east_, north_, up_, hant_, target_, agl_, nrange_, maxrange_}) {
        stateSet_->addUniform(u.get());
    }
    stateSet_->addUniform(new osg::Uniform("fc3d_vs_angles", anglesUnit_));
    stateSet_->addUniform(new osg::Uniform("fc3d_vs_ranges", rangesUnit_));
    rebuildTextures();  // 1-layer placeholders, so the samplers always have a texture of their type
    spdlog::info("viewshed: shader on the terrain surface, texture units {} and {}", anglesUnit_, rangesUnit_);
}

void Viewshed::setEmitters(const std::vector<ViewshedEmitter>& emitters) {
    emitters_.assign(emitters.begin(), emitters.begin() + std::min(emitters.size(), kMaxEmitters));
    std::vector<const HorizonTable*> tables;
    for (const auto& e : emitters_) tables.push_back(e.table);
    if (tables != tables_) {
        tables_ = tables;
        rebuildTextures();
    }
    for (size_t i = 0; i < emitters_.size(); ++i) {
        const ViewshedEmitter& e = emitters_[i];
        hant_->setElement(i, float(e.table->height_m));
        agl_->setElement(i, e.agl ? 1 : 0);
        nrange_->setElement(i, e.table->nRange);
        maxrange_->setElement(i, float(e.range_m));
        target_->setElement(i, float(e.height_m));
    }
    applyCount();
}

// Angles: width = the widest table, height 720 bearings, one layer per table, padded with +90 deg past
// a table's own samples. Ranges: same width, height 1, padded with 1e9 m. With no tables, 1x1 layers.
void Viewshed::rebuildTextures() {
    int width = 1;
    for (const HorizonTable* t : tables_) width = std::max(width, t->nRange);
    const int layers = std::max<int>(1, int(tables_.size()));
    osg::ref_ptr<osg::Texture2DArray> angles = floatArray(width, 720, layers);
    osg::ref_ptr<osg::Texture2DArray> ranges = floatArray(width, 1, layers);
    for (int layer = 0; layer < layers; ++layer) {
        osg::ref_ptr<osg::Image> a = floatImage(width, 720, 90.0f);
        osg::ref_ptr<osg::Image> r = floatImage(width, 1, 1.0e9f);
        if (layer < int(tables_.size())) {
            const HorizonTable& t = *tables_[layer];
            float* ad = reinterpret_cast<float*>(a->data());
            float* rd = reinterpret_cast<float*>(r->data());
            for (int i = 0; i < 720; ++i) std::copy_n(t.angles.data() + size_t(i) * t.nRange, t.nRange, ad + size_t(i) * width);
            for (int k = 0; k < t.nRange; ++k) rd[k] = float(t.ranges[k]);
        }
        angles->setImage(layer, a.get());
        ranges->setImage(layer, r.get());
    }
    stateSet_->setTextureAttribute(anglesUnit_, angles.get(), osg::StateAttribute::ON);
    stateSet_->setTextureAttribute(rangesUnit_, ranges.get(), osg::StateAttribute::ON);
    spdlog::info("viewshed: {} table(s) uploaded, {} range samples wide", tables_.size(), width);
}

void Viewshed::setEnabled(bool on) {
    enabled_ = on;
    applyCount();
}

void Viewshed::applyCount() { count_->set(enabled_ ? int(emitters_.size()) : 0); }

// For each emitter: its antenna's local East-North-Up frame (GeoPoint::createLocalToWorld, double),
// times the view matrix, gives the origin (its translation) and the three axes (the unit East, North
// and Up vectors turned by its 3x3 part, normalised); then all are cast to float for the uniforms.
void Viewshed::update(const osg::Camera* camera, double sutAltM) {
    if (!enabled_ || emitters_.empty()) return;
    const osgEarth::SpatialReference* geo = mapNode_->getMapSRS()->getGeographicSRS();
    const osg::Matrixd& view = camera->getViewMatrix();
    for (size_t i = 0; i < emitters_.size(); ++i) {
        const ViewshedEmitter& e = emitters_[i];
        osgEarth::GeoPoint point(geo, e.table->lon, e.table->lat, e.table->height_m, osgEarth::ALTMODE_ABSOLUTE);
        osg::Matrixd localToWorld;
        point.createLocalToWorld(localToWorld);
        osg::Matrixd localToView = localToWorld * view;
        auto axis = [&](double x, double y, double z) {
            osg::Vec3d v = osg::Matrixd::transform3x3(osg::Vec3d(x, y, z), localToView);
            v.normalize();
            return osg::Vec3f(v);
        };
        origin_->setElement(i, osg::Vec3f(localToView.getTrans()));
        east_->setElement(i, axis(1, 0, 0));
        north_->setElement(i, axis(0, 1, 0));
        up_->setElement(i, axis(0, 0, 1));
        target_->setElement(i, float(e.sutMode ? sutAltM : e.height_m));
    }
}

}  // namespace fc3d
