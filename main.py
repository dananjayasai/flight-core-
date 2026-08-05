"""Entry point: launches FlightCore.

See README.md for how to launch FlightGear itself so this app has
something to connect to.
"""

import sys

from fgcore.gui.app import main

if __name__ == "__main__":
    sys.exit(main())
