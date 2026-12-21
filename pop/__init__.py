"""Personal Offline Planner desktop runtime."""

import sys

TARGET = "1.0.0"
VERSION = TARGET if getattr(sys, "pop_release", False) else TARGET + "-dev"
