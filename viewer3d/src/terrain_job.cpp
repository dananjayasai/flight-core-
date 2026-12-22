// E2: the window-free terrain converter (see terrain_job.h). Four actions on the GDAL the viewer ships:
//   inspect   - reads a file's georeferencing, units and heights without changing it, or refuses it with a reason;
//   convert   - warps a file to WGS84 Float32 EHdr (.flt/.hdr/.prj), -32768 void, then applies unit scale + offset;
//   grid      - linear-interpolates scattered points onto a regular EHdr raster, in blocks;
//   translate - turns an EHdr file into another GDAL format (tests only).
// Everything runs in this one process; runTerrainJob catches every C++ exception and always writes the result file.
#include "terrain_job.h"

#include <windows.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <memory>

#include <cpl_conv.h>
#include <cpl_error.h>
#include <cpl_string.h>
#include <gdal.h>
#include <gdal_alg.h>
#include <gdal_priv.h>
#include <gdal_utils.h>
#include <ogr_spatialref.h>

namespace fs = std::filesystem;

namespace fc3d {

namespace {

constexpr double kStepFloorDeg = 1.0 / 10800.0;  // no output finer than 1/3 arc-second (about 10 m)
constexpr float kVoid = -32768.0f;               // the height files' void value
constexpr double kMinHeightM = -12000.0, kMaxHeightM = 9000.0;
constexpr int kMaxBlock = 1024;                  // grid block edge, posts
constexpr size_t kMaxPointsPerCall = 250000;     // beyond this a grid block is halved

// The progress window of the file being worked on: a job with several files maps each file's 0..1 into
// [g_progBase, g_progBase + g_progSpan] of the whole job.
double g_progBase = 0.0, g_progSpan = 1.0;

// Prints one `PROGRESS <0..1> <text>` line on stdout and flushes it so FlightCore sees it at once.
void progressLine(double fraction, const std::string& text) {
    std::printf("PROGRESS %.3f %s\n", g_progBase + g_progSpan * std::clamp(fraction, 0.0, 1.0), text.c_str());
    std::fflush(stdout);
}

// GDAL progress callback that forwards to progressLine; pData is a const char* text.
int CPL_STDCALL gdalProgress(double fraction, const char*, void* pData) {
    progressLine(fraction, pData ? static_cast<const char*>(pData) : "working");
    return TRUE;
}

// The folder fc3d.exe runs from.
fs::path programDir() {
    wchar_t buffer[MAX_PATH];
    GetModuleFileNameW(nullptr, buffer, MAX_PATH);
    return fs::path(buffer).parent_path();
}

std::string lower(std::string s) {
    std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return char(std::tolower(c)); });
    return s;
}

// Closes a GDAL dataset when it goes out of scope.
struct DatasetCloser {
    void operator()(void* h) const { if (h) GDALClose(h); }
};
using DatasetPtr = std::unique_ptr<void, DatasetCloser>;

// True for a path that could make GDAL leave the local disk: a UNC share (\\\\host or //host, which on Windows
// would also send the user's NTLM credentials), any GDAL virtual file system (/vsicurl/, /vsis3/ ...) or a URL.
bool isRemotePath(const std::string& path) {
    std::string p = lower(path);
    return p.rfind("\\\\", 0) == 0 || p.rfind("//", 0) == 0 || p.rfind("/vsi", 0) == 0 || p.find("://") != std::string::npos;
}

// The absolute, normalised UTF-8 form of a user path, or "" when the path is remote-looking (before or after
// being made absolute) or cannot be converted. How: fs::absolute against the current folder, then
// lexically_normal (collapses "." / ".." and turns every separator into '\'). Why: GDAL builds companion names
// from the folder of the path it was given (HFA joins a stored .ige/.rrd name onto it), and for a bare relative
// "x.img" that folder is empty, so a stored "\\host\share\..." name would be used as-is. With an absolute path the
// stored name always lands under a local drive folder. The remote check runs on both forms: the raw one catches
// "/vsicurl/http://..." (which absolute() would mangle into a harmless-looking local path), the absolute one
// catches a relative path resolved against a current folder that is itself a UNC share.
std::string absoluteLocalPath(const std::string& path) {
    if (path.empty() || isRemotePath(path)) return "";
    try {
        std::string abs = fs::absolute(fs::u8path(path)).lexically_normal().u8string();
        return isRemotePath(abs) ? "" : abs;
    } catch (const std::exception&) {  // invalid UTF-8 or no current folder
        return "";
    }
}

// Companion files a format in kAllowedDrivers reads by a fixed same-stem name: .hdr (EHdr, ENVI), .prj (EHdr,
// AAIGrid, BT), .tfw/.tifw/.tiffw/.wld (GeoTIFF world files), .ige (HFA spill file), .stx/.clr (EHdr statistics
// and colours). Overviews (.ovr, .rrd), masks (.msk) and .aux files are deliberately NOT here.
const char* const kCompanionExts[] = {".hdr", ".prj", ".tfw", ".tifw", ".tiffw", ".wld", ".ige", ".stx", ".clr"};

