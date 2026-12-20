import {
  LIVE_CAPTURE_DELEGATION_DEFAULT_MINUTES,
  TournamentIncomingClient,
  type IncomingTournamentResult,
  type TournamentEvidenceRecord,
  type TournamentLiveCaptureDelegation,
} from "./tournament-incoming-client.js";
import type { TournamentDocument } from "./tournament-operation-client.js";
import { localized } from "./product-language.js";
import { displayTournamentGroupLabel } from "./tournaments-view-labels.js";
import {
  activeLiveCaptureDelegation,
  delegationMoment,
  liveCaptureDelegationPanel,
} from "./tournament-live-delegation-section.js";

type MountOptions = Readonly<{
  document: Document;
  container: HTMLElement;
  tournament: TournamentDocument;
  signal?: AbortSignal;
  participantAliases?: ReadonlyMap<string, readonly string[]>;
  confirmedMappings?: Map<string, string>;
  onChanged(): Promise<void>;
}>;

export type ProvisionalIncomingGroupSummary = Readonly<{
  groupId: string;
  races: number;
  connectionErrors: number;
  blocked: boolean;
  totals: readonly Readonly<{ observedPlayer: string; points: number }>[];
}>;

function row(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? value as Record<string, unknown>
    : {};
}

function input(document: Document, type = "text"): HTMLInputElement {
  const element = document.createElement("input");
  element.type = type;
  return element;
}

function label(document: Document, text: string, control: HTMLElement): HTMLLabelElement {
  const element = document.createElement("label");
  const title = document.createElement("span");
  title.textContent = text;
  element.append(title, control);
  return element;
}

function normalizedName(value: string): string {
  return value.normalize("NFKD").replace(/[\u0300-\u036f]/g, "")
    .toLocaleLowerCase().replace(/[^a-z0-9]/g, "");
}

function sourceName(sourceKind: string): string {
  if (sourceKind === "tournament_live_capture") return "Tournament Live";
  if (sourceKind === "recorded_video" || sourceKind === "tournament_recorded_video") return "Tournament Processor";
  if (sourceKind === "spreadsheet_import") return localized("Excel import", "Excel-import");
  return localized("Imported result", "Geïmporteerde uitslag");
}

function phaseForStep(step: number): "qualifier" | "final" {
  return step >= 7 ? "final" : "qualifier";
}

function suggestedGroupId(
  tournament: TournamentDocument,
  observedLabel: string,
  phase: "qualifier" | "final",
): string | null {
  const observed = normalizedName(observedLabel)
    .replace(/^groep/, "group")
    .replace(/^champion/, "kampioen");
  const eligible = tournament.groups.filter((group) => group.stage === phase);
  const exact = eligible.filter((group) => {
    const candidate = normalizedName(group.name)
      .replace(/^groep/, "group")
      .replace(/^champion/, "kampioen");
    return candidate === observed;
  });
  if (exact.length === 1) return exact[0]!.groupId;
  const number = observed.match(/(?:group)?(\d+)$/)?.[1];
  if (number !== undefined) {
    const numeric = eligible.filter((group) => normalizedName(group.name).match(/(\d+)$/)?.[1] === number);
    if (numeric.length === 1) return numeric[0]!.groupId;
  }
  return null;
}

