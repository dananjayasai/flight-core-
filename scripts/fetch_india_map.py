"""One-time offline tool: downloads a real satellite image covering India
and saves it as the app's default map background.

Not run automatically, and NOT part of the running app's own network
usage - fgcore/gui/main_window.py only ever reads the resulting local file
(fgcore/data/india_map.jpg) off disk, so the app itself stays fully
offline at runtime. This script is the one place that needs internet, and
only when you choose to (re-)run it yourself.

Uses Esri's public World Imagery map service (server.arcgisonline.com) -
free, no API key, no account needed. Fetches a single static image for
India's bounding box via ArcGIS REST's documented "export" operation
(stdlib urllib only, no new dependency).

Usage:
    python scripts/fetch_india_map.py
"""

import sys
import urllib.error
import urllib.request
from pathlib import Path

# Matches fgcore/gui/widgets/map_view.py's _NEUTRAL_BOUNDS (India's four
# ICAO regions - VA/VE/VI/VO - with a small margin).
BOUNDS = {"min_lat": 6.0, "max_lat": 37.5, "min_lon": 67.5, "max_lon": 98.0}

IMAGE_WIDTH = 2048
IMAGE_HEIGHT = 2048

EXPORT_URL = (
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/export"
    "?bbox={min_lon},{min_lat},{max_lon},{max_lat}"
    "&bboxSR=4326&imageSR=4326"
    "&size={width},{height}"
    "&format=jpg&f=image"
)

OUT_PATH = Path(__file__).resolve().parent.parent / "fgcore" / "data" / "india_map.jpg"


def main() -> int:
    url = EXPORT_URL.format(
        min_lon=BOUNDS["min_lon"],
        min_lat=BOUNDS["min_lat"],
        max_lon=BOUNDS["max_lon"],
        max_lat=BOUNDS["max_lat"],
        width=IMAGE_WIDTH,
        height=IMAGE_HEIGHT,
    )
    print(f"Fetching India satellite imagery from Esri World Imagery...\n{url}")
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read()
    except urllib.error.URLError as exc:
        print(f"Download failed: {exc}\nCheck your internet connection and try again.")
        return 1

    if len(data) < 5000:
        print("Downloaded file is suspiciously small - the service may have returned an error page, not an image.")
        return 1

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_bytes(data)
    print(f"Saved {len(data) / 1024:.0f} KB to {OUT_PATH}")
    print("Restart the app - it will auto-load this as the default map background.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
