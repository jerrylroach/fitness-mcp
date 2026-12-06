"""Transport-independent analysis API. The MCP tools and the CLI are thin wrappers over this."""

from __future__ import annotations

import os
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from .metrics import LoadDay, best_effort, power_stats, training_load
from .models import Activity
from .parsers import SUPPORTED, parse_activity

DEFAULT_FTP = 250.0


def default_data_dir() -> Path:
    env = os.environ.get("FITNESS_MCP_DATA")
    if env:
        return Path(env)
    repo = Path(__file__).resolve().parents[2] / "data" / "samples"
    return repo


def default_ftp() -> float:
    return float(os.environ.get("FITNESS_MCP_FTP", DEFAULT_FTP))


@lru_cache(maxsize=8)
def _load(data_dir: str, mtime_key: tuple) -> tuple[Activity, ...]:
    acts = []
    for f in sorted(Path(data_dir).iterdir()):
        if f.suffix.lower() in SUPPORTED:
            acts.append(parse_activity(f))
    return tuple(sorted(acts, key=lambda a: a.start))


def load_activities(data_dir: str | Path | None = None) -> list[Activity]:
    d = Path(data_dir) if data_dir else default_data_dir()
    if not d.is_dir():
        raise FileNotFoundError(f"data directory not found: {d}")
    key = tuple((f.name, f.stat().st_mtime_ns) for f in sorted(d.iterdir()))
    return list(_load(str(d), key))


def _get(acts: list[Activity], activity_id: str) -> Activity:
    for a in acts:
        if a.id == activity_id:
            return a
    raise KeyError(f"unknown activity id: {activity_id!r}")


def _row(a: Activity, ftp: float) -> dict:
    s = power_stats(a, ftp)
    return {
        "id": a.id,
        "name": a.name,
        "date": a.date.isoformat(),
        "duration_min": round(s.duration_s / 60, 1),
        "avg_power_w": round(s.avg_power),
        "np_w": round(s.normalized_power),
        "if": round(s.intensity_factor, 2),
        "tss": round(s.tss, 1),
    }


def list_activities(
    data_dir=None, ftp: float | None = None, since: str | None = None, limit: int = 50
) -> list[dict]:
    ftp = ftp or default_ftp()
    acts = load_activities(data_dir)
    if since:
        cut = date.fromisoformat(since)
        acts = [a for a in acts if a.date >= cut]
    return [_row(a, ftp) for a in acts[-limit:]]


def activity_summary(activity_id: str, data_dir=None, ftp: float | None = None) -> dict:
    ftp = ftp or default_ftp()
    a = _get(load_activities(data_dir), activity_id)
    s = power_stats(a, ftp)
    out = _row(a, ftp) | {
        "ftp_w": ftp,
        "max_power_w": round(s.max_power),
        "variability_index": round(s.variability_index, 2),
        "best_5min_w": round(best_effort(a.power, a.interval_s, 300)),
        "best_20min_w": round(best_effort(a.power, a.interval_s, 1200)),
        "elevation_gain_m": round(a.elevation_gain_m),
        "source": a.source,
    }
    if a.distance_m:
        out["distance_km"] = round(a.distance_m / 1000, 1)
    if a.heart_rate:
        out["avg_hr_bpm"] = round(sum(a.heart_rate) / len(a.heart_rate))
        out["max_hr_bpm"] = round(max(a.heart_rate))
    return out


def daily_tss(acts: list[Activity], ftp: float) -> dict[date, float]:
    out: dict[date, float] = {}
    for a in acts:
        out[a.date] = out.get(a.date, 0.0) + power_stats(a, ftp).tss
    return out


def load_series(data_dir=None, ftp: float | None = None, days: int | None = None) -> list[LoadDay]:
    ftp = ftp or default_ftp()
    daily = daily_tss(load_activities(data_dir), ftp)
    series = training_load(daily)
    return series[-days:] if days else series


def training_load_report(data_dir=None, ftp: float | None = None, days: int = 28) -> dict:
    series = load_series(data_dir, ftp, days)
    if not series:
        return {"days": [], "current": None}
    last = series[-1]
    state = "fresh" if last.tsb > 5 else "fatigued" if last.tsb < -20 else "neutral"
    return {
        "current": {
            "date": last.day.isoformat(),
            "ctl": round(last.ctl, 1),
            "atl": round(last.atl, 1),
            "tsb": round(last.tsb, 1),
            "state": state,
        },
        "days": [
            {
                "date": d.day.isoformat(),
                "tss": round(d.tss, 1),
                "ctl": round(d.ctl, 1),
                "atl": round(d.atl, 1),
                "tsb": round(d.tsb, 1),
            }
            for d in series
        ],
    }


def compare_activities(id_a: str, id_b: str, data_dir=None, ftp: float | None = None) -> dict:
    ftp = ftp or default_ftp()
    a = activity_summary(id_a, data_dir, ftp)
    b = activity_summary(id_b, data_dir, ftp)
    keys = [
        "duration_min",
        "avg_power_w",
        "np_w",
        "if",
        "tss",
        "variability_index",
        "best_5min_w",
        "best_20min_w",
        "elevation_gain_m",
    ]
    return {
        "a": a,
        "b": b,
        "delta_b_minus_a": {k: round(b[k] - a[k], 2) for k in keys},
    }


def weekly_report(week_start: str | None = None, data_dir=None, ftp: float | None = None) -> dict:
    """Report for the ISO week (Mon-Sun) containing `week_start` (default: latest ride's week)."""
    ftp = ftp or default_ftp()
    acts = load_activities(data_dir)
    if not acts:
        raise ValueError("no activities found")
    ref = date.fromisoformat(week_start) if week_start else acts[-1].date
    monday = ref - timedelta(days=ref.weekday())
    sunday = monday + timedelta(days=6)
    week = [a for a in acts if monday <= a.date <= sunday]
    rows = [_row(a, ftp) for a in week]
    series = {d.day: d for d in training_load(daily_tss(acts, ftp), monday, sunday)}
    end = series.get(sunday) or (series[max(series)] if series else None)
    prev = date.fromordinal(monday.toordinal() - 7)
    prev_tss = sum(power_stats(a, ftp).tss for a in acts if prev <= a.date < monday)
    total = sum(r["tss"] for r in rows)
    return {
        "week": f"{monday.isoformat()} to {sunday.isoformat()}",
        "rides": len(rows),
        "hours": round(sum(r["duration_min"] for r in rows) / 60, 1),
        "total_tss": round(total, 1),
        "prev_week_tss": round(prev_tss, 1),
        "tss_change_pct": round((total - prev_tss) / prev_tss * 100, 1) if prev_tss else None,
        "hardest_ride": max(rows, key=lambda r: r["tss"]) if rows else None,
        "end_of_week": None
        if end is None
        else {"ctl": round(end.ctl, 1), "atl": round(end.atl, 1), "tsb": round(end.tsb, 1)},
        "activities": rows,
    }
