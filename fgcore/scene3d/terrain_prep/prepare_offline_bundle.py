"""Prepares everything needed to set up the terrain-tile toolchain (see
README.md in this folder) on a machine with no internet access: the
Python 3.12 installer itself, plus every wheel `pip install` would
otherwise fetch from the internet - all saved into one folder that can
be copied to the offline machine and installed from with `pip install
--no-index --find-links=<folder>`.

Run this with the SAME .venv-terrain312 environment the rest of this
folder's tooling uses (it just needs `pip` itself, nothing else) - see
README.md for how that environment is set up in the first place.
"""

import argparse
import os
import subprocess
import sys
import urllib.request

PYTHON_VERSION = "3.12.10"
PYTHON_INSTALLER_URL = f"https://www.python.org/ftp/python/{PYTHON_VERSION}/python-{PYTHON_VERSION}-amd64.exe"
REQUIRED_PACKAGES = ["rasterio", "quantized-mesh-encoder", "numpy"]


def download_python_installer(out_dir: str) -> None:
    dest = os.path.join(out_dir, os.path.basename(PYTHON_INSTALLER_URL))
    print(f"Downloading Python {PYTHON_VERSION} installer...")
    urllib.request.urlretrieve(PYTHON_INSTALLER_URL, dest)
    print(f"  -> {dest}")


def download_wheels(out_dir: str) -> None:
    print(f"Downloading wheels for: {', '.join(REQUIRED_PACKAGES)}")
    subprocess.run(
        [
            sys.executable, "-m", "pip", "download",
            *REQUIRED_PACKAGES,
            "--dest", out_dir,
            "--platform", "win_amd64",
            "--python-version", "312",
            "--implementation", "cp",
            "--abi", "cp312",
            "--only-binary=:all:",
        ],
        check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, help="Output folder for the offline bundle")
    args = parser.parse_args()

    os.makedirs(args.out, exist_ok=True)
    download_python_installer(args.out)
    download_wheels(args.out)
    print(f"\nDone. Copy the whole '{args.out}' folder to the offline machine - see this folder's README.md for install steps.")


if __name__ == "__main__":
    main()
