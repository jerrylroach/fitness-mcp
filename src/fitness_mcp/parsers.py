"""Readers for GPX, JSON, CSV and (optionally) FIT activity files.

JSON stream format::

    {"name": "...", "start": "2026-01-05T07:00:00", "interval_s": 5,
     "power": [...], "heart_rate": [...], "speed": [...], "elevation_gain_m": 123}

CSV stream format: leading ``# key: value`` lines (name, start, interval_s), then a
header row with ``power`` and optional ``heart_rate``, ``speed``, ``altitude`` columns.
"""

from __future__ import annotations

import csv
import json
import math
import statistics
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from .models import Activity

SUPPORTED = {".gpx", ".json", ".csv", ".fit"}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (
        math.sin((p2 - p1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * r * math.asin(math.sqrt(a))


def _gain(altitudes: list[float], threshold: float = 1.0) -> float:
    """Cumulative ascent, ignoring changes smaller than `threshold` metres (GPS noise)."""
    if not altitudes:
        return 0.0
    gain, ref = 0.0, altitudes[0]
    for a in altitudes[1:]:
        if a - ref >= threshold:
            gain += a - ref
            ref = a
        elif ref - a >= threshold:
            ref = a
    return gain


def _parse_dt(text: str) -> datetime:
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return dt.replace(tzinfo=None) if dt.tzinfo else dt


def parse_gpx(path: Path) -> Activity:
    root = ET.parse(path).getroot()
    name = path.stem
    for el in root.iter():
        if _local(el.tag) == "name" and el.text:
            name = el.text.strip()
            break
    times, power, hr, ele, pts = [], [], [], [], []
    for pt in root.iter():
        if _local(pt.tag) != "trkpt":
            continue
        pts.append((float(pt.get("lat", 0)), float(pt.get("lon", 0))))
        p = h = None
        for el in pt.iter():
            tag = _local(el.tag)
            if tag == "time" and el.text:
                times.append(_parse_dt(el.text.strip()))
            elif tag == "ele" and el.text:
                ele.append(float(el.text))
            elif tag in ("power", "watts") and el.text:
                p = float(el.text)
            elif tag == "hr" and el.text:
                h = float(el.text)
        power.append(p if p is not None else 0.0)
        if h is not None:
            hr.append(h)
    if len(times) < 2:
        raise ValueError(f"{path.name}: GPX needs at least two timestamped trackpoints")
    deltas = [(b - a).total_seconds() for a, b in zip(times, times[1:], strict=False)]
    interval = statistics.median(deltas)
    dist = sum(_haversine(*a, *b) for a, b in zip(pts, pts[1:], strict=False))
    return Activity(
        id=path.stem,
        name=name,
        start=times[0],
        interval_s=interval,
        power=power,
        heart_rate=hr if len(hr) == len(power) else [],
        distance_m=dist,
        elevation_gain_m=_gain(ele),
        source=path.name,
    )


def parse_json(path: Path) -> Activity:
    d = json.loads(path.read_text())
    return Activity(
        id=path.stem,
        name=d.get("name", path.stem),
        start=_parse_dt(d["start"]),
        interval_s=float(d.get("interval_s", 1)),
        power=[float(x) for x in d["power"]],
        heart_rate=[float(x) for x in d.get("heart_rate", [])],
        speed=[float(x) for x in d.get("speed", [])],
        elevation_gain_m=float(d.get("elevation_gain_m", 0.0)),
        source=path.name,
    )


def parse_csv(path: Path) -> Activity:
    meta: dict[str, str] = {}
    lines = path.read_text().splitlines()
    body = []
    for ln in lines:
        if ln.startswith("#"):
            k, _, v = ln[1:].partition(":")
            meta[k.strip()] = v.strip()
        elif ln.strip():
            body.append(ln)
    rows = list(csv.DictReader(body))
    if not rows or "power" not in rows[0]:
        raise ValueError(f"{path.name}: CSV needs a 'power' column")
    cols = rows[0].keys()
    alt = [float(r["altitude"]) for r in rows] if "altitude" in cols else []
    return Activity(
        id=path.stem,
        name=meta.get("name", path.stem),
        start=_parse_dt(meta["start"]),
        interval_s=float(meta.get("interval_s", 1)),
        power=[float(r["power"]) for r in rows],
        heart_rate=[float(r["heart_rate"]) for r in rows] if "heart_rate" in cols else [],
        speed=[float(r["speed"]) for r in rows] if "speed" in cols else [],
        elevation_gain_m=_gain(alt),
        source=path.name,
    )


def parse_fit(path: Path) -> Activity:
    try:
        from fitparse import FitFile
    except ImportError as exc:  # pragma: no cover - depends on optional extra
        raise ImportError("FIT support needs: pip install 'fitness-mcp[fit]'") from exc
    times, power, hr, speed, alt = [], [], [], [], []
    for rec in FitFile(str(path)).get_messages("record"):
        v = rec.get_values()
        if v.get("timestamp") is None:
            continue
        times.append(v["timestamp"])
        power.append(float(v.get("power") or 0))
        hr.append(float(v.get("heart_rate") or 0))
        speed.append(float(v.get("speed") or v.get("enhanced_speed") or 0))
        alt.append(float(v.get("altitude") or v.get("enhanced_altitude") or 0))
    if len(times) < 2:
        raise ValueError(f"{path.name}: no record messages")
    interval = statistics.median(
        (b - a).total_seconds() for a, b in zip(times, times[1:], strict=False)
    )
    return Activity(
        id=path.stem,
        name=path.stem,
        start=times[0],
        interval_s=interval,
        power=power,
        heart_rate=hr if any(hr) else [],
        speed=speed if any(speed) else [],
        elevation_gain_m=_gain(alt),
        source=path.name,
    )


_PARSERS = {".gpx": parse_gpx, ".json": parse_json, ".csv": parse_csv, ".fit": parse_fit}


def parse_activity(path: str | Path) -> Activity:
    path = Path(path)
    try:
        return _PARSERS[path.suffix.lower()](path)
    except KeyError:
        raise ValueError(f"unsupported file type: {path.suffix}") from None
