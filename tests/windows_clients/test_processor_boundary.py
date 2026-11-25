import pytest
from mk8dx_tournament_extraction import CanonicalizationError
from tournament_processor.recorded_export import canonicalize_recorded_rows

from rows import confirmed_rows


def test_recorded_export_preserves_source_and_score():
    result, = canonicalize_recorded_rows(confirmed_rows(), session_id="synthetic-session",
                                         producer_version="test-1", created_at_ms=1000,
                                         source_media_id="synthetic-media")
    assert result["source"]["kind"] == "tournament_recorded_video"
    assert result["source"]["sourceMediaId"] == "synthetic-media"
    assert result["placements"][0]["scoring"]["racePoints"] == 15


def _two_races_first_unknown() -> list[dict[str, object]]:
    first = [dict(row, Track="UNKNOWN") for row in confirmed_rows()]
    second = [dict(row, Race=2, **{"Total Before Race": row["Total After Race"],
                                   "Total After Race": 2 * row["Total After Race"]}) for row in confirmed_rows()]
    return first + second


def test_a_race_without_track_does_not_stop_the_rest_of_the_recording():
    result, = canonicalize_recorded_rows(_two_races_first_unknown(), session_id="synthetic-session",
                                         producer_version="test-1", created_at_ms=1000,
                                         source_media_id="synthetic-media", skip_missing_tracks=True)
    assert result["raceNumber"] == 2
    assert result["trackId"] == "track.toad_harbour"
    assert [row["scoring"]["totalAfterRace"] for row in result["placements"]] == [30, 24]


def test_without_skipping_a_race_without_track_fails_closed():
    with pytest.raises(CanonicalizationError, match="race 1: track not filled in yet"):
        canonicalize_recorded_rows(_two_races_first_unknown(), session_id="synthetic-session",
                                   producer_version="test-1", created_at_ms=1000, source_media_id="synthetic-media")
