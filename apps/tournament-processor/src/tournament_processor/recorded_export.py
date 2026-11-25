from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Iterable, Mapping

from mk8dx_tournament_extraction import SourceDescriptor, canonicalize_confirmed_rows, races_with_missing_track


def canonicalize_recorded_rows(
    rows: Iterable[Mapping[str, object]],
    *,
    session_id: str,
    producer_version: str,
    created_at_ms: int,
    source_media_id: str | None = None,
    skip_missing_tracks: bool = False,
) -> list[dict[str, object]]:
    """With ``skip_missing_tracks`` a race whose Track is empty or the placeholder is left out of the canonical
    results (the workbook keeps it, with UNKNOWN, for the organiser to fill in) instead of stopping the export of
    every race of the recording. Without it such a race fails closed."""
    rows = list(rows)
    if skip_missing_tracks:
        missing = set(races_with_missing_track(rows))
        rows = [row for row in rows if _race_of(row) not in missing]
    by_video: dict[str, list[Mapping[str, object]]] = defaultdict(list)
    for row in rows:
        label = str(row.get("Video") or row.get("RaceClass") or "recorded-video").strip()
        by_video[label].append(row)
    results: list[dict[str, object]] = []
    for label in sorted(by_video):
        results.extend(
            canonicalize_confirmed_rows(
                by_video[label],
                source=SourceDescriptor(
                    kind="tournament_recorded_video",
                    session_id=session_id,
                    producer_version=producer_version,
                    source_media_id=source_media_id or f"source.{_opaque_label(label)}",
                ),
                created_at_ms=created_at_ms,
            )
        )
    return sorted(results, key=lambda result: (str(result["source"]["sourceMediaId"]), int(result["raceNumber"])))


def _race_of(row: Mapping[str, object]) -> tuple[str, int]:
    video = str(row.get("Video") or row.get("RaceClass") or "").strip()
    try:
        return video, int(str(row.get("Race") or row.get("RaceIDNumber") or "").strip())
    except ValueError:
        return video, -1


def _opaque_label(label: str) -> str:
    import hashlib

    return hashlib.sha256(label.encode("utf-8")).hexdigest()[:16]


def write_recorded_results(
    rows: Iterable[Mapping[str, object]],
    output_path: Path,
    *,
    session_id: str,
    producer_version: str,
    created_at_ms: int,
    source_media_id: str | None = None,
    skip_missing_tracks: bool = False,
) -> list[dict[str, object]]:
    results = canonicalize_recorded_rows(
        rows,
        session_id=session_id,
        producer_version=producer_version,
        created_at_ms=created_at_ms,
        source_media_id=source_media_id,
        skip_missing_tracks=skip_missing_tracks,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return results
