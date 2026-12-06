from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(slots=True)
class Activity:
    """One ride. Streams are parallel lists sampled every `interval_s` seconds."""

    id: str
    name: str
    start: datetime
    interval_s: float
    power: list[float] = field(default_factory=list)  # watts
    heart_rate: list[float] = field(default_factory=list)  # bpm, may be empty
    distance_m: float | None = None  # explicit total (e.g. from GPS); else derived
    elevation_gain_m: float = 0.0
    speed: list[float] = field(default_factory=list)  # m/s, may be empty
    source: str = ""

    @property
    def duration_s(self) -> float:
        return len(self.power) * self.interval_s

    @property
    def date(self):
        return self.start.date()