function evidenceRecordCard(
  options: MountOptions,
  client: TournamentIncomingClient,
  evidence: TournamentEvidenceRecord,
  delegations: readonly TournamentLiveCaptureDelegation[] | null = null,
  nowMs: number = Date.now(),
): HTMLElement {
  const { document, tournament } = options;
  const card = document.createElement("article");
  card.className = "tournament-op__card tournament-op__evidence-card";
  const heading = document.createElement("h4");
  heading.textContent = `${sourceName(evidence.sourceKind)} · ${evidence.uploadedBy.displayName}`;
  const status = document.createElement("p");
  status.setAttribute("role", "status");
  const times = document.createElement("p");
  const started = evidence.startedAtMs === null ? localized("start unknown", "start onbekend") : new Date(evidence.startedAtMs).toLocaleString();
  const stopped = evidence.stoppedAtMs === null ? localized("stop unknown", "stop onbekend") : new Date(evidence.stoppedAtMs).toLocaleString();
  times.textContent = localized(
    `Recording: ${started} – ${stopped} · analysis ${evidence.analysisCompletedAtMs === null ? "not completed" : "completed"}`,
    `Opname: ${started} – ${stopped} · analyse ${evidence.analysisCompletedAtMs === null ? "niet voltooid" : "voltooid"}`,
  );
  const suggestion = document.createElement("p");
  suggestion.className = "tournament-op__hint";
  suggestion.textContent = evidence.suggestedTournamentId === tournament.summary.tournamentId
    ? localized("The uploader suggested this Tournament. You remain responsible for the final link.", "De uploader stelde dit toernooi voor. Jij bepaalt de definitieve koppeling.")
    : evidence.suggestedTournamentName === null
      ? localized("No Tournament was suggested by the uploader.", "De uploader heeft geen toernooi voorgesteld.")
      : localized(`The uploader suggested “${evidence.suggestedTournamentName}”; you are viewing this record as an alternative.`, `De uploader stelde “${evidence.suggestedTournamentName}” voor; je bekijkt deze opname als alternatief.`);
  card.append(heading, times, suggestion);

  const phase = evidence.live?.mappings[0]?.phase === "final" || evidence.live?.mappings[0]?.phase === "qualifier"
    ? evidence.live.mappings[0].phase
    : phaseForStep(tournament.summary.workflowStep);
  const observedGroups = evidence.groups.length > 0 ? evidence.groups : (evidence.live?.mappings ?? []).map((mapping) => ({
    observedGroupLabel: mapping.observedGroupLabel, races: 0, connectionErrors: 0, topThree: [],
  }));
  const mappings: Array<{ observedGroupLabel: string; select: HTMLSelectElement; phase: string }> = [];
  for (const observed of observedGroups) {
    const block = document.createElement("section");
    const summary = document.createElement("p");
    summary.textContent = `${observed.observedGroupLabel} · ${observed.races} ${localized("races", "races")} · ${observed.connectionErrors} ${localized("connection errors", "verbindingsfouten")}`;
    const topThree = document.createElement("p");
    topThree.className = "tournament-op__hint";
    topThree.textContent = observed.topThree.length === 0
      ? localized("Top 3 unavailable", "Top 3 niet beschikbaar")
      : `${localized("Top 3", "Top 3")}: ${observed.topThree.map((score, index) => `${index + 1}. ${score.observedPlayer} (${score.points})`).join(" · ")}`;
    const select = document.createElement("select");
    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = localized("Choose the matching group", "Kies de bijbehorende groep");
    select.append(placeholder);
    const existingMapping = evidence.live?.mappings.find((mapping) => mapping.observedGroupLabel === observed.observedGroupLabel);
    const proposed = existingMapping?.groupId ?? suggestedGroupId(tournament, observed.observedGroupLabel, phase);
    for (const group of tournament.groups.filter((candidate) => candidate.stage === phase)) {
      const option = document.createElement("option");
      option.value = group.groupId;
      const optionName = displayTournamentGroupLabel(group.name, group.tierKey);
      option.textContent = group.groupId === proposed
        ? `${optionName} — ${localized("suggested", "voorgesteld")}`
        : optionName;
      option.selected = group.groupId === proposed;
      select.append(option);
    }
    mappings.push({ observedGroupLabel: observed.observedGroupLabel, select, phase: existingMapping?.phase ?? phase });
    block.append(summary, topThree, label(document, localized("Link to group", "Koppelen aan groep"), select));
    card.append(block);
  }
  const uploaderDelegation = activeLiveCaptureDelegation(delegations, evidence.uploadedBy.userAccountId, nowMs);
  const withdrawnAtMs = evidence.live?.withdrawnAtMs ?? null;
  if (evidence.live?.status === "requested" && withdrawnAtMs !== null) {
    // The server refuses every roster match on a withdrawn feed, delegated or not, until the Director reopens it.
    status.textContent = localized(
      `You withdrew this live feed on ${delegationMoment(withdrawnAtMs)}. It stays off the public view: no roster match or capture delegation opens it again. Confirm the live routing below to put it back.`,
      `Je hebt deze live-feed op ${delegationMoment(withdrawnAtMs)} teruggetrokken. Hij blijft van de openbare weergave: geen rostermatch of capturedelegatie opent hem opnieuw. Bevestig hieronder de live-koppeling om hem terug te zetten.`,
    );
  } else if (evidence.live?.status === "requested") {
    status.textContent = uploaderDelegation === null
      ? localized(
        "Waiting for the Director. Nothing is public yet: a roster match alone never opens a live feed. Confirm the live routing below, or delegate live capture for this night to this account.",
        "Wacht op de toernooileider. Er is nog niets openbaar: een rostermatch alleen opent nooit een live-feed. Bevestig hieronder de live-koppeling, of delegeer de live-capture voor deze avond aan dit account.",
      )
      : localized(
        `This account holds your capture delegation until ${delegationMoment(uploaderDelegation.expiresAtMs)}. The next race whose names match the group list opens the public view; you can also confirm it now.`,
        `Dit account heeft jouw capturedelegatie tot ${delegationMoment(uploaderDelegation.expiresAtMs)}. De volgende race waarvan de namen bij de groepslijst passen, opent de openbare weergave; je kunt hem ook nu bevestigen.`,
      );
  } else if (evidence.live?.status === "active") {
    status.textContent = localized(
      "Live now: public viewers see in-game names and Total. Player linking follows after Stop.",
      "Nu live: openbare kijkers zien ingamenamen en Total. Player-koppeling volgt na Stop.",
    );
  } else if (evidence.live?.status === "stopping") {
    status.textContent = localized("Stop received; waiting for the final upload.", "Stop ontvangen; de laatste upload wordt afgewacht.");
  } else if (evidence.live?.status === "complete") {
    status.textContent = localized(
      "Live feed complete. Check the final totals, then link the observed names to Players.",
      "Live-feed voltooid. Controleer de eindtotalen en koppel daarna de waargenomen namen aan Players.",
    );
  } else if (evidence.status === "linked") {
    status.textContent = localized(
      "This record is linked. Its races remain available for review. If the layout changed, review the suggestions below and update the group links.",
      "Deze opname is gekoppeld. De races blijven beschikbaar voor controle. Controleer na een gewijzigde indeling de voorstellen hieronder en werk de groepskoppelingen bij.",
    );
  } else if (!evidence.complete) {
    status.textContent = localized("The run is still uploading or analysing and cannot be linked yet.", "De run wordt nog geüpload of geanalyseerd en kan nog niet worden gekoppeld.");
  } else if (mappings.length === 0 || tournament.groups.filter((group) => group.stage === phase).length === 0) {
    status.textContent = localized("Create the relevant Tournament groups first; this recording remains safely available.", "Maak eerst de betreffende toernooigroepen; deze opname blijft veilig beschikbaar.");
  } else {
    status.textContent = "";
  }
  if (evidence.live !== undefined && evidence.live.status !== "invalidated" && mappings.length > 0) {
    const liveButton = document.createElement("button");
    liveButton.type = "button";
    liveButton.className = "tt-auth__button tt-auth__button--primary";
    liveButton.textContent = evidence.live.status === "requested"
      ? localized("Confirm live routing manually", "Live-koppeling handmatig bevestigen")
      : localized("Repair live group links", "Live-groepskoppelingen herstellen");
    liveButton.addEventListener("click", () => {
      if (mappings.some((mapping) => mapping.select.value === "")) {
        status.textContent = localized("Choose one Tournament group for every sticker feed.", "Kies voor iedere stickerfeed één toernooigroep.");
        return;
      }
      if (new Set(mappings.map((mapping) => mapping.select.value)).size !== mappings.length) {
        status.textContent = localized("A Tournament group cannot use two live feeds.", "Een toernooigroep kan niet twee live-feeds gebruiken.");
        return;
      }
      liveButton.disabled = true;
      status.textContent = localized("Saving the checked live routing…", "Gecontroleerde live-routering opslaan…");
      void client.approveLiveAssociation(tournament.summary.tournamentId, evidence, mappings.map((mapping) => ({
        observedGroupLabel: mapping.observedGroupLabel,
        groupId: mapping.select.value,
        phase: mapping.phase,
      })), options.signal).then(options.onChanged).catch((error: unknown) => {
        status.textContent = error instanceof Error ? error.message : localized("The live routing could not be saved.", "De live-routering kon niet worden opgeslagen.");
        liveButton.disabled = false;
      });
    });
    card.append(liveButton);
  }
  // F05: the Director's shortcut for the capture operator whose feed waits here.
  if (evidence.live?.status === "requested" && withdrawnAtMs === null && delegations !== null && uploaderDelegation === null) {
    const delegateButton = document.createElement("button");
    delegateButton.type = "button";
    delegateButton.className = "tt-auth__button";
    delegateButton.textContent = localized(
      `Delegate live capture to ${evidence.uploadedBy.displayName} (12 hours)`,
      `Live-capture delegeren aan ${evidence.uploadedBy.displayName} (12 uur)`,
    );
    delegateButton.addEventListener("click", () => {
      delegateButton.disabled = true;
      status.textContent = localized("Saving the capture delegation…", "Capturedelegatie wordt opgeslagen…");
      void client.grantLiveCaptureDelegation(tournament.summary.tournamentId, {
        delegateUserAccountId: evidence.uploadedBy.userAccountId,
        expiresInMinutes: LIVE_CAPTURE_DELEGATION_DEFAULT_MINUTES,
      }, options.signal).then(options.onChanged).catch((error: unknown) => {
        status.textContent = error instanceof Error ? error.message
          : localized("The capture delegation could not be saved.", "De capturedelegatie kon niet worden opgeslagen.");
        delegateButton.disabled = false;
      });
    });
    card.append(delegateButton);
  }
  // F05: a feed on the public view can be taken off it; its evidence stays here.
  if (evidence.live !== undefined && ["active", "stopping", "complete"].includes(evidence.live.status) &&
      !(evidence.live.status === "stopping" && evidence.live.approvedAtMs === null)) {
    const withdrawButton = document.createElement("button");
    withdrawButton.type = "button";
    withdrawButton.className = "tt-auth__button";
    withdrawButton.textContent = localized("Withdraw this live feed", "Deze live-feed terugtrekken");
    let withdrawArmed = false;
    withdrawButton.addEventListener("click", () => {
      if (!withdrawArmed) {
        withdrawArmed = true;
        withdrawButton.textContent = localized("Click again to withdraw", "Klik nogmaals om terug te trekken");
        status.textContent = localized(
          "Withdrawing takes this feed off the public view at once. Its races stay here for review, and only you can open it again; a roster match cannot.",
          "Terugtrekken haalt deze feed direct van de openbare weergave. De races blijven hier voor controle en alleen jij kunt hem weer openen; een rostermatch niet.",
        );
        return;
      }
      withdrawButton.disabled = true;
      status.textContent = localized("Withdrawing the live feed…", "Live-feed wordt teruggetrokken…");
      void client.withdrawLiveAssociation(tournament.summary.tournamentId, evidence, options.signal)
        .then(options.onChanged).catch((error: unknown) => {
          status.textContent = error instanceof Error ? error.message
            : localized("The live feed could not be withdrawn.", "De live-feed kon niet worden teruggetrokken.");
          withdrawArmed = false;
          withdrawButton.textContent = localized("Withdraw this live feed", "Deze live-feed terugtrekken");
          withdrawButton.disabled = false;
        });
    });
    card.append(withdrawButton);
  }
  // A request that never went public (no approval was ever recorded) can be
  // retired; aborted runs otherwise stay here forever.
  if (evidence.live !== undefined && (evidence.live.status === "requested" ||
      (evidence.live.status === "stopping" && evidence.live.approvedAtMs === null))) {
    const dismissButton = document.createElement("button");
    dismissButton.type = "button";
    dismissButton.className = "tt-auth__button";
    dismissButton.textContent = localized("Dismiss this live request", "Deze Live-aanvraag negeren");
    let armed = false;
    dismissButton.addEventListener("click", () => {
      if (!armed) {
        armed = true;
        dismissButton.textContent = localized("Click again to dismiss", "Klik nogmaals om te negeren");
        status.textContent = localized(
          "Dismissing removes this live request from the list. It was never public and its races are not scored.",
          "Negeren haalt deze Live-aanvraag uit de lijst. Hij was nooit openbaar en de races tellen niet mee.",
        );
        return;
      }
      dismissButton.disabled = true;
      status.textContent = localized("Dismissing the live request…", "Live-aanvraag wordt genegeerd…");
      void client.dismissLiveRequest(tournament.summary.tournamentId, evidence, options.signal)
        .then(options.onChanged).catch((error: unknown) => {
          status.textContent = error instanceof Error ? error.message : localized("The live request could not be dismissed.", "De Live-aanvraag kon niet worden genegeerd.");
          armed = false;
          dismissButton.textContent = localized("Dismiss this live request", "Deze Live-aanvraag negeren");
          dismissButton.disabled = false;
        });
    });
    card.append(dismissButton);
  }
  if (evidence.complete && mappings.length > 0 &&
      tournament.groups.filter((group) => group.stage === phase).length > 0 &&
      evidence.status !== "uploading" && evidence.status !== "blocked") {
    const linkButton = document.createElement("button");
    linkButton.type = "button";
    linkButton.className = "tt-auth__button tt-auth__button--primary";
    linkButton.textContent = evidence.status === "linked"
      ? localized("Update reviewed group links", "Gecontroleerde groepskoppelingen bijwerken")
      : localized("Link reviewed recording", "Gecontroleerde opname koppelen");
    linkButton.addEventListener("click", () => {
      if (mappings.some((mapping) => mapping.select.value === "")) {
        status.textContent = localized("Choose a Tournament group for every recorded feed.", "Kies voor iedere opgenomen feed een toernooigroep.");
        return;
      }
      if (new Set(mappings.map((mapping) => mapping.select.value)).size !== mappings.length) {
        status.textContent = localized("Every recorded feed must map to a different Tournament group.", "Iedere opgenomen feed moet aan een andere toernooigroep worden gekoppeld.");
        return;
      }
      linkButton.disabled = true;
      status.textContent = localized("Linking races as pending evidence…", "Races worden als bewijs in afwachting gekoppeld…");
      void client.linkEvidenceRecord(tournament.summary.tournamentId, evidence, mappings.map((mapping) => ({
        observedGroupLabel: mapping.observedGroupLabel,
        groupId: mapping.select.value,
        phase,
      })), options.signal).then(options.onChanged).catch((error: unknown) => {
        status.textContent = error instanceof Error ? error.message : localized("The recording could not be linked.", "De opname kon niet worden gekoppeld.");
        linkButton.disabled = false;
      });
    });
    card.append(linkButton);
  }
  card.append(status);
  return card;
}

