# Telemetry Analysis Engine (TAE) — Phase 0 through 6

An AI-assisted motorsport telemetry platform for performance engineering,
driver coaching and setup optimisation. See `TAE_Project_Plan.md` (in your
outputs) for the full roadmap.

- **Phase 0**: canonical schema, adapters, corner segmentation, minimal API.
- **Phase 1**: Driver Performance Engine + Vehicle Balance Detection.
- **Phase 2**: Tyre Intelligence, Brake Performance, Powertrain, config system, physics sanity-check layer.
- **Phase 3**: Lap-Time Sensitivity decomposition + the Engineering Recommendation Engine.
- **Phase 4**: the AI Engineer — a tool-calling loop grounded in every module above, plus response caching.
- **Phase 5**: Generic CSV + Sim Racing adapters — real multi-source support.
- **Phase 6**: React + TypeScript frontend, Docker/CI, deployment guide.

All 86 backend tests pass (`pytest backend/tests/ -v`), with **95% code
coverage** (`pytest backend/tests/ --cov=backend --cov-report=term-missing`)
— the two meaningful gaps are `fastf1_adapter.py` (0%, documented as
untestable in this sandbox — no network access to F1's timing servers)
and a handful of defensive error branches elsewhere that are hard to
trigger without deliberately malformed input. Frontend typechecks,
lints, and builds clean.

**Full-stint performance benchmark** (`python3 -m
backend.benchmarks.benchmark_stint`, run in this sandbox — re-run on
your own hardware before quoting elsewhere): a 30-lap stint, 18 corners
per lap, 110,700 total telemetry frames, runs through the ENTIRE
pipeline — segmentation, driver metrics, balance, tyre, brake,
powertrain, physics validation, and recommendations, across every lap —
in **~1.2 seconds** of actual analysis time (measured separately from
synthetic-data generation overhead, which doesn't exist when loading
real FastF1/CSV data). That's real-time-capable for a full race stint,
not just a toy demo size.

## Quick start

```bash
# backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.api.main:app --reload --port 8123

# frontend (separate terminal)
cd frontend
npm install
cp .env.example .env   # points at localhost:8123 by default
npm run dev

# performance benchmark (optional, prints timing breakdown)
python3 -m backend.benchmarks.benchmark_stint
```

---

## Phase 6 — Frontend, Docker, CI

### Frontend (`frontend/`)

React + TypeScript + Vite, plotted with Plotly, routed with
react-router-dom (`/` = landing page, `/app` = the analysis dashboard).

**Theme**: F1 broadcast/brand aesthetic — navy-black (#15151E) + F1 red
(#E10600), Titillium Web bold italic for headers, skewed-parallelogram
shapes for tabs and tags (matching F1's actual broadcast graphic
language), JetBrains Mono for every data value. See
`frontend/DESIGN_NOTES.md` for the full reasoning, including the pivot
from an earlier MoTeC-style dark-telemetry-tool look.

**No stock photography or Pinterest images were used** — real F1
photography is heavily copyrighted/trademarked, and licensed sports
content including F1 is explicitly outside what I can pull from web
image search. Every landing-page visual is original: SVG graphics
(abstract speed lines, an original track-curve illustration — not any
real circuit) and a stylized, honest mockup of the actual balance panel
(representative of the real UI, not a fabricated screenshot claiming
functionality that doesn't exist). The landing page footer includes an
explicit "not affiliated with Formula 1" disclaimer given the visual
inspiration.

- **`src/pages/Landing.tsx`** — marketing page: full-bleed hero, a
  highlights quick-nav strip, alternating feature sections, Apple-style
  oversized stat callouts (86 tests, 95% coverage, 1.2s full-stint
  analysis, 3 data sources — all real numbers pulled from this build,
  not placeholder marketing copy), and a final CTA. Structural layout
  pattern (hero → highlights → alternating features → big stats →
  footer) is a generic, non-copyrightable web convention — no Apple
  copy, imagery, or trademarks were used, only the structural idea.
- **`src/pages/Dashboard.tsx`** — the actual analysis tool (this is what
  used to be the whole app before the landing page existed).
- **`src/components/graphics/`** — original SVG art: `SpeedLinesHero`,
  `TrackCurveGraphic`, `BalanceMockup`.
- **`src/lib/api.ts`** — typed client for every backend endpoint.
- **`src/types.ts`** — TypeScript types mirroring the backend's Pydantic
  response shapes.
- **`src/components/`** — `TraceChart` (the dashboard centerpiece —
  speed/throttle/brake with corner markers overlaid), `SessionRail`
  (synthetic session controls + CSV upload), `AIChatDrawer`,
  `ConfidenceTick` (signature element — a small 5-bar indicator next to
  every derived metric, because confidence-scoring is this product's
  actual differentiator, not an arbitrary flourish), and one panel per
  analysis module (Driver, Balance, Tyre, Brake, Powertrain, Compare,
  Recommendations).

**What's actually verified:** `npx tsc --noEmit` (zero type errors),
`npm run lint` (zero warnings via oxlint, this scaffold's configured
linter), and `npm run build` (clean production build) all pass. That's
real, meaningful verification — it proves every component's types check
out against the API client's types, which themselves mirror the backend's
actual response shapes. **What's NOT verified:** actual browser
rendering, click-through behavior, or whether the Plotly chart looks
right — there's no browser in this environment. Run `npm run dev` and
click through it yourself before trusting the UI beyond "it compiles."

One real bug the build caught: `TyrePanel` imported `ConfidenceTick` but
never used it directly (routed through the `Metric` component instead) —
`tsc -b`'s stricter unused-import check failed the build until removed.
Also code-split Plotly out of the main bundle after the initial build
warned about a 4.8MB chunk — main app shell now loads at ~82KB gzipped
(after adding react-router-dom for the landing page), with the ~1.4MB
Plotly chunk loading lazily only once a session is active. A second,
similar unused-import bug (`Link` imported into `Dashboard.tsx` but only
actually used in `SessionRail.tsx`) got caught by `oxlint` the same way
when the landing page was added — same class of mistake, same tooling
catching it both times.

### Docker (`Dockerfile.backend`, `Dockerfile.frontend`, `docker-compose.yml`)

**No Docker daemon was available in this sandbox** — these were written
and carefully reviewed, not built or run. The backend Dockerfile
deliberately runs the full pytest suite as a build step (so a broken
image fails to build at all, not just fails silently at runtime) — that
part is at least logically sound since I know the exact command
(`pytest backend/tests/ -q`) passes locally. Build and run these
yourself before trusting them:

```bash
docker build -t tae-backend -f Dockerfile.backend .
docker run -p 8123:8123 tae-backend
curl localhost:8123/health   # confirm before trusting further
```

`docker-compose.yml` includes a Redis service, wired for when
`backend/ai_engineer/cache.py`'s `InMemoryCache` gets swapped for a real
Redis client (documented in that file as a one-file change) — not
required for the app to run today.

### CI (`.github/workflows/ci.yml`)

Three jobs: backend tests, frontend lint+typecheck+build, then Docker
image builds (gated on the first two passing). YAML syntax validated
with `yaml.safe_load()`; the actual GitHub Actions run itself is
untested since that needs a real push to a real repo — but every
individual command in the workflow (`pytest backend/tests/ -v`, `npm run
lint`, `npm run build`) is one I've personally run and confirmed passing
in this sandbox, so the workflow isn't guessing at what commands exist.

### Deployment (`DEPLOY.md`)

Concrete Fly.io + Vercel instructions, explicitly **not deployed or
tested live** — there's no way to spin up external hosting from this
sandbox. Written as a real starting point with the actual gotchas (Vite
env vars are compile-time, CORS is wide open by default, in-memory cache
is fine for a single-instance demo) rather than generic deployment
advice.

---

## Everything from Phases 0-5

See the previous README sections preserved in git history, or the
inline docstrings in each module — every module's physics assumptions,
confidence-scoring logic, and known limitations are documented at the
top of its own file (`backend/modules/*.py`, `backend/pipeline/*.py`,
`backend/adapters/*.py`), which is the more durable place for that detail
to live than a README that gets rewritten every phase.

Quick reference — try any of these against a running backend:

```bash
curl -X POST "http://127.0.0.1:8123/sessions/synthetic?n_corners=3&n_laps=8&grip_decay_per_lap=0.03&brake_fade_from_lap=5"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/laps/1/corners"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/laps/1/driver-report"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/balance-report?lap_number=1"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/tyre-stint-report"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/brake-stint-report"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/laps/1/powertrain-report"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/compare-laps?lap_a=1&lap_b=4"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/recommendations"
curl -F "file=@your_export.csv" http://127.0.0.1:8123/sessions/csv/preview-columns
```

## What's next

The engine (backend) and the demo shell (frontend) are both real and
tested to the extent this environment allows. What's left is the stuff
that genuinely needs a human: click through the actual UI in a browser,
build the Docker images and confirm they run, deploy to real hosting and
confirm it survives a cold start, and — if you want the AI Engineer
chat panel to work — set a real `ANTHROPIC_API_KEY` and see whether the
tool descriptions actually get good behavior out of the model.


## Phase 0 — Foundation

- **`backend/schema/models.py`** — the canonical telemetry schema every
  data source gets normalized into (`Session` / `Lap` / `TelemetryFrame`).
  Fields are `Optional` because different sources give different
  channels — modules degrade confidence gracefully rather than assuming
  data that isn't there.
- **`backend/adapters/base.py`** — the adapter interface. Every source
  (FastF1, sim racing, generic CSV, synthetic) implements `.load()` and
  returns a `Session`; everything downstream is source-agnostic.
- **`backend/pipeline/segmentation.py`** — track-independent corner
  detection (braking zone → turn-in → apex → exit → full throttle),
  derived from speed/steering/lat-G, not hardcoded track positions.

```bash
curl -X POST "http://127.0.0.1:8123/sessions/synthetic?n_corners=3"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/laps/1/corners"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/laps/1/trace"
```

### ⚠️ About the FastF1 adapter

`FastF1Adapter` is written and ready, but the `fastf1` package fetches
data live from F1's timing/Ergast mirrors at runtime — it needs open
outbound internet access, which a sandboxed dev environment with a
restricted network allowlist won't have. Test it from your own machine:

```python
from backend.adapters.fastf1_adapter import FastF1Adapter
session = FastF1Adapter().load(year=2023, gp="Silverstone", session_type="Q", driver="VER")
```

Everything downstream is indistinguishable between FastF1, synthetic, or
CSV data — that's the whole point of the adapter pattern.

---

## Phase 1 — Driver Performance Engine + Vehicle Balance Detection

- **`backend/modules/driver_performance.py`** — per-corner braking,
  steering, throttle, and racing-line metrics, plus a cross-lap
  consistency report (std dev of braking point, apex speed, etc.). Every
  result carries a `confidence` score based on which channels were
  actually available.
- **`backend/modules/vehicle_balance.py`** — classifies entry/mid/exit of
  every corner as neutral/understeer/oversteer. Self-calibrates a
  steering-gain model per lap (fits `lat_g ≈ k · steering_angle ·
  (speed/100)²` by least squares) rather than assuming a fixed car
  constant.

Validated by injecting a *known* understeer/oversteer signature (e.g.
"reduce lat_g by 50% during corner-2 entry only") and confirming the
classifier both catches it and doesn't flag unbiased corners/phases.
While tuning the threshold, a ~40% bias sat right at the sensitivity
boundary — the classifier's response is graded, not a hard cliff, worth
knowing before treating one borderline classification as gospel.

```bash
curl -X POST "http://127.0.0.1:8123/sessions/synthetic?n_corners=3&n_laps=5&noise_std=0.04"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/laps/1/driver-report"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/balance-report?lap_number=1"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/consistency-report"
```

---

## Phase 2 — Tyre, Brake, Powertrain, Config, Physics Validation

- **`backend/config/rules.yaml` + `rules.py`** — every threshold and
  physical constant lives here, typed via Pydantic. Swap in a different
  YAML file to retune the whole engine for a different car class.
- **`backend/pipeline/physics_validation.py`** — flags telemetry frames
  outside physically plausible bounds *before* downstream modules trust
  them. Tested by injecting a 900 km/h reading and a 15g corner into
  clean synthetic data and confirming both get caught, while a genuinely
  clean lap produces zero false positives.
- **`backend/modules/tyre.py`** — estimates a per-lap "grip index" and
  fits a degradation trend across a stint. No source gives real tyre
  wear data, so this is explicitly an estimate.
- **`backend/modules/brake.py`** — brake energy per zone (real physics:
  ΔKE = ½m(v₁²−v₂²)), a lumped thermal proxy, and fade detection.
- **`backend/modules/powertrain.py`** — shift detection, early-upshift
  flagging, coast/lift-and-coast detection, gear usage by distance.

**Two real bugs caught here:**
1. Brake thermal proxy read ~1960°C after a single braking zone — a
   miscalibrated constant in `rules.yaml`, off by ~10x. Fixed and
   reverified against known carbon-brake behavior (~150-200°C is realistic).
2. Gear-band RPM interpolation had a genuine off-by-one in the synthetic
   generator (looked up each band's *own* max speed instead of the
   *previous* band's), collapsing RPM to a near-constant value. Caught
   because every shift RPM was landing suspiciously exactly on `rpm_lo`.

```bash
curl -X POST "http://127.0.0.1:8123/sessions/synthetic?n_corners=3&n_laps=8&grip_decay_per_lap=0.03&brake_fade_from_lap=5"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/tyre-stint-report"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/brake-stint-report"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/laps/1/powertrain-report"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/laps/1/physics-check"
```

---

## Phase 3 — Lap-Time Sensitivity + Recommendation Engine

- **`backend/modules/lap_time_sensitivity.py`** — attributes the time
  delta between two laps to specific corners/straights using DISTANCE
  (not time) as the alignment axis, since corner positions are fixed by
  track geometry regardless of pace. Segment deltas reconcile back to
  the actual total lap-time difference to within ~0.01-0.05s.
- **`backend/recommendations/engine.py`** — synthesizes balance, tyre,
  brake, and powertrain findings into structured recommendations with
  cited evidence and confidence. Requires a *pattern* (same understeer
  direction repeating across ≥2 corners) before calling it a setup
  characteristic — a single corner showing bias is reported as
  corner-specific, not surfaced as a car-wide recommendation.

**The most consequential bugs of the whole build surfaced here:**
1. **Corner arc length was tied to a fixed number of TIME-steps, not a
   fixed physical DISTANCE.** When cornering speed changed (e.g. from
   grip decay), the corner covered different ground in the same 30
   steps — its position literally drifted along the track between laps,
   breaking the entire premise of distance-based lap comparison. Same
   issue existed in the straight-line phase (step count estimated from
   entry speed silently drifted total lap distance by ~25m between
   laps). Fixed by switching all three phases to distance-domain
   integration (fixed distance step, time derived from local speed) —
   verified by checking total lap distance now matches exactly between
   differently-paced laps of the same synthetic track.
2. The sensitivity module was computing driver-performance metrics for
   lap B using lap A's corner segment *indices* — silently wrong
   whenever frame counts differ. Caught because "associated factors"
   kept coming back empty. Fixed by segmenting each lap independently
   and matching by `corner_index`.
3. A design conflict, not a bug: reusing `balance_bias` to test "does
   understeer cost lap time" would have broken the balance classifier's
   own tests, since that classifier specifically needs speed held
   independent of the injected bias. Resolved with a separate
   `speed_penalty` parameter, keeping the two test concerns independent.

```bash
curl "http://127.0.0.1:8123/sessions/synthetic-latest/compare-laps?lap_a=1&lap_b=4"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/recommendations"
```

---

## Phase 4 — AI Engineer (tool-calling loop)

- **`backend/ai_engineer/tools.py`** — the model's ONLY way to see
  session data. Every tool wraps an already-tested module — the model
  never sees raw telemetry and can't fabricate a number that didn't come
  from a real computation.
- **`backend/ai_engineer/loop.py`** — multi-turn tool-calling
  orchestration, written against a minimal `LLMClient` protocol matching
  the real Anthropic SDK's response shape, so the same loop code runs
  against either the real SDK or a scripted mock.
- **`backend/ai_engineer/cache.py`** — response cache keyed on
  `(session snapshot hash, question)`. In-memory for now; interface is
  intentionally Redis-shaped for a later one-file swap.
- **`POST /sessions/{id}/ask`** — ask a question, get an answer plus the
  full tool-call trace.

### What's tested here vs. what needs your own API key

**No `ANTHROPIC_API_KEY` exists in this sandbox**, so no live model call
was possible. What *was* fully verified: all 9 tools against real
synthetic sessions, and the entire loop control flow (multi-tool-call
turns, tool errors passed back instead of crashing, the turn-limit
cutoff, and — importantly — that a cache hit genuinely skips calling the
model, verified by handing the second call a mock with zero scripted
responses that would raise if ever invoked) against a scripted
`MockLLMClient`.

**Not verified:** whether the real model, given these tool schemas and
system prompt, picks good tools and writes a good answer. Set
`ANTHROPIC_API_KEY` and hit `/ask` to find out — if tool choices seem
off, the fix is almost always in the `description` fields in
`tools.py`, not the loop logic.

```bash
export ANTHROPIC_API_KEY=sk-...
curl -X POST "http://127.0.0.1:8123/sessions/synthetic-latest/ask?question=What%20should%20I%20focus%20on?"
```

Without a key, this returns a clean 503 explaining why — verified live
(that part needs no key to test).

---

## Phase 5 — Generic CSV + Sim Racing adapters

- **`backend/adapters/generic_csv_adapter.py`** — the backend logic
  behind the "column-mapping wizard": `list_csv_columns()` shows a UI
  what's in the file, `infer_column_mapping()` auto-guesses the mapping
  from common header naming conventions, `load()` accepts the auto-guess
  or an explicit override. Missing channels are always honestly flagged;
  missing time gets synthesized at a stated sample rate with a note, not
  silently faked as real.
- **`backend/adapters/sim_racing_adapter.py`** — documented default
  iRacing/ACC-style column names, falling back to auto-inference for
  anything that doesn't match. **I had no real sim racing export file to
  test against in this sandbox** — these defaults are a strong starting
  guess, not a verified match to a live export. The adapter *logic*
  (parsing, lap splitting, mapping) is fully tested via round-tripping
  known synthetic data through CSV, which is a different, weaker claim
  than "verified against a real file." If your export doesn't load
  cleanly, check `data_quality.available_channels` — low coverage means
  the headers didn't match; use `preview-columns` + an explicit mapping.
- **`POST /sessions/csv/preview-columns`** and **`POST /sessions/csv`** —
  upload a CSV, see columns + suggested mapping, load as generic or
  sim-racing. Verified live via a real HTTP upload: correct column
  detection, correct corner count, full pipeline (segmentation → driver
  metrics → recommendations) ran on CSV-sourced data exactly like on
  synthetic data.

**One real bug found:** `SIM_RACING_DEFAULT_MAPPING` originally omitted
position (`gps_x`/`gps_y`) — I'd just forgotten them. A test asserting
"a full default-mapped load should be high-confidence" caught it
(completeness landed at 0.75, not >0.8). Real iRacing/ACC exports
typically do include position, so this was a real gap in the default,
not a test-tuning issue — fixed by adding `PosX`/`PosY` defaults.

```bash
curl -F "file=@your_export.csv" http://127.0.0.1:8123/sessions/csv/preview-columns
curl -F "file=@your_export.csv" -F "source_type=sim_racing" http://127.0.0.1:8123/sessions/csv
# if the suggested mapping is wrong:
curl -F "file=@your_export.csv" -F "source_type=generic" \
     -F 'column_mapping_json={"speed":"YourSpeedColumn","throttle":"YourThrottleColumn"}' \
     http://127.0.0.1:8123/sessions/csv
```

