import math
from datetime import date, timedelta

import pytest

from fitness_mcp.metrics import (
    best_effort,
    intensity_factor,
    normalized_power,
    training_load,
    training_stress_score,
)


def test_constant_power_np_equals_power():
    assert normalized_power([200.0] * 3600, 1) == pytest.approx(200.0)


def test_one_hour_at_ftp_is_100_tss():
    np_ = normalized_power([250.0] * 3600, 1)
    assert intensity_factor(np_, 250) == pytest.approx(1.0)
    assert training_stress_score(3600, np_, 250) == pytest.approx(100.0)


def test_tss_scales_with_intensity_squared():
    # 1 h at 75% FTP -> IF 0.75 -> TSS 56.25
    assert training_stress_score(3600, 150, 200) == pytest.approx(56.25)


def test_np_exceeds_average_for_variable_effort():
    # 30 s blocks alternating 100 W / 300 W, avg 200 W. With a 30 s window of 1 Hz
    # samples, windows straddle blocks, so NP lies strictly between avg and 300.
    power = ([100.0] * 30 + [300.0] * 30) * 30
    np_ = normalized_power(power, 1)
    assert 200 < np_ < 300


def test_np_known_value_two_level_signal():
    # Aligned 30 s windows would give mean(100^4, 300^4)^(1/4) = 253.04
    expected = ((100**4 + 300**4) / 2) ** 0.25
    assert expected == pytest.approx(253.04, abs=0.01)
    # Sampling at 30 s intervals makes the window a single sample, so NP is exactly that.
    assert normalized_power([100.0, 300.0] * 20, 30) == pytest.approx(expected)


def test_np_respects_sample_interval():
    # 5 s sampling -> 6-sample window; constant signal is invariant to interval
    assert normalized_power([180.0] * 720, 5) == pytest.approx(180.0)


def test_short_ride_falls_back_to_average():
    assert normalized_power([100.0, 200.0], 1) == pytest.approx(150.0)


def test_empty_power():
    assert normalized_power([], 1) == 0.0


def test_best_effort():
    power = [100.0] * 100 + [400.0] * 60 + [100.0] * 100
    assert best_effort(power, 1, 60) == pytest.approx(400.0)
    assert best_effort(power, 1, 1000) == 0.0


def test_ftp_must_be_positive():
    with pytest.raises(ValueError):
        intensity_factor(200, 0)


def test_single_day_impulse_response():
    d = date(2026, 1, 1)
    s = training_load({d: 100.0}, end=d + timedelta(days=1))
    assert s[0].ctl == pytest.approx(100 * (1 - math.exp(-1 / 42)))
    assert s[0].atl == pytest.approx(100 * (1 - math.exp(-1 / 7)))
    assert s[0].tsb == 0.0  # form uses the previous day's state
    assert s[1].tsb == pytest.approx(s[0].ctl - s[0].atl)
    assert s[1].tsb < 0  # fatigue outweighs fitness right after a hard day


def test_steady_state_converges_to_daily_tss():
    d0 = date(2026, 1, 1)
    daily = {d0 + timedelta(days=i): 80.0 for i in range(400)}
    last = training_load(daily)[-1]
    assert last.ctl == pytest.approx(80.0, abs=0.1)
    assert last.atl == pytest.approx(80.0, abs=1e-6)
    assert last.tsb == pytest.approx(0.0, abs=0.1)


def test_rest_days_decay_and_form_turns_positive():
    d0 = date(2026, 1, 1)
    daily = {d0 + timedelta(days=i): 100.0 for i in range(60)}
    s = training_load(daily, end=d0 + timedelta(days=80))
    assert s[-1].tss == 0
    assert s[-1].tsb > 0
    assert s[-1].atl < s[59].atl


def test_window_does_not_reset_model():
    d0 = date(2026, 1, 1)
    daily = {d0 + timedelta(days=i): 100.0 for i in range(30)}
    full = training_load(daily)
    windowed = training_load(daily, start=d0 + timedelta(days=20))
    assert windowed[0].ctl == pytest.approx(full[20].ctl)


def test_empty_load():
    assert training_load({}) == []