// The sibling-file list handed to GDALOpenEx for a user file (an absolute path): the file's own name plus every
// existing <stem><ext> and <name><ext> for ext in kCompanionExts (ENVI accepts both x.hdr and x.bsq.hdr).
// Why: for a driver that hands the list on to GDAL's overview, mask and .aux lookups (GDALDefaultOverviews, via
// CPLCheckForFile and CSLFindString), those lookups only find names in this list and never probe the disk, so a
// planted x.tif.ovr, x.tif.msk, x.aux or a nested x.tif.ovr.ovr, which could be VRT/MRF text naming a
// \\host\share source and leak the user's NTLM credentials, is never discovered at any depth. The fc3d_tests case "nested sidecars are never touched" records GDAL's file access to prove it for GTiff
// (AAIGrid behaves the same). HFA, SRTMHGT, EHdr and ENVI ignore the list for their overview/mask/.aux search and
// probe the disk anyway; that is made harmless by configureJobGdal, which leaves no driver registered that could
// follow a path stored in whatever sidecar they find.
char** siblingList(const fs::path& file) {
    char** list = CSLAddString(nullptr, file.filename().u8string().c_str());
    fs::path stem = file;
    stem.replace_extension("");
    std::error_code ec;
    for (const char* ext : kCompanionExts) {
        for (const fs::path& base : {stem, file}) {
            fs::path side = base;
            side += ext;
            std::string name = side.filename().u8string();
            if (fs::is_regular_file(side, ec) && CSLFindString(list, name.c_str()) < 0) list = CSLAddString(list, name.c_str());
        }
    }
    return list;
}

// The only drivers a user file may be opened with (an ALLOW-list: deny-lists kept leaking). All are plain raster
// formats that read one file plus fixed-name sidecars and never follow a path stored inside the file:
//   GTiff (also reads COG files)          one TIFF (+ world file); .ovr/.msk sidecars are hidden by siblingList
//   SRTMHGT, DTED, USGSDEM, BT            single-file elevation formats (.hgt, .dt*, .dem, .bt)
//   AAIGrid, GRASSASCIIGrid, XYZ          single-file ASCII grids (a .prj beside AAIGrid is only read as text)
//   GSAG, GSBG, GS7BG                     single-file Golden Software grids
//   EHdr, ENVI                            a raw file plus its same-stem .hdr/.prj
//   HFA                                   Erdas .img (what the test-only translate writes); it joins stored .ige/.rrd
//                                         names onto the .img's own folder, which absoluteLocalPath makes a local one
// MRF, GTI, VRT, netCDF, Zarr, MBTiles, NITF and the like are left out because they can name other files.
// configureJobGdal also deregisters every driver not on this list (MEM aside), so the same set is all GDAL has
// for any file it opens on its own, such as an overview sidecar.
const char* const kAllowedDrivers[] = {"GTiff", "SRTMHGT", "AAIGrid", "GRASSASCIIGrid", "HFA", "EHdr", "ENVI", "DTED",
                                       "USGSDEM", "XYZ", "BT", "GSAG", "GSBG", "GS7BG"};

// Opens a raster read-only (or update) with errors silenced. How: the path is made absolute and checked by
// absoluteLocalPath, then GDALOpenEx gets only kAllowedDrivers and the siblingList of that path. A remote-looking
// path, a file no allowed driver reads, or a bad file all just return null; overview/mask/.aux sidecars beside the
// file are ignored (never opened), so a genuine one does not stop a good file from opening either.
GDALDatasetH openRaster(const std::string& path, bool update = false) {
    std::string abs = absoluteLocalPath(path);
    if (abs.empty()) return nullptr;
    char** allowed = nullptr;
    for (const char* name : kAllowedDrivers)
        if (GDALGetDriverByName(name)) allowed = CSLAddString(allowed, name);
    char** siblings = siblingList(fs::u8path(abs));
    CPLPushErrorHandler(CPLQuietErrorHandler);
    GDALDatasetH ds = GDALOpenEx(abs.c_str(), GDAL_OF_RASTER | (update ? GDAL_OF_UPDATE : GDAL_OF_READONLY),
                                 allowed, nullptr, siblings);
    CPLPopErrorHandler();
    CSLDestroy(siblings);
    CSLDestroy(allowed);
    return ds;
}

// Which band holds the heights: the only band, or the one whose description or name contains height, elev,
// dem or dtm. 0 when there is more than one band and none is clearly named.
int chooseBand(GDALDatasetH ds) {
    int n = GDALGetRasterCount(ds);
    if (n == 1) return 1;
    for (int b = 1; b <= n; ++b) {
        GDALRasterBandH band = GDALGetRasterBand(ds, b);
        std::string text = lower(std::string(GDALGetDescription(band) ? GDALGetDescription(band) : ""));
        const char* name = GDALGetMetadataItem(band, "NAME", nullptr);
        if (name) text += " " + lower(name);
        for (const char* key : {"height", "elev", "dem", "dtm"})
            if (text.find(key) != std::string::npos) return b;
    }
    return 0;
}

// A raster's place on the globe in degrees, found by transforming its pixel-edge outline to WGS84.
struct Geo {
    double west = 0, south = 0, east = 0, north = 0, stepX = 0, stepY = 0;
    bool geographic = false;
    OGRSpatialReference srs;  // the source SRS (override or the file's own)
};

