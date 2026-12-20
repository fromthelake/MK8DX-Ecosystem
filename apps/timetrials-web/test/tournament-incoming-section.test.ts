import { afterEach, describe, expect, it, vi } from "vitest";

import {
  correctedResult,
  mountTournamentIncomingSection,
  provisionalIncomingGroupSummaries,
  reviewIssueMessages,
  reviewedPlacementScores,
} from "../src/tournament-incoming-section.js";
import type { IncomingTournamentResult } from "../src/tournament-incoming-client.js";
import { FakeDocument, descendants, type FakeNode } from "./dom-double.js";

function race(id: string, segment: number, ben: number, evan: number): IncomingTournamentResult {
  return {
    incomingResultId: id,
    tournamentId: "tournament.synthetic_feed",
    sourceKind: "tournament_live_capture",
    status: "pending",
    revision: 1,
    result: {
      scoringSegment: segment,
      placements: [
        { observedPlayerName: "Ben", scoring: { racePoints: ben }, participantReference: { namespace: "producer_local_player", value: "ben" } },
        { observedPlayerName: "Evan", scoring: { racePoints: evan }, participantReference: { namespace: "producer_local_player", value: "evan" } },
      ],
    },
    suggestedPhase: "qualifier",
    suggestedGroupId: "tournament_group.feed_a",
    suggestedRaceNumber: 1,
    occurredAtMs: null,
    capturedAtMs: 1,
    duplicateWarning: false,
    evidenceRecordId: "evidence-1",
    submittedByDisplayName: "Capture operator",
    createdAtMs: 1,
  };
}

describe("provisional Tournament desktop feed", () => {
  it("aggregates part totals and derives connection errors from the highest segment", () => {
    expect(provisionalIncomingGroupSummaries([
      race("incoming.1", 1, 15, 12),
      race("incoming.2", 2, 10, 15),
      race("incoming.3", 2, 12, 10),
    ])).toEqual([{
      groupId: "tournament_group.feed_a",
      races: 3,
      connectionErrors: 1,
      blocked: false,
      totals: [
        { observedPlayer: "Ben", points: 37 },
        { observedPlayer: "Evan", points: 37 },
      ],
    }]);
  });

  it("blocks more than three resets instead of truncating the feed", () => {
    expect(provisionalIncomingGroupSummaries([race("incoming.5", 5, 15, 12)])[0]).toMatchObject({
      connectionErrors: 4,
      blocked: true,
    });
  });
});

function liveRecord(recordId: string, status: "requested" | "active" | "stopping", approvedAtMs: number | null) {
  return {
    recordId, clientRecordId: `run-${recordId}`, revision: 3, status: "uploading",
    sourceKind: "tournament_live_capture",
    uploadedBy: { userAccountId: "user_account.capture", displayName: "Capture operator" },
    startedAtMs: 1, stoppedAtMs: null, analysisCompletedAtMs: null, complete: false,
    suggestedTournamentId: "tournament.synthetic_live", suggestedTournamentName: "Live night",
    linkedTournamentId: null, groups: [], resultCount: 0, createdAtMs: 1, updatedAtMs: 2,
    live: {
      status, approvedAtMs, stoppedAtMs: null, completedAtMs: null, withdrawnAtMs: null,
      mappings: [{ observedGroupLabel: "Capture Card A", groupId: "tournament_group.live_a", phase: "qualifier" }],
    },
  };
}

