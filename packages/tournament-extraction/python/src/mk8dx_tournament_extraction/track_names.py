"""Track names and OCR languages per game locale for Tournament track recognition (languages roadmap A2).

The track card shows the name in the console's game locale. Without a chosen locale ("auto") the card is read in
every game locale (`read_attempts`): first EasyOCR with English and Dutch, matched against the names of all ten
Latin-script locales (UK and US English, French, German, Spanish, Italian, Dutch, Portuguese); only when that
names no track, the Cyrillic, Japanese, Korean, simplified and traditional Chinese readers, each matched against
its own locale's names. A card in English or Dutch costs no more than before. A chosen locale (one of the 15 in
`game_messages.GAME_LOCALES`, per console in Live or `MK8DX_TOURNAMENT_GAME_LOCALE` for recorded video) reads once,
with that language's script, against its names in both regions (English, French and Spanish have two) plus UK
English and Dutch as a safety net against a wrong choice. The console language the Processor finds on the race
counters of a recording (counter_language) reads once against that language's names only: the video says the
language, and the names of other languages are what a read could be confused with.

Overlap between languages: no name is the same for two different tracks in any two locales (checked in the
tests), and the same name in several locales is one track. Similar names of different tracks in different
languages do exist (25 Nov 2026, similarity >= 0.70: 97 pairs among the ten Latin-script locales, for example
Portuguese 'Circuito do Mario' and Italian 'DS Circuito di Mario', English 'GBA Cheese Land' and German
'GBA Schneeland'; none among the other scripts, each read on its own). The title matcher declines a read without
enough lead, so such a pair costs a decline in auto, and nothing once the language is known. Names come from
`track-names-v1.json`, generated from Clean Assets (tooling/tournament/build_track_names.py).
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from importlib.resources import files
from typing import Iterable

from . import game_messages

ENVIRONMENT_LOCALE = "MK8DX_TOURNAMENT_GAME_LOCALE"
DEFAULT_OCR_LANGUAGES = ("en", "nl")
BUILT_IN_NAME_LOCALES = ("en-GB", "nl-NL")

# Game locale -> the Clean Assets names locale that the track card prints.
NAME_LOCALE = {
    "EUen": "en-GB", "USen": "en-US", "EUfr": "fr-FR", "USfr": "fr-CA", "EUde": "de-DE", "EUes": "es-ES",
    "USes": "es-419", "EUit": "it-IT", "EUnl": "nl-NL", "EUpt": "pt-PT", "EUru": "ru-RU", "JPja": "ja-JP",
    "KRko": "ko-KR", "CNzh": "zh-CN", "TWzh": "zh-TW",
}
# Game locale -> EasyOCR languages for the track card. Latin locales keep English and Dutch beside their own
# language; the other scripts pair with English, as EasyOCR requires.
OCR_LANGUAGES = {
    "EUen": ("en", "nl"), "USen": ("en", "nl"), "EUnl": ("en", "nl"),
    "EUfr": ("en", "nl", "fr"), "USfr": ("en", "nl", "fr"), "EUde": ("en", "nl", "de"),
    "EUes": ("en", "nl", "es"), "USes": ("en", "nl", "es"), "EUit": ("en", "nl", "it"), "EUpt": ("en", "nl", "pt"),
    "EUru": ("ru", "en"), "JPja": ("ja", "en"), "KRko": ("ko", "en"),
    "CNzh": ("ch_sim", "en"), "TWzh": ("ch_tra", "en"),
}

# Auto: one read per script, in this order, each matched against the names that script prints. The first read that
# names a track wins, so an English or Dutch card is read once, as before.
_NON_LATIN = {"ru-RU": ("ru", "en"), "ja-JP": ("ja", "en"), "ko-KR": ("ko", "en"),
              "zh-CN": ("ch_sim", "en"), "zh-TW": ("ch_tra", "en")}
LATIN_NAME_LOCALES = tuple(dict.fromkeys(
    ("en-GB", "nl-NL", *(n for n in NAME_LOCALE.values() if n not in _NON_LATIN))))
AUTO_READ_ATTEMPTS: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (DEFAULT_OCR_LANGUAGES, LATIN_NAME_LOCALES),
    *((languages, (names,)) for names, languages in _NON_LATIN.items()),
)

_STREAM_LOCALES: dict[str, str] = {}
_STREAM_CONSOLE_LANGUAGES: dict[str, str] = {}


@lru_cache(maxsize=1)
def _table() -> dict[str, dict[str, str]]:
    document = json.loads(files("mk8dx_tournament_extraction").joinpath("track-names-v1.json").read_text(encoding="utf-8"))
    return {track["names"]["en-GB"]: track["names"] for track in document["tracks"]}


def set_stream_locale(stream_id: str, locale: object) -> None:
    """The operator's choice for one console (Live); `auto` clears it."""
    _STREAM_LOCALES[str(stream_id)] = game_messages.normalize_game_locale(locale)