// Fills geo from the dataset's geotransform and srs (a non-empty override replaces the file's SRS).
// False with error when there is no usable georeferencing.
bool describeGeo(GDALDatasetH ds, const std::string& srsOverride, Geo& geo, std::string& error) {
    if (!srsOverride.empty()) {
        // Only EPSG codes, WKT and PROJ strings: the limitations list sets ALLOW_NETWORK_ACCESS=NO and
        // ALLOW_FILE_ACCESS=NO, so URLs and file paths are refused; the path check is a second guard.
        if (isRemotePath(srsOverride) ||
            geo.srs.SetFromUserInput(srsOverride.c_str(), OGRSpatialReference::SET_FROM_USER_INPUT_LIMITATIONS_get()) != OGRERR_NONE) {
            error = "cannot read the coordinate system " + srsOverride;
            return false;
        }
    } else if (const OGRSpatialReference* s = GDALDataset::FromHandle(ds)->GetSpatialRef()) {
        geo.srs = *s;
    } else {
        error = "no coordinate system";
        return false;
    }
    geo.srs.SetAxisMappingStrategy(OAMS_TRADITIONAL_GIS_ORDER);
    double gt[6];
    if (GDALGetGeoTransform(ds, gt) != CE_None) {
        error = "no georeferencing";
        return false;
    }
    OGRSpatialReference wgs;
    wgs.SetWellKnownGeogCS("WGS84");
    wgs.SetAxisMappingStrategy(OAMS_TRADITIONAL_GIS_ORDER);
    std::unique_ptr<OGRCoordinateTransformation> ct(OGRCreateCoordinateTransformation(&geo.srs, &wgs));
    if (!ct) {
        error = "cannot transform to WGS84";
        return false;
    }
    int cols = GDALGetRasterXSize(ds), rows = GDALGetRasterYSize(ds);
    geo.geographic = geo.srs.IsGeographic() != 0;
    double lo = 1e300, hi = -1e300, la = 1e300, lb = -1e300;
    // Outline: corners plus edge midpoints, so a rotated or curved edge is covered.
    for (int i = 0; i <= 2; ++i) {
        for (int j = 0; j <= 2; ++j) {
            double px = cols * i / 2.0, py = rows * j / 2.0;
            double x = gt[0] + px * gt[1] + py * gt[2], y = gt[3] + px * gt[4] + py * gt[5];
            if (!ct->Transform(1, &x, &y)) {
                error = "cannot transform to WGS84";
                return false;
            }
            lo = std::min(lo, x); hi = std::max(hi, x); la = std::min(la, y); lb = std::max(lb, y);
        }
    }
    geo.west = lo; geo.east = hi; geo.south = la; geo.north = lb;
    geo.stepX = geo.geographic ? std::fabs(gt[1]) : (hi - lo) / cols;
    geo.stepY = geo.geographic ? std::fabs(gt[5]) : (lb - la) / rows;
    return true;
}

// "m", "ft" or "" from a band's unit string.
std::string unitOf(GDALRasterBandH band) {
    const char* u = GDALGetRasterUnitType(band);
    std::string s = lower(u ? u : "");
    if (s == "ft" || s == "foot" || s == "feet" || s == "us survey foot") return "ft";
    if (s == "m" || s == "metre" || s == "meter" || s == "metres" || s == "meters") return "m";
    return "";
}

// "msl" when the file names a geoid (EGM96/EGM2008/MSL), "ellipsoid" when it names the ellipsoid, else "".
// Looks only at the SRS name (and its vertical part), the band description and the dataset metadata, never the
// geographic datum's own ellipsoid, which every WGS 84 file carries.
std::string verticalOf(GDALDatasetH ds, GDALRasterBandH band, const OGRSpatialReference& srs) {
    std::string text = srs.GetName() ? srs.GetName() : "";
    if (const char* v = srs.GetAttrValue("VERT_CS")) text += std::string(" ") + v;
    if (const char* d = GDALGetDescription(band)) text += std::string(" ") + d;
    if (CSLConstList md = GDALGetMetadata(ds, nullptr))
        for (; *md; ++md) text += std::string(" ") + *md;
    text = lower(text);
    if (text.find("egm") != std::string::npos || text.find("msl") != std::string::npos ||
        text.find("mean sea level") != std::string::npos) return "msl";
    if (text.find("ellipsoid") != std::string::npos || text.find("wgs 84 height") != std::string::npos) return "ellipsoid";
    return "";
}

// True when v is the band's declared nodata or NaN.
bool isNoData(double v, bool hasNd, double nd) {
    return std::isnan(v) || (hasNd && std::fabs(v - nd) <= 1e-6 * std::max(1.0, std::fabs(nd)));
}

// Marks out as refused for the given reason; always returns false so callers can `return refuse(...)`.
bool refuse(nlohmann::json& out, const std::string& reason) {
    out["refused"] = reason;
    return false;
}

// Writes json to path through path.tmp and a rename, so a reader never sees a half-written result.
void writeJsonAtomic(const std::string& path, const nlohmann::json& j) {
    std::string tmp = path + ".tmp";
    {
        std::ofstream f(tmp, std::ios::binary | std::ios::trunc);
        f << j.dump();
    }
    std::error_code ec;
    fs::remove(path, ec);
    fs::rename(tmp, path, ec);
    if (ec) std::fprintf(stderr, "cannot write result %s: %s\n", path.c_str(), ec.message().c_str());
}

// Rewrites every non-void post of an EHdr file as h*scale + offset, 128 rows at a time.
bool scaleHeights(const std::string& path, double scale, double offset, std::string& error) {
    if (scale == 1.0 && offset == 0.0) return true;
    DatasetPtr ds(openRaster(path, true));
    if (!ds) {
        error = "cannot reopen " + path + " to apply the unit";
        return false;
    }
    GDALRasterBandH band = GDALGetRasterBand(ds.get(), 1);
    int cols = GDALGetRasterXSize(ds.get()), rows = GDALGetRasterYSize(ds.get());
    std::vector<float> buf(size_t(cols) * 128);
    for (int y = 0; y < rows; y += 128) {
        int n = std::min(128, rows - y);
        if (GDALRasterIO(band, GF_Read, 0, y, cols, n, buf.data(), cols, n, GDT_Float32, 0, 0) != CE_None) {
            error = "read failed while applying the unit";
            return false;
        }
        for (size_t i = 0; i < size_t(cols) * n; ++i)
            if (buf[i] != kVoid && !std::isnan(buf[i])) buf[i] = float(buf[i] * scale + offset);
        if (GDALRasterIO(band, GF_Write, 0, y, cols, n, buf.data(), cols, n, GDT_Float32, 0, 0) != CE_None) {
            error = "write failed while applying the unit";
            return false;
        }
    }
    return true;
}

