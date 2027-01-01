"""Coins and mushrooms per lap in the submission: a misread coin counter and a pause must not change them."""

import importlib
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parents[1] / "vision-runtime" / "livetrial"


@pytest.fixture()
def module(monkeypatch):
    monkeypatch.syspath_prepend(str(ENGINE))
    return lambda name: importlib.import_module(f"livetrial.{name}")


def _race(module, monkeypatch, reads):
    """The engine's own racing step on (wall ms, coins shown) pairs; everything else on screen reads as nothing."""
    engine = module("engine")
    an = engine.Analyzer.__new__(engine.Analyzer)
    shown = {}
    monkeypatch.setattr(engine.hudcounters, "read_coins", lambda frame, is_rgb=False: shown["coins"])
    monkeypatch.setattr(engine.hudcounters, "read_lap", lambda frame, is_rgb=False: 1)
    monkeypatch.setattr(engine.hudtimes, "clock_is_lap_time", lambda frame, is_rgb=False: True)
    monkeypatch.setattr(engine.hudtimes, "read_clock_time", lambda frame, is_rgb=False: None)
    monkeypatch.setattr(engine.hudtimes, "read_delta", lambda frame, is_rgb=False: None)

    class Templates:
        def __getattr__(self, name):
            return {"corr": lambda *a, **k: 0.0, "match": lambda *a, **k: False,
                    "best_state": lambda *a, **k: (None, -1.0), "read_lap_count": lambda *a, **k: None,
                    "read_coins": lambda *a, **k: (None, 0.0)}[name]

    an.tdb = Templates()
    an.flow = {"raceRules": {"mushrooms": {"ring": "ring", "useTriggers": {"3to2": "a", "2to1": "b"}}},
               "raceStart": {"countdownSequence": []}, "finish": {"gate": {"anyOf": []}, "banners": {}}}
    an.stable, an.hud_lost_since, an.ring_lost_since = {}, None, None
    an.pause_hold_until, an.pause_started_at = None, None
    an._lapcount_ms, an._late_finish_ms, an._clock_sample_ms = 0, 0, 0
    an.replay_row, an.replay_choice, an._menu_gone_since = None, None, None
    an.run = {"run": 1, "goAtMs": 0, "lapCount": 3, "lap": 1, "coins": 0, "mushrooms": 3, "events": []}
    for ms, coins in reads:
        shown["coins"] = coins
        an._racing_frame(None, 0, ms)
    return [(e["from"], e["to"]) for e in an.run["events"] if e["type"] == "coin"]


def _show(*spans, step=17):
    """(until ms, coins) spans as one read per frame."""
    reads, ms = [], 12_000
    for until, coins in spans:
        while ms < until:
            reads.append((ms, coins))
            ms += step
    return reads


def test_short_jump_of_six_coins_is_a_misread(module, monkeypatch):
    # Water Park, 1 January 2027: the counter shows 03 throughout, bright water made it read 9 for 233 ms
    reads = _show((12_500, 1), (13_000, 2), (13_500, 3), (13_733, 9), (15_000, 3), (15_500, 4))
    assert _race(module, monkeypatch, reads) == [(0, 1), (1, 2), (2, 3), (3, 4)]


def test_quick_pickup_of_three_coins_still_counts(module, monkeypatch):
    assert _race(module, monkeypatch, _show((12_500, 1), (12_700, 4), (13_500, 5))) == [(0, 1), (1, 4), (4, 5)]


def test_big_jump_that_stays_is_taken_over(module, monkeypatch):
    # the counter was covered while several coins came in
    assert _race(module, monkeypatch, _show((12_500, 1), (15_000, 7))) == [(0, 1), (1, 7)]


def _run(events, lap_sum_ok=True):
    return {"run": 1, "lapCount": 3, "events": events, "context": {}, "identity": {},
            "results": {"player": {"totalMs": 90_000, "lapTimesMs": [30_000] * 3, "lapSumOk": lap_sum_ok}}}


def test_events_after_a_pause_stay_in_their_own_lap(module):
    # a pause of 5 s early in lap 1: a mushroom at 28 s on the game clock is 33 s on the wall clock
    events = [{"t": 33_000, "race": 28_000, "type": "mushroom_use_3to2"},
              {"t": 34_000, "race": 29_000, "type": "coin", "from": 0, "to": 1},
              {"t": 36_000, "race": 31_000, "type": "coin", "from": 1, "to": 2}]
    splits = module("export").run_to_submission(_run(events), captured_at_ms=1)["splits"]
    assert splits["mushroomsPerLap"] == [1, 0, 0]
    assert splits["coinCountsPerLap"] == [1, 1, 0]
    assert splits["events"]["mushroomEvents"][0]["timeMs"] == 28_000
    assert [e["timeMs"] for e in splits["events"]["coinEvents"]] == [29_000, 31_000]


def test_lap_events_are_on_the_same_clock_when_the_card_has_no_lap_times(module):
    events = [{"t": 33_000, "race": 28_000, "type": "mushroom_use_3to2"},
              {"t": 35_500, "race": 30_500, "type": "lap", "lap": 2}]
    splits = module("export").run_to_submission(_run(events, lap_sum_ok=False), captured_at_ms=1)["splits"]
    assert splits["mushroomsPerLap"] == [1, 0, 0]


def test_runs_without_a_race_clock_keep_their_wall_time(module):
    events = [{"t": 31_000, "type": "coin", "from": 0, "to": 1}]
    splits = module("export").run_to_submission(_run(events), captured_at_ms=1)["splits"]
    assert splits["coinCountsPerLap"] == [0, 1, 0]
