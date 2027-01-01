"""The live view keeps moving while a race is paused; only the clip skips the middle of a long pause.

On hardware (1 January 2027) the view stood still for as long as the pause menu was open, because the branch that
skips the recording also skipped the preview.
"""

import re
from pathlib import Path

WATCH = Path(__file__).resolve().parents[1] / "vision-runtime" / "livetrial" / "watch.py"


def test_the_preview_is_published_before_the_recording_is_held():
    source = WATCH.read_text(encoding="utf-8")
    loop = source[source.index("def media_loop("):]
    assert len(re.findall(r"store\.set_preview\(", loop)) == 1
    assert loop.index("store.set_preview(") < loop.index("if holding:")
