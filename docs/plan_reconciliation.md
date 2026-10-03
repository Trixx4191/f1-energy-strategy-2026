# Plan Reconciliation — aligning this repo to the 2026 Lap + Energy Model plan

## CHANGELOG (Gate F discipline: one physics change per tag, residual before/after)

### Tag v0.2 — 19SEP2026 — recalibrate CRANK_RPM_PER_MS

- **Change:** `src/plant.py`'s `CRANK_RPM_PER_MS` proxy constant: 55 → 440
  (derived as `RPM_OPTIMAL / ICE_FULL_POWER_SPEED_MS`, `ICE_FULL_POWER_SPEED_MS = 25.0`).
- **Why:** diagnosed by printing `ice_power_kw()` across the speed range —
  the old constant never reached `RPM_OPTIMAL` (11000) at any realistic
  road speed; even at 324 km/h the ICE delivered only 180 kW of its rated
  400 kW. This was silently starving propulsion lap-wide, not a tire-grip
  or aero defect as the residual shape might have suggested.
- **Residual before:** peak speed -5.9 km/h, min corner speed -51.2 km/h
  (worst apex s=1282m).
- **Residual after:** peak speed **+25.9 km/h**, min corner speed
  **+13.7 km/h** (worst apex s=2944m). Lap remains LEGAL
  (ΔSoC 4.00/4.00 MJ).
- **Verdict:** Gate E error magnitude dropped ~3.7x (51.2 → 13.7). Gate A
  flipped sign and grew (sim now runs hot, not slow) — expected, since the
  RPM-proxy bug was masking a second defect (found immediately after,
  below) that was always there but couldn't dominate while the engine was
  artificially starved.

### Tag v0.3 — 19SEP2026 — mode-dependent drag (downforce still inert)

- **Change:** `src/plant.py` gained `aero_forces_n(v, delta_wing, cfg)`,
  interpolating Cd/Cl continuously by the wing-slew state rather than
  `correlate_demo.py` hardcoding `drag_coeff_x_mode` everywhere (and
  `downforce_n=0.0`, which turned out to be inert either way --
  `step()` accepts a `downforce_n` parameter but never uses it in the
  longitudinal force balance; cornering grip is handled separately via
  `corner_speed_limit_ms`, correctly, in `driver.py`/`correlate_demo.py`).
- **Residual before:** peak +25.9 km/h, corner +13.7 km/h.
- **Residual after:** peak +25.7 km/h, corner +17.8 km/h (worse on E).
- **Verdict:** correct fix (drag by actual aero state, not a fixed mode),
  but near-zero measured effect -- expected in hindsight: the X-mode
  retraction lookahead (tag-independent, already in place) means
  `delta_wing` was already near 0 (Z-mode drag) in and near corners even
  before this fix, so the old bug's exposure window was small (mostly
  mid-transition). Kept because it's the physically correct thing to do
  and removes a latent trap, not because it explains the residual.

### Root cause of the remaining ~+20-26 km/h overshoot: NOT a plant defect

Traced (not guessed) to a genuine apples-to-oranges comparison, not a
physics bug:

- `build_reduced_fidelity_telemetry()`'s reference trace runs
  `baseline_policy()` -- a **fixed 35% deploy fraction spread evenly**
  across every straight -- through the OLD simulator
  (`src/energy/physics.py::tractive_power_available_w`, which has **no
  RPM gating at all**, full ICE always available).
- The new plant's v0 driver (`driver.py::deploy_request_kw`) uses a
  **greedy heuristic**: deploy at max available power until the 4.0 MJ
  budget is exhausted, front-loaded.
- Both respect roughly the same total per-lap energy ceiling (~4 MJ), but
  spend it on completely different schedules. The new sim is simply
  using a different, more aggressive-early strategy than the reference
  was built with -- not generating more energy than physically legal
  (the auditor already confirms ΔSoC = 4.00/4.00 MJ, exactly at the real
  cap) and not exhibiting a drag/downforce/RPM modeling defect.
- **This is Known Gap #1 (no raw point telemetry) manifesting concretely,
  not a new problem.** Continuing to retune `plant.py`'s physics to chase
  closer agreement with a synthetic reference built on a different,
  arbitrary deploy strategy would be curve-fitting one guess to another
  guess -- exactly what the plan's own philosophy warns against ("Lap
  time is a scalar that hides the lie" applies equally to a fabricated
  reference trace). **Stopping physics tuning here.**

**Actual next step, unchanged from before:** extend
`scripts/extract_track_from_telemetry.py` to pull a real point-by-point
speed trace, so Gates A/E are measured against VER's actual driven lap
instead of another model's baseline policy. Until then, `plant.py`'s
physics (RPM-gated ICE, mode-dependent aero, fail-closed ERS budget) are
in a defensible, internally-consistent state and further "improvement"
against the current reference would be noise, not signal.



