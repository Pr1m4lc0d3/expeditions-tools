"""Where the libraries this package borrows live."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("EXPEDITIONS_ROOT", r"F:\Expeditions"))


def setup() -> None:
    """Put the Toolkit and the Vehicle Importer on the path, the importer first: both hold a
    vehicle_ui.py, and the importer's is the one trucks use."""
    for folder in (ROOT / "Toolkit", ROOT / "VehicleImporter"):
        if str(folder) in sys.path:
            sys.path.remove(str(folder))
        sys.path.insert(0, str(folder))
