import asyncio
from datetime import date

import pytest

from fitness_mcp import service, synth


@pytest.fixture(autouse=True)
def _env(monkeypatch, samples):
    monkeypatch.setenv("FITNESS_MCP_DATA", str(samples))
    monkeypatch.setenv("FITNESS_MCP_FTP", "250")


def test_list_and_summary():
    rows = service.list_activities(limit=1000)
    assert len(rows) >= 40
    s = service.activity_summary(rows[0]["id"])
    assert s["np_w"] >= s["avg_power_w"]
    assert 0 < s["if"] < 1.5
    assert s["best_20min_w"] <= s["max_power_w"]


def test_since_filter():
    rows = service.list_activities(since="2026-03-01", limit=1000)
    assert rows and all(r["date"] >= "2026-03-01" for r in rows)


def test_unknown_activity():
    with pytest.raises(KeyError):
        service.activity_summary("nope")


def test_compare_deltas():
    ids = [r["id"] for r in service.list_activities(limit=1000)]
    c = service.compare_activities(ids[0], ids[1])
    assert c["delta_b_minus_a"]["tss"] == pytest.approx(c["b"]["tss"] - c["a"]["tss"], abs=0.05)


def test_training_load_report():
    r = service.training_load_report(days=14)
    assert len(r["days"]) == 14
    assert r["current"]["state"] in {"fresh", "neutral", "fatigued"}


def test_weekly_report_totals_match_activities():
    r = service.weekly_report("2026-02-10")
    assert r["week"] == "2026-02-09 to 2026-02-15"
    assert r["total_tss"] == pytest.approx(sum(a["tss"] for a in r["activities"]), abs=0.5)
    assert r["rides"] == len(r["activities"])


def test_ftp_changes_tss():
    low = service.list_activities(ftp=200, limit=1)[0]["tss"]
    high = service.list_activities(ftp=300, limit=1)[0]["tss"]
    assert low > high


def test_generator_is_deterministic(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    fa, fb = synth.generate(a, seed=7), synth.generate(b, seed=7)
    assert [p.name for p in fa] == [p.name for p in fb]
    assert all(x.read_text() == y.read_text() for x, y in zip(fa, fb, strict=True))
    assert date.fromisoformat(fa[0].stem.removeprefix("ride-"))


def test_mcp_tools_registered_and_callable():
    from mcp import Client

    from fitness_mcp.server import mcp

    async def go():
        async with Client(mcp) as c:
            names = {t.name for t in (await c.list_tools()).tools}
            res = await c.call_tool("training_load", {"days": 7})
            return names, res

    names, res = asyncio.run(go())
    assert names == {
        "list_activities",
        "activity_summary",
        "training_load",
        "compare_activities",
        "weekly_report",
    }
    assert not res.is_error
