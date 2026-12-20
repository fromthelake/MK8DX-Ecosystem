# Central reader (`packages/icon-matcher`)

The central reader turns what a scanner sees into result fields: which character, kart body, tyres, glider
and flag are on a result card, which digits form the total and lap times, and where on the screen the card,
the lap rows and the Select-a-Ghost panel are. It exists three times, kept equal by shared test vectors:

| Implementation | Directory | Used by |
| --- | --- | --- |
| Python (the reference) | `python/mk8dx_icon_matcher/` | tests, vector generation; LiveTrial and Tournament in the ecosystem |
| TypeScript | `ts/` | the browser scanner (`apps/timetrials-scanner-web`) |
| Java | `java/`, `java-result/` | the Android scan runtime |

The reader declares one **field-semantics version** (`FIELD_SEMANTICS_VERSION`, source candidate `0.4.3`). The Python,
TypeScript and Java declarations must be equal; `python/tests/test_version.py` checks this.

Ghost Select picker version 2 can use an independently accepted top icon to
complete a shorter printed name contained as whole words in a longer catalog
name (for example `Normal`/`Normal Blue`), provided panel colour is reliable.
It leaves the OCR variant order and acceptance thresholds unchanged. See
[`OPENCV5_REQUALIFICATION_2026-11-05.md`](../../docs/qa/OPENCV5_REQUALIFICATION_2026-11-05.md)
for the same-source qualification.

> The browser scanner, Android and LiveTrial use this reader for their integrated
> fields. Tournament uses it for exported character rows and selected geometry,
> digit and name rules. Pixel processing and some sequence rules remain local;
> the exact boundary and package paths are in the
> [recognition pipeline](../../docs/architecture/RECOGNITION_PIPELINE.md).

## What it decides

| Stage | Python | TypeScript | Java |
| --- | --- | --- | --- |
| Card region from the detector output | `card_roi` | `sharedCardRoi.ts` | `CardRoi.java` |
| Card corners (deskew) | `card_quad` | `sharedCardQuad.ts` | `CardQuad.java` |
| Frame geometry and card registration | `frame_geometry` | `sharedFrameGeometry.ts` | `FrameGeometry.java` |
| Select-a-Ghost panel registration | `panel_registration` | `sharedPanelRegistration.ts` | `PanelRegistration.java` |
| Canonical card geometry (warp bounds, target box, alignment, anti-alias; OpenCV solve and warps in the products) | `canonical_warp` | `sharedCanonicalWarp.ts` | `CanonicalWarp.java` |
| Detector post-processing | `detections` | `sharedDetections.ts` | `Detections.java` |
| Icon crop position (decision steps and constants shared; pixel work in the products, see below) | `crop_search` | `sharedCropSearch.ts` (decision) | `CropSearch.java` (decision) |
| Lap-row grid (digit slots) | `lap_grid` | `sharedLapGrid.ts` | `LapGrid.java` |
| Seven-segment digits | `segment_digits` | `sharedSegmentDigits.ts` | `SegmentDigits.java` |
| Time decision (lap sum, repair) | `time_decision` | `sharedTimeDecision.ts` | `TimeDecision.java` |
| Names, console language, track titles | `name_match` | `sharedNameMatch.ts` | `NameMatch.java` |
| Select-a-Ghost picker | `ghost_panel` | `sharedGhostPanel.ts` | `GhostPanel.java` |
| Icon matching (character, kart parts, flag) | `matcher`, `field_reader` | `sharedIconScorer.ts`, `sharedIconCvReader.ts` | `IconScorer.java` |
| Open-set "Mii" suggestion | `open_set` | `sharedOpenSet.ts` | `OpenSet.java` |
| Decision over several frames | `sequence_decision` | `sharedSequenceDecision.ts` | `SequenceDecision.java` |
| The final scan result | `scan_result` | `sharedScanResult.ts` | `ScanResult.java` |

Icon matching compares a normalized crop with the reference images of the game catalog (masked colour
shortlist, then shape and colour refinement within a character family). When no catalog character fits
well, the open-set step suggests a Mii instead of the closest look-alike.

### Kart and glider colour follow the character