function exactSuggestedPlayer(
  options: MountOptions,
  observed: string,
  groupId: string,
): string | null {
  const normalized = normalizedName(observed);
  const remembered = options.confirmedMappings?.get(normalized);
  const group = options.tournament.groups.find((candidate) => candidate.groupId === groupId);
  const eligible = new Set(group?.members.map((member) => member.playerId) ?? []);
  if (remembered !== undefined && eligible.has(remembered)) return remembered;
  const matches = options.tournament.participants.filter((participant) => {
    if (!eligible.has(participant.playerId)) return false;
    const names = [participant.username, participant.displayName,
      ...(options.participantAliases?.get(participant.playerId) ?? [])];
    return names.some((name) => normalizedName(name) === normalized);
  });
  return matches.length === 1 ? matches[0]!.playerId : null;
}

export type ReviewedPlacementScore = Readonly<{
  racePoints: number;
  totalBeforeRace: number;
  totalAfterRace: number;
  rankAfterRace: number;
}>;

/**
 * The reviewed score of every placement: the total after the race is the
 * reviewed total before it plus the race points (unchanged when the race does
 * not count), and the rank is the competition rank of those totals. This is
 * the equation the API checks on acceptance (`validateScoringSemantics`), so a
 * reviewer corrects a misread cumulative total, never the race points.
 * Returns null for a row whose values cannot be used.
 */
