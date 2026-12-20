"""Tournament Live keeps a score warning when it turns selected scoreboard rows into tournament rows.

The score readers mark a doubtful row (for example `total_score_mismatch`: old total plus race points is not the new
total) with `ReviewNeeded`/`ReviewReason`. Before, `to_expected_tournament_rows` wrote `Needs Review: False` for every
row, so such a total reached the export as if it had been checked. A doubtful total must be reviewed, not trusted.
"""

from __future__ import annotations

from live_processor.consensus_from_selected import to_expected_tournament_rows


def _rows(**review):
    row = {"Position": "1", "Player": "Speler", "Character": "Mario", "RacePoints": "15", "OldTotalScore": "20",
           "NewTotalRacePoint": "40", **review}
    return to_expected_tournament_rows([row], {"race_sequence": 1, "stream_id": "s1"}, {}, {})


def test_a_review_warning_reaches_the_export():
    (row,) = _rows(ReviewNeeded="True", ReviewReason="total_score_mismatch")
    assert row["Needs Review"] == "True"
    assert row["Review Reason"] == "total_score_mismatch"


def test_a_boolean_review_flag_is_honoured_too():
    (row,) = _rows(ReviewNeeded=True, ReviewReason="total_score_mismatch")
    assert row["Needs Review"] == "True"


def test_a_clean_row_stays_clean():
    (row,) = _rows(ReviewNeeded="False", ReviewReason="")
    assert row["Needs Review"] == "False"
    assert row["Review Reason"] == ""
    (row,) = _rows()
    assert row["Needs Review"] == "False"
