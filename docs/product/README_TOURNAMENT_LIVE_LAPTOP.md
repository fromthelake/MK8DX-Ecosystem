# Tournament Live on a local laptop

Extract the full package, run `Install-MK8DX-TournamentTools.cmd`, then start
`TournamentLive.cmd`. Use the capture-device selector to choose a local video
source. Start a new session, review recognized racers and scores, then confirm
each race before exporting canonical results. Keep recordings, workbooks and
`TournamentLive/` outside source control. Optional Tournament Manager delivery
requires an operator-configured server and browser sign-in. See
[Tournament Tools](USING_MK8DX_TOURNAMENT_TOOLS.md) for asset paths and updates.

## Score review and corrections

Tournament Live can recognize and deliver a race while misreading an OCR name
or cumulative score. On one reviewed 12-player recording, the race points were
correct but one displayed total was exported one point too high. Tournament
Live now keeps its score-mismatch warning in the canonical export, so such a
race arrives in Tournament Manager as needing review, with the reason.

In Tournament Manager's **Incoming results**, the card of a flagged race shows
the reason. For every placement the Director can correct the observed name, link
it to a Player and correct the total before the race. The page recalculates the
total after the race and the rank from the race points as the Director types,
and marks a total that differs from the submitted one. The race points
themselves are not editable: a race with wrong points is rejected and corrected
in the desktop session. On confirmation the API checks the corrected result
again (total after race = total before race + race points, competition rank
from those totals) and refuses one that does not add up. Only a pending result
can be corrected this way; an already accepted race is never changed by it, and
the submitted result stays stored as the incoming evidence.

Check the names and totals against the recording before accepting an official
result. No automatic OCR-accuracy claim follows from a successful upload. The
correction is covered by website unit tests and a browser check of the review
screen; it has not been tried on a full race night.
