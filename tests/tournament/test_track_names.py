"""Track names and OCR languages per game locale: auto reads the track card in all 15 game locales."""
from __future__ import annotations

import json
from importlib.resources import files

import pytest

from mk8dx_tournament_extraction import game_messages, track_names


@pytest.fixture(autouse=True)
def _no_environment_locale(monkeypatch):
    monkeypatch.delenv(track_names.ENVIRONMENT_LOCALE, raising=False)
    monkeypatch.delenv("MK8_TRACK_EASYOCR_LANGS", raising=False)
    track_names._STREAM_LOCALES.clear()
    yield
    track_names._STREAM_LOCALES.clear()


TRACKS = [
    (1, "Mario Kart Stadium", "Mario Kart-Stadion", 1, "Mushroom Cup"),
    (2, "Water Park", "Waterpretpark", 1, "Mushroom Cup"),
]


def _document() -> dict:
    return json.loads(files("mk8dx_tournament_extraction").joinpath("track-names-v1.json").read_text(encoding="utf-8"))


def _all_tracks() -> list[tuple]:
    return [(i, t["names"]["en-GB"], t["names"]["nl-NL"], 0, "") for i, t in enumerate(_document()["tracks"])]


def test_the_table_has_all_96_tracks_in_all_15_locales() -> None:
    document = _document()
    assert len(document["tracks"]) == 96
    assert all(len(track["names"]) == 15 and all(track["names"].values()) for track in document["tracks"])
    assert set(track_names.NAME_LOCALE) == {code for code, _ in game_messages.GAME_LOCALES}
    assert set(track_names.OCR_LANGUAGES) == {code for code, _ in game_messages.GAME_LOCALES}


def test_the_catalog_names_every_track_of_the_table() -> None:
    from mk8dx_tournament_extraction.engine.game_catalog import load_track_tuples

    assert {t["names"]["en-GB"] for t in _document()["tracks"]} == {track[1] for track in load_track_tuples()}


def test_no_name_means_two_tracks_in_any_two_locales() -> None:
    from mk8dx_icon_matcher.name_match import normalize

    owner: dict[str, set[str]] = {}
    for track in _document()["tracks"]:
        for name in track["names"].values():
            owner.setdefault(normalize(name), set()).add(track["names"]["en-GB"])
    assert {name: tracks for name, tracks in owner.items() if len(tracks) > 1} == {}


def test_auto_reads_latin_first_then_each_other_script() -> None:
    assert track_names.game_locale() == "auto"
    assert track_names.ocr_languages("auto") == ("en", "nl")
    attempts = track_names.read_attempts("auto")
    assert attempts[0] == (("en", "nl"), ("en-GB", "nl-NL", "en-US", "fr-FR", "fr-CA", "de-DE", "es-ES", "es-419",
                                          "it-IT", "pt-PT"))
    assert [languages for languages, _ in attempts[1:]] == [("ru", "en"), ("ja", "en"), ("ko", "en"),
                                                            ("ch_sim", "en"), ("ch_tra", "en")]
    covered = [locale for _, locales in attempts for locale in locales]
    assert sorted(covered) == sorted(set(track_names.NAME_LOCALE.values()))  # every names locale once
    assert len(track_names.vocabulary(TRACKS, "auto")) == 2 * 15


@pytest.mark.parametrize(("locale", "languages", "stadium"), [
    ("EUfr", ("en", "nl", "fr"), "Champidrome"),
    ("JPja", ("ja", "en"), "マリオカートスタジアム"),
    ("EUru", ("ru", "en"), "Стадион Mario Kart"),
    ("TWzh", ("ch_tra", "en"), "瑪利歐賽車競技場"),
])
def test_a_chosen_locale_reads_once_with_its_names_and_script(locale, languages, stadium) -> None:
    (read_languages, names), = track_names.read_attempts(locale)
    assert read_languages == languages
    assert names[:2] == ("en-GB", "nl-NL") and track_names.NAME_LOCALE[locale] in names  # the safety net stays
    pairs = track_names.vocabulary(TRACKS, locale)
    assert (f"Mario Kart Stadium#{track_names.NAME_LOCALE[locale]}", stadium) in pairs
    assert len(pairs) == 2 * len(names)


@pytest.mark.parametrize("locale", [code for code, _ in game_messages.GAME_LOCALES])
def test_a_chosen_language_names_all_96_tracks(locale) -> None:
    assert len({key.split("#")[0] for key, _ in track_names.vocabulary(_all_tracks(), locale)}) == 96


def test_the_console_choice_wins_over_the_environment(monkeypatch) -> None:
    monkeypatch.setenv(track_names.ENVIRONMENT_LOCALE, "EUde")
    assert track_names.game_locale("console-1") == "EUde"
    track_names.set_stream_locale("console-1", "KRko")
    assert track_names.game_locale("console-1") == "KRko"
    assert track_names.game_locale("console-1", explicit="USes") == "USes"
    track_names.set_stream_locale("console-1", "auto")
    assert track_names.game_locale("console-1") == "EUde"