describe("stale Tournament Live requests", () => {
  afterEach(() => { vi.unstubAllGlobals(); });

  async function mount(records: readonly unknown[], dismiss: (body: unknown) => Response) {
    const posted: { url: string; body: unknown }[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/v1/session/csrf") return Response.json({ headerName: "x-mk8dx-csrf", value: "proof" });
      if (url.endsWith("/evidence-records")) return Response.json({ records });
      if (url.endsWith("/incoming-results")) return Response.json({ results: [] });
      if (url.includes("/actions/dismiss-live")) {
        const body = JSON.parse(String(init?.body)) as unknown;
        posted.push({ url, body });
        return dismiss(body);
      }
      throw new Error(`unexpected ${url}`);
    }));
    const document = new FakeDocument();
    const container = document.createElement("div");
    const onChanged = vi.fn(async () => undefined);
    await mountTournamentIncomingSection({
      document: document as never,
      container: container as never,
      tournament: {
        summary: { tournamentId: "tournament.synthetic_live", workflowStep: 5 },
        groups: [{ groupId: "tournament_group.live_a", stage: "qualifier", name: "Group 1", tierKey: null, members: [], races: [] }],
        participants: [],
      } as never,
      onChanged,
    });
    return { container: container as unknown as FakeNode, posted, onChanged };
  }

  const settle = async () => { for (let index = 0; index < 6; index += 1) await Promise.resolve(); };
  const dismissButtons = (root: FakeNode) => descendants(root).filter((node) =>
    node.textContent === "Dismiss this live request" || node.textContent === "Click again to dismiss");

  it("offers dismissal only for requests that never went public, after a second click", async () => {
    const { container, posted, onChanged } = await mount([
      liveRecord("evidence.requested", "requested", null),
      liveRecord("evidence.active", "active", 5),
      liveRecord("evidence.stopping_approved", "stopping", 5),
      liveRecord("evidence.stopping_unapproved", "stopping", null),
    ], () => Response.json({ record: { ...liveRecord("evidence.requested", "requested", null), revision: 4,
      live: { status: "invalidated", mappings: [], approvedAtMs: null, stoppedAtMs: null, completedAtMs: null, withdrawnAtMs: null } } }));
    const buttons = dismissButtons(container);
    expect(buttons).toHaveLength(2);
    const first = buttons[0]!;
    first.click();
    await settle();
    expect(posted).toHaveLength(0);
    expect(first.textContent).toBe("Click again to dismiss");
    first.click();
    await vi.waitFor(() => expect(onChanged).toHaveBeenCalledTimes(1));
    expect(posted).toEqual([{
      url: "/v1/administrator/tournaments/tournament.synthetic_live/evidence-records/evidence.requested/actions/dismiss-live",
      body: { expectedRevision: 3, reason: "Stale live request dismissed by Tournament director" },
    }]);
  });

  it("re-arms the button and shows the refusal when the API refuses", async () => {
    const { container, onChanged } = await mount([liveRecord("evidence.requested", "requested", null)],
      () => Response.json({ code: "tournament_conflict", message: "refused" }, { status: 409 }));
    const button = dismissButtons(container)[0]!;
    button.click();
    button.click();
    expect(button.disabled).toBe(true);
    await vi.waitFor(() => expect(button.disabled).toBe(false));
    expect(onChanged).not.toHaveBeenCalled();
    expect(button.textContent).toBe("Dismiss this live request");
  });
});

// The delegation panel shares the card class; the race card is the one titled "Needs review".
function reviewCard(root: FakeNode): FakeNode {
  return root.querySelectorAll(".tournament-op__incoming-card").find((card) =>
    (card.querySelector("h4")?.textContent ?? "").includes("Needs review"))!;
}

function reviewRace(): IncomingTournamentResult {
  // Ben's total was misread one point too high (an OCR total of 31 after 15 points); Evan's is right.
  return {
    ...race("incoming.review", 1, 15, 12),
    result: {
      schemaVersion: "mk8dx.tournament-race-result.v1",
      raceResultId: "tournament_race_result.review",
      revision: 1,
      raceNumber: 3,
      scoringSegment: 1,
      trackId: "track.synthetic",
      countsTowardStandings: true,
      source: { kind: "tournament_live_capture" },
      timestamps: { createdAtMs: 1 },
      placements: [
        { finishPosition: 1, observedPlayerName: "Bne", participantReference: { namespace: "producer_local_player", value: "ben" },
          scoring: { racePoints: 15, totalBeforeRace: 16, totalAfterRace: 31, rankAfterRace: 1 } },
        { finishPosition: 2, observedPlayerName: "Evan", participantReference: { namespace: "producer_local_player", value: "evan" },
          scoring: { racePoints: 12, totalBeforeRace: 18, totalAfterRace: 30, rankAfterRace: 2 } },
      ],
      verification: { status: "needs_review", method: "legacy_confirmed_scoreboard_rows",
        issues: [{ code: "producer.review_needed", message: "total_score_mismatch: expected 30, OCR 31" }] },
    },
  };
}