// Writes a WGS84 .prj beside an EHdr file when GDAL did not (same ESRI text Python writes).
void ensurePrj(const std::string& flt) {
    fs::path prj = fs::path(flt).replace_extension(".prj");
    if (fs::exists(prj)) return;
    std::ofstream f(prj, std::ios::binary);
    f << "GEOGCS[\"GCS_WGS_1984\",DATUM[\"D_WGS_1984\",SPHEROID[\"WGS_1984\",6378137.0,298.257223563]],"
         "PRIMEM[\"Greenwich\",0.0],UNIT[\"Degree\",0.0174532925199433]]";
}

// Creates a Float32 EHdr file (Create, not CreateCopy) with WGS84 georeferencing and -32768 nodata.
GDALDatasetH createEHdr(const std::string& dst, int cols, int rows, double west, double north, double step) {
    GDALDriverH drv = GDALGetDriverByName("EHdr");
    if (!drv) return nullptr;
    GDALDatasetH ds = GDALCreate(drv, dst.c_str(), cols, rows, 1, GDT_Float32, nullptr);
    if (!ds) return nullptr;
    double gt[6] = {west - step / 2, step, 0, north + step / 2, 0, -step};
    GDALSetGeoTransform(ds, gt);
    OGRSpatialReference wgs;
    wgs.SetWellKnownGeogCS("WGS84");
    char* wkt = nullptr;
    wgs.exportToWkt(&wkt);
    GDALSetProjection(ds, wkt);
    CPLFree(wkt);
    GDALSetRasterNoDataValue(GDALGetRasterBand(ds, 1), kVoid);
    return ds;
}

// Convex hull of the points (counter-clockwise, monotone chain); fewer than 3 distinct points give an empty hull.
std::vector<std::pair<double, double>> convexHull(const std::vector<double>& xs, const std::vector<double>& ys) {
    std::vector<std::pair<double, double>> p(xs.size());
    for (size_t i = 0; i < xs.size(); ++i) p[i] = {xs[i], ys[i]};
    std::sort(p.begin(), p.end());
    p.erase(std::unique(p.begin(), p.end()), p.end());
    if (p.size() < 3) return {};
    auto cross = [](const std::pair<double, double>& o, const std::pair<double, double>& a, const std::pair<double, double>& b) {
        return (a.first - o.first) * (b.second - o.second) - (a.second - o.second) * (b.first - o.first);
    };
    std::vector<std::pair<double, double>> h(2 * p.size());
    size_t k = 0;
    for (size_t i = 0; i < p.size(); ++i) {
        while (k >= 2 && cross(h[k - 2], h[k - 1], p[i]) <= 0) --k;
        h[k++] = p[i];
    }
    for (size_t i = p.size() - 1, t = k + 1; i > 0; --i) {
        while (k >= t && cross(h[k - 2], h[k - 1], p[i - 1]) <= 0) --k;
        h[k++] = p[i - 1];
    }
    h.resize(k - 1);
    return h;
}

