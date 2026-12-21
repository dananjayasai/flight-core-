"""E3 regression report: compares the pre-E3 AzElMask (tests/legacy_azel_mask.py: 2 degree bearings, 0.5 km
steps, 50 km cap, sea-level shortcut) with the E3 horizon-table AzElMask for every ground/sea emitter, over
a fixed SUT track (36 bearings x 7 ranges x 4 altitudes), and writes certification/e3_regression_report.md.

How: for each emitter it builds both masks at the same antenna height (ground + mast, as MainWindow's
_emitter_lat_lon_height_m does), asks each "is a target at this bearing/range/altitude visible?" and records
every disagreement with its cause. Differences are reported, never tuned away. Deterministic: no random
numbers, sorted inputs. Needs real DTED: TerrainLibrary(["terrain_data/dted"]) (a junction to the main
checkout's terrain_data is fine). Optional argv[1]: the scenarios folder (default <repo>/scenarios; the
folder is gitignored, so a worktree may need to point at the main checkout's).
Prints E3_REGRESSION_REPORT_OK <N flips>."""

import os
import sys
from collections import Counter
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import legacy_azel_mask as old  # noqa: E402  (frozen pre-E3 engine)
from fgcore.gui.widgets.add_emitter_dialog import DEFAULT_EMITTER_MAST_HEIGHT_M  # noqa: E402
from fgcore.los import engine as new  # noqa: E402
from fgcore.los import terrain_mask  # noqa: E402
from fgcore.los.dted import TerrainLibrary  # noqa: E402
from fgcore.mapping.geo import destination_point_deg, haversine_distance_km  # noqa: E402
from fgcore.mapping.scenario import load_scenario_file  # noqa: E402

BEARINGS = list(range(0, 360, 10))
RANGES_KM = [5, 10, 20, 40, 60, 100, 200]
ALTITUDES_M = [150, 1000, 3000, 9000]
CAUSE_CAP = "beyond the old 50 km cap"
CAUSE_NO_DTED = "emitter site has no DTED: old engine used smooth earth on every bearing"
CAUSE_FINE = "finer sampling (0.5° bearings, DTED posts near the site)"
CAUSES = [CAUSE_CAP, CAUSE_NO_DTED, CAUSE_FINE]
# Fixed fixture sites inside / outside the DTED patch (south India, lat 11-18, lon 74-78): the shipped
# scenarios carry no ground emitters, so these stand in for typical placements.
FIXTURES = [
    ("Fixture Bengaluru plateau", 13.0, 77.6), ("Fixture Mysuru", 12.3, 76.6),
    ("Fixture Goa coast", 15.4, 74.0), ("Fixture Hyderabad", 17.4, 78.4),
    ("Fixture Ooty hills", 11.4, 76.7), ("Fixture Palakkad (site just south of DTED, terrain north)", 10.95, 76.6), ("Fixture patch edge (no DTED to the north)", 18.9, 77.0),
    ("Fixture Delhi (no DTED at site)", 28.6, 77.2),
]


def scenario_emitters(folder: Path):
    """[(scenario, name, lat, lon, mast_m)] for every non-airborne emitter in folder/*.json (sorted), plus
    {scenario: emitter count} so the report can say a scenario had none."""
    found, counts = [], {}
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        emitters = load_scenario_file(str(path)).get("emitters", [])
        counts[path.stem] = len(emitters)
        for e in emitters:
            if e.get("kind") == "emitter_airborne":
                continue
            mast = e.get("mast_height_agl_m")
            found.append((path.stem, e["name"], e["lat"], e["lon"], DEFAULT_EMITTER_MAST_HEIGHT_M if mast is None else mast))
    return found, counts


def compare(terrain, scenario, name, lat, lon, mast_m):
    """Runs the track for one emitter; returns (points checked, flips[list of dict], has_terrain)."""
    has = terrain.has_coverage(lat, lon)
    height = (terrain.height_m(lat, lon) if has else 0.0) + mast_m
    old_mask = old.AzElMask(lat, lon, height, terrain)
    new_mask = new.AzElMask(lat, lon, height, terrain)
    flips, checked = [], 0
    for az in BEARINGS:
        for rng in RANGES_KM:
            tlat, tlon = destination_point_deg(lat, lon, float(az), float(rng))
            for alt in ALTITUDES_M:
                checked += 1
                actual = old.elevation_angle_deg(height, alt, rng * 1000.0)
                req_old = old_mask.required_elevation_deg(az, rng)
                req_new = new_mask.required_elevation_deg(az, rng)
                vis_old, vis_new = actual >= req_old, actual >= req_new
                if vis_old == vis_new:
                    continue
                # Distance from the site to the ridge sample that sets the new requirement (None when only
                # the smooth-earth horizon past the table blocks).
                ridge = terrain_mask.ridge_point(new_mask.table, az, rng * 1000.0)
                ridge_km = haversine_distance_km(lat, lon, ridge[0], ridge[1]) if ridge else None
                # Cause by where the blocking terrain is and what the old engine had at the site (not by the
                # target's range): no ridge, or one past the old 50 km cap -> cap; else a site without
                # DTED -> no-DTED; else the new table simply sampled finer.
                cause = (CAUSE_CAP if ridge is None or ridge_km > 50.0 else CAUSE_NO_DTED if not has else CAUSE_FINE)
                flips.append(dict(scenario=scenario, emitter=name, az=az, rng=rng, alt=alt, vis_old=vis_old,
                                  vis_new=vis_new, req_old=req_old, req_new=req_new, ridge_km=ridge_km, cause=cause,
                                  ridge=ridge, lat=lat, lon=lon, height=height))
    return checked, flips, has


