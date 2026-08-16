"""Wrapper entrypoint to support standard HackerRank layout."""
import os
import sys

# Ensure repository root is on sys.path so src imports resolve correctly
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.main import main

if __name__ == "__main__":
    sys.exit(main())