// One grid block: interpolates the points near [i0,i0+bc) x [j0,j0+br) and writes the posts into band.
// A block with more than kMaxPointsPerCall nearby points is split in half along its longer side first.
bool gridBlock(const std::vector<double>& pts, double west, double north, double step, int i0, int j0, int bc,
               int br, GDALRasterBandH band, std::string& error) {
    // The block's outer edges (posts are centred on the grid, so edges sit half a post out).
    double xmin = west + (i0 - 0.5) * step, xmax = xmin + bc * step;
    double ymax = north - (j0 - 0.5) * step, ymin = ymax - br * step;
    double margin = 0.05 * bc * step;
    std::vector<double> xs, ys, zs;
    for (size_t k = 0; k + 2 < pts.size(); k += 3) {
        if (pts[k] < xmin - margin || pts[k] > xmax + margin || pts[k + 1] < ymin - margin || pts[k + 1] > ymax + margin) continue;
        xs.push_back(pts[k]); ys.push_back(pts[k + 1]); zs.push_back(pts[k + 2]);
    }
    // GDAL 3.13 triangulates with an absolute tolerance, so raw degrees (extent 0.01) silently degrade to
    // nearest-neighbour values (spec risk 13.4 finding). Hand it block-local coordinates in 1/8-post units instead.
    const double unit = 8.0 / step;
    std::vector<double> lx(xs.size()), ly(ys.size());
    for (size_t i = 0; i < xs.size(); ++i) { lx[i] = (xs[i] - xmin) * unit; ly[i] = (ys[i] - ymin) * unit; }
    if (xs.size() > kMaxPointsPerCall && (bc > 1 || br > 1)) {
        if (bc >= br) {
            int h = bc / 2;
            return gridBlock(pts, west, north, step, i0, j0, h, br, band, error) &&
                   gridBlock(pts, west, north, step, i0 + h, j0, bc - h, br, band, error);
        }
        int h = br / 2;
        return gridBlock(pts, west, north, step, i0, j0, bc, h, band, error) &&
               gridBlock(pts, west, north, step, i0, j0 + h, bc, br - h, band, error);
    }
    std::vector<float> out(size_t(bc) * br, kVoid);
    if (xs.size() >= 3) {
        GDALGridLinearOptions opt{};
        opt.nSizeOfStructure = sizeof(opt);
        // Radius -1 is the only setting where GDAL 3.13 interpolates inside the triangles at all (any other radius
        // returned nodata everywhere, even inside), but it also fills outside the hull with the nearest point; the
        // hull mask below turns those posts back into voids.
        opt.dfRadius = -1.0;
        opt.dfNoDataValue = kVoid;
        CPLErrorReset();
        CPLPushErrorHandler(CPLQuietErrorHandler);
        // Y is passed north then south (yMax, yMin): GDAL then writes north-first rows.
        CPLErr e = GDALGridCreate(GGA_Linear, &opt, GUInt32(xs.size()), lx.data(), ly.data(), zs.data(), 0.0,
                                  bc * step * unit, br * step * unit, 0.0, GUInt32(bc), GUInt32(br), GDT_Float32,
                                  out.data(), nullptr, nullptr);
        CPLPopErrorHandler();
        if (e != CE_None) {
            const char* m = CPLGetLastErrorMsg();
            error = std::string("linear gridding failed: ") + (m && *m ? m : "unknown error");
            return false;
        }
    }
    // Posts outside the convex hull of the block's points are voids (GDAL filled them with the nearest point).
    std::vector<std::pair<double, double>> hull = convexHull(xs, ys);
    if (hull.empty()) {
        std::fill(out.begin(), out.end(), kVoid);
    } else {
        for (int r = 0; r < br; ++r) {
            double y = north - (j0 + r) * step;
            for (int c = 0; c < bc; ++c) {
                double x = west + (i0 + c) * step;
                for (size_t e = 0; e < hull.size(); ++e) {
                    const auto &a = hull[e], &b = hull[(e + 1) % hull.size()];
                    if ((b.first - a.first) * (y - a.second) - (b.second - a.second) * (x - a.first) < 0) {
                        out[size_t(r) * bc + c] = kVoid;
                        break;
                    }
                }
            }
        }
    }
    if (GDALRasterIO(band, GF_Write, i0, j0, bc, br, out.data(), bc, br, GDT_Float32, 0, 0) != CE_None) {
        error = "cannot write the grid";
        return false;
    }
    return true;
}

// translate: GDALTranslate src to dst in the named GDAL format (tests only).
bool translateFile(const std::string& src, const std::string& dst, const std::string& format, std::string& error) {
    DatasetPtr ds(openRaster(src));
    if (!ds) {
        error = "not readable";
        return false;
    }
    std::vector<std::string> args = {"-of", format};
    // SRTMHGT stores 16-bit integers only.
    if (format == "SRTMHGT") { args.push_back("-ot"); args.push_back("Int16"); }
    std::vector<char*> argv;
    for (auto& a : args) argv.push_back(a.data());
    argv.push_back(nullptr);
    GDALTranslateOptions* opts = GDALTranslateOptionsNew(argv.data(), nullptr);
    if (!opts) {
        error = "bad format " + format;
        return false;
    }
    CPLPushErrorHandler(CPLQuietErrorHandler);
    GDALDatasetH out = GDALTranslate(dst.c_str(), ds.get(), opts, nullptr);
    CPLPopErrorHandler();
    GDALTranslateOptionsFree(opts);
    if (!out) {
        error = "translate failed";
        return false;
    }
    GDALClose(out);
    return true;
}

// Reads a little-endian float64 file of `count` (lon, lat, height) triples.
bool readPoints(const std::string& path, size_t count, std::vector<double>& pts, std::string& error) {
    std::ifstream f(path, std::ios::binary);
    pts.resize(count * 3);
    if (!f.read(reinterpret_cast<char*>(pts.data()), std::streamsize(pts.size() * sizeof(double)))) {
        error = "cannot read the points file " + path;
        return false;
    }
    return true;
}

// Runs the job's action and returns the result object (ok true/false); exceptions propagate to runTerrainJob.
nlohmann::json doJob(const nlohmann::json& job) {
    std::string action = job.value("action", "");
    nlohmann::json res = {{"ok", true}};
    std::string error;
    if (action == "inspect") {
        int samples = job.value("samples", 2000);
        res["files"] = nlohmann::json::array();
        nlohmann::json refused = nlohmann::json::array();
        size_t n = job["files"].size(), k = 0;
        for (const auto& f : job["files"]) {
            g_progBase = double(k) / n; g_progSpan = 1.0 / n;
            nlohmann::json entry;
            if (!inspectFile(f.get<std::string>(), samples, entry))
                refused.push_back({{"file", entry["file"]}, {"reason", entry["refused"]}});
            res["files"].push_back(entry);
            progressLine(1.0, "inspected");
            ++k;
        }
        if (!refused.empty()) {
            res["ok"] = false;
            res["error"] = std::to_string(refused.size()) + " file(s) refused";
            res["refused"] = refused;
        }
    } else if (action == "convert") {
        double scale = job.value("unit", "m") == "ft" ? 0.3048 : 1.0;
        double offset = job.value("offset_m", 0.0);
        std::string srs = job.contains("srs") && job["srs"].is_string() ? job["srs"].get<std::string>() : "";
        size_t n = job["files"].size(), k = 0;
        res["files"] = nlohmann::json::array();
        for (const auto& f : job["files"]) {
            g_progBase = double(k) / n; g_progSpan = 1.0 / n;
            std::string src = f["src"], dst = f["dst"];
            if (!convertFile(src, dst, scale, offset, srs, error))
                return {{"ok", false}, {"error", error}, {"refused", {{{"file", src}, {"reason", error}}}}};
            res["files"].push_back(dst);
            ++k;
        }
    } else if (action == "grid") {
        std::vector<double> pts;
        if (!readPoints(job["points"], job["count"].get<size_t>(), pts, error) ||
            !gridPoints(pts, job["west"], job["north"], job["step"], job["cols"], job["rows"], job["dst"], error))
            return {{"ok", false}, {"error", error}};
        res["files"] = {job["dst"]};
    } else if (action == "translate") {
        if (!translateFile(job["src"], job["dst"], job.value("format", "GTiff"), error))
            return {{"ok", false}, {"error", error}};
        res["files"] = {job["dst"]};
    } else {
        return {{"ok", false}, {"error", "unknown action '" + action + "'"}};
    }
    return res;
}

}  // namespace

