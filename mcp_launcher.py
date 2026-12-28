"""Launcher that loads the forked freefall-mcp before the installed package."""
import os
import sys

# Insert this fork's src/ so it shadows the installed freefall package
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from freefall.cli import main
sys.argv = ["freefall-brain", "mcp"]
main()