export function reviewedPlacementScores(
  racePoints: readonly unknown[],
  totalsBefore: readonly string[],
  countsTowardStandings: boolean,
): readonly (ReviewedPlacementScore | null)[] {
  const after = racePoints.map((points, index) => {
    const text = totalsBefore[index]?.trim() ?? "";
    const before = /^\d+$/.test(text) ? Number(text) : Number.NaN;
    if (!Number.isSafeInteger(before) || typeof points !== "number" ||
        !Number.isSafeInteger(points) || points < 0) return null;
    const total = before + (countsTowardStandings ? points : 0);
    return Number.isSafeInteger(total) ? { racePoints: points, before, total } : null;
  });
  const totals = after.flatMap((entry) => entry === null ? [] : [entry.total]);
  return after.map((entry) => entry === null ? null : {
    racePoints: entry.racePoints,
    totalBeforeRace: entry.before,
    totalAfterRace: entry.total,
    rankAfterRace: 1 + totals.filter((total) => total > entry.total).length,
  });
}

/**
 * The result the Director accepts: Track, Player links, reviewed observed
 * names and reviewed totals. The submitted result is left untouched; the API
 * keeps it as the incoming evidence and validates this one before it writes.
 */
export function correctedResult(
  pending: IncomingTournamentResult,
  trackId: string,
  playerIds: readonly string[],
  names: readonly string[],
  totalsBefore: readonly string[],
): Readonly<Record<string, unknown>> {
  const result = { ...pending.result };
  const placementsValue = result["placements"];
  if (!Array.isArray(placementsValue)) throw new Error("The pending result has no placements.");
  const placements = placementsValue.map(row);
  const scores = reviewedPlacementScores(
    placements.map((placement) => row(placement["scoring"])["racePoints"]),
    totalsBefore,
    result["countsTowardStandings"] !== false,
  );
  if (scores.some((score) => score === null)) {
    throw new Error(localized(
      "Enter a whole total before the race (0 or more) for every Player. A result without race points cannot be accepted here; reject it.",
      "Vul voor elke speler een heel totaal vóór de race in (0 of meer). Een uitslag zonder racepunten kan hier niet worden geaccepteerd; wijs hem af.",
    ));
  }
  const trimmedNames = placements.map((_, index) => names[index]?.trim() ?? "");
  if (trimmedNames.some((name) => name.length < 1 || name.length > 64)) {
    throw new Error(localized(
      "Enter an observed name of 1 to 64 characters for every Player.",
      "Vul voor elke speler een waargenomen naam van 1 tot 64 tekens in.",
    ));
  }
  result["trackId"] = trackId.trim();
  // The issues stay with the accepted result: the audit shows what was flagged.
  result["verification"] = {
    ...row(result["verification"]),
    status: "producer_check_passed",
    method: "tournament_manager_human_confirmation",
  };
  result["placements"] = placements.map((placement, index) => {
    const score = scores[index]!;
    return {
      ...placement,
      observedPlayerName: trimmedNames[index]!,
      participantReference: { namespace: "player", value: playerIds[index] ?? "" },
      scoring: {
        ...row(placement["scoring"]),
        totalBeforeRace: score.totalBeforeRace,
        totalAfterRace: score.totalAfterRace,
        rankAfterRace: score.rankAfterRace,
      },
    };
  });
  return result;
}

/** The review messages a producer attached to a result (e.g. a total-score mismatch). */
export function reviewIssueMessages(result: Readonly<Record<string, unknown>>): readonly string[] {
  const verification = row(result["verification"]);
  if (verification["status"] !== "needs_review" && verification["status"] !== "producer_check_failed") return [];
  const issues = Array.isArray(verification["issues"]) ? verification["issues"] : [];
  return issues.map((issue) => row(issue)["message"])
    .filter((message): message is string => typeof message === "string" && message.trim() !== "");
}

export function provisionalIncomingGroupSummaries(
  incoming: readonly IncomingTournamentResult[],
): readonly ProvisionalIncomingGroupSummary[] {
  const groups = new Map<string, { races: number; maximumSegment: number; totals: Map<string, number> }>();
  for (const entry of incoming.filter((candidate) => candidate.status === "pending" && candidate.suggestedGroupId !== null)) {
    const groupId = entry.suggestedGroupId!;
    const aggregate = groups.get(groupId) ?? { races: 0, maximumSegment: 1, totals: new Map<string, number>() };
    aggregate.races += 1;
    const segment = Number(entry.result["scoringSegment"] ?? 1);
    if (Number.isSafeInteger(segment) && segment > aggregate.maximumSegment) aggregate.maximumSegment = segment;
    const placements = entry.result["placements"];
    if (Array.isArray(placements)) {
      for (const value of placements) {
        const placement = row(value);
        const reference = row(placement["participantReference"]);
        const scoring = row(placement["scoring"]);
        const observed = typeof placement["observedPlayerName"] === "string"
          ? placement["observedPlayerName"]
          : typeof reference["value"] === "string" ? reference["value"] : "Unknown Player";
        const points = Number(scoring["racePoints"] ?? 0);
        if (Number.isSafeInteger(points) && points >= 0) {
          aggregate.totals.set(observed, (aggregate.totals.get(observed) ?? 0) + points);
        }
      }
    }
    groups.set(groupId, aggregate);
  }
  return [...groups].map(([groupId, aggregate]) => ({
    groupId,
    races: aggregate.races,
    connectionErrors: aggregate.maximumSegment - 1,
    blocked: aggregate.maximumSegment - 1 > 3,
    totals: [...aggregate.totals].map(([observedPlayer, points]) => ({ observedPlayer, points }))
      .sort((left, right) => right.points - left.points || left.observedPlayer.localeCompare(right.observedPlayer)),
  }));
}

type PendingCardHandle = Readonly<{
  element: HTMLElement;
  group: HTMLSelectElement;
  draft(): Readonly<{
    incomingResultId: string;
    expectedRevision: number;
    raceNumber: number;
    correctedResult: Readonly<Record<string, unknown>>;
    occurredAtMs?: number;
  }>;
  rememberMappings(): void;
  setStatus(message: string): void;
}>;