def main():
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "scenarios"
    terrain = TerrainLibrary([ROOT / "terrain_data" / "dted"])
    folder_label = f"`{sys.argv[1]}` (given explicitly)" if len(sys.argv) > 1 else "`scenarios/` (repository default)"
    sites, counts = scenario_emitters(folder)
    scenario_sites = list(sites)
    sites += [("(fixture)", n, la, lo, DEFAULT_EMITTER_MAST_HEIGHT_M) for n, la, lo in FIXTURES]
    rows, all_flips = [], []
    for scenario, name, lat, lon, mast in sites:
        checked, flips, has = compare(terrain, scenario, name, lat, lon, mast)
        rows.append((scenario, name, has, checked, flips))
        all_flips += flips
    suspects = [f for f in all_flips if f["cause"] == CAUSE_FINE and abs(f["req_new"] - f["req_old"]) > 1.0]
    # Direct check of the claim "the old grid could not see this rise", for every suspect: take the old
    # engine's own sample points (every 0.5 km, strictly closer than the target and within its 50 km cap)
    # along the exact bearing (the test bearings are multiples of 2 degrees, so no interpolation), read the
    # terrain there from DTED, and take the highest elevation angle. Two conditions:
    # (a) the angle to the reported ridge point agrees with the new requirement. This is a consistency check
    #     of the table with itself, not an independent terrain reading: ridge_point derives the ridge's height
    #     from the table's own angle, so it shows the reported point is the one that set the requirement;
    # (b) the old maximum, read independently from DTED, sits below the new requirement by at least 80% of
    #     the reported gap.
    problems = []
    for f in suspects:
        direct_old = max(old.elevation_angle_deg(f["height"], terrain.height_m(*destination_point_deg(
            f["lat"], f["lon"], float(f["az"]), k * old.RANGE_STEP_KM)) if terrain.has_coverage(*destination_point_deg(
            f["lat"], f["lon"], float(f["az"]), k * old.RANGE_STEP_KM)) else 0.0, k * old.RANGE_STEP_KM * 1000.0)
            for k in range(1, int(round(min(f["rng"], old.MAX_MASK_RANGE_KM) / old.RANGE_STEP_KM) + 1))
            if k * old.RANGE_STEP_KM < f["rng"] - 1e-9)
        table_ridge = old.elevation_angle_deg(f["height"], f["ridge"][2], haversine_distance_km(
            f["lat"], f["lon"], f["ridge"][0], f["ridge"][1]) * 1000.0)
        f["old_max"], f["table_ridge"] = direct_old, table_ridge
        gap = f["req_new"] - f["req_old"]
        if abs(table_ridge - f["req_new"]) > 0.1 or direct_old > f["req_new"] - 0.8 * gap:
            problems.append(f)
    unexplained = problems
    ratios = [(f["req_new"] - f["old_max"]) / (f["req_new"] - f["req_old"]) for f in suspects]
    if ratios:
        print(f"direct check: old max sat below the new requirement by {min(ratios):.2f}-{max(ratios):.2f} of the reported gap")
    sym = lambda v: "visible" if v else "blocked"  # noqa: E731
    out = ["# E3 regression report: pre-E3 mask vs E3 horizon tables", "",
           "Generated by `tests/e3_regression_report.py` (deterministic). Old = frozen `tests/legacy_azel_mask.py` "
           "(2° bearings, 0.5 km steps, 50 km cap, sea-level shortcut when the site has no DTED). New = E3 "
           "`AzElMask` over a `HorizonTable` (0.5° bearings, DTED-post steps, range to the 20 km-target radio horizon).", "",
           f"Track: {len(BEARINGS)} bearings (every 10°) x ranges {RANGES_KM} km x altitudes {ALTITUDES_M} m MSL "
           f"= {len(BEARINGS) * len(RANGES_KM) * len(ALTITUDES_M)} points per emitter. Antenna height = ground + mast "
           f"(default mast {DEFAULT_EMITTER_MAST_HEIGHT_M} m). Terrain: real DTED.", "",
           f"Scenario folder scanned: {folder_label}. Scenarios found: "
           + (", ".join(f"{k} ({v} emitters)" for k, v in sorted(counts.items())) or "none")
           + ". " + ("No ground emitters were found there, so only the" if not scenario_sites else "Besides those, the")
           + " fixed fixture sites below are checked (south-India DTED patch, one site with no DTED at all, one just "
           "south of the DTED coverage with terrain to its north).", "",
           "Body masks are default-off on every attachment, so none of the flips below come from them.", "",
           "## Summary", "", "| Scenario | Emitter | DTED at site | Points | Flips | " + " | ".join(CAUSES) + " |",
           "|---|---|---|---|---|" + "---|" * len(CAUSES)]
    for scenario, name, has, checked, flips in rows:
        c = Counter(f["cause"] for f in flips)
        out.append(f"| {scenario} | {name} | {'yes' if has else 'no'} | {checked} | {len(flips)} | "
                   + " | ".join(str(c[k]) for k in CAUSES) + " |")
    total = Counter(f["cause"] for f in all_flips)
    out += ["", f"**Total flips: {len(all_flips)}** (" + ", ".join(f"{k}: {total[k]}" for k in CAUSES) + ").",
            f"Flips with the ridge within 50 km, DTED at the site and a required-elevation difference over 1°: {len(suspects)}.",
            f"Each of those was checked directly against the old sample points (see below): confirmed "
            f"{len(suspects) - len(unexplained)}, unexplained {len(unexplained)}.",
            f"Old visible -> new blocked: {sum(1 for f in all_flips if f['vis_old'])}; "
            f"old blocked -> new visible: {sum(1 for f in all_flips if f['vis_new'])}.", "",
           "## Why each cause is expected", "",
           f"- **{CAUSE_CAP}** (rule: the ridge that sets the new requirement is more than 50 km from the site, or "
           "there is none and only the smooth-earth horizon blocks). The old mask stopped sampling terrain at 50 km "
           "and past that only assumed sea-level ground; the E3 table samples real terrain out to the radio horizon "
           "of a 20 km target, so a ridge beyond 50 km now blocks.",
           f"- **{CAUSE_NO_DTED}** (rule: the ridge is within 50 km and the site itself has no DTED). The old engine "
           "skipped terrain on every bearing when the antenna's own site lacked DTED (ruling 6). The new table "
           "always samples along each bearing, so DTED around the site is honoured.",
           f"- **{CAUSE_FINE}** (rule: the ridge is within 50 km and the site has DTED). 0.5° bearings (old 2°) and "
           "steps of one DTED post near the site (old 0.5 km) catch rises the old grid stepped over. These are real "
           "differences caused by resolution, not tuning. For every such flip whose required elevation differs by "
           "more than 1°, the script re-reads DTED at the old engine's own 0.5 km sample points on that bearing and "
           "asserts the old maximum angle sat well below the new requirement, i.e. the rise lay within the "
           "old first 0.5 km step or between two old samples. It also asserts that the angle to the reported ridge "
           "point matches the new requirement; the ridge's height there is derived from the table itself, so that part "
           "only shows the table agrees with itself and is not an independent DTED reading. The Ridge km column gives "
           "the ridge's distance.", "",
           "## Full list of flips", ""]
    if all_flips:
        out += ["| Scenario | Emitter | Bearing | Range km | Alt m | Old -> New | Req old° | Req new° | Ridge km | Cause |",
                "|---|---|---|---|---|---|---|---|---|---|"]
        for f in all_flips:
            out.append(f"| {f['scenario']} | {f['emitter']} | {f['az']} | {f['rng']} | {f['alt']} | "
                       f"{sym(f['vis_old'])} -> {sym(f['vis_new'])} | {f['req_old']:.3f} | {f['req_new']:.3f} | "
                       f"{'-' if f['ridge_km'] is None else format(f['ridge_km'], '.2f')} | {f['cause']} |")
    else:
        out.append("No flips.")
    if unexplained:
        out += ["", "## UNEXPLAINED flips (real differences, script fails)", ""] + [
            f"- {f['emitter']} bearing {f['az']} range {f['rng']} km: req old {f['req_old']:.3f}, req new {f['req_new']:.3f}, "
            f"direct old max {f['old_max']:.3f}, table ridge {f['table_ridge']:.3f}" for f in unexplained]
    path = ROOT / "certification" / "e3_regression_report.md"
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    assert all(f["cause"] in CAUSES for f in all_flips)
    assert not unexplained, f"{len(unexplained)} suspect flips not explained by the old sampling; see the report"
    print(f"E3_REGRESSION_REPORT_OK {len(all_flips)} ({len(suspects)} over 1 deg with the ridge within 50 km, {len(unexplained)} unexplained)")


if __name__ == "__main__":
    main()