def set_stream_console_language(stream_id: str, language: str | None) -> None:
    """The console language the race counters of one stream show (Live, counter_language); None clears it."""
    if language:
        _STREAM_CONSOLE_LANGUAGES[str(stream_id)] = language
    else:
        _STREAM_CONSOLE_LANGUAGES.pop(str(stream_id), None)


def stream_console_language(stream_id: str | None) -> str | None:
    return _STREAM_CONSOLE_LANGUAGES.get(str(stream_id)) if stream_id is not None else None


def track_card_attempts(locale: str, console_language: str | None = None):
    """The reads of a track card: a chosen locale reads as chosen; with `auto`, a console language from the race
    counters reads that language's names only; otherwise every language (read_attempts)."""
    if locale == game_messages.AUTO and console_language:
        return read_attempts_for_console(console_language)
    return read_attempts(locale)


def game_locale(stream_id: str | None = None, explicit: object = None) -> str:
    """The game locale for a read: an explicit value, else the console's choice, else the environment, else auto."""
    for candidate in (explicit, _STREAM_LOCALES.get(str(stream_id)) if stream_id is not None else None,
                      os.environ.get(ENVIRONMENT_LOCALE)):
        locale = game_messages.normalize_game_locale(candidate)
        if locale != game_messages.AUTO:
            return locale
    return game_messages.AUTO


def ocr_languages(locale: str) -> tuple[str, ...]:
    """The languages of the first (for a chosen locale: the only) track-card read."""
    return OCR_LANGUAGES.get(locale, DEFAULT_OCR_LANGUAGES)


def _language_of(locale: str) -> str | None:
    return next((language for language, locales in game_messages.LOCALES_FOR_CONSOLE_LANGUAGE.items()
                 if locale in locales), None)


def language_name_locales(language: str) -> tuple[str, ...]:
    """The names locales of one console language: both regions where the game has two (en, fr, es)."""
    return tuple(NAME_LOCALE[locale] for locale in game_messages.LOCALES_FOR_CONSOLE_LANGUAGE.get(language, ()))


def name_locales(locale: str) -> tuple[str, ...]:
    """The names locales a read is matched against: all 15 for auto; for a chosen locale UK English and Dutch (as
    before, a safety net: a read of a card in another language than the one chosen then meets its own name and is
    declined instead of becoming the nearest name of the chosen language) plus the chosen language in both regions
    (an organiser may pick UK English for a US console)."""
    if locale not in NAME_LOCALE:
        return (*LATIN_NAME_LOCALES, *_NON_LATIN)
    own = language_name_locales(_language_of(locale) or "") or (NAME_LOCALE[locale],)
    return tuple(dict.fromkeys((*BUILT_IN_NAME_LOCALES, *own)))


def read_attempts(locale: str) -> tuple[tuple[tuple[str, ...], tuple[str, ...]], ...]:
    """(OCR languages, names locales) per read of the track card, in order; stop at the first that names a track."""
    if locale not in NAME_LOCALE:
        return AUTO_READ_ATTEMPTS
    return ((ocr_languages(locale), name_locales(locale)),)


def read_attempts_for_console(language: str) -> tuple[tuple[tuple[str, ...], tuple[str, ...]], ...]:
    """The one read for the console language the race counters of the recording show (counter_language): that
    language's OCR script and only its names (English: UK and US, which print the same counter). The video itself
    says the language, so names of other languages - the ones a read can be confused with, such as German
    'GBA Schneeland' for 'GBA Cheese Land' - stay out."""
    locales = game_messages.LOCALES_FOR_CONSOLE_LANGUAGE.get(language, ())
    if not locales:
        return AUTO_READ_ATTEMPTS
    return ((ocr_languages(locales[0]), language_name_locales(language)),)


def vocabulary(track_list: Iterable[tuple], locale: str,
               locales: Iterable[str] | None = None) -> list[tuple[str, str]]:
    """(key, name) pairs for the central title matcher; the key is `<UK name>#<names locale>`.

    The names of `locales`, by default `name_locales(locale)`. UK English and Dutch come from the track list (the
    catalog), the others from track-names-v1.json."""
    wanted = tuple(locales) if locales is not None else name_locales(locale)
    table = _table()
    pairs: list[tuple[str, str]] = []
    for track in track_list:
        english_name, dutch_name = track[1], track[2]
        if not english_name:
            continue
        names = table.get(english_name, {})
        for names_locale in wanted:
            if names_locale == "en-GB":
                name = english_name
            elif names_locale == "nl-NL":
                name = dutch_name
            else:
                name = names.get(names_locale, "")
            if name:
                pairs.append((f"{english_name}#{names_locale}", name))
    return pairs