Body (kart) and glider families with more than one colour give each character one catalog colour (the
catalog holds 1,148 body and 164 glider colour relations; tyres have none). The context rule
(`context.combine_part`, `sharedPartContext.ts`, `ContextRules.java`) uses that link so that a stored result never
pairs a character with a kart or glider colour that character cannot have (field semantics 0.4.3, issue #99):

- **Character accepted** and the catalog links it to this family: the catalog colour is the part. A close
  colour in the visual top three is replaced silently (`character_part_top3_variant`). When the icon clearly
  showed another colour, the field becomes `conflict` with the catalog colour as `suggestedId` and
  `character_colour_conflict_review`: a clear clash usually means the character is wrong.
- **Character not accepted** (unknown, suggested or conflict): the colour can only come from the icon. When the
  icon's own top colour stands and the printed name reads the same family, it is accepted
  (`name_supported_icon_colour`, owner option 2 in #173). Otherwise a readable part family is still settled (it
  carries the stats) but not its colour: the decision is `family_only` (`body_colour_needs_character` /
  `glider_colour_needs_character`) without `suggestedId`, and the colour proposal is the colour the icon shows.
  An unconfirmed or suggested character never supplies or vetoes a colour.
- **No catalog link** (a single-colour part, or no link for an accepted character): the icon decides.
- Existing gates stay: a weak visual read needs score 0.80 or a readable name before a relation applies, and a
  near-tied glider family without a readable name stays in review (`weak_family_relation_review`). When a gate
  blocks, the field is `unknown` with the catalog colour as `suggestedId` (`character_colour_suggestion`).

`suggestedId` is only a review proposal: the result proposal shows it first with a `?` and never accepts it.

### Result-card accept guards for photos

The result proposal (`result_proposal`, `sharedResultProposal.ts`, `ResultProposal.java`) keeps three readings
as a reviewed best match (`?`) instead of accepting them. A wrong ID is worse than a decline; on phone photos of a
TV these readings accepted wrong IDs (a Mii as Metal Mario or white Yoshi, an Inkling Girl as black Birdo, NL and US
as AR).

- **A character settled by its icon alone** (no printed name supports it; result profile) needs a top score of at
  least `VISUAL_CHARACTER_MIN` (0.83) instead of the 0.80 closed-set gate (`weak_visual_character`). The wrong
  readings scored at most 0.8252; a character that is not in the catalog, such as a Mii, still finds a look-alike
  there. A name decision and the Select-a-Ghost profile are unchanged.
- **A kart or glider colour taken from the character's catalog colour** (`character_part_relation`,
  `character_part_top3_variant`) is accepted only while the card accepts that character
  (`character_colour_unaccepted`), the same rule as above: an unaccepted character never settles a colour.
- **A flag whose pattern rank disagrees** (the contrast-invariant `shape_rank_qa` puts another flag more than
  `FLAG_PATTERN_TIE` (0.05) ahead, or leaves the flag out of its top three) needs a colour score of at least
  `FLAG_PATTERN_DISAGREE_MIN` (0.85) (`flag_pattern_disagreement`). Flags with one pattern (NL and LU) stay within the
  tie. The wrong AR readings scored 0.825 and 0.805; the correct disagreeing readings on the public test set (MR and
  CY, the pattern arm off by a small crop shift) scored 0.857 and 0.867.

### Numeric clue IDs

A tyre row number is a numeric clue ID only when it consists of ASCII `0`-`9`. OCR text is normalized before
the context rules run (`name_match.normalize`, `normalizeName`, `NameMatch.normalize`); that step turns
full-width digits (U+FF10-FF19) into ASCII. Other digit scripts are no numeric IDs.

## Inputs it needs

- **Reference images**: the schema-9 game catalog from the internal asset collection
  (`packages/assets/collection/`). These are Nintendo game images; see
  [Third-party materials](../../docs/THIRD_PARTY_MATERIALS.md).
- **Frame definitions** (`python/mk8dx_icon_matcher/references/scoreboard-frames-v1.json`) and panel photometry.
- Optional private evaluation sets (labelled screenshots and video frames). They are not part of this
  repository; tests that need them look for them through environment variables such as
  `MK8DX_FRAME_DEFINITIONS` and skip when they are absent.

## Run the tests