Three real defects found and fixed while wiring braking/harvest into
`correlate_demo.py`'s drive loop (the "next evening" item from the first
version of this document):

1. **`build_reduced_fidelity_telemetry()` was silently broken.** It read a
   `Segment.apex_speed_kmh` attribute that doesn't exist on this repo's
   `Segment` dataclass; `getattr(..., None)` masked the `AttributeError`
   and the whole "telemetry" trace held flat at 60 m/s for the entire lap.
   Fixed to reuse this repo's own tested `eval_straight`/`eval_corner`
   evaluators via `simulate_lap()`, anchored at each segment's real,
   apex-speed-calibrated exit point. Guarded by three new tests
   (`test_reduced_fidelity_telemetry_is_not_flat` and friends) that would
   have caught this the first time.
2. **The deploy budget check used the wrong source of truth.** The drive
   loop checked remaining deploy budget against `config.py`'s
   `max_deploy_energy_per_lap_mj` (8.5 MJ, an independent tunable
   estimate) instead of `regs_2026.yaml`'s actual `delta_soc_cap_mj_per_lap`
   (4.0 MJ, the value the auditor enforces) -- which is a large part of
   why the very first open-loop run blew the cap by more than 2x (8.5 MJ
   deployed vs. a 4.0 MJ legal limit). Fixed to use the regs value as
   authoritative.
3. **Gate E conflated straight-line lag with corner-speed error.** It
   computed `argmin(sim - telemetry)` over the *entire* lap, which finds
   whatever single point has the most negative residual anywhere --
   including mid-straight, where the coarse telemetry's linear
   interpolation between segment-exit anchors ramps optimistically ahead
   of the sim. First real run reported a nonsensical -123.9 km/h "min
   corner speed" at a point nowhere near a corner. Fixed to evaluate Gate
   E at known corner-apex reference points specifically (which are
   themselves real, telemetry-calibrated values -- see finding 1), not a
   whole-lap argmin. Locked in by
   `test_gate_e_uses_apex_points_not_whole_lap_argmin`.

Also closed: the braking/harvest gap flagged as "Known gap 5" below (the
open-loop driver now brakes into every corner via `driver.py`'s
constant-deceleration model and harvests during that braking, using
`driver.py::brake_request_newtons` and a lookahead-gated X-mode
retraction so the wing-slew lag finishes *before* an illegal zone starts,
not after).

**Current state:** `correlate_demo.py` produces a LEGAL lap (ΔSoC exactly
at the 4.0 MJ cap, harvest 0.31 MJ) with a real residual sentence:

```
Peak speed -5.9 km/h, min corner speed -51.2 km/h.
  Gate A (Peak speed)       [RED]  -5.9   (within 3 km/h = green)
  Gate E (Min corner speed) [RED]  -51.2  worst of 7 known apexes, at s=1282m
```

Per the plan's own Phase 4 defect catalog: Gate A red / Gate E red with
peak speed close but corner speed far off points at cornering grip (`mu`,
`Cl_Z`) or the braking-deceleration assumption
(`ASSUMED_MAX_BRAKING_MS2 = 5.5g`, an ESTIMATE in `correlate_demo.py`)
rather than aero drag -- that's the next thing to tune, not the deploy
heuristic or the force balance, which are now producing sane, legal
output.

This repo (`f1-energy-strategy-2026`) and the planning documents
(`F1_2026_Energy_Model_Analysis_and_Suggestions.pdf`,
`F1_2026_Energy_Model_Mathematics_and_Physics_Guide.pdf`, and their
addenda) solve **related but different problems**:

- **This repo's original goal:** find the *optimal* per-segment deploy /
  harvest / aero-mode policy via dynamic programming, validated against
  one number (baseline lap time within ~0.1s of a real lap time).
- **The plan's goal:** *correlate* a physics model against a real driven
  lap until it matches, point by point, via distance-based integration
  and gates A–F.

Merging them meant deciding what to keep, remove, improve, or add. This
document records that decision, made 18SEP2026, so the reasoning isn't
lost.

## Keep (as-is or lightly touched)

- **Real-telemetry pipeline** (`scripts/extract_track_from_telemetry.py`,
  `data/tracks/suzuka_2026_q_ver_lap11.json`). Genuinely valuable — a real
  extracted lap, not synthetic data. Used as-is by the new
  `src/track_distance.py` and `src/correlate.py`.
