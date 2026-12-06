"""Seeded generator for the bundled SYNTHETIC sample rides. No real data is used."""

from __future__ import annotations

import json
import math
import random
from datetime import date, datetime, timedelta
from pathlib import Path

from .parsers import _gain

FTP = 250
INTERVAL_S = 5
SEED = 20260101
START_DAY = date(2026, 1, 5)
WEEKS = 12

# (name, kind, minutes, target fraction of FTP, variability)
_TEMPLATES = {
    "recovery": ("Recovery Spin", 45, 0.50, 0.05),
    "endurance": ("Endurance Ride", 105, 0.65, 0.12),
    "tempo": ("Tempo Session", 75, 0.78, 0.15),
    "sweetspot": ("Sweet Spot Intervals", 70, 0.80, 0.0),
    "vo2": ("VO2 Intervals", 60, 0.70, 0.0),
    "race": ("Group Ride", 90, 0.80, 0.30),
}
# weekday -> kinds (Mon=0); None = rest
_WEEK = {
    0: None,
    1: "sweetspot",
    2: "endurance",
    3: "vo2",
    4: "recovery",
    5: "race",
    6: "endurance",
}


def _power_stream(kind: str, minutes: int, frac: float, var: float, rng: random.Random):
    n = minutes * 60 // INTERVAL_S
    out = []
    for i in range(n):
        t = i * INTERVAL_S
        base = frac * FTP
        if kind == "sweetspot":
            blk = (t // 60) % 20  # 3 x ~12min blocks with recoveries
            base = 0.90 * FTP if 10 <= (t // 60) < 58 and blk < 12 else 0.55 * FTP
        elif kind == "vo2":
            cyc = t % 480  # 3 min on / 5 min off, after warm-up
            base = 1.15 * FTP if t > 900 and cyc < 180 else 0.55 * FTP
        else:
            base *= 1 + var * math.sin(t / rng.uniform(40, 90)) + rng.gauss(0, var / 2)
        noise = rng.gauss(0, 0.04 * FTP)
        out.append(max(0.0, round(base + noise)))
    return out


def _hr_stream(power, rng):
    hr, cur = [], 100.0
    for p in power:
        target = 95 + 0.38 * p
        cur += (target - cur) * 0.08 + rng.gauss(0, 0.6)
        hr.append(round(cur))
    return hr


def _elevation(n: int, rng: random.Random) -> list[float]:
    ele, out = 150.0, []
    for i in range(n):
        ele += 0.4 * math.sin(i / 40) + rng.gauss(0, 0.15)
        out.append(round(ele, 1))
    return out


def _gpx(path: Path, name: str, start: datetime, power, hr, eles, rng):
    lat, lon = 30.2672, -97.7431
    heading = rng.uniform(0, 6.28)
    pts = []
    for i, (p, h, ele) in enumerate(zip(power, hr, eles, strict=True)):
        speed = max(1.0, 2.0 + 0.045 * p)  # crude m/s
        heading += rng.gauss(0, 0.05)
        lat += speed * INTERVAL_S * math.cos(heading) / 111_000
        lon += speed * INTERVAL_S * math.sin(heading) / 96_000
        t = (start + timedelta(seconds=i * INTERVAL_S)).isoformat() + "Z"
        pts.append(
            f'<trkpt lat="{lat:.6f}" lon="{lon:.6f}"><ele>{ele:.1f}</ele><time>{t}</time>'
            f"<extensions><power>{p:.0f}</power><hr>{h}</hr></extensions></trkpt>"
        )
    path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="fitness-mcp-synth" '
        'xmlns="http://www.topografix.com/GPX/1/1"><trk><name>'
        f"{name}</name><trkseg>\n" + "\n".join(pts) + "\n</trkseg></trk></gpx>\n"
    )


def generate(out_dir: str | Path, seed: int = SEED) -> list[Path]:
    """Write ~10 weeks of rides as GPX/JSON/CSV into `out_dir`. Deterministic for a seed."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    written: list[Path] = []
    for old in out.glob("ride-*"):
        old.unlink()
    for w in range(WEEKS):
        for dow in range(7):
            day = START_DAY + timedelta(days=7 * w + dow)
            kind = _WEEK[dow]
            if w % 4 == 3 and dow in (3, 5):  # recovery week: drop hard days
                kind = None
            if kind is None or rng.random() < 0.08:  # occasional skipped ride
                continue
            label, minutes, frac, var = _TEMPLATES[kind]
            minutes = int(minutes * rng.uniform(0.9, 1.1))
            start = datetime.combine(day, datetime.min.time()) + timedelta(hours=7)
            power = _power_stream(kind, minutes, frac * (1 + 0.004 * w), var, rng)
            hr = _hr_stream(power, rng)
            stem = f"ride-{day.isoformat()}"
            name = f"{label} {day.isoformat()}"
            fmt = ("json", "csv", "gpx")[(w * 7 + dow) % 3]
            path = out / f"{stem}.{fmt}"
            eles = _elevation(len(power), rng)
            gain = round(_gain(eles))
            if fmt == "json":
                path.write_text(
                    json.dumps(
                        {
                            "name": name,
                            "start": start.isoformat(),
                            "interval_s": INTERVAL_S,
                            "power": power,
                            "heart_rate": hr,
                            "elevation_gain_m": gain,
                        },
                        separators=(",", ":"),
                    )
                )
            elif fmt == "csv":
                lines = [
                    f"# name: {name}",
                    f"# start: {start.isoformat()}",
                    f"# interval_s: {INTERVAL_S}",
                    "power,heart_rate,altitude",
                ]
                lines += [f"{p:.0f},{h},{e}" for p, h, e in zip(power, hr, eles, strict=True)]
                path.write_text("\n".join(lines) + "\n")
            else:
                _gpx(path, name, start, power, hr, eles, rng)
            written.append(path)
    return written


if __name__ == "__main__":  # pragma: no cover
    import sys

    target = sys.argv[1] if len(sys.argv) > 1 else "data/samples"
    print(f"wrote {len(generate(target))} rides to {target}")