From the repository root:

```sh
# TypeScript: unit tests and parity with the Python reference on the shared vectors
node --experimental-strip-types --no-warnings \
  --experimental-loader ./packages/icon-matcher/ts/ts_resolve_hook.mjs \
  --test "packages/icon-matcher/ts/*.test.mjs"

# Python (3.12, with numpy, opencv-python, jsonschema and pytest)
PYTHONPATH=packages/icon-matcher/python python -m pytest -q packages/icon-matcher/python/tests
```

Each `ts/*_parity.mjs` script compares one TypeScript stage with the Python records in `vectors/`, for
example `node --experimental-strip-types ts/scan_result_parity.mjs` from this directory;
`ts/vectorParity.test.mjs` runs them all as part of the command above and fails when a vector file has no
TypeScript replay. Python replays the same files in `python/tests` and the Java implementation in the
Android unit tests, so CI checks every committed vector in all three runtimes.

Frame-geometry and lap-grid tests also need `frame-definitions-v1.json` from the public recognition pack.
CI materializes it; locally:

```sh
node tooling/assets/materialize_collection.mjs recognition-pack "$PWD/.cache/recognition-pack"
export MK8DX_FRAME_DEFINITIONS="$PWD/.cache/recognition-pack/frame-definitions-v1.json"
```

## Generated public vectors

`tools/generate_vectors.py` writes two vectors from the Python reference, without private inputs
(issue #99):

| Vector | What it pins | Replayed by |
| --- | --- | --- |
| `vectors/context-v1.json` | `combine_character` / `combine_part` over a synthetic catalog and synthetic text clues, one case per branch and on every threshold edge, plus the OCR digit normalization | `python/tests/test_generated_vectors.py`, `ts/contextVectors.test.mjs`, Android `ContextParityTest` |
| `vectors/icon-score-v1.json` | masked RGB rank (`center_shortlist`, `center_then_shortlist`) on box-sized uint8 queries built from the public recognition pack's own references | `python/tests/test_generated_vectors.py`, `ts/iconScoreVectors.test.mjs`, Android `IconScoreParityTest` |

```sh
node tooling/assets/materialize_collection.mjs recognition-pack "$PWD/.pack"     # absolute path
PYTHONPATH=packages/icon-matcher/python python packages/icon-matcher/tools/generate_vectors.py --pack .pack
python packages/icon-matcher/tools/generate_vectors.py --pack .pack --check          # committed bytes still current
MK8DX_RECOGNITION_PACK="$PWD/.pack" ...                                               # lets the icon-score replays run
```

The output is deterministic (no random numbers, sorted keys, LF). `--check` is byte-exact under the pinned
`requirements-dev.txt` (numpy 2.5.5, OpenCV 5.0); another numpy can change float32 sums in the last bit, which the
replays tolerate (scores within 1e-6, decisions identical). Cases within 1e-5 of the 0.80 score or 0.02 margin gate
carry `"boundary": true` and are reported rather than failed. The context replays have no known exceptions: Python,
TypeScript and Java must give identical decisions for every `context-v1` case. `python/tests/test_reference_bank_matches_pack.py` checks that the PNG-built Python
reference bank equals the pack's tensors.

`tools/generate_rule_vectors.py` (same options) writes the remaining rule vectors, also without private inputs:

| Vector | What it pins | Replayed by |
| --- | --- | --- |
| `vectors/refinement-v1.json` | shape rank, distinctive flag rank, NL/LU band ratio, NL/LU/PY tricolour, flag exposure, character family colour and neutral chroma on box-sized queries built from the pack's references; each case carries the upstream inputs (visual read, shape rank, shortlist) Python computed, so one refinement is replayed at a time | `python/tests/test_rule_vectors.py`, `ts/refinementVectors.test.mjs`, Android `RefinementParityTest` |
| `vectors/frame-geometry-v1.json` | panel, registration window, deploy box, slot, search window and text strip for every race key and owner, static and anchored, registered or not | `python/tests/test_rule_vectors.py`, `ts/frame_geometry_parity.mjs`, Android `FrameGeometryParityTest` |
| `vectors/lap-grid-v1.json` | `build_dynamic_grid` on synthetic lap-index and owner-box detections (resolved, refined, nominal, clipped and every blocked status) | `python/tests/test_rule_vectors.py`, `ts/lap_grid_parity.mjs`, Android `LapGridParityTest` |
| `vectors/segment-digits-v1.json` | the 7-segment matcher on rendered slots (every digit, shifts, noise, dropped points, scale clamps, zero-width and zero-height patches, required digit) with synthetic colour-coded templates | `python/tests/test_rule_vectors.py`, `ts/segment_digits_parity.mjs`, Android `SegmentDigitsParityTest` |
| `vectors/name-match-v1.json` | name match, locale vote, same-name locales and title match on an invented multi-script vocabulary with synthetic OCR damage | `python/tests/test_rule_vectors.py`, `ts/name_match_parity.mjs`, Android `NameMatchParityTest` |

frame-geometry and lap-grid need the pack's `frame-definitions-v1.json` (`MK8DX_RECOGNITION_PACK` or
`MK8DX_FRAME_DEFINITIONS`); refinement needs its tensor pack. Without them those replays skip. The Java tests
still accept private vectors through their former `MK8DX_*_VECTORS` variables.