- **`src/config.py`** vehicle parameters — kept as the tunable-params
  source (the plan's "one `params.yaml`"), separate from the new
  `regs_2026.yaml` (the plan's "one `regs_2026.yaml`"). Noted discrepancy:
  `mass_kg = 768` here vs. the regs' 800 kg minimum — not reconciled yet,
  flagged below under Known Gaps.
- **`src/energy/battery.py`** SoC clamp + harvest-disables-aero rule — the
  underlying physics concept is sound and is reused conceptually in
  `src/plant.py`'s budget accounting, though the enforcement mechanism
  changed (see Improve, below).
- **15 original tests** — all still pass, untouched.

## Removed from the v0 critical path (moved to `archive/`, not deleted)

- **`dashboard/` → `archive/dashboard/`.** The plan is explicit: *"Do not
  wrap this in Streamlit, Flask, or a 'war room'... No website... Those
  are how this project dies."* The v0 interface is a printed residual
  sentence (`correlate_demo.py`), not an HTML dashboard. The dashboard
  code is untouched and still runs (see below) — it's out of the v0 path,
  not deleted, since it's real working code for a different, later
  purpose (the plan's own stated exception: "after v1 is green, a minimal
  web viewer can be built... PERF-2026-003").
- **`src/optimizer/` (DP solver + Monte Carlo) → `archive/optimizer_strategy_layer/`.**
  This is a strategy *optimizer*, not a correlation *validator* — a
  different problem class, exactly as this repo's own README already
  says about its relationship to other projects. Keeping it in the
  critical path would mean spending Phase 0–4 evenings maintaining two
  unrelated models. Archived with its two test files and `demo.py`
  (its CLI entry point), imports fixed, verified still runs standalone:
  `PYTHONPATH=$(pwd) python archive/optimizer_strategy_layer/demo.py`.
- One reusable piece, `_baseline_policy`, was extracted out of the DP
  solver into `src/simulator/baseline_policy.py` before archiving, since
  the real-lap-time calibration test (`test_baseline_matches_real_lap_time...`)
  depends on it and has nothing to do with DP optimization itself.

## Improved (existing code, corrected against the hardened plan)

- **Force-balance convention** (PDF addendum S13 / analysis Finding 1).
  The original `physics.py` used one undifferentiated tractive force.
  `src/plant.py` now enforces: `Fx_tire` = mechanical brake only (≤ 0),
  `Fx_PU` = net power-unit force (ICE + MGU-K, signed). Stated as a
  header-comment convention, not left implicit.
- **Rotational inertia.** `m_eff` (1.04× per §3.2) was entirely absent
  from the original force balance. Added in `plant.py`.
- **ERS enforcement: soft clamp → fail-closed audit.** The original
  `apply_energy_delta` silently clamps SoC at the bounds (a deliberate,
  documented choice for the *optimizer's* use case — see its
  `docs/decisions.md` §2, which still applies to the archived layer).
  The plan's correlation use case needs the opposite: a lap that would
  violate a hard clamp must be flagged, not silently rescued. New
  `src/regs_auditor.py` raises `IllegalLapError` — see Add, below.
- **Per-lap ERS budget reset** (PDF addendum S15 / analysis Finding 3).
  Neither harvest nor ΔSoC had a per-lap counter distinct from the SoC
  state itself in the original code — not a bug for a single-lap DP
  solve, but exactly the kind of thing that silently breaks a multi-lap
  run. `plant.py`'s `ErsBudget` + `reset_for_new_lap()` closes this, with
  a regression test (`test_ers_budget_resets_per_lap_not_soc`).
- **CI workflow.** `.github/workflows/ci.yml` referenced a
  `backend/tests/`, a `frontend/`, and two Dockerfiles that do not exist
  anywhere in this repo — an unadapted template that was testing nothing.
  Replaced with a workflow that actually runs `tests/`, the archived
  layer (non-blocking), and the correlation demo.

## Added (did not exist before, plan-mandated)

- **`regs_2026.yaml`** — hard clamps, separated from tunable params, each
  with a `citation_status` field (`placeholder` — PDF addendum S18 /
  Finding 6: the "Art. 5.x" citations are not yet verified against the
  actual FIA text).
- **`src/regs_auditor.py`** — fail-closed, iterates every key in
  `regs_2026.yaml` rather than a hardcoded subset (analysis Finding 5),
  including the two constraints the plan's own Suggestion G list was
  missing: MGU-K torque cap and the RPM-scheduled fuel-flow derate below
  10500 RPM.
- **`tests/test_regs_auditor.py`** — the actual Night-1 test:
  `test_4_1_mj_delta_soc_lap_rejected`. A 4.1 MJ lap must raise
  `IllegalLapError`. If this test doesn't exist, the project has a
  script, not a model.
- **`src/driver.py`** — the v0 deploy heuristic (PDF addendum S14 /
  Finding 2: no deploy strategy was defined anywhere, which left Gate A
  undefined) plus the constant-deceleration braking-point model from §9.1.
- **`src/track_distance.py`** — bridges the existing segment/radius track
  model to a continuous s-grid with κ(s), per the plan's §1. Documented
  limitation: κ(s) here is piecewise-constant per corner (one radius per
  corner, inverted from its one known apex speed), not continuously
  varying from smoothed GPS, because the committed track asset only has
  apex speed + segment length, not a raw trace. See Known Gaps.
- **`src/correlate.py`** — the single biggest gap this merge closes:
  point-by-point residuals (`residual_v(s)`, `residual_SoC(s)`) and gates
  A–F, resampled onto a shared 1 m grid, replacing the original single
  "lap time within 0.1s" check. Gates C and D are honestly reported as
  `NOT_AVAILABLE` rather than faked, since sector times and aero-mode
  telemetry require data this repo doesn't have (see Known Gaps).
- **`correlate_demo.py`** — the plan's actual v0 interface: run the plant
  over the real track, audit it, correlate it, print one residual
  sentence and a gate table. No dashboard.
- **`tests/test_plant.py`, `tests/test_correlate.py`** — 15 new tests
  covering the force convention, wing slew, deploy taper, per-lap reset,
  grid convergence (PDF addendum S16 / Finding 4), and the correlation
  harness itself.
- **`pytest.ini`** — scopes default `pytest` collection to `tests/`, so
  the archived optimizer layer doesn't get swept into the core suite.

## Known gaps (honest, not silently patched)

1. **No raw point telemetry.** `data/tracks/suzuka_2026_q_ver_lap11.json`
   only has corner apex speed + segment length. `src/correlate.py`'s
   `build_reduced_fidelity_telemetry()` is a documented, lower-fidelity
   stand-in (piecewise-linear between apex speeds). Gates B, C, D can't
   be meaningfully evaluated against it. **Fix:** extend
   `scripts/extract_track_from_telemetry.py` to also dump the raw
   resampled distance/speed (and, if present, brake/throttle) trace
   at GPS resolution — a small addition, not attempted here since the
   raw TracingInsights telemetry file isn't in this repo's committed
   assets and wasn't re-fetched.
2. **Mass discrepancy.** `config.py`'s `mass_kg = 768` vs. `regs_2026.yaml`'s
   800 kg minimum (incl. driver) — not reconciled. Likely `768` was meant
   as chassis-only with driver added elsewhere; needs a decision, not a
   silent fix.
3. **Crank RPM is a speed-only proxy** (`crank_rpm_proxy` in `plant.py`,
   `CRANK_RPM_PER_MS`), not a real gear model. Adequate to make the
   RPM-scheduled fuel-flow check exercisable and testable, not adequate
   for real correlation — needs a gear ratio table before v1.
4. **X-mode legality is derived, not annotated.** `track_distance.py`
   marks X-mode legal on straights only, as a conservative default. The
   plan flags real X-zone mapping as a HIGH-risk item requiring manual
   annotation from telemetry (analysis doc, Critical Risk Areas) — this
   default is a placeholder for that, not a substitute.
5. ~~`correlate_demo.py`'s open-loop lap has no braking/harvest wired
   in~~ **RESOLVED 19SEP2026** — see "Progress since 18SEP2026" above.

## Suggested next evenings (mirrors the plan's Phase structure)

1. ~~Wire `driver.py`'s braking/harvest logic into `correlate_demo.py`'s
   drive loop~~ **DONE 19SEP2026.**
2. **Next up (Phase 4, defect category 3 in the plan's own catalog —
   "min corner speed wrong, peaks OK → touch Cl_Z and mu, NOT aero
   drag"):** the current -51.2 km/h Gate E residual at s=1282m. Two
   candidate causes, change one at a time per Gate F discipline:
   a) `ASSUMED_MAX_BRAKING_MS2` in `correlate_demo.py` (currently a flat
   5.5g estimate) may be too conservative for that corner; b) `tyre_grip_coeff`
   / `downforce_coeff_z_mode` in `config.py` may need retuning now that
   there's a real per-apex residual to fit against, rather than only the
   single aggregate lap-time number they were calibrated to before.
3. Extend the extractor to dump a real point-telemetry trace; swap
   `build_reduced_fidelity_telemetry()` for the real thing; Gates B–D
   become evaluable, and Gate E can move from 7 apex points to a
   continuous residual.
4. Add a gear ratio table to replace the RPM proxy.
5. Reconcile the mass discrepancy and mark `citation_status` fields as
   `verified` once checked against the actual FIA text.