void configureGdalPaths() {
    fs::path dir = programDir();
    std::error_code ec;
    // Bundled data (installed copy and viewer3d/bin); a bare build-tree run keeps MSYS2's own defaults.
    if (fs::is_directory(dir / "share" / "gdal", ec)) _putenv_s("GDAL_DATA", (dir / "share" / "gdal").string().c_str());
    if (fs::is_directory(dir / "share" / "proj", ec)) _putenv_s("PROJ_DATA", (dir / "share" / "proj").string().c_str());
    _putenv_s("GDAL_DRIVER_PATH", "");
    // TRUE (no directory listings, but GDAL still probes for named sidecar files): E2 imports are .flt files
    // whose .hdr GDAL's EHdr driver finds only by probing; "EMPTY_DIR" hid it and the import failed to open.
    CPLSetConfigOption("GDAL_DISABLE_READDIR_ON_OPEN", "TRUE");
    CPLSetConfigOption("GDAL_HTTP_TIMEOUT", "1");
}

void configureJobGdal() {
    // Driver registry allow-list: only the kAllowedDrivers formats and MEM stay registered in the converter.
    // Why: GDAL opens overview/mask/.aux sidecars (and the sidecars of those) with EVERY registered driver, and
    // the sibling list openRaster hands GDALOpenEx does not stop every driver from looking: measured in fix round 5,
    // HFA, SRTMHGT, EHdr and ENVI still stat and open <file>.ovr, <file>.msk, <file>.aux and <stem>.aux on disk
    // (GTiff and AAIGrid do not), and with VRT registered a planted x.flt.ovr VRT sent GDAL to its \\host source.
    // The bundled GDAL 3.13.3 registers 213 drivers, and many follow a path or URL written inside a file (VRT,
    // MRF, GTI, GDALG, DERIVED, NITF/RPFTOC/ECRGTOC, SAFE, SENTINEL2, DIMAP, TIL, KMLSUPEROVERLAY, MBTiles, PDF,
    // OGR_VRT ...) or talk to a server (WMS, WCS, WFS, OAPIF, PostGISRaster, ODBC, Elasticsearch, GPSBabel ...).
    // With none of them registered, a planted sidecar can only ever be read as a plain raster by a driver that
    // never follows a stored path, so no file can make the converter reach a UNC share (NTLM leak) or the network,
    // whatever sidecar search the opening driver does. MEM is kept because GDAL builds in-memory rasters with it
    // (it never opens a file by name: MEM::: open strings are off by default since GDAL 3.10).
    // How: register the drivers if nobody has yet, then deregister and destroy every other driver by hand
    // (walking the list from the end so indexes stay valid). GDAL_SKIP cannot do this: GDAL reads it only at the
    // process's first registration, and any later GDALAllRegister() re-registers every driver that is missing.
    // That is why inspectFile, convertFile and gridPoints call this function (not GDALAllRegister) on entry: if
    // anything re-registered drivers in between, they are removed again before the converter opens a file. Cheap
    // when already locked: GTiff is registered, so it only walks the 15 kept drivers.
    // GDALWarp and GDALTranslate need no VRT driver (they build their internal VRTs as objects): the E2 task 5
    // fix round 5 report shows byte-identical warp output with and without it.
    if (!GDALGetDriverByName("GTiff")) GDALAllRegister();
    for (int i = GDALGetDriverCount() - 1; i >= 0; --i) {
        GDALDriverH driver = GDALGetDriver(i);
        const char* name = GDALGetDriverShortName(driver);
        bool keep = EQUAL(name, "MEM");
        for (const char* allowed : kAllowedDrivers) keep = keep || EQUAL(name, allowed);
        if (keep) continue;
        GDALDeregisterDriver(driver);
        GDALDestroyDriver(driver);
    }
    // /vsicurl/ may only read files with an extension no real file has, so even a path that slipped through
    // cannot be fetched; the 1 s HTTP timeout (configureGdalPaths) bounds any attempt anyway.
    CPLSetConfigOption("CPL_VSIL_CURL_ALLOWED_EXTENSIONS", ".fc3d-never-matches");
    // No .aux.xml sidecars: they can name other files and the converter never needs to write one.
    CPLSetConfigOption("GDAL_PAM_ENABLED", "NO");
    CPLSetConfigOption("GDAL_HTTP_TIMEOUT", "1");
}

