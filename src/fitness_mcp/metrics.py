"""Power metrics and the fitness/fatigue/form (CTL/ATL/TSB) model.

Formulas follow the published Coggan/TrainingPeaks definitions:

* NP  = (mean(rolling_30s_mean(P) ** 4)) ** 0.25
* IF  = NP / FTP
* TSS = duration_s * NP * IF / (FTP * 3600) * 100
* CTL/ATL are exponentially weighted averages of daily TSS (tau 42 / 7 days)
* TSB (form) for a day = CTL - ATL at the end of the *previous* day
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from .models import Activity

CTL_DAYS = 42
ATL_DAYS = 7
NP_WINDOW_S = 30


def normalized_power(power: Sequence[float], interval_s: float = 1.0) -> float:
    """Normalized power. The 30 s rolling window is `round(30/interval_s)` samples.

    Only full windows contribute. Rides shorter than one window fall back to average power.
    """
    if not power:
        return 0.0
    win = max(1, round(NP_WINDOW_S / interval_s))
    if len(power) < win:
        return sum(power) / len(power)
    running = sum(power[:win])
    total = (running / win) ** 4
    count = 1
    for i in range(win, len(power)):
        running += power[i] - power[i - win]
        total += (running / win) ** 4
        count += 1
    return (total / count) ** 0.25


def intensity_factor(np_watts: float, ftp: float) -> float:
    if ftp <= 0:
        raise ValueError("ftp must be positive")
    return np_watts / ftp


def training_stress_score(duration_s: float, np_watts: float, ftp: float) -> float:
    if_ = intensity_factor(np_watts, ftp)
    return duration_s * np_watts * if_ / (ftp * 3600) * 100


def variability_index(np_watts: float, avg_watts: float) -> float:
    return np_watts / avg_watts if avg_watts else 0.0


@dataclass(frozen=True, slots=True)
class PowerStats:
    duration_s: float
    avg_power: float
    normalized_power: float
    intensity_factor: float
    tss: float
    variability_index: float
    max_power: float


def power_stats(activity: Activity, ftp: float) -> PowerStats:
    p = activity.power
    avg = sum(p) / len(p) if p else 0.0
    np_ = normalized_power(p, activity.interval_s)
    return PowerStats(
        duration_s=activity.duration_s,
        avg_power=avg,
        normalized_power=np_,
        intensity_factor=intensity_factor(np_, ftp),
        tss=training_stress_score(activity.duration_s, np_, ftp),
        variability_index=variability_index(np_, avg),
        max_power=max(p) if p else 0.0,
    )


def best_effort(power: Sequence[float], interval_s: float, seconds: int) -> float:
    """Best average power over any window of `seconds`."""
    win = max(1, round(seconds / interval_s))
    if len(power) < win:
        return 0.0
    running = sum(power[:win])
    best = running
    for i in range(win, len(power)):
        running += power[i] - power[i - win]
        best = max(best, running)
    return best / win


@dataclass(frozen=True, slots=True)
class LoadDay:
    day: date
    tss: float
    ctl: float
    atl: float
    tsb: float


def training_load(
    daily_tss: dict[date, float],
    start: date | None = None,
    end: date | None = None,
    ctl_days: int = CTL_DAYS,
    atl_days: int = ATL_DAYS,
) -> list[LoadDay]:
    """CTL/ATL/TSB for every calendar day from `start` to `end` (rest days count as 0 TSS).

    The model is seeded at zero on the first day of data, so values for the first
    ~6 weeks are an underestimate of true fitness.
    """
    if not daily_tss:
        return []
    first = min(daily_tss)
    start = start or first
    end = end or max(daily_tss)
    # always integrate from the first data point so a window never resets the model
    day = min(first, start)
    k_ctl = 1 - math.exp(-1 / ctl_days)
    k_atl = 1 - math.exp(-1 / atl_days)
    ctl = atl = 0.0
    out: list[LoadDay] = []
    while day <= end:
        tss = daily_tss.get(day, 0.0)
        tsb = ctl - atl  # form going into the day
        ctl += (tss - ctl) * k_ctl
        atl += (tss - atl) * k_atl
        if day >= start:
            out.append(LoadDay(day, tss, ctl, atl, tsb))
        day += timedelta(days=1)
    return out