def test_every_name_of_every_locale_resolves_in_auto() -> None:
    """Each name, matched in the auto read of its own script, gives its own track (no cross-locale overlap)."""
    from mk8dx_icon_matcher.name_match import match_title

    tracks = _all_tracks()
    vocabs = [(set(locales), track_names.vocabulary(tracks, "auto", locales))
              for _, locales in track_names.read_attempts("auto")]
    wrong = []
    for track in _document()["tracks"]:
        for locale, name in track["names"].items():
            vocab = next(v for locales, v in vocabs if locale in locales)
            key = match_title(name, vocab).key
            if not key or key.split("#")[0] != track["names"]["en-GB"]:
                wrong.append((locale, name, key))
    assert wrong == []


def test_a_us_english_card_resolves_in_auto() -> None:
    """TN11 final (25 Nov 2026): a console in English (US) showed `3DS Rock Rock Mountain`; auto now finds it."""
    from live_processor.baseline_export_metadata import match_track_name

    tracks = _all_tracks()
    assert match_track_name("3DS Rock Rock Mountain", tracks) == "3DS Alpine Pass"
    assert match_track_name("Champidrome", TRACKS) == "Mario Kart Stadium"
    # A read that names no track stays the read, for the Director.
    assert match_track_name("Zzyzx Qwerty", TRACKS) == "Zzyzx Qwerty"


class _Reader:
    """A stand-in for the OCR reads: per languages tuple, the text that reader returns."""

    def __init__(self, texts: dict[tuple[str, ...], str]):
        self.texts, self.calls = texts, []

    def __call__(self, image, locale="auto", languages=None):
        self.calls.append(tuple(languages))
        return self.texts.get(tuple(languages), ""), 90.0


def test_live_reads_the_other_scripts_only_when_latin_names_no_track(monkeypatch) -> None:
    from live_processor import baseline_export_metadata as live

    reader = _Reader({("en", "nl"): "Mario Kart Stadium"})
    monkeypatch.setattr(live, "extract_track_text_from_image", reader)
    assert live.read_track_card(None, TRACKS) == ("Mario Kart Stadium", 90.0, "Mario Kart Stadium")
    assert reader.calls == [("en", "nl")]

    reader = _Reader({("en", "nl"): "7777", ("ja", "en"): "マリオカートスタジアム"})
    monkeypatch.setattr(live, "extract_track_text_from_image", reader)
    assert live.read_track_card(None, TRACKS) == ("マリオカートスタジアム", 90.0, "Mario Kart Stadium")
    assert reader.calls == [("en", "nl"), ("ru", "en"), ("ja", "en")]

    reader = _Reader({("en", "nl"): "7777"})
    monkeypatch.setattr(live, "extract_track_text_from_image", reader)
    assert live.read_track_card(None, TRACKS) == ("7777", 90.0, "7777")
    assert len(reader.calls) == 6

    reader = _Reader({("en", "nl", "de"): "Mario Kart-Stadion"})
    monkeypatch.setattr(live, "extract_track_text_from_image", reader)
    assert live.read_track_card(None, TRACKS, "EUde")[2] == "Mario Kart Stadium"
    assert reader.calls == [("en", "nl", "de")]


def test_the_processor_reads_the_other_scripts_only_when_latin_names_no_track(monkeypatch) -> None:
    from mk8dx_tournament_extraction.engine import extract_text

    calls = []

    def fake(image, coordinates, lang, config, languages=None):
        calls.append(tuple(languages))
        return {"TrackName": ["Стадион Mario Kart" if languages == ("ru", "en") else "####"]}, [80]

    monkeypatch.setattr(extract_text, "extract_text_with_confidence", fake)
    assert extract_text.read_track_card(None, TRACKS) == ("Стадион Mario Kart", "Mario Kart Stadium")
    assert calls == [("en", "nl"), ("ru", "en")]
    monkeypatch.setenv("MK8_TRACK_EASYOCR_LANGS", "en")
    calls.clear()
    assert extract_text.read_track_card(None, TRACKS) == ("####", "####")
    assert len(calls) == 1


def test_a_console_language_reads_once_with_all_its_names() -> None:
    assert track_names.read_attempts_for_console("en") == ((("en", "nl"), ("en-GB", "en-US")),)
    assert track_names.read_attempts_for_console("nl") == ((("en", "nl"), ("nl-NL",)),)
    assert track_names.read_attempts_for_console("es") == ((("en", "nl", "es"), ("es-ES", "es-419")),)
    assert track_names.read_attempts_for_console("zh-cn") == ((("ch_sim", "en"), ("zh-CN",)),)
    # A chosen UK English locale also accepts the US names: the organiser may not know the console's region.
    assert track_names.name_locales("EUen") == ("en-GB", "nl-NL", "en-US")
    assert track_names.name_locales("EUde") == ("en-GB", "nl-NL", "de-DE")
    assert track_names.read_attempts_for_console("xx") == track_names.AUTO_READ_ATTEMPTS