bool inspectFile(const std::string& path, int samples, nlohmann::json& out) {
    configureJobGdal();  // re-asserts the driver lockdown before any file is opened
    out = nlohmann::json::object();
    out["file"] = path;
    out["refused"] = nullptr;
    out["samples"] = nlohmann::json::array();
    DatasetPtr ds(openRaster(path));
    if (!ds) return refuse(out, "not readable");
    GDALDatasetH h = ds.get();
    int cols = GDALGetRasterXSize(h), rows = GDALGetRasterYSize(h);
    out["format"] = GDALGetDriverShortName(GDALGetDatasetDriver(h));
    out["cols"] = cols;
    out["rows"] = rows;
    out["bands"] = GDALGetRasterCount(h);
    if (GDALGetRasterCount(h) < 1 || cols < 1 || rows < 1) return refuse(out, "no heights");
    int bandNo = chooseBand(h);
    if (bandNo == 0) return refuse(out, "more than one band without a clear height band");
    Geo geo;
    std::string error;
    if (!describeGeo(h, "", geo, error)) {
        // Without a coordinate system the raw geotransform still gives the bounds, so FlightCore can tell whether
        // the numbers fit latitude/longitude (spec 5.3: then WGS84 is assumed and the user types nothing).
        // looks_geographic: a real geotransform, bounds within -180..180 / -90..90 and posts under 1 degree.
        if (error == "no coordinate system") {
            double gt[6];
            bool haveGt = GDALGetGeoTransform(h, gt) == CE_None && gt[2] == 0 && gt[4] == 0 && gt[1] != 0 && gt[5] != 0;
            bool fits = false;
            if (haveGt) {
                double x0 = gt[0], x1 = gt[0] + cols * gt[1], y0 = gt[3], y1 = gt[3] + rows * gt[5];
                out["west"] = std::min(x0, x1); out["east"] = std::max(x0, x1);
                out["south"] = std::min(y0, y1); out["north"] = std::max(y0, y1);
                out["step_x"] = std::fabs(gt[1]); out["step_y"] = std::fabs(gt[5]);
                fits = out["west"].get<double>() >= -180 && out["east"].get<double>() <= 180 &&
                       out["south"].get<double>() >= -90 && out["north"].get<double>() <= 90 &&
                       std::fabs(gt[1]) < 1.0 && std::fabs(gt[5]) < 1.0;
            }
            out["looks_geographic"] = fits;
        }
        return refuse(out, "no coordinate system");
    }
    GDALRasterBandH band = GDALGetRasterBand(h, bandNo);
    char* wkt = nullptr;
    geo.srs.exportToWkt(&wkt);
    out["srs"] = wkt ? wkt : "";
    CPLFree(wkt);
    out["geographic"] = geo.geographic;
    out["west"] = geo.west; out["south"] = geo.south; out["east"] = geo.east; out["north"] = geo.north;
    out["step_x"] = geo.stepX; out["step_y"] = geo.stepY;
    out["unit"] = unitOf(band);
    out["vertical"] = verticalOf(h, band, geo.srs);

    // Heights: approximate min/max (skips nodata); a failure means the file holds nothing but nodata.
    double mm[2] = {0, 0};
    CPLPushErrorHandler(CPLQuietErrorHandler);
    CPLErr e = GDALComputeRasterMinMax(band, TRUE, mm);
    CPLPopErrorHandler();
    if (e != CE_None || !std::isfinite(mm[0]) || !std::isfinite(mm[1])) return refuse(out, "no heights");
    out["min"] = mm[0];
    out["max"] = mm[1];
    double toM = out["unit"] == "ft" ? 0.3048 : 1.0;
    if (mm[0] * toM < kMinHeightM || mm[1] * toM > kMaxHeightM) return refuse(out, "heights outside -12000 to 9000 m");

    // Samples: evenly spaced pixels, nodata skipped, as [lat, lon, height] in WGS84.
    int hasNd = 0;
    double nd = GDALGetRasterNoDataValue(band, &hasNd);
    double gt[6];
    GDALGetGeoTransform(h, gt);
    OGRSpatialReference wgs;
    wgs.SetWellKnownGeogCS("WGS84");
    wgs.SetAxisMappingStrategy(OAMS_TRADITIONAL_GIS_ORDER);
    std::unique_ptr<OGRCoordinateTransformation> ct(OGRCreateCoordinateTransformation(&geo.srs, &wgs));
    long long total = (long long)cols * rows;
    long long n = std::min<long long>(samples, total);
    auto& list = out["samples"];
    for (long long i = 0; i < n; ++i) {
        long long idx = i * total / n;
        int px = int(idx % cols), py = int(idx / cols);
        float v = 0;
        if (GDALRasterIO(band, GF_Read, px, py, 1, 1, &v, 1, 1, GDT_Float32, 0, 0) != CE_None) continue;
        if (isNoData(v, hasNd != 0, nd)) continue;
        double x = gt[0] + (px + 0.5) * gt[1] + (py + 0.5) * gt[2], y = gt[3] + (px + 0.5) * gt[4] + (py + 0.5) * gt[5];
        if (!ct || !ct->Transform(1, &x, &y)) continue;
        list.push_back({y, x, double(v)});
    }
    if (list.empty()) return refuse(out, "no heights");
    return true;
}