### Icon crop search: real crops from the public test set

The character, kart-body and glider crops the shared reader scores are cut by the Web scanner's `cleanAssets.ts`
`identifyCropSearch` and the scale sweep in `kartConfig.ts`, and by the APK's `CleanAssetsMatcher` and
`KartConfigMatcher`. `python/mk8dx_icon_matcher/crop_search.py` is a Python reference of that search, pixel work
included: the nominal crop's score, the masked `TM_SQDIFF` position pass over every reference, the shifted crop,
the ghost-card saturation boost, the seven character scales and the crop box. Tyre and flag crops are not part of
it; they come from the central tyre window and `flag_window`.

Since phase 4 of issue #99 the products keep only the pixel work (resizing, `matchTemplate`, HSV, the crop score).
Every decision step and constant comes from `sharedCropSearch.ts` (Web) and `CropSearch.java` (Android):
`searchWindow`, `windowGain`, `votes`, `pickPosition`, `pickedShift`, `acceptShift`, `boostRegion`,
`boostFactor`, `lookBox` with `CHARACTER_SCALES`, `betterLook`, `searchPx` and `cropBox`. The vectors' `constants`
record and `helperCases` (one call per branch of every step) are checked in all three runtimes.

| Vector | What it pins | Replayed by |
| --- | --- | --- |
| `vectors/crop-search-v1.json` | the searcher's constants, 64 helper cases, and the search decision (window, position vote, shift acceptance, scale choice, crop box). 26 synthetic cases cover every branch and rounding edge. 50 **real crops** (17 character, 17 kart, 16 glider fields from all 12 public test-set frames) carry the reference's measurements on the canonical cards the Web scanner produced, together with the Web scanner's own decision. | `python/tests/test_crop_search_vectors.py`, `ts/crop_search_parity.mjs` (`sharedCropSearch.ts`), Android `CropSearchParityTest` (`CropSearch.java`) |

A real case holds numbers only, and no pixels. It stores the slot, the nominal and shifted scores, the five best
references of the position pass and the decisions. On those 50 fields the reference's own pixel search equals the
Web scanner on every one of its 154 searches: scale, shift, score, margins, top three and crop box. To regenerate
the real cases, record the browser scanner on the public test set. The reference then searches the same canonical
cards. The capture holds those cards, so keep it outside the repository:

```sh
# needs the scanner's npm ci, sync-assets and Playwright Chromium
node packages/icon-matcher/tools/capture_crop_search_web.mjs /tmp/crop-search-capture.json.gz
PYTHONPATH=packages/icon-matcher/python python packages/icon-matcher/tools/generate_crop_search_vectors.py \
  --capture /tmp/crop-search-capture.json.gz --clean-assets apps/timetrials-scanner-web/public/assets/clean_assets
python packages/icon-matcher/tools/generate_crop_search_vectors.py --check   # synthetic part current, real cases kept
```

