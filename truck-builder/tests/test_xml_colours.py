import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from truck_builder import truck_xml  # noqa: E402

LINE = '<Flare _template="HeadLight" Color="g(245; 225; 200) x 1.3" Size="0.4" Pos="(2.47; 1.17; 0.89)" />'


def test_a_colour_is_never_moved_as_a_position():
    out = truck_xml.move(LINE, "HeadLight", lambda x, y, z: (9.0, 9.0, 9.0))
    assert 'Color="g(245; 225; 200) x 1.3"' in out and 'Pos="(9; 9; 9)"' in out