bool convertFile(const std::string& src, const std::string& dst, double scale, double offset,
                 const std::string& srs, std::string& error) {
    configureJobGdal();  // re-asserts the driver lockdown before any file is opened
    // The coordinate system text goes to GDAL's SetFromUserInput and -s_srs, which fetch http(s):// definitions
    // and open file paths; refuse anything remote-looking so a job can never trigger a network or UNC access.
    if (!srs.empty() && isRemotePath(srs)) {
        error = "coordinate system must not be a URL or network path";
        return false;
    }
    DatasetPtr ds(openRaster(src));
    if (!ds) {
        error = "not readable";
        return false;
    }
    int bandNo = chooseBand(ds.get());
    if (bandNo == 0) {
        error = "more than one band without a clear height band";
        return false;
    }
    Geo geo;
    if (!describeGeo(ds.get(), srs, geo, error)) return false;
    // Own degree spacing, floored at 1/10800 degree; finer sources are averaged down, the rest interpolated.
    double trX = std::max(geo.stepX, kStepFloorDeg), trY = std::max(geo.stepY, kStepFloorDeg);
    bool finer = geo.stepX < kStepFloorDeg * 0.999 || geo.stepY < kStepFloorDeg * 0.999;
    std::error_code ec;
    fs::create_directories(fs::path(dst).parent_path(), ec);
    fs::remove(dst, ec);

    // Spacing like 1/10800 needs full precision, so format it by hand (std::to_string keeps 6 decimals).
    char sx[64], sy[64];
    std::snprintf(sx, sizeof sx, "%.17g", trX);
    std::snprintf(sy, sizeof sy, "%.17g", trY);
    std::vector<std::string> args = {"-t_srs", "EPSG:4326", "-of", "EHdr", "-ot", "Float32", "-dstnodata", "-32768",
                                     "-novshift", "-r", finer ? "average" : "bilinear", "-tr", sx, sy, "-overwrite"};
    if (!srs.empty()) {
        // Hand GDALWarp the WKT of the SRS validated above, never the raw user string (which it would parse itself).
        char* srsWkt = nullptr;
        geo.srs.exportToWkt(&srsWkt);
        args.push_back("-s_srs");
        args.push_back(srsWkt ? srsWkt : "");
        CPLFree(srsWkt);
    }
    if (GDALGetRasterCount(ds.get()) > 1) { args.push_back("-srcband"); args.push_back(std::to_string(bandNo)); }
    std::vector<char*> argv;
    for (auto& a : args) argv.push_back(a.data());
    argv.push_back(nullptr);

    GDALWarpAppOptions* opts = GDALWarpAppOptionsNew(argv.data(), nullptr);
    if (!opts) {
        error = "cannot build the warp options";
        return false;
    }
    static char kText[] = "warping";
    GDALWarpAppOptionsSetProgress(opts, gdalProgress, kText);
    GDALDatasetH srcs[1] = {ds.get()};
    int usageError = 0;
    CPLErrorReset();
    CPLPushErrorHandler(CPLQuietErrorHandler);
    GDALDatasetH outDs = GDALWarp(dst.c_str(), nullptr, 1, srcs, opts, &usageError);
    CPLPopErrorHandler();
    GDALWarpAppOptionsFree(opts);
    if (!outDs) {
        const char* m = CPLGetLastErrorMsg();
        error = std::string("warp failed: ") + (m && *m ? m : "unknown error");
        return false;
    }
    GDALClose(outDs);
    if (!scaleHeights(dst, scale, offset, error)) return false;
    ensurePrj(dst);
    return true;
}

bool gridPoints(const std::vector<double>& lonLatH, double west, double north, double step, int cols, int rows,
                const std::string& dst, std::string& error) {
    configureJobGdal();  // re-asserts the driver lockdown before any file is opened
    if (cols < 1 || rows < 1 || step <= 0) {
        error = "empty grid";
        return false;
    }
    std::error_code ec;
    fs::create_directories(fs::path(dst).parent_path(), ec);
    fs::remove(dst, ec);
    DatasetPtr ds(createEHdr(dst, cols, rows, west, north, step));
    if (!ds) {
        error = "cannot create " + dst;
        return false;
    }
    GDALRasterBandH band = GDALGetRasterBand(ds.get(), 1);
    int done = 0, bx = (cols + kMaxBlock - 1) / kMaxBlock, by = (rows + kMaxBlock - 1) / kMaxBlock;
    for (int j = 0; j < by; ++j) {
        for (int i = 0; i < bx; ++i) {
            int i0 = i * kMaxBlock, j0 = j * kMaxBlock;
            if (!gridBlock(lonLatH, west, north, step, i0, j0, std::min(kMaxBlock, cols - i0),
                           std::min(kMaxBlock, rows - j0), band, error)) return false;
            progressLine(double(++done) / (bx * by), "gridding");
        }
    }
    ds.reset();
    ensurePrj(dst);
    return true;
}

int runTerrainJob(const std::string& jobPath) {
    nlohmann::json job;
    try {
        std::ifstream in(jobPath, std::ios::binary);
        if (!in) return 2;
        job = nlohmann::json::parse(in);
    } catch (const std::exception&) {
        return 2;
    }
    if (!job.is_object() || !job.contains("result") || !job["result"].is_string()) return 2;
    std::string resultPath = job["result"];
    int code = 0;
    nlohmann::json res;
    try {
        configureGdalPaths();
        configureJobGdal();
        res = doJob(job);
    } catch (const std::exception& ex) {
        res = {{"ok", false}, {"error", std::string("crash guard: ") + ex.what()}};
        code = 1;
    } catch (...) {
        res = {{"ok", false}, {"error", "crash guard: unknown exception"}};
        code = 1;
    }
    writeJsonAtomic(resultPath, res);
    return code;
}

}  // namespace fc3d
