"""LiveTrial reads a track name only on a screen that shows one (track options, ghost menu).

The cup, character and vehicle screens carry the same grey name bar at the same place. It resembles the 150cc track
banner closely enough to pass its threshold, so the vehicle screen put "Pipe Frame" and "Prancer" in the live
`ctx.track`. The scores below are what the engine's own templates gave on capture-card stills of each screen (setup
route of 17 November to 22 December 2026); the stills themselves are not in the repository."""

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ENGINE = Path(__file__).resolve().parents[1] / "vision-runtime" / "livetrial"
#                            150cc   200cc   cup (grey)
SCORES = {
    "vehicle":              (0.807, -0.341, 0.784),   # "Pipe Frame"
    "vehicle, widest lead": (0.795, -0.364, 0.729),
    "character":            (0.829, -0.374, 0.822),   # "Peachette"
    "cup":                  (0.904, -0.375, 0.903),   # "Mushroom Cup"
    "cup, widest lead":     (0.902, -0.422, 0.868),
    "track options":        (0.993, -0.557, 0.754),   # "Water Park"
    "track, narrowest lead": (0.965, -0.432, 0.786),  # a recording from July 2026
}
TRACK_SCREENS = ("track options", "track, narrowest lead")
OTHER_SCREENS = tuple(name for name in SCORES if name not in TRACK_SCREENS)


@pytest.fixture()
def analyzer(monkeypatch, tmp_path):
    """The engine's own menu step on one screen's banner scores, with a text reader that returns what the bar says."""
    monkeypatch.syspath_prepend(str(ENGINE))
    engine = importlib.import_module("livetrial.engine")
    an = engine.Analyzer.__new__(engine.Analyzer)
    an.screen = None

    def corr(frame, rec_id, search=0):
        banners = ("menu_banner_150cc", "menu_banner_200cc", "menu_banner_cup_select")
        slug = rec_id.removeprefix("hud_template.")
        return SCORES[an.screen][banners.index(slug)] if slug in banners else -1.0

    zone = [{"role": "track_name", "x": 480, "y": 651, "w": 298, "h": 29}]
    an.tdb = SimpleNamespace(corr=corr, best_state=lambda *args: (None, -1.0),
                             # the cup picker's own context reset is a separate rule and stays out of this test
                             match=lambda frame, rec_id, thr=0.8: False,
                             ocr_zones={"menu_banner_150cc": zone, "menu_banner_200cc": zone})
    an.flow = {"ccMode": {cc: {"banner": f"hud_template.menu_banner_{cc}cc", "badge": "absent"}
                          for cc in ("150", "200")},
               "raceStart": {"countdownSequence": []}}
    an.ctx, an.stable, an.runs, an.out = an._fresh_context(), {}, [], tmp_path
    an.language = SimpleNamespace(track_reader=lambda: None, wants_ocr=lambda: False)
    an._language_menu_text = lambda *args: None
    an._language_probe = lambda *args: None
    an._ghost_menu_frame = lambda *args: None
    an._ghost_row = lambda frame: (None, 0.0, 0.0)
    an._match_track = lambda raw: {"raw": raw, "trackId": "track.water_park" if raw == "Water Park" else None,
                                   "ratio": 1.0 if raw == "Water Park" else 0.3}
    yield an
    for name in [n for n in sys.modules if n == "livetrial" or n.startswith("livetrial.")]:
        del sys.modules[name]


def _show(an, screen, text, ms):
    an.screen = screen
    an._reader = SimpleNamespace(readtext=lambda crop: [(None, text, 1.0)])
    an._menu_frame(np.zeros((720, 1280, 3), dtype=np.uint8), ms, ms)


@pytest.mark.parametrize("screen", OTHER_SCREENS)
def test_a_name_bar_without_a_track_is_not_a_track_banner(analyzer, screen) -> None:
    analyzer.screen = screen
    assert analyzer._menu_cc(None) is None


@pytest.mark.parametrize("screen", TRACK_SCREENS)
def test_a_track_screen_still_gives_its_class(analyzer, screen) -> None:
    analyzer.screen = screen
    assert analyzer._menu_cc(None) == "150"


@pytest.mark.parametrize("screen, text", [("vehicle", "Pipe Frame"), ("vehicle, widest lead", "Prancer"),
                                          ("character", "Peachette")])
def test_a_part_or_driver_name_never_becomes_the_track(analyzer, screen, text) -> None:
    for ms in range(0, 30_000, 1000):   # longer than the 20 reads one visit allows
        _show(analyzer, screen, text, ms)
    assert "trackName" not in analyzer.ctx and analyzer.ctx["ocrTries"] == 0
    _show(analyzer, "track options", "Water Park", 30_000)
    assert analyzer.ctx["trackName"]["trackId"] == "track.water_park"


def test_a_track_read_earlier_survives_the_vehicle_screen(analyzer) -> None:
    _show(analyzer, "track options", "Water Park", 0)
    _show(analyzer, "vehicle", "Pipe Frame", 1000)
    assert analyzer.ctx["trackName"]["trackId"] == "track.water_park" and analyzer.ctx["trackKnown"]