function pendingCard(
  options: MountOptions,
  client: TournamentIncomingClient,
  pending: IncomingTournamentResult,
  blockedByResetLimit = false,
): PendingCardHandle {
  const { document, tournament } = options;
  const card = document.createElement("article");
  card.className = "tournament-op__card tournament-op__incoming-card";
  const title = document.createElement("h4");
  const result = pending.result;
  title.textContent = `${sourceName(pending.sourceKind)} · ${localized("race", "race")} ${String(result["raceNumber"] ?? "?")} · ${localized("Needs review", "Moet worden gecontroleerd")}`;
  const meta = document.createElement("p");
  meta.textContent = `${pending.capturedAtMs === null ? localized("Time unknown", "Tijd onbekend") : new Date(pending.capturedAtMs).toLocaleString()}${pending.duplicateWarning ? localized(" · Likely duplicate: review existing race", " · Waarschijnlijk dubbel: controleer de bestaande race") : ""}`;
  if (pending.duplicateWarning) meta.className = "tournament-op__warning";

  const group = document.createElement("select");
  const activePhase = phaseForStep(tournament.summary.workflowStep);
  for (const tournamentGroup of tournament.groups.filter((candidate) => candidate.stage === activePhase)) {
    const option = document.createElement("option");
    option.value = tournamentGroup.groupId;
    option.textContent = `${tournamentGroup.stage} · ${tournamentGroup.name}`;
    option.selected = pending.suggestedGroupId === tournamentGroup.groupId;
    group.append(option);
  }
  const raceNumber = input(document, "number");
  raceNumber.min = "1";
  raceNumber.max = "64";
  const selectedGroup = tournament.groups.find((candidate) => candidate.groupId === group.value) ??
    tournament.groups.find((candidate) => candidate.stage === activePhase);
  raceNumber.value = String(pending.suggestedRaceNumber ?? ((selectedGroup?.races.length ?? 0) + 1));
  const track = input(document);
  track.value = typeof result["trackId"] === "string" ? result["trackId"] : "";

  const issueMessages = reviewIssueMessages(result);
  const reviewNotice = document.createElement("p");
  reviewNotice.className = "tournament-op__warning";
  reviewNotice.textContent = issueMessages.length === 0 ? "" : localized(
    `Flagged for review: ${issueMessages.join(" · ")}. Check the names and totals against the recording; correct the total before the race where it was misread.`,
    `Gemarkeerd voor controle: ${issueMessages.join(" · ")}. Controleer de namen en totalen met de opname; corrigeer het totaal vóór de race waar het verkeerd is gelezen.`,
  );

  const placements = Array.isArray(result["placements"]) ? result["placements"] : [];
  const countsTowardStandings = result["countsTowardStandings"] !== false;
  const observedNames: string[] = [];
  const names: HTMLInputElement[] = [];
  const totalsBefore: HTMLInputElement[] = [];
  const scoreNotes: HTMLParagraphElement[] = [];
  const racePoints = placements.map((placementValue) => row(row(placementValue)["scoring"])["racePoints"]);
  const submittedAfter = placements.map((placementValue) => row(row(placementValue)["scoring"])["totalAfterRace"]);
  // Recalculate every row on each edit: one corrected total can change every rank.
  const refreshScores = (): void => {
    const scores = reviewedPlacementScores(racePoints, totalsBefore.map((before) => before.value), countsTowardStandings);
    scores.forEach((score, index) => {
      const note = scoreNotes[index]!;
      const points = typeof racePoints[index] === "number" ? String(racePoints[index]) : "?";
      const submitted = typeof submittedAfter[index] === "number" ? submittedAfter[index] as number : null;
      if (score === null) {
        note.className = "tournament-op__warning";
        note.textContent = localized(
          `Race points: ${points} · enter a whole total before the race to calculate the total after it.`,
          `Racepunten: ${points} · vul een heel totaal vóór de race in om het totaal erna te berekenen.`,
        );
        return;
      }
      const changed = submitted !== null && submitted !== score.totalAfterRace;
      note.className = changed ? "tournament-op__warning" : "tournament-op__hint";
      note.textContent = changed
        ? localized(
          `Race points: ${score.racePoints} · total after race: ${score.totalAfterRace} · rank: ${score.rankAfterRace} · submitted total was ${submitted}`,
          `Racepunten: ${score.racePoints} · totaal na race: ${score.totalAfterRace} · positie: ${score.rankAfterRace} · aangeleverd totaal was ${submitted}`,
        )
        : localized(
          `Race points: ${score.racePoints} · total after race: ${score.totalAfterRace} · rank: ${score.rankAfterRace}`,
          `Racepunten: ${score.racePoints} · totaal na race: ${score.totalAfterRace} · positie: ${score.rankAfterRace}`,
        );
    });
  };
  const mappings = placements.map((placementValue, index) => {
    const placement = row(placementValue);
    const reference = row(placement["participantReference"]);
    const select = document.createElement("select");
    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = localized("Choose Player", "Kies een speler");
    select.append(placeholder);
    const observed = typeof placement["observedPlayerName"] === "string"
      ? placement["observedPlayerName"]
      : typeof reference["value"] === "string" ? reference["value"] : `Position ${index + 1}`;
    observedNames.push(observed);
    const name = input(document);
    name.maxLength = 64;
    name.value = observed;
    names.push(name);
    const before = input(document, "number");
    before.min = "0";
    before.step = "1";
    before.inputMode = "numeric";
    const submittedBefore = row(placement["scoring"])["totalBeforeRace"];
    before.value = typeof submittedBefore === "number" ? String(submittedBefore) : "";
    before.addEventListener("input", refreshScores);
    totalsBefore.push(before);
    const scoreNote = document.createElement("p");
    scoreNotes.push(scoreNote);
    const suggestion = exactSuggestedPlayer(options, observed, group.value);
    for (const participant of tournament.participants) {
      const option = document.createElement("option");
      option.value = participant.playerId;
      option.textContent = participant.playerId === suggestion
        ? `${participant.displayName} — ${localized("suggested match", "voorgestelde koppeling")}`
        : participant.displayName;
      option.selected = (reference["namespace"] === "player" && reference["value"] === participant.playerId) ||
        (reference["namespace"] !== "player" && participant.playerId === suggestion);
      select.append(option);
    }
    const position = String(placement["finishPosition"] ?? index + 1);
    // One row per placement: what was read, who it is, and the total it starts from.
    const placementRow = document.createElement("div");
    placementRow.className = "tournament-op__incoming-placement";
    placementRow.append(
      label(document, `${position}. ${localized("Observed name", "Waargenomen naam")}`, name),
      label(document, `${position}. ${localized("Player", "Speler")}`, select),
      label(document, `${position}. ${localized("Total before race", "Totaal vóór race")}`, before),
      scoreNote,
    );
    card.append(placementRow);
    return select;
  });
  refreshScores();
  const reviewedResult = (): Readonly<Record<string, unknown>> => correctedResult(
    pending, track.value, mappings.map((mapping) => mapping.value),
    names.map((name) => name.value), totalsBefore.map((before) => before.value),
  );

  const reason = input(document);
  reason.value = localized("Confirmed by the Director", "Bevestigd door de Directeur");
  const actions = document.createElement("div");
  actions.className = "tournament-op__toolbar";
  const accept = document.createElement("button");
  accept.type = "button";
  accept.className = "tt-auth__button tt-auth__button--primary";
  accept.textContent = localized("Accept confirmed result", "Bevestigde uitslag accepteren");
  accept.disabled = blockedByResetLimit;
  const reject = document.createElement("button");
  reject.type = "button";
  reject.className = "tt-auth__button";
  reject.textContent = localized("Reject", "Afwijzen");
  const status = document.createElement("p");
  status.setAttribute("role", "status");
  if (blockedByResetLimit) {
    status.textContent = localized(
      "Confirmation is blocked because this group contains more than three connection resets. Correct the desktop session first; no segments were discarded.",
      "Bevestiging is geblokkeerd omdat deze groep meer dan drie verbindingsherstarts bevat. Corrigeer eerst de desktopsessie; er zijn geen scoredelen verwijderd.",
    );
  }
  const batchManaged = pending.suggestedGroupId !== null && tournament.groups.some(
    (candidate) => candidate.groupId === pending.suggestedGroupId && candidate.stage === activePhase,
  );
  if (batchManaged && !blockedByResetLimit) {
    status.textContent = localized(
      "Map and review this race, then confirm the complete group feed with the button above.",
      "Koppel en controleer deze race en bevestig daarna de volledige groepsfeed met de knop hierboven.",
    );
  }

  accept.addEventListener("click", () => {
    const selectedRace = Number(raceNumber.value);
    const groupPlayerIds = new Set(tournament.groups.find((candidate) => candidate.groupId === group.value)
      ?.members.map((member) => member.playerId) ?? []);
    if (group.value === "" || !Number.isSafeInteger(selectedRace) || track.value.trim() === "" ||
        mappings.some((mapping) => mapping.value === "" || !groupPlayerIds.has(mapping.value))) {
      status.textContent = localized(
        "Choose the group, race number, Track, and every Player from that group.",
        "Kies de groep, het racenummer, het circuit en elke speler uit die groep.",
      );
      return;
    }
    let reviewed: Readonly<Record<string, unknown>>;
    try {
      reviewed = reviewedResult();
    } catch (error) {
      status.textContent = error instanceof Error ? error.message : String(error);
      return;
    }
    accept.disabled = true;
    void client.accept(pending, {
      tournamentRevision: tournament.summary.revision,
      groupId: group.value,
      raceNumber: selectedRace,
      correctedResult: reviewed,
      ...(pending.occurredAtMs === null ? {} : { occurredAtMs: pending.occurredAtMs }),
      reason: reason.value,
    }, options.signal).then(() => {
      mappings.forEach((mapping, index) => options.confirmedMappings?.set(
        normalizedName(observedNames[index]!), mapping.value,
      ));
      return options.onChanged();
    }).catch((error: unknown) => {
      status.textContent = error instanceof Error ? error.message : "The result could not be accepted.";
      accept.disabled = false;
    });
  });
  reject.addEventListener("click", () => {
    const rejectionReason = prompt(localized(
      "Why is this incoming result rejected?",
      "Waarom wordt deze binnenkomende uitslag afgewezen?",
    ));
    if (rejectionReason === null || rejectionReason.trim().length < 1) return;
    reject.disabled = true;
    void client.reject(pending, rejectionReason, options.signal).then(options.onChanged).catch((error: unknown) => {
      status.textContent = error instanceof Error ? error.message : "The result could not be rejected.";
      reject.disabled = false;
    });
  });

  if (!batchManaged) actions.append(accept);
  actions.append(reject);
  card.prepend(title, meta, ...(reviewNotice.textContent === "" ? [] : [reviewNotice]), label(document, localized("Group / phase", "Groep / fase"), group), label(document, localized("Race number", "Racenummer"), raceNumber), label(document, localized("Track", "Circuit"), track));
  card.append(label(document, localized("Review note", "Controlenotitie"), reason), actions, status);
  return {
    element: card,
    group,
    draft() {
      const selectedRace = Number(raceNumber.value);
      const groupPlayerIds = new Set(tournament.groups.find((candidate) => candidate.groupId === group.value)
        ?.members.map((member) => member.playerId) ?? []);
      if (group.value === "" || !Number.isSafeInteger(selectedRace) || track.value.trim() === "" ||
          mappings.some((mapping) => mapping.value === "" || !groupPlayerIds.has(mapping.value))) {
        throw new Error("Choose the group, race number, Track, and every Player from that group before confirming this feed.");
      }
      return {
        incomingResultId: pending.incomingResultId,
        expectedRevision: pending.revision,
        raceNumber: selectedRace,
        correctedResult: (() => {
          try {
            return reviewedResult();
          } catch (error) {
            // Say it on this race's card as well: the batch reports on the first card only.
            status.textContent = error instanceof Error ? error.message : String(error);
            throw error;
          }
        })(),
        ...(pending.occurredAtMs === null ? {} : { occurredAtMs: pending.occurredAtMs }),
      };
    },
    rememberMappings() {
      mappings.forEach((mapping, index) => options.confirmedMappings?.set(
        normalizedName(observedNames[index]!), mapping.value,
      ));
    },
    setStatus(message) { status.textContent = message; },
  };
}