def test_the_console_language_follows_livetrials_rule() -> None:
    """Two counters decide, a counter of another language before that restarts the count, three in a row of another
    language re-open a decided language (the Switch's language changed)."""
    from mk8dx_tournament_extraction import counter_language as cl

    state = cl.StreamLanguage()
    assert [state.observe(x) for x in ("en", None, "en")] == [None, None, "en"]  # undecided counters do not count
    assert [state.observe(x) for x in ("nl", "nl", "en")] == ["en", "en", "en"]  # two against, then support
    assert [state.observe(x) for x in ("de", "de", "de")] == ["en", "en", "de"]  # three in a row: German now
    assert state.reopened == 1
    assert cl.stream_language(["nl", "en", "en"]) == "en"  # newer evidence restarts the count
    assert cl.stream_language(["en"]) is None  # one counter is not enough
    assert cl.stream_language(["en"] * 11 + ["nl"]) == "en"
    mixed = cl.StreamLanguage()
    for x in ("en", "en", "nl", "de", "fr"):
        mixed.observe(x)
    assert mixed.code is None  # three that disagree re-open without a new decision
    assert cl.decide({"en": 0.80, "nl": 0.70, "de": 0.2}) == ("en", 0.80, pytest.approx(0.10))
    assert cl.decide({"en": 0.80, "nl": 0.78})[0] is None  # too close
    assert cl.decide({"en": 0.40, "nl": 0.10})[0] is None  # too weak


def test_the_console_language_keeps_other_languages_out_of_the_match(monkeypatch) -> None:
    """GBA Cheese Land read with a typo: German 'GBA Schneeland' (Snow Land) is too close in auto; on an English
    console (from its race counters) the German names are not candidates."""
    from mk8dx_tournament_extraction.engine import extract_text

    def fake(image, coordinates, lang, config, languages=None):
        return {"TrackName": ["GBA Cheee Land"]}, [80]

    monkeypatch.setattr(extract_text, "extract_text_with_confidence", fake)
    tracks = _all_tracks()
    assert extract_text.read_track_card(None, tracks) == ("GBA Cheee Land", "GBA Cheee Land")
    assert extract_text.read_track_card(None, tracks, "en") == ("GBA Cheee Land", "GBA Cheese Land")
    # A chosen game locale wins over the counters. Chosen wrongly (German for an English card), the safety net of
    # UK English and Dutch names makes the read a decline, not the German 'GBA Snow Land'.
    monkeypatch.setenv(track_names.ENVIRONMENT_LOCALE, "EUde")
    assert extract_text.read_track_card(None, tracks, "en")[1] == "GBA Cheee Land"
    # Only the language's names would read it as the wrong track: that is why only the counters' language,
    # which the video itself shows, drops the other languages.
    from mk8dx_icon_matcher.name_match import match_title
    german = track_names.vocabulary(tracks, "EUde", ("de-DE",))
    assert match_title("GBA Cheee Land", german).key == "GBA Snow Land#de-DE"


def test_live_reads_the_track_card_in_the_stream_console_language(monkeypatch) -> None:
    """Live: once the stream's race counters decided English, the card meets only the English names; a chosen
    locale still wins, and clearing the stream's language returns to every language."""
    from live_processor import baseline_export_metadata as live

    def fake(image, locale="auto", languages=None):
        return "GBA Cheee Land", 0.8

    monkeypatch.setattr(live, "extract_track_text_from_image", fake)
    monkeypatch.delenv(track_names.ENVIRONMENT_LOCALE, raising=False)
    tracks = _all_tracks()
    try:
        track_names.set_stream_console_language("feed-1", "en")
        assert live.read_track_card(None, tracks, "auto", track_names.stream_console_language("feed-1"))[2] \
            == "GBA Cheese Land"
        assert live.read_track_card(None, tracks, "EUde", "en")[2] == "GBA Cheee Land"  # chosen wins: safety net
        track_names.set_stream_console_language("feed-1", None)
        assert track_names.stream_console_language("feed-1") is None
        assert live.read_track_card(None, tracks, "auto", None)[2] == "GBA Cheee Land"  # auto declines
    finally:
        track_names.set_stream_console_language("feed-1", None)


def _counter_frame(template_file, x: int, y: int):
    import cv2
    import numpy as np

    frame = np.full((720, 1280), 90, dtype=np.uint8)
    template = cv2.imread(str(template_file), cv2.IMREAD_GRAYSCALE)
    frame[y:y + template.shape[0], x:x + template.shape[1]] = template
    return frame


def test_the_word_race_on_the_right_is_english_on_the_left_dutch() -> None:
    from conftest import recorded_assets

    from mk8dx_tournament_extraction import counter_language as cl

    assets = recorded_assets()
    if assets is None:
        pytest.skip("needs the recorded runtime assets")
    templates = assets / "assets" / "templates"
    assert cl.decide(cl.score_frame(_counter_frame(templates / "Race_template.png", 640, 590), templates))[0] == "en"
    assert cl.decide(cl.score_frame(_counter_frame(templates / "Race_template.png", 540, 590), templates))[0] == "nl"
    assert cl.decide(cl.score_frame(_counter_frame(templates / "Race_template_NL_final.png", 694, 594), templates))[0] == "nl"
    cl._CANDIDATES = None
