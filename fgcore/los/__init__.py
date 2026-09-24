"""Line-of-sight engine (architecture.md's "Stage 1d"): Az-El horizon
masks for ground/static/marine/ship emitters, plain lat/lon/height
elevation lookups shared by that and the straight-line terrain-profile
check used for airborne-to-airborne pairs. Deliberately Python-only, no
Qt/GUI dependency, so it can be reasoned about and tested on its own -
MainWindow is the only caller.
"""