describe("score review corrections", () => {
  it("recalculates the total after the race and the competition rank from the race points", () => {
    expect(reviewedPlacementScores([15, 12], ["15", "18"], true)).toEqual([
      { racePoints: 15, totalBeforeRace: 15, totalAfterRace: 30, rankAfterRace: 1 },
      { racePoints: 12, totalBeforeRace: 18, totalAfterRace: 30, rankAfterRace: 1 },
    ]);
    // A race that does not count keeps every total as it was.
    expect(reviewedPlacementScores([15, 12], ["15", "18"], false).map((score) => score?.totalAfterRace)).toEqual([15, 18]);
    expect(reviewedPlacementScores([15, 12], ["", "-1"], true)).toEqual([null, null]);
    expect(reviewedPlacementScores([15, 12], ["1.5", "1e3"], true)).toEqual([null, null]);
    expect(reviewedPlacementScores([undefined, 12], ["0", "0"], true)[0]).toBeNull();
  });

  it("corrects a name and a total without touching the submitted result", () => {
    const pending = reviewRace();
    const reviewed = correctedResult(pending, " track.synthetic ", ["player.ben", "player.evan"], [" Ben ", "Evan"], ["15", "18"]);
    expect(reviewed["placements"]).toEqual([
      { finishPosition: 1, observedPlayerName: "Ben", participantReference: { namespace: "player", value: "player.ben" },
        scoring: { racePoints: 15, totalBeforeRace: 15, totalAfterRace: 30, rankAfterRace: 1 } },
      { finishPosition: 2, observedPlayerName: "Evan", participantReference: { namespace: "player", value: "player.evan" },
        scoring: { racePoints: 12, totalBeforeRace: 18, totalAfterRace: 30, rankAfterRace: 1 } },
    ]);
    expect(reviewed["trackId"]).toBe("track.synthetic");
    // The flagged issue stays on the accepted result for the audit.
    expect(reviewed["verification"]).toEqual({
      status: "producer_check_passed",
      method: "tournament_manager_human_confirmation",
      issues: [{ code: "producer.review_needed", message: "total_score_mismatch: expected 30, OCR 31" }],
    });
    expect(pending.result["placements"]).toEqual(reviewRace().result["placements"]);
    expect(() => correctedResult(pending, "track.synthetic", ["player.ben", "player.evan"], ["Ben", "Evan"], ["", "18"]))
      .toThrow(/total before the race/u);
    expect(() => correctedResult(pending, "track.synthetic", ["player.ben", "player.evan"], ["Ben", " "], ["15", "18"]))
      .toThrow(/observed name/u);
    expect(() => correctedResult(pending, "track.synthetic", ["player.ben", "player.evan"], ["Ben", "x".repeat(65)], ["15", "18"]))
      .toThrow(/observed name/u);
  });

  it("names the producer's review issues only for a result that needs review", () => {
    expect(reviewIssueMessages(reviewRace().result)).toEqual(["total_score_mismatch: expected 30, OCR 31"]);
    expect(reviewIssueMessages({ verification: { status: "producer_check_passed" } })).toEqual([]);
    expect(reviewIssueMessages({})).toEqual([]);
  });

  describe("in the incoming review", () => {
    afterEach(() => { vi.unstubAllGlobals(); });

    async function mountReview() {
      const posted: unknown[] = [];
      vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
        if (url === "/v1/session/csrf") return Response.json({ headerName: "x-mk8dx-csrf", value: "proof" });
        if (url.endsWith("/evidence-records")) return Response.json({ records: [] });
        if (url.endsWith("/live-capture-delegations")) return Response.json({ delegations: [] });
        if (url.endsWith("/incoming-results")) return Response.json({ results: [reviewRace()] });
        if (url.endsWith("/actions/accept-group")) {
          posted.push(JSON.parse(String(init?.body)) as unknown);
          return Response.json({ raceResultIds: ["tournament_race_result.review"], tournamentRevision: 8 });
        }
        throw new Error(`unexpected ${url}`);
      }));
      const document = new FakeDocument();
      const container = document.createElement("div");
      const onChanged = vi.fn(async () => undefined);
      const controller = new AbortController();
      const members = [{ playerId: "player.ben" }, { playerId: "player.evan" }];
      await mountTournamentIncomingSection({
        document: document as never,
        container: container as never,
        signal: controller.signal,
        tournament: {
          summary: { tournamentId: "tournament.synthetic_feed", workflowStep: 5, revision: 7 },
          groups: [{ groupId: "tournament_group.feed_a", stage: "qualifier", name: "Group 1", tierKey: null, members, races: [] }],
          participants: [
            { playerId: "player.ben", username: "ben", displayName: "Ben" },
            { playerId: "player.evan", username: "evan", displayName: "Evan" },
          ],
        } as never,
        onChanged,
      });
      // The double has no option-to-select reflection: choose the group and the Players as the reviewer would.
      const card = reviewCard(container as unknown as FakeNode);
      const [groupSelect, benSelect, evanSelect] = descendants(card).filter((node) => node.tagName === "select");
      groupSelect!.value = "tournament_group.feed_a";
      benSelect!.value = "player.ben";
      evanSelect!.value = "player.evan";
      return { root: container as unknown as FakeNode, posted, onChanged, stop: () => controller.abort() };
    }

    const inputs = (root: FakeNode) => descendants(reviewCard(root))
      .filter((node) => node.tagName === "input");
    const text = (root: FakeNode) => descendants(root).map((node) => node.textContent ?? "").join("\n");

    it("shows the flag, recalculates as the reviewer types and sends the corrected totals", async () => {
      const { root, posted, onChanged, stop } = await mountReview();
      try {
        expect(text(root)).toContain("Flagged for review: total_score_mismatch: expected 30, OCR 31");
        // Inputs: race number, Track, then per placement the observed name and the total before the race, then the note.
        const [, , benName, benBefore, , evanBefore] = inputs(root);
        expect([benName!.value, benBefore!.value, evanBefore!.value]).toEqual(["Bne", "16", "18"]);
        expect(text(root)).toContain("Race points: 15 · total after race: 31 · rank: 1");
        benName!.value = "Ben";
        benBefore!.value = "15";
        benBefore!.dispatch("input");
        expect(text(root)).toContain("Race points: 15 · total after race: 30 · rank: 1 · submitted total was 31");
        // Evan's own total is unchanged, but the tie moves his rank up.
        expect(text(root).split("\n")).toContain("Race points: 12 · total after race: 30 · rank: 1");
        const confirm = descendants(root).find((node) => node.tagName === "button" && node.textContent === "Confirm Group 1 feed (1)");
        confirm!.click();
        await vi.waitFor(() => expect(onChanged).toHaveBeenCalledTimes(1));
        const body = posted[0] as { entries: { correctedResult: { placements: unknown[] } }[] };
        expect(body.entries[0]!.correctedResult.placements).toMatchObject([
          { observedPlayerName: "Ben", scoring: { totalBeforeRace: 15, totalAfterRace: 30, rankAfterRace: 1 } },
          { observedPlayerName: "Evan", scoring: { totalBeforeRace: 18, totalAfterRace: 30, rankAfterRace: 1 } },
        ]);
      } finally {
        stop();
      }
    });

    it("sends nothing while a total before the race is missing", async () => {
      const { root, posted, stop } = await mountReview();
      try {
        const before = inputs(root)[3]!;
        before.value = "";
        before.dispatch("input");
        expect(text(root)).toContain("enter a whole total before the race");
        descendants(root).find((node) => node.tagName === "button" && node.textContent === "Confirm Group 1 feed (1)")!.click();
        await Promise.resolve();
        expect(posted).toEqual([]);
        expect(text(root)).toContain("Enter a whole total before the race (0 or more) for every Player.");
      } finally {
        stop();
      }
    });
  });
});
