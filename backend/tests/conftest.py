"""Make the backend's flat app modules importable for pytest from repo root or /backend."""

import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
