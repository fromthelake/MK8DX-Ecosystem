import {
  IMPLAUSIBLE_TIME_MESSAGE,
  isImplausiblyFast,
  type WorldRecordTimes,
} from "./world-record-plausibility.js";

const submissionIdPattern =
  /^user_submission\.time\.[A-Za-z0-9][A-Za-z0-9_-]{5,127}$/;
const playerIdPattern = /^player\.[a-z0-9]+(?:[._-][a-z0-9]+)*$/;
const assetPatterns = {
  track: /^track\.[a-z0-9]+(?:_[a-z0-9]+)*$/,
  character: /^character\.[a-z0-9]+(?:_[a-z0-9]+)*$/,
  characterVariant:
    /^character_variant\.[a-z0-9]+(?:_[a-z0-9]+)*\.[0-9]{3}_[a-z0-9]+(?:_[a-z0-9]+)*$/,
  body: /^body\.[a-z0-9]+(?:_[a-z0-9]+)*$/,
  bodyVariant:
    /^body_variant\.[a-z0-9]+(?:_[a-z0-9]+)*\.[0-9]{3}_[a-z0-9]+(?:_[a-z0-9]+)*$/,
  tire: /^tire\.[a-z0-9]+(?:_[a-z0-9]+)*$/,
  glider: /^glider\.[a-z0-9]+(?:_[a-z0-9]+)*$/,
  gliderVariant:
    /^glider_variant\.[a-z0-9]+(?:_[a-z0-9]+)*\.[0-9]{3}_[a-z0-9]+(?:_[a-z0-9]+)*$/,
  country: /^country\.[a-z]{2}$/,
} as const;
const mediaTypePattern =
  /^[a-z0-9][a-z0-9!#$&^_.+-]*\/[a-z0-9][a-z0-9!#$&^_.+-]*$/;
const sha256Pattern = /^[a-f0-9]{64}$/;
const keyVersionPattern = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;
const maxEpochMs = 253_402_300_799_999;
// The https origin of another community (ADR-0225): scheme, lower-case host (or a bracketed IPv6
// address) and an optional port, nothing after it. The JSON schema states the same pattern.
const carriedOriginPattern =
  /^https:\/\/(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*|\[[0-9a-f:.]{2,45}\])(?::[0-9]{1,5})?$/;

export type TimeTrialPlayerReference = Readonly<{
  namespace:
    | "player"
    | "legacy_firebase_user"
    | "producer_local_profile"
    | "unresolved_observation";
  value: string;
}>;

export type TimeTrialLap = Readonly<{
  lapNumber: number;
  timeMs: number;
  coinsCollected?: number;
  mushroomsUsed?: number;
  confidence?: number;
}>;

export type TimeTrialLoadout = Readonly<{
  characterId?: string;
  characterVariantId?: string;
  bodyId?: string;
  bodyVariantId?: string;
  tireId?: string;
  gliderId?: string;
  gliderVariantId?: string;
}>;

export type TimeTrialEvidence = Readonly<{
  kind: "screenshot" | "video" | "capture_session" | "scan_result";
  reference: string;
  sha256?: string;
  mediaType?: string;
}>;

export type TimeTrialVerification = Readonly<{
  status:
    | "not_checked"
    | "producer_check_passed"
    | "producer_check_failed"
    | "needs_review";
  method?: string;
  lapSumMatches?: boolean;
  confidence?: number;
  fieldConfidence?: Readonly<{
    totalTime?: number;
    track?: number;
    character?: number;
    characterVariant?: number;
    body?: number;
    tire?: number;
    glider?: number;
    country?: number;
    playerName?: number;
  }>;
  correctedFields?: readonly TimeTrialCorrectedField[];
}>;

export type TimeTrialCorrectedField =
  | "track"
  | "mode"
  | "totalTime"
  | "laps"
  | "coins"
  | "mushrooms"
  | "character"
  | "characterVariant"
  | "body"
  | "bodyVariant"
  | "tire"
  | "glider"
  | "gliderVariant"
  | "country"
  | "playerName";

export const timeTrialCorrectedFields = new Set<TimeTrialCorrectedField>([
  "track", "mode", "totalTime", "laps", "coins", "mushrooms",
  "character", "characterVariant", "body", "bodyVariant", "tire",
  "glider", "gliderVariant", "country", "playerName",
]);

/**
 * Where a carried time comes from (ADR-0225): the community it was first submitted to. The run
 * itself (source, laps, loadout, occurredAtMs) is described unchanged by the rest of the submission.
 */
export type TimeTrialCarriedFrom = Readonly<{
  origin: string;
  communityName?: string;
  originalSubmissionId?: string;
  originalSubmittedAtMs: number;
}>;

/** The receiving administrator's choice (installation setting carriedTimes, ADR-0225). */
export type CarriedTimesPolicy = "off" | "review" | "allowed";

export type TimeTrialCarriedTimesGate = Readonly<{
  /** The current setting; read for every carried submission, never cached. */
  policy(): Promise<CarriedTimesPolicy>;
  /** This installation's own public origins; a time carried "from" one of them is refused. */
  ownOrigins: readonly string[];
}>;

export type TimeTrialSubmissionV1 = Readonly<{
  schemaVersion: "mk8dx.time-trial-submission.v1";
  submissionId: string;
  revision: number;
  mode: 150 | 200;
  trackId: string;
  totalTimeMs: number;
  laps: readonly TimeTrialLap[];
  loadout?: TimeTrialLoadout;
  countryId?: string;
  playerReference: TimeTrialPlayerReference;
  observedPlayerName?: string;
  source: Readonly<{
    kind:
      | "web_manual"
      | "web_scan"
      | "android_manual"
      | "android_scan"
      | "android_scan_test"
      | "livetrial_capture"
      | "livetrial_recorded_video";
    /** Which screen a scan was read from (ADR-0204); absent for typed submissions. */
    captureLayout?: "time_trial_result" | "ghost_details";
    producerVersion?: string;
    localRecordId?: string;
  }>;
  timestamps: Readonly<{
    occurredAtMs?: number;
    capturedAtMs?: number;
    createdAtMs: number;
    submittedAtMs?: number;
  }>;
  evidence?: readonly TimeTrialEvidence[];
  verification?: TimeTrialVerification;
  carriedFrom?: TimeTrialCarriedFrom;
}>;

export type TimeTrialAssetReferences = Readonly<{
  trackId: string;
  loadout?: TimeTrialLoadout;
  countryId?: string;
}>;

export interface TimeTrialAssetCatalog {
  validateReferences(references: TimeTrialAssetReferences): Promise<readonly unknown[]>;
}

export type ProtectedValue = Readonly<{
  ciphertext: Uint8Array;
  encryptionKeyVersion: string;
}>;

export type ProtectedLookupValue = ProtectedValue &
  Readonly<{
    lookupHmac: Uint8Array;
    lookupKeyVersion: string;
  }>;

export interface TimeTrialSensitiveValueProtector {
  protectParticipantReference(
    namespace: Exclude<TimeTrialPlayerReference["namespace"], "player">,
    value: string,
  ): Promise<ProtectedLookupValue>;
  protectEvidenceReference(reference: string): Promise<ProtectedValue>;
}

export type ProtectedTimeTrialEvidence = Readonly<{
  sequenceNumber: number;
  kind: TimeTrialEvidence["kind"];
  protectedReference: ProtectedValue;
  sha256?: Uint8Array;
  mediaType?: string;
}>;

export type TimeTrialRevisionPersistenceInput = Readonly<{
  submission: Omit<TimeTrialSubmissionV1, "playerReference" | "evidence">;
  playerId: string | null;
  restrictedParticipant:
    | (Readonly<{
        namespace: Exclude<TimeTrialPlayerReference["namespace"], "player">;
      }> & ProtectedLookupValue)
    | null;
  protectedEvidence: readonly ProtectedTimeTrialEvidence[];
  publicationEligibility?:
    | "runtime_eligible"
    | "explicit_review_required"
    | "producer_verification_withheld";
}>;

export type TimeTrialSubmissionContext = Readonly<{
  publicationIntent: "trusted_runtime" | "explicit_review_required";
  /** The signed-in account sending it; a carried fill is audited under it (ADR-0225 amendment). */
  actorUserAccountId?: string;
}>;

/** An active run of the same Player with the same track, class and time as a carried one. */
export type TimeTrialEqualRun = Readonly<{
  submissionId: string;
  revision: number;
  loadout: TimeTrialLoadout;
  laps: readonly TimeTrialLap[];
}>;

/** What filling the empty fields of an equal run changes (ADR-0225 amendment). */
export type TimeTrialCarriedFillPlan = Readonly<{
  filledFields: readonly TimeTrialFilledField[];
  /** The whole kart setup after filling (present parts kept, empty parts filled). */
  loadout: TimeTrialLoadout;
  /** The whole lap list after filling. */
  laps: readonly TimeTrialLap[];
}>;

export type TimeTrialFilledField =
  | "characterId" | "characterVariantId" | "bodyId" | "bodyVariantId" | "tireId"
  | "gliderId" | "gliderVariantId" | "laps" | "coins" | "mushrooms";

/** Where a carried time came from, as this installation records it (origin normalised). */
export type TimeTrialCarriedOriginal = Readonly<{
  origin: string;
  originalSubmissionId: string | null;
}>;

/**
 * Who a stored submission belongs to, as the store recorded it. A revision continues the same
 * result, so it must keep this owner and source class; the client's message is never the evidence.
 */
export type TimeTrialSubmissionOwner = Readonly<{
  /**
   * The one central Player every stored revision names. Null when there is none (a legacy, import
   * or restricted participant) or when stored revisions disagree; such a submission is not revised
   * through the ordinary submission path.
   */
  playerId: string | null;
  /** The source kind of the first revision; its source class must not change. */
  sourceKind: string;
  /** Whether the first revision was carried from another community (ADR-0225). */
  carried: boolean;
}>;

export type TimeTrialSubmissionState = Readonly<{
  firstCreatedAtMs: number;
  latestRevision: number;
  owner: TimeTrialSubmissionOwner;
}>;

export interface TimeTrialWriteTransaction {
  findSubmissionForUpdate(
    submissionId: string,
  ): Promise<TimeTrialSubmissionState | null>;
  findActiveHumanPlayerForUpdate(playerId: string): Promise<boolean>;
  /**
   * Whether the account currently holds a verified claim on the Player, locking that claim for the
   * rest of the transaction. A store without it cannot accept a revision of an existing submission.
   */
  accountHoldsVerifiedClaimForUpdate?(userAccountId: string, playerId: string): Promise<boolean>;
  /**
   * Whether the stored revision with this number holds exactly what is sent again. Optional: a store
   * without it answers a repeated revision with a conflict.
   */
  isStoredRevision?(submission: TimeTrialSubmissionV1): Promise<boolean>;
  insertSubmission(submissionId: string, firstCreatedAtMs: number): Promise<void>;
  insertRevision(input: TimeTrialRevisionPersistenceInput): Promise<void>;
  // ADR-0225 amendment. Optional so stores without carried originals (tests, the scan-test path)
  // keep working; the MySQL store implements all three.
  /** The submission an original was already accepted as (run or fill), or null. */
  findCarriedOriginal?(original: TimeTrialCarriedOriginal): Promise<string | null>;
  /** Records the original as the run just inserted; carried_duplicate when it was taken meanwhile. */
  recordCarriedRun?(original: TimeTrialCarriedOriginal, submissionId: string, nowMs: number): Promise<void>;
  /** The oldest active run of the Player with the same track, class and time, locked. */
  findEqualActiveRunForUpdate?(input: Readonly<{
    playerId: string; trackId: string; mode: 150 | 200; totalTimeMs: number; excludingSubmissionId: string;
  }>): Promise<TimeTrialEqualRun | null>;
  /** Writes the filled revision of the equal run, keeps its publication, audits and records the original. */
  fillEqualRun?(input: Readonly<{
    run: TimeTrialEqualRun;
    plan: TimeTrialCarriedFillPlan;
    original: TimeTrialCarriedOriginal;
    actorUserAccountId: string;
  }>): Promise<number>;
}

export interface TimeTrialWriteRepository {
  transaction<T>(
    work: (transaction: TimeTrialWriteTransaction) => Promise<T>,
  ): Promise<T>;
}

export type TimeTrialSubmissionResult = Readonly<{
  submissionId: string;
  revision: number;
  /** Present when a carried time filled the empty fields of an equal existing run instead. */
  carriedFill?: Readonly<{ filledFields: readonly TimeTrialFilledField[] }>;
}>;

export type TimeTrialSubmissionErrorCode =
  | "invalid_submission"
  | "invalid_assets"
  | "player_not_found"
  | "submission_forbidden"
  | "revision_conflict"
  | "protection_failed"
  | "implausible_time"
  | "carried_times_disabled"
  | "carried_from_self"
  | "carried_duplicate"
  | "carried_nothing_to_fill";

export class TimeTrialSubmissionError extends Error {
  public constructor(
    public readonly code: TimeTrialSubmissionErrorCode,
    message: string,
  ) {
    super(message);
    this.name = "TimeTrialSubmissionError";
  }
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function hasExactKeys(
  value: Record<string, unknown>,
  required: readonly string[],
  optional: readonly string[] = [],
): boolean {
  const keys = Object.keys(value);
  const allowed = new Set([...required, ...optional]);
  return required.every((key) => Object.hasOwn(value, key)) &&
    keys.every((key) => allowed.has(key));
}

function boundedString(value: unknown, minimum: number, maximum: number): value is string {
  if (typeof value !== "string") {
    return false;
  }
  const length = Array.from(value).length;
  return length >= minimum && length <= maximum;
}

function boundedInteger(value: unknown, minimum: number, maximum: number): boolean {
  return Number.isSafeInteger(value) &&
    (value as number) >= minimum &&
    (value as number) <= maximum;
}

function confidence(value: unknown): boolean {
  return typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 1;
}

function optionalString(
  value: Record<string, unknown>,
  key: string,
  maximum: number,
): boolean {
  return !Object.hasOwn(value, key) || boundedString(value[key], 1, maximum);
}

function optionalConfidence(value: Record<string, unknown>, key: string): boolean {
  return !Object.hasOwn(value, key) || confidence(value[key]);
}

export function validateLoadout(value: unknown): value is TimeTrialLoadout {
  if (!isObject(value)) {
    return false;
  }
  const keys = [
    "characterId",
    "characterVariantId",
    "bodyId",
    "bodyVariantId",
    "tireId",
    "gliderId",
    "gliderVariantId",
  ];
  if (Object.keys(value).length === 0 || !hasExactKeys(value, [], keys)) {
    return false;
  }
  const checks: readonly [string, RegExp][] = [
    ["characterId", assetPatterns.character],
    ["characterVariantId", assetPatterns.characterVariant],
    ["bodyId", assetPatterns.body],
    ["bodyVariantId", assetPatterns.bodyVariant],
    ["tireId", assetPatterns.tire],
    ["gliderId", assetPatterns.glider],
    ["gliderVariantId", assetPatterns.gliderVariant],
  ];
  if (
    checks.some(
      ([key, pattern]) => Object.hasOwn(value, key) &&
        (typeof value[key] !== "string" ||
          (value[key] as string).length > 255 ||
          !pattern.test(value[key] as string)),
    )
  ) {
    return false;
  }
  return (!Object.hasOwn(value, "characterVariantId") || Object.hasOwn(value, "characterId")) &&
    (!Object.hasOwn(value, "bodyVariantId") || Object.hasOwn(value, "bodyId")) &&
    (!Object.hasOwn(value, "gliderVariantId") || Object.hasOwn(value, "gliderId"));
}

export function validateLap(value: unknown, expectedNumber: number): value is TimeTrialLap {
  if (!isObject(value) || !hasExactKeys(
    value,
    ["lapNumber", "timeMs"],
    ["coinsCollected", "mushroomsUsed", "confidence"],
  )) {
    return false;
  }
  return value.lapNumber === expectedNumber &&
    boundedInteger(value.timeMs, 1, 599_999) &&
    (!Object.hasOwn(value, "coinsCollected") || boundedInteger(value.coinsCollected, 0, 10)) &&
    (!Object.hasOwn(value, "mushroomsUsed") || boundedInteger(value.mushroomsUsed, 0, 3)) &&
    (!Object.hasOwn(value, "confidence") || confidence(value.confidence));
}

export function validateEvidence(value: unknown): value is TimeTrialEvidence {
  if (!isObject(value) || !hasExactKeys(
    value,
    ["kind", "reference"],
    ["sha256", "mediaType"],
  )) {
    return false;
  }
  return ["screenshot", "video", "capture_session", "scan_result"].includes(value.kind as string) &&
    boundedString(value.reference, 1, 512) &&
    (!Object.hasOwn(value, "sha256") ||
      (typeof value.sha256 === "string" && sha256Pattern.test(value.sha256))) &&
    (!Object.hasOwn(value, "mediaType") ||
      (typeof value.mediaType === "string" && value.mediaType.length <= 128 &&
        mediaTypePattern.test(value.mediaType)));
}

function validateVerification(value: unknown): value is TimeTrialVerification {
  if (!isObject(value) || !hasExactKeys(
    value,
    ["status"],
    ["method", "lapSumMatches", "confidence", "fieldConfidence", "correctedFields"],
  )) {
    return false;
  }
  if (![
    "not_checked",
    "producer_check_passed",
    "producer_check_failed",
    "needs_review",
  ].includes(value.status as string) ||
    !optionalString(value, "method", 128) ||
    (Object.hasOwn(value, "lapSumMatches") && typeof value.lapSumMatches !== "boolean") ||
    !optionalConfidence(value, "confidence")) {
    return false;
  }
  if (Object.hasOwn(value, "correctedFields")) {
    const corrected = value.correctedFields;
    if (!Array.isArray(corrected) || corrected.length < 1 || corrected.length > 15 ||
        new Set(corrected).size !== corrected.length ||
        corrected.some((field) => typeof field !== "string" ||
          !timeTrialCorrectedFields.has(field as TimeTrialCorrectedField))) {
      return false;
    }
  }
  if (!Object.hasOwn(value, "fieldConfidence")) { return true; }
  const fields = value.fieldConfidence;
  const keys = [
    "totalTime", "track", "character", "characterVariant", "body", "tire",
    "glider", "country", "playerName",
  ];
  return isObject(fields) && hasExactKeys(fields, [], keys) &&
    keys.every((key) => optionalConfidence(fields, key));
}

export function validateCarriedFrom(value: unknown): value is TimeTrialCarriedFrom {
  if (!isObject(value) || !hasExactKeys(
    value,
    ["origin", "originalSubmittedAtMs"],
    ["communityName", "originalSubmissionId"],
  )) {
    return false;
  }
  return typeof value.origin === "string" && value.origin.length <= 255 &&
    carriedOriginPattern.test(value.origin) &&
    optionalString(value, "communityName", 80) &&
    optionalString(value, "originalSubmissionId", 128) &&
    boundedInteger(value.originalSubmittedAtMs, 0, maxEpochMs);
}

/** The comparable form of an origin: what `new URL(...).origin` says, or null when it is not one. */
export function normalizedOrigin(value: string): string | null {
  try {
    const parsed = new URL(value);
    return parsed.origin === "null" ? null : parsed.origin;
  } catch {
    return null;
  }
}

export function validateTimeTrialSubmission(
  input: unknown,
): asserts input is TimeTrialSubmissionV1 {
  if (!isObject(input) || !hasExactKeys(
    input,
    [
      "schemaVersion", "submissionId", "revision", "mode", "trackId",
      "totalTimeMs", "laps", "playerReference", "source", "timestamps",
    ],
    ["loadout", "countryId", "observedPlayerName", "evidence", "verification", "carriedFrom"],
  )) {
    throw new TimeTrialSubmissionError("invalid_submission", "submission shape is invalid");
  }
  if (
    input.schemaVersion !== "mk8dx.time-trial-submission.v1" ||
    typeof input.submissionId !== "string" || !submissionIdPattern.test(input.submissionId) ||
    !boundedInteger(input.revision, 1, Number.MAX_SAFE_INTEGER) ||
    (input.mode !== 150 && input.mode !== 200) ||
    typeof input.trackId !== "string" || input.trackId.length > 255 ||
    !assetPatterns.track.test(input.trackId) ||
    !boundedInteger(input.totalTimeMs, 1, 599_999)
  ) {
    throw new TimeTrialSubmissionError("invalid_submission", "submission scalar is invalid");
  }
  if (!Array.isArray(input.laps) || ![0, 3, 7].includes(input.laps.length) ||
    input.laps.some((lap, index) => !validateLap(lap, index + 1))) {
    throw new TimeTrialSubmissionError("invalid_submission", "laps are invalid");
  }
  if (input.laps.length > 0) {
    const lapSum = input.laps.reduce((sum, lap) => sum + (lap as TimeTrialLap).timeMs, 0);
    const mushroomSum = input.laps.reduce(
      (sum, lap) => sum + ((lap as TimeTrialLap).mushroomsUsed ?? 0), 0,
    );
    if (lapSum !== input.totalTimeMs || mushroomSum > 3) {
      throw new TimeTrialSubmissionError("invalid_submission", "lap semantics are invalid");
    }
  }
  if (Object.hasOwn(input, "loadout") && !validateLoadout(input.loadout)) {
    throw new TimeTrialSubmissionError("invalid_submission", "loadout is invalid");
  }
  if (Object.hasOwn(input, "countryId") &&
    (typeof input.countryId !== "string" || input.countryId.length > 10 ||
      !assetPatterns.country.test(input.countryId))) {
    throw new TimeTrialSubmissionError("invalid_submission", "countryId is invalid");
  }
  if (Object.hasOwn(input, "observedPlayerName") &&
    !boundedString(input.observedPlayerName, 1, 64)) {
    throw new TimeTrialSubmissionError("invalid_submission", "observedPlayerName is invalid");
  }
  const participant = input.playerReference;
  if (!isObject(participant) || !hasExactKeys(participant, ["namespace", "value"]) ||
    !["player", "legacy_firebase_user", "producer_local_profile", "unresolved_observation"]
      .includes(participant.namespace as string) ||
    typeof participant.value !== "string" ||
    (participant.namespace === "player"
      ? !playerIdPattern.test(participant.value)
      : !boundedString(participant.value, 1, 128))) {
    throw new TimeTrialSubmissionError("invalid_submission", "playerReference is invalid");
  }
  const source = input.source;
  if (!isObject(source) ||
    !hasExactKeys(source, ["kind"], ["captureLayout", "producerVersion", "localRecordId"]) ||
    !["web_manual", "web_scan", "android_manual", "android_scan", "android_scan_test", "livetrial_capture", "livetrial_recorded_video"]
      .includes(source.kind as string) ||
    !optionalString(source, "producerVersion", 64) || !optionalString(source, "localRecordId", 128)) {
    throw new TimeTrialSubmissionError("invalid_submission", "source is invalid");
  }
  // The capture layout is a screen fact (ADR-0204): only a producer that read a screen may state it,
  // and only the two screens the producers can read. LiveTrial reads the same screens off the
  // capture card or a recording, including the Select-a-Ghost panel (ADR-0210); a typed entry never.
  if (Object.hasOwn(source, "captureLayout") &&
    (!["time_trial_result", "ghost_details"].includes(source.captureLayout as string) ||
      !["web_scan", "android_scan", "android_scan_test", "livetrial_capture", "livetrial_recorded_video"]
        .includes(source.kind as string))) {
    throw new TimeTrialSubmissionError("invalid_submission", "source captureLayout is invalid");
  }
  const timestamps = input.timestamps;
  if (!isObject(timestamps) || !hasExactKeys(
    timestamps,
    ["createdAtMs"],
    ["occurredAtMs", "capturedAtMs", "submittedAtMs"],
  ) || ["occurredAtMs", "capturedAtMs", "createdAtMs", "submittedAtMs"].some(
    (key) => Object.hasOwn(timestamps, key) && !boundedInteger(timestamps[key], 0, maxEpochMs),
  )) {
    throw new TimeTrialSubmissionError("invalid_submission", "timestamps are invalid");
  }
  if (Object.hasOwn(input, "evidence") &&
    (!Array.isArray(input.evidence) || input.evidence.length > 8 ||
      input.evidence.some((item) => !validateEvidence(item)))) {
    throw new TimeTrialSubmissionError("invalid_submission", "evidence is invalid");
  }
  if (Object.hasOwn(input, "verification") && !validateVerification(input.verification)) {
    throw new TimeTrialSubmissionError("invalid_submission", "verification is invalid");
  }
  if (Object.hasOwn(input, "carriedFrom") && !validateCarriedFrom(input.carriedFrom)) {
    throw new TimeTrialSubmissionError("invalid_submission", "carriedFrom is invalid");
  }
  if (Object.hasOwn(input, "carriedFrom") && source.kind === "android_scan_test") {
    throw new TimeTrialSubmissionError("invalid_submission", "a scan test cannot be carried");
  }
  const validatedVerification = input.verification as TimeTrialVerification | undefined;
  const validatedSource = input.source as TimeTrialSubmissionV1["source"];
  if (validatedVerification?.correctedFields !== undefined &&
      !["web_scan", "android_scan", "android_scan_test", "livetrial_capture", "livetrial_recorded_video"]
        .includes(validatedSource.kind)) {
    throw new TimeTrialSubmissionError(
      "invalid_submission",
      "manual sources cannot carry recognition correction provenance",
    );
  }
}

function validateProtectedValue(
  value: ProtectedValue,
  maximumCiphertextBytes: number,
): void {
  if (!(value.ciphertext instanceof Uint8Array) || value.ciphertext.length < 1 ||
    value.ciphertext.length > maximumCiphertextBytes ||
    !keyVersionPattern.test(value.encryptionKeyVersion)) {
    throw new TimeTrialSubmissionError("protection_failed", "protected value is invalid");
  }
}

function sha256Bytes(value: string): Uint8Array {
  return Uint8Array.from(Buffer.from(value, "hex"));
}

export class TimeTrialSubmissionService {
  public constructor(
    private readonly repository: TimeTrialWriteRepository,
    private readonly assetCatalog: TimeTrialAssetCatalog,
    private readonly protector: TimeTrialSensitiveValueProtector,
    // Optional so every existing composition and test keeps working; the runtime passes the
    // daily World Records (world-record-plausibility.ts).
    private readonly worldRecords?: WorldRecordTimes,
    // ADR-0225. Without it every carried time is refused, as with the setting off.
    private readonly carriedTimes?: TimeTrialCarriedTimesGate,
  ) {}

  public async submit(
    input: TimeTrialSubmissionV1,
    context: TimeTrialSubmissionContext = {
      publicationIntent: "explicit_review_required",
    },
  ): Promise<TimeTrialSubmissionResult> {
    validateTimeTrialSubmission(input);
    if (input.source.kind === "android_scan_test") {
      throw new TimeTrialSubmissionError(
        "invalid_submission",
        "ephemeral Android scan tests require the dedicated retention service",
      );
    }
    const carriedPolicy = input.carriedFrom === undefined
      ? null
      : await this.carriedPolicy(input.carriedFrom);
    const assetIssues = await this.assetCatalog.validateReferences({
      trackId: input.trackId,
      ...(input.loadout === undefined ? {} : { loadout: input.loadout }),
      ...(input.countryId === undefined ? {} : { countryId: input.countryId }),
    });
    if (assetIssues.length > 0) {
      throw new TimeTrialSubmissionError("invalid_assets", "asset references are invalid");
    }
    if (this.worldRecords !== undefined &&
      isImplausiblyFast(input.totalTimeMs, await this.worldRecords.timeMs(input.trackId, input.mode))) {
      throw new TimeTrialSubmissionError("implausible_time", IMPLAUSIBLE_TIME_MESSAGE);
    }

    let restrictedParticipant: TimeTrialRevisionPersistenceInput["restrictedParticipant"] = null;
    if (input.playerReference.namespace !== "player") {
      let protectedValue: ProtectedLookupValue;
      try {
        protectedValue = await this.protector.protectParticipantReference(
          input.playerReference.namespace,
          input.playerReference.value,
        );
      } catch {
        throw new TimeTrialSubmissionError(
          "protection_failed",
          "participant reference protection failed",
        );
      }
      validateProtectedValue(protectedValue, 1024);
      if (!(protectedValue.lookupHmac instanceof Uint8Array) ||
        protectedValue.lookupHmac.length !== 32 ||
        !keyVersionPattern.test(protectedValue.lookupKeyVersion)) {
        throw new TimeTrialSubmissionError("protection_failed", "participant lookup is invalid");
      }
      restrictedParticipant = {
        namespace: input.playerReference.namespace,
        ...protectedValue,
      };
    }

    const protectedEvidence: ProtectedTimeTrialEvidence[] = [];
    for (const [index, evidence] of (input.evidence ?? []).entries()) {
      let protectedReference: ProtectedValue;
      try {
        protectedReference = await this.protector.protectEvidenceReference(
          evidence.reference,
        );
      } catch {
        throw new TimeTrialSubmissionError(
          "protection_failed",
          "evidence reference protection failed",
        );
      }
      validateProtectedValue(protectedReference, 2048);
      protectedEvidence.push({
        sequenceNumber: index + 1,
        kind: evidence.kind,
        protectedReference,
        ...(evidence.sha256 === undefined ? {} : { sha256: sha256Bytes(evidence.sha256) }),
        ...(evidence.mediaType === undefined ? {} : { mediaType: evidence.mediaType }),
      });
    }

    return this.repository.transaction(async (transaction) => {
      const current = await transaction.findSubmissionForUpdate(input.submissionId);
      if (current !== null) {
        // Decided before the revision number, so a stranger learns nothing from guessing it.
        await requireRevisionOwner(current, input, context, transaction);
        // A client that lost the acknowledgement sends the same revision again. It is stored already,
        // so the owner gets the same answer and nothing is written; any difference stays a conflict.
        if (input.carriedFrom === undefined && input.revision === current.latestRevision &&
            await transaction.isStoredRevision?.(input) === true) {
          return { submissionId: input.submissionId, revision: input.revision };
        }
      }
      if (current === null) {
        if (input.revision !== 1) {
          throw new TimeTrialSubmissionError(
            "revision_conflict",
            "a new submission must begin at revision 1",
          );
        }
      } else if (input.revision !== current.latestRevision + 1) {
        throw new TimeTrialSubmissionError(
          "revision_conflict",
          "submission revision is not the next revision",
        );
      }

      const playerId = input.playerReference.namespace === "player"
        ? input.playerReference.value
        : null;
      if (playerId !== null &&
        !(await transaction.findActiveHumanPlayerForUpdate(playerId))) {
        throw new TimeTrialSubmissionError("player_not_found", "active Player was not found");
      }
      const original: TimeTrialCarriedOriginal | null = input.carriedFrom === undefined ? null : {
        origin: normalizedOrigin(input.carriedFrom.origin) ?? input.carriedFrom.origin,
        originalSubmissionId: input.carriedFrom.originalSubmissionId ?? null,
      };
      // ADR-0225 amendment: the same original twice is refused, wherever it went the first time.
      if (original?.originalSubmissionId !== null && original !== null &&
          transaction.findCarriedOriginal !== undefined) {
        const taken = await transaction.findCarriedOriginal(original);
        if (taken !== null && taken !== input.submissionId) {
          throw new TimeTrialSubmissionError("carried_duplicate", "This time was already carried here.");
        }
      }
      // An equal run of the same Player is not repeated: only its empty fields are filled.
      if (original !== null && current === null && playerId !== null &&
          transaction.findEqualActiveRunForUpdate !== undefined && transaction.fillEqualRun !== undefined) {
        const equal = await transaction.findEqualActiveRunForUpdate({
          playerId, trackId: input.trackId, mode: input.mode, totalTimeMs: input.totalTimeMs,
          excludingSubmissionId: input.submissionId,
        });
        if (equal !== null) {
          const plan = planCarriedFill(equal, input);
          if (plan.filledFields.length === 0) {
            throw new TimeTrialSubmissionError(
              "carried_nothing_to_fill", "This time is already here with everything it records.",
            );
          }
          if (context.actorUserAccountId === undefined) {
            throw new TimeTrialSubmissionError("invalid_submission", "a carried fill needs a signed-in account");
          }
          const revision = await transaction.fillEqualRun({
            run: equal, plan, original, actorUserAccountId: context.actorUserAccountId,
          });
          return { submissionId: equal.submissionId, revision, carriedFill: { filledFields: plan.filledFields } };
        }
      }
      if (current === null) {
        await transaction.insertSubmission(input.submissionId, input.timestamps.createdAtMs);
      }
      const { playerReference: _playerReference, evidence: _evidence, ...publicFields } = input;
      await transaction.insertRevision({
        submission: publicFields,
        playerId,
        restrictedParticipant,
        protectedEvidence,
        // A carried time under "review" waits for an administrator whatever the normal rules say.
        publicationEligibility:
          context.publicationIntent === "explicit_review_required" || carriedPolicy === "review"
            ? "explicit_review_required"
            : input.verification?.status === "producer_check_failed" ||
                input.verification?.status === "needs_review"
              ? "producer_verification_withheld"
              : "runtime_eligible",
      });
      if (original !== null && transaction.recordCarriedRun !== undefined) {
        await transaction.recordCarriedRun(original, input.submissionId, input.timestamps.createdAtMs);
      }
      return { submissionId: input.submissionId, revision: input.revision };
    });
  }

  /**
   * The receiving community decides (ADR-0225): a time carried from this installation itself is
   * refused as a mistake, then the setting answers. Returns the policy that admitted it.
   */
  private async carriedPolicy(carriedFrom: TimeTrialCarriedFrom): Promise<"review" | "allowed"> {
    const from = normalizedOrigin(carriedFrom.origin);
    const own = new Set((this.carriedTimes?.ownOrigins ?? [])
      .map(normalizedOrigin)
      .filter((origin): origin is string => origin !== null));
    if (from === null || own.has(from)) {
      throw new TimeTrialSubmissionError(
        "carried_from_self",
        "A time cannot be carried from this community to itself.",
      );
    }
    const policy = this.carriedTimes === undefined ? "off" : await this.carriedTimes.policy();
    if (policy === "off") {
      throw new TimeTrialSubmissionError(
        "carried_times_disabled",
        "This community does not accept times from other communities.",
      );
    }
    return policy;
  }
}

/** The source classes a revision may not cross; android_manual and android_scan are one app. */
export function timeTrialSourceClass(sourceKind: string): string {
  switch (sourceKind) {
    case "web_manual":
    case "web_scan":
      return "web";
    case "android_manual":
    case "android_scan":
    case "android_scan_test":
      return "android";
    case "livetrial_capture":
    case "livetrial_recorded_video":
      return "livetrial";
    default:
      return `other:${sourceKind}`;
  }
}

/**
 * A revision of an existing submission is the stored owner's own: the same central Player, the same
 * source class and carried state, sent by an account that holds a verified claim on that Player now
 * (checked under lock, inside the write transaction). A submission without a central Player owner
 * fails closed. An owner is never changed here; the authorized, logged administrator correction
 * (lifecycle-service.ts) keeps the owner as well.
 */
async function requireRevisionOwner(
  current: TimeTrialSubmissionState,
  input: TimeTrialSubmissionV1,
  context: TimeTrialSubmissionContext,
  transaction: TimeTrialWriteTransaction,
): Promise<void> {
  const forbidden = (): never => {
    throw new TimeTrialSubmissionError(
      "submission_forbidden",
      "the revision is not the stored owner's",
    );
  };
  const owner = current.owner as TimeTrialSubmissionOwner | undefined;
  if (owner === undefined || owner.playerId === null) forbidden();
  if (input.playerReference.namespace !== "player" ||
    input.playerReference.value !== owner!.playerId) forbidden();
  if (timeTrialSourceClass(input.source.kind) !== timeTrialSourceClass(owner!.sourceKind) ||
    (input.carriedFrom !== undefined) !== owner!.carried) forbidden();
  if (context.actorUserAccountId === undefined ||
    transaction.accountHoldsVerifiedClaimForUpdate === undefined ||
    !(await transaction.accountHoldsVerifiedClaimForUpdate(
      context.actorUserAccountId,
      owner!.playerId!,
    ))) forbidden();
}

const fillableParts: readonly (readonly [keyof TimeTrialLoadout, (keyof TimeTrialLoadout) | null])[] = [
  ["characterId", "characterVariantId"],
  ["bodyId", "bodyVariantId"],
  ["tireId", null],
  ["gliderId", "gliderVariantId"],
];

/**
 * ADR-0225 amendment: which empty fields of an equal run a carried time fills. A present value is
 * never replaced. A part is filled when it is empty; a colour variant only when its base part is the
 * carried one (filled now or already equal). Laps: the whole list when the run has none; otherwise,
 * when both lists have the same lap times, each lap's missing coins and mushrooms (mushrooms only
 * while the race stays within three).
 */
export function planCarriedFill(existing: TimeTrialEqualRun, carried: TimeTrialSubmissionV1): TimeTrialCarriedFillPlan {
  const filled: TimeTrialFilledField[] = [];
  const loadout: Record<string, string> = { ...existing.loadout };
  const incoming = carried.loadout ?? {};
  for (const [base, variant] of fillableParts) {
    const carriedBase = incoming[base];
    if (loadout[base] === undefined && carriedBase !== undefined) {
      loadout[base] = carriedBase;
      filled.push(base as TimeTrialFilledField);
    }
    if (variant !== null && carriedBase !== undefined && loadout[variant] === undefined &&
        incoming[variant] !== undefined && loadout[base] === carriedBase) {
      loadout[variant] = incoming[variant]!;
      filled.push(variant as TimeTrialFilledField);
    }
  }
  let laps: TimeTrialLap[] = existing.laps.map((lap) => ({ ...lap }));
  if (existing.laps.length === 0 && carried.laps.length > 0) {
    laps = carried.laps.map(({ confidence: _confidence, ...lap }) => ({ ...lap }));
    filled.push("laps");
  } else if (existing.laps.length > 0 && existing.laps.length === carried.laps.length &&
      existing.laps.every((lap, index) => lap.timeMs === carried.laps[index]!.timeMs)) {
    const coins = laps.map((lap, index) => lap.coinsCollected === undefined &&
      carried.laps[index]!.coinsCollected !== undefined);
    if (coins.some(Boolean)) {
      laps = laps.map((lap, index) => coins[index]
        ? { ...lap, coinsCollected: carried.laps[index]!.coinsCollected! } : lap);
      filled.push("coins");
    }
    const mushrooms = laps.map((lap, index) => lap.mushroomsUsed === undefined &&
      carried.laps[index]!.mushroomsUsed !== undefined);
    if (mushrooms.some(Boolean)) {
      const after = laps.map((lap, index) => mushrooms[index]
        ? { ...lap, mushroomsUsed: carried.laps[index]!.mushroomsUsed! } : lap);
      if (after.reduce((sum, lap) => sum + (lap.mushroomsUsed ?? 0), 0) <= 3) {
        laps = after;
        filled.push("mushrooms");
      }
    }
  }
  return { filledFields: filled, loadout: loadout as TimeTrialLoadout, laps };
}