/** How often the visible Step 5/9 view re-reads the capture delegations. */
export const LIVE_DELEGATION_REFRESH_MS = 30_000;

/** What the delegation panel shows: each delegation, and whether it is still in force. */
export function liveCaptureDelegationSignature(
  delegations: readonly TournamentLiveCaptureDelegation[] | null,
  nowMs: number,
): string {
  if (delegations === null) return "unavailable";
  return delegations.map((delegation) => `${delegation.delegationId}:${delegation.status}:` +
    `${delegation.status === "active" && delegation.expiresAtMs > nowMs ? "in-force" : "ended"}`).join("|");
}

export async function mountTournamentIncomingSection(options: MountOptions): Promise<void> {
  const { document, container, tournament } = options;
  const section = document.createElement("section");
  section.className = "tournament-op__section tournament-score-incoming";
  const scoreStep = tournament.summary.workflowStep >= 7 ? 9 : 5;
  const atScoreStep = tournament.summary.workflowStep === 5 || tournament.summary.workflowStep === 9;
  const step = scoreStep;
  const groupNameEnglish = step === 9 ? "final group" : "qualifier group";
  const groupNameDutch = step === 9 ? "finalegroep" : "kwalificatiegroep";
  const heading = document.createElement("h3");
  heading.textContent = localized(
    `Step ${step} · Tournament Live / Processor incoming results`,
    `Stap ${step} · Binnenkomende uitslagen van Tournament Live / Processor`,
  );
  const intro = document.createElement("p");
  intro.textContent = localized(
    "The capture operator selects this Tournament and a different current group for each sticker-named feed before Start. Race 1 opens the public View automatically only for a feed from you, an administrator or an account you delegated live capture to; other feeds wait for you. Scores still wait for your Player and full group review after Stop.",
    "De capture-operator selecteert dit toernooi en vóór START voor iedere feed met stickernaam een andere actuele groep. Race 1 opent de openbare View alleen automatisch voor een feed van jou, een beheerder of een account waaraan jij de live-capture hebt gedelegeerd; andere feeds wachten op jou. Scores wachten na STOP nog op jouw Player-koppeling en volledige groepscontrole.",
  );
  container.append(section);
  try {
    const client = new TournamentIncomingClient();
    const evidenceRecords = await client.listEvidenceRecords(tournament.summary.tournamentId, options.signal);
    // A failed delegation read must not hide the recordings: the panel says so and feeds keep waiting.
    const delegations = await client.listLiveCaptureDelegations(tournament.summary.tournamentId, options.signal)
      .catch((error: unknown) => {
        if (options.signal?.aborted === true) throw error;
        return null;
      });
    const nowMs = Date.now();
    const evidenceHeading = document.createElement("h4");
    evidenceHeading.textContent = localized(
      `Available Tournament Live recordings (${evidenceRecords.length})`,
      `Beschikbare Tournament Live-opnamen (${evidenceRecords.length})`,
    );
    section.append(evidenceHeading, intro);
    if (evidenceRecords.length === 0) {
      const evidenceEmpty = document.createElement("p");
      evidenceEmpty.className = "tournament-score-incoming__empty";
      evidenceEmpty.textContent = localized(
        "No completed recording is available yet.",
        "Er is nog geen voltooide opname beschikbaar.",
      );
      section.append(evidenceEmpty);
    } else {
      for (const evidenceRecord of evidenceRecords) {
        section.append(evidenceRecordCard(options, client, evidenceRecord, delegations, nowMs));
      }
    }
    section.append(liveCaptureDelegationPanel({
      document, client, tournamentId: tournament.summary.tournamentId, delegations, evidenceRecords, nowMs,
      onChanged: options.onChanged,
      ...(options.signal === undefined ? {} : { signal: options.signal }),
    }));
    section.append(heading);
    const incoming = await client.list(tournament.summary.tournamentId, options.signal);
    const activeStage = phaseForStep(tournament.summary.workflowStep);
    const pending = incoming.filter((result) => result.status === "pending" &&
      (result.suggestedPhase === null || result.suggestedPhase === activeStage));
    if (!atScoreStep && pending.length > 0) {
      const deferred = document.createElement("p");
      deferred.className = "tournament-op__hint";
      deferred.textContent = localized(
        `These races remain available. Continue or return to Step ${scoreStep} to reconcile Players, Track and order and accept the scores.`,
        `Deze races blijven beschikbaar. Ga door of terug naar Stap ${scoreStep} om spelers, circuit en volgorde te controleren en de scores te accepteren.`,
      );
      section.append(deferred);
    }
    if (pending.length === 0) {
      const empty = document.createElement("p");
      empty.className = "tournament-score-incoming__empty";
      empty.textContent = localized(
        `Nothing is waiting yet. In Tournament Live connect to this Tournament and select the correct ${groupNameEnglish} for every feed. Connected results appear here automatically and do not count until accepted.`,
        `Er staat nog niets klaar. Verbind Tournament Live met dit toernooi en selecteer voor iedere feed de juiste ${groupNameDutch}. Verbonden uitslagen verschijnen hier automatisch en tellen pas mee na acceptatie.`,
      );
      section.append(empty);
    } else if (atScoreStep) {
      const count = document.createElement("strong");
      count.textContent = localized(`${pending.length} waiting`, `${pending.length} in afwachting`);
      section.append(count);
      const summaries = provisionalIncomingGroupSummaries(pending);
      for (const summary of summaries) {
        const group = tournament.groups.find((candidate) => candidate.groupId === summary.groupId);
        const provisional = document.createElement("p");
        provisional.className = summary.blocked ? "tournament-op__warning" : "tournament-op__hint";
        provisional.textContent = localized(
          `${group?.name ?? summary.groupId} · provisional feed: ${summary.races} race(s), ${summary.connectionErrors} connection error(s)`,
          `${group?.name ?? summary.groupId} · voorlopige feed: ${summary.races} race(s), ${summary.connectionErrors} verbindingsfout(en)`,
        ) +
          `${summary.totals.length === 0 ? "" : ` · ${summary.totals.map((row) => `${row.observedPlayer} ${row.points}`).join(" · ")}`}` +
          `${summary.blocked ? " · BLOCKED: more than 3 resets; review the desktop session instead of truncating it." : ""}`;
        section.append(provisional);
      }
      const blockedGroups = new Set(summaries.filter((summary) => summary.blocked).map((summary) => summary.groupId));
      const grouped = new Map<string | null, IncomingTournamentResult[]>();
      for (const result of pending) {
        const validSuggestion = tournament.groups.some((group) =>
          group.groupId === result.suggestedGroupId && group.stage === activeStage)
          ? result.suggestedGroupId : null;
        grouped.set(validSuggestion, [...(grouped.get(validSuggestion) ?? []), result]);
      }
      for (const [suggestedGroupId, results] of grouped) {
        const handles = results.map((result) => pendingCard(options, client, result,
          suggestedGroupId !== null && blockedGroups.has(suggestedGroupId)));
        if (suggestedGroupId !== null && !blockedGroups.has(suggestedGroupId) && handles.length > 0) {
          const existingGroup = tournament.groups.find((group) => group.groupId === suggestedGroupId);
          const existingMaximumRace = existingGroup?.races.reduce(
            (maximum, race) => Math.max(maximum, race.raceNumber), 0,
          ) ?? 0;
          const incomingRaceNumbers = results.map((result) => result.suggestedRaceNumber)
            .filter((raceNumber): raceNumber is number => raceNumber !== null)
            .sort((left, right) => left - right);
          const overlapsExisting = results.some((result) =>
            result.suggestedRaceNumber !== null && existingGroup?.races.some(
              (race) => race.raceNumber === result.suggestedRaceNumber,
            ));
          const completeReplacement = overlapsExisting && existingMaximumRace > 0 &&
            incomingRaceNumbers.length === results.length &&
            incomingRaceNumbers.length >= existingMaximumRace &&
            incomingRaceNumbers.every((raceNumber, index) => raceNumber === index + 1);
          const confirmGroup = document.createElement("button");
          confirmGroup.type = "button";
          confirmGroup.className = "tt-auth__button tt-auth__button--primary";
          const groupName = existingGroup === undefined ? localized("group", "groep") : displayTournamentGroupLabel(existingGroup.name, existingGroup.tierKey);
          confirmGroup.textContent = completeReplacement
            ? localized(`Replace complete ${groupName} feed (${handles.length})`, `Volledige feed van ${groupName} vervangen (${handles.length})`)
            : localized(`Confirm ${groupName} feed (${handles.length})`, `Feed van ${groupName} bevestigen (${handles.length})`);
          if (overlapsExisting && !completeReplacement) {
            confirmGroup.disabled = true;
            const warning = document.createElement("p");
            warning.className = "tournament-op__warning";
            warning.textContent = localized(
              "This feed overlaps accepted races but is not a complete replacement from race 1. Reject it or upload the complete group feed.",
              "Deze feed overlapt geaccepteerde races, maar is geen volledige vervanging vanaf race 1. Wijs hem af of upload de volledige groepsfeed.",
            );
            section.append(warning);
          }
          confirmGroup.addEventListener("click", () => {
            try {
              if (completeReplacement && !globalThis.confirm(localized(
                `Replace every accepted race in ${groupName} with this reviewed ${handles.length}-race feed? Existing races remain in the audit history but no longer count toward standings.`,
                `Alle geaccepteerde races in ${groupName} vervangen door deze gecontroleerde feed met ${handles.length} races? Bestaande races blijven in de auditgeschiedenis, maar tellen niet meer mee voor de stand.`,
              ))) return;
              const entries = handles.map((handle) => {
                if (handle.group.value !== suggestedGroupId) throw new Error("Every result in the batch must stay in the same group.");
                return handle.draft();
              });
              confirmGroup.disabled = true;
              void client.acceptGroup({
                tournamentRevision: tournament.summary.revision,
                groupId: suggestedGroupId,
                entries,
                ...(completeReplacement ? { replaceExisting: true } : {}),
                reason: completeReplacement
                  ? "Complete group feed replacement confirmed by Tournament operator"
                  : "Complete group feed confirmed by Tournament operator",
              }, options.signal).then(() => {
                handles.forEach((handle) => handle.rememberMappings());
                return options.onChanged();
              }).catch((error: unknown) => {
                handles[0]!.setStatus(error instanceof Error ? error.message : "The group feed could not be confirmed.");
                confirmGroup.disabled = false;
              });
            } catch (error) {
              handles[0]!.setStatus(error instanceof Error ? error.message : "Complete every mapping first.");
            }
          });
          section.append(confirmGroup);
        }
        for (const handle of handles) section.append(handle.element);
      }
    }
    let signature = [
      ...pending.map((result) => `result:${result.incomingResultId}:${result.revision}:${result.status}`),
      ...evidenceRecords.map((record) => `record:${record.recordId}:${record.revision}:${record.status}`),
    ].join("|");
    // The feed is polled because race-day results arrive from another client.
    // Two fixed 5 s calls for as long as the page is open cost 1440 requests an
    // hour per operator, most of them answering "nothing changed", and they
    // kept running while the operator was in Excel. So: nothing while the tab
    // is hidden, an immediate catch-up when it comes back, and a back-off from
    // 5 s to 20 s over quiet polls that any change resets. Race-day
    // responsiveness is unchanged - the first arrival snaps the interval back.
    const fastPeriodMs = 5_000;
    const slowPeriodMs = 20_000;
    const quietPollsBeforeBackOff = 6;
    let quietPolls = 0;
    // The delegation panel refreshes on the same visible-only loop, but at most
    // every 30 s: a delegation that expires or is issued or revoked elsewhere
    // (another Director tab, the app) shows up without a reload. A failed read
    // keeps what the panel shows.
    let delegationSignature = liveCaptureDelegationSignature(delegations, nowMs);
    let delegationsReadAtMs = nowMs;
    let timer: ReturnType<typeof globalThis.setTimeout> | undefined;
    let stopped = false;
    const periodMs = (): number =>
      quietPolls >= quietPollsBeforeBackOff ? slowPeriodMs : fastPeriodMs;
    const schedule = (delayMs = periodMs()): void => {
      if (stopped) { return; }
      timer = globalThis.setTimeout(() => { void tick(); }, delayMs);
    };
    const tick = async (): Promise<void> => {
      if (stopped) { return; }
      if (globalThis.document?.visibilityState === "hidden") { schedule(); return; }
      try {
        const readDelegations = Date.now() - delegationsReadAtMs >= LIVE_DELEGATION_REFRESH_MS;
        const [latest, latestRecords, latestDelegations] = await Promise.all([
          client.list(tournament.summary.tournamentId, options.signal),
          client.listEvidenceRecords(tournament.summary.tournamentId, options.signal),
          readDelegations
            ? client.listLiveCaptureDelegations(tournament.summary.tournamentId, options.signal).catch(() => undefined)
            : Promise.resolve(undefined),
        ]);
        if (readDelegations) {
          delegationsReadAtMs = Date.now();
          const nextDelegations = latestDelegations === undefined ? delegationSignature
            : liveCaptureDelegationSignature(latestDelegations, delegationsReadAtMs);
          if (nextDelegations !== delegationSignature) {
            delegationSignature = nextDelegations;
            quietPolls = 0;
            await options.onChanged();
            return;
          }
        }
        const next = [
          ...latest.filter((result) => result.status === "pending" &&
            (result.suggestedPhase === null || result.suggestedPhase === activeStage))
            .map((result) => `result:${result.incomingResultId}:${result.revision}:${result.status}`),
          ...latestRecords.map((record) => `record:${record.recordId}:${record.revision}:${record.status}`),
        ].join("|");
        if (next !== signature) {
          signature = next;
          quietPolls = 0;
          await options.onChanged();
          return;
        }
        quietPolls += 1;
      } catch { /* a failed poll is not an operator-facing error */ }
      schedule();
    };
    const wake = (): void => {
      if (stopped || globalThis.document?.visibilityState === "hidden") { return; }
      // Coming back to the tab is exactly when the operator wants the truth.
      quietPolls = 0;
      if (timer !== undefined) { globalThis.clearTimeout(timer); }
      schedule(0);
    };
    globalThis.document?.addEventListener("visibilitychange", wake);
    schedule();
    options.signal?.addEventListener("abort", () => {
      stopped = true;
      if (timer !== undefined) { globalThis.clearTimeout(timer); }
      globalThis.document?.removeEventListener("visibilitychange", wake);
    }, { once: true });
  } catch (error) {
    if (options.signal?.aborted === true) return;
    const message = document.createElement("p");
    message.textContent = error instanceof Error
      ? error.message
      : localized("Incoming results could not be loaded.", "Binnenkomende uitslagen konden niet worden geladen.");
    section.append(message);
  }
}
