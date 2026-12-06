import json
from datetime import datetime

import pytest

from fitness_mcp.parsers import parse_activity


def test_json_roundtrip(tmp_path):
    f = tmp_path / "a.json"
    f.write_text(
        json.dumps(
            {
                "name": "X",
                "start": "2026-02-01T07:00:00",
                "interval_s": 5,
                "power": [100, 200],
                "heart_rate": [120, 130],
            }
        )
    )
    a = parse_activity(f)
    assert a.start == datetime(2026, 2, 1, 7)
    assert a.power == [100, 200] and a.interval_s == 5 and a.duration_s == 10


def test_csv_with_header_comments(tmp_path):
    f = tmp_path / "a.csv"
    f.write_text(
        "# name: C\n# start: 2026-02-01T07:00:00\n# interval_s: 1\n"
        "power,heart_rate,altitude\n100,120,10\n150,125,13\n140,126,12\n"
    )
    a = parse_activity(f)
    assert a.name == "C" and a.power == [100, 150, 140]
    assert a.elevation_gain_m == pytest.approx(3.0)


def test_csv_missing_power_column(tmp_path):
    f = tmp_path / "a.csv"
    f.write_text("# start: 2026-02-01T07:00:00\nhr\n1\n")
    with pytest.raises(ValueError, match="power"):
        parse_activity(f)


GPX = """<?xml version="1.0"?>
<gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1"><trk><name>G</name><trkseg>
<trkpt lat="30.0" lon="-97.0"><ele>100</ele><time>2026-02-01T07:00:00Z</time>
<extensions><power>200</power><hr>130</hr></extensions></trkpt>
<trkpt lat="30.001" lon="-97.0"><ele>105</ele><time>2026-02-01T07:00:05Z</time>
<extensions><power>220</power><hr>132</hr></extensions></trkpt>
<trkpt lat="30.002" lon="-97.0"><ele>103</ele><time>2026-02-01T07:00:10Z</time>
<extensions><power>240</power><hr>134</hr></extensions></trkpt>
</trkseg></trk></gpx>"""


def test_gpx(tmp_path):
    f = tmp_path / "g.gpx"
    f.write_text(GPX)
    a = parse_activity(f)
    assert a.name == "G" and a.interval_s == 5
    assert a.power == [200, 220, 240] and a.heart_rate == [130, 132, 134]
    assert a.distance_m == pytest.approx(222, abs=2)  # 0.002 deg latitude
    assert a.elevation_gain_m == pytest.approx(5.0)


def test_unsupported_extension(tmp_path):
    with pytest.raises(ValueError):
        parse_activity(tmp_path / "x.tcx")


def test_bundled_samples_cover_all_formats(samples):
    kinds = {p.suffix for p in samples.iterdir()}
    assert {".gpx", ".json", ".csv"} <= kinds
    for p in samples.iterdir():
        assert len(parse_activity(p).power) > 100