Tolerances: decisions and rounded scores are identical in all three runtimes. Two OpenCV operations are written
out in the reference because desktop OpenCV differs from OpenCV.js there. `HSV2BGR` on desktop SIMD gives values one
lower on about a third of all inputs; `hsv_to_bgr` equals OpenCV.js on all 11.8 million. The other is the 8-bit
`convertTo` scale. Masked `TM_SQDIFF` differs between the two builds in the last float bits (about 2e-7 relative).
The closest real position vote is 3e-4 apart, so that difference does not reach a decision.

Android computes the crop score (`dRgbScore`) and the achromatic guard's saturation (`qSatHue`) in float32 and
converts bytes with `convertTo`; the Web and the reference use double and `v / 255`. Phase 4 left that pixel work in
place and measured it: with Android's float32 arithmetic emulated on the 50 real fields, the 21,607 reference scores
differ by at most 5e-8. One of them rounds differently at four digits, but it is not a winner. No score, margin,
top three, shift or scale of any search changes.

LiveTrial has no icon crop search of its own: it reads fixed HDMI positions with this reader. Its engine's former
matcher and search (`identify_crop`, `identify_crop_search`) were only a Select-a-Ghost fallback when the reader was
not loaded and were removed in phase 5; without the reader those fields stay unknown.

### Canonical card geometry before the crop

Between the card quad and the crop search the Web scanner and Android (stages 17 and 18) warp the frame onto the
1280x720 canonical card. `canonical_warp` (`sharedCanonicalWarp.ts`, `CanonicalWarp.java`) holds that geometry, and
both products call it: the warp's bounding rectangle (`bounding_rect`, `shifted_quad` for the ghost_detail deskew
seed), its destination corners (`quad_from_rect`), the canonical target box (`target_box`: fixed race-7 boxes, the
race-3 box from the relative grid's `content_extent`, the ghost_detail panel boxes), the alignment
(`canonical_align`, composed onto the homography with `compose` in OpenCV `gemm` order) and the reduction before a
strongly shrinking warp (`antialias_plan`). OpenCV's perspective solve and panel registration are pixel work: their
matrices are inputs.

| Vector | What it pins | Replayed by |
| --- | --- | --- |
| `vectors/canonical-warp-v1.json` | the constants, 35 helper cases, 11 synthetic cards (seeds, every target rule, clipping, the anti-alias reduction, a registered panel) and 12 **real cards** of the public test set: the quad, frame size and OpenCV homography the Web scanner used, and its destination corners, alignment, composed and final matrix and warp source size. | `python/tests/test_canonical_warp_vectors.py`, `ts/canonical_warp_parity.mjs` (`sharedCanonicalWarp.ts`), Android `CanonicalWarpParityTest` (`CanonicalWarp.java`) |

The real cards equal the Web scanner double for double. Two deskew-seed attempts of the capture are left out
because the ROI's fractional origin is not recorded; the synthetic deskew card covers that branch. To regenerate
(the capture holds numbers only, but keep it outside the repository like the other captures):

```sh
node packages/icon-matcher/tools/capture_canonical_warp_web.mjs /tmp/canonical-warp-capture.json
PYTHONPATH=packages/icon-matcher/python python packages/icon-matcher/tools/generate_canonical_warp_vectors.py \
  --capture /tmp/canonical-warp-capture.json --grid apps/timetrials-scanner-web/public/assets/grid
python packages/icon-matcher/tools/generate_canonical_warp_vectors.py --check
```

## Changing the reader

1. Change the Python reference first and add or update its tests.
2. Make the same change in TypeScript and Java.
3. Regenerate the affected vectors in `vectors/` from the Python reference and run the parity checks of all
   three implementations.
4. Raise `FIELD_SEMANTICS_VERSION` in all three places when a decision can change for the same input.
5. Run the browser scanner's build and tests (`apps/timetrials-scanner-web`), the reader's main consumer here.

Keep reference packs, evaluation images, labels and reports outside Git.

## Example

```python
from pathlib import Path
import cv2
from mk8dx_icon_matcher import IconMatcher, ReferenceBank

bank = ReferenceBank(Path("path/to/clean-assets"))      # a schema-9 asset directory
crop = cv2.imread("character_crop.png")                  # a BGR crop of a result-card icon
result = IconMatcher(bank).match(crop, "characters", profile="result")
print(result.status, result.id, result.top, result.margin)
```
