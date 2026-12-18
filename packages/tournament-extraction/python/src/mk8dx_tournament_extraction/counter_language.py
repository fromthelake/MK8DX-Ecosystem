"""The console language of a recorded video, from its race counters ("1st Race", "Race 1", "Laatste race", ...).

Every race starts with a counter banner in the console's language, and the initial scan saves it per race
(`Race_NNN/1RaceNumber`). The counter is scored against every counter template the scan uses, the way the scan does
(`preprocess_roi` of the RaceNumber target, `match_template`), and each template names a language:

* the built-in `Race_template.png` is the word "Race": on the right of the banner (x 640) it is English
  ("1st Race" ... "Final Race"), on the left (x 540) Dutch ("Race 1" ... "Race 11");
* the built-in `Race_template_NL_final.png` is Dutch "Laatste race" (the last race);
* the manifest's `race` templates (`locale_templates.json`) name their game locale.

A race's counter decides when its best language scores at least `FRAME_MIN` and leads the best other language by
`FRAME_MARGIN`. English UK and US print the same counter, so the counter names a console language, not a region
(`game_messages.LOCALES_FOR_CONSOLE_LANGUAGE`).

The counters of one stream or recording go through `StreamLanguage`, the rule LiveTrial uses for its console
language (livetrial/consolelang.py), with race counters as the evidence: the language is decided by
`DECIDE_COUNTERS` decided counters naming it (a counter naming another language before that restarts the count),
and kept from then on; `REOPEN_COUNTERS` decided counters in a row naming another language re-open it (changing the
Switch's language restarts the game, so a capture left running can change language). Tournament Live feeds each
counter as it is saved and reads the following track cards in the decided language; the Processor feeds a
recording's counters in race order and uses the result for every race. A language the organiser chose is not
detected (track_names.game_locale wins).

Measured on TN11 (25 Nov 2026, six recordings, 129 counters, three English and three Dutch consoles): every counter
named its console's language; the smallest lead was 0.10 (English "Final Race" against the Dutch "race" template),
the best scores 0.74-0.96.

The track card is then read in that language (`track_names.read_attempts_for_console`), so a name of another
language can no longer win over the right one (German "GBA Schneeland" against "GBA Cheese Land"). The track names
themselves never decide the language. This module lives outside `engine/`, like locale_templates.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Iterable, Optional

from . import game_messages, locale_templates

FRAME_MIN = 0.5          # the scan's own counter threshold for manifest templates
FRAME_MARGIN = 0.05      # lead over the best other language (measured minimum 0.10)
DECIDE_COUNTERS = 2      # decided counters naming one language decide it (LiveTrial: evidence from two frames)
REOPEN_COUNTERS = 3      # decided counters in a row naming another language re-open it

# (language, roi, template file) of the built-in counter templates; the rois are the scan's (extract_initial_scan).
BUILT_IN = (
    ("nl", (540, 590, 144, 48), "Race_template.png"),
    ("en", (640, 590, 144, 48), "Race_template.png"),
    ("nl", (694, 594, 130, 40), "Race_template_NL_final.png"),
)

_LOCK = threading.Lock()
_CANDIDATES: Optional[list] = None
_FRAME_CACHE: dict[tuple[str, float], tuple[Optional[str], float, float]] = {}


def language_of_locale(locale: str) -> Optional[str]:
    return next((language for language, locales in game_messages.LOCALES_FOR_CONSOLE_LANGUAGE.items()
                 if locale in locales), None)


def _load_template(path: Path):
    import cv2

    template = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if template is None:
        return None
    if template.ndim == 3 and template.shape[2] == 4:  # as extract_frames loads its templates
        gray = cv2.cvtColor(template, cv2.COLOR_BGRA2GRAY)
        _, alpha = cv2.threshold(template[:, :, 3], 0, 255, cv2.THRESH_BINARY)
        _, binary = cv2.threshold(gray, 180, 255, cv2.THRESH_BINARY)
        return binary, alpha
    if template.ndim == 3:
        gray = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
        _, binary = cv2.threshold(gray, 180, 255, cv2.THRESH_BINARY)
        return binary, None
    return template, None


def _candidates(templates_dir: Optional[Path] = None) -> list:
    global _CANDIDATES
    with _LOCK:
        if _CANDIDATES is None or templates_dir is not None:
            if templates_dir is None:
                from .engine.data_paths import resolve_asset_file

                templates_dir = Path(resolve_asset_file("templates", "Race_template.png")).parent
            found = []
            for language, roi, name in BUILT_IN:
                loaded = _load_template(Path(templates_dir) / name)
                if loaded is not None:
                    found.append((language, roi, loaded))
            for entry in locale_templates.read_manifest(Path(templates_dir)):
                language = language_of_locale(entry.locale) if entry.kind == "race" else None
                loaded = _load_template(entry.file) if language else None
                if loaded is not None:
                    found.append((language, entry.roi, loaded))
            _CANDIDATES = found
        return _CANDIDATES


def score_frame(gray_image, templates_dir: Optional[Path] = None) -> dict[str, float]:
    """language -> the best counter-template score on a 1280x720 grey frame."""
    import cv2

    from .engine.extract_common import match_template, preprocess_roi
    from .engine.extract_initial_scan import INITIAL_SCAN_TARGETS, _expanded_roi

    process_type = next(i for i, target in enumerate(INITIAL_SCAN_TARGETS) if target.get("kind") == "race")
    best: dict[str, float] = {}
    for language, roi, (template, alpha) in _candidates(templates_dir):
        x, y, w, h = _expanded_roi(gray_image, roi)
        processed = preprocess_roi(gray_image[y:y + h, x:x + w], process_type)
        if processed.shape[0] < template.shape[0] or processed.shape[1] < template.shape[1]:
            processed = cv2.resize(processed, (max(template.shape[1], processed.shape[1]),
                                               max(template.shape[0], processed.shape[0])))
        best[language] = max(best.get(language, -1.0), float(match_template(processed, template, alpha)))
    return best


def decide(scores: dict[str, float]) -> tuple[Optional[str], float, float]:
    """(language or None, best score, lead over the best other language)."""
    ranked = sorted(scores.items(), key=lambda item: -item[1])
    if not ranked:
        return None, 0.0, 0.0
    best = ranked[0][1]
    lead = best - (ranked[1][1] if len(ranked) > 1 else 0.0)
    return (ranked[0][0] if best >= FRAME_MIN and lead >= FRAME_MARGIN else None), best, lead


def frame_language(path: Path) -> tuple[Optional[str], float, float]:
    """The counter frame's language (cached per file and modification time)."""
    import cv2

    path = Path(path)
    try:
        key = (str(path), path.stat().st_mtime)
    except OSError:
        return None, 0.0, 0.0
    if key in _FRAME_CACHE:
        return _FRAME_CACHE[key]
    image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    result = decide(score_frame(image)) if image is not None and image.shape[:2] == (720, 1280) else (None, 0.0, 0.0)
    _FRAME_CACHE[key] = result
    return result


class StreamLanguage:
    """The console language of one stream or recording, from its race counters in order."""

    def __init__(self) -> None:
        self.code: Optional[str] = None
        self._candidate: Optional[str] = None
        self._support = 0
        self._against: list[str] = []
        self.reopened = 0

    def observe(self, language: Optional[str]) -> Optional[str]:
        """One counter's language (None: undecided, no evidence); returns the language decided now."""
        if not language:
            return self.code
        if self.code is None:
            if language != self._candidate:
                self._candidate, self._support = language, 0  # newer evidence restarts the count
            self._support += 1
            if self._support >= DECIDE_COUNTERS:
                self.code, self._against = language, []
            return self.code
        if language == self.code:
            self._against = []
            return self.code
        self._against.append(language)
        if len(self._against) >= REOPEN_COUNTERS:
            self.reopened += 1
            latest = self._against[-1]
            agreeing = sum(1 for seen in self._against if seen == latest)
            self.code = latest if agreeing >= DECIDE_COUNTERS else None
            self._candidate, self._support, self._against = latest, agreeing, []
        return self.code


def stream_language(languages: Iterable[Optional[str]]) -> Optional[str]:
    """StreamLanguage over these counter languages, in order: the language decided at the end."""
    state = StreamLanguage()
    for language in languages:
        state.observe(language)
    return state.code


def recording_language(counter_frames: Iterable[Path]) -> Optional[str]:
    """The language of a recording's counter frames (Race_NNN/1RaceNumber), in race order."""
    return stream_language(frame_language(path)[0] for path in sorted(counter_frames, key=lambda p: str(p)))
