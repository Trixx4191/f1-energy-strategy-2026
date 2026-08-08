# Engineering Decisions

This project has been through adversarial testing rather than feature-only
development, matching the standard set by the companion
[F1-Strategy-AI](https://github.com/Trixx4191/F1-Strategy-AI) repo. This doc
records the real design decisions and the real bug found along the way —
kept here rather than smoothed over, because the debugging story is more
useful than a clean narrative that never happened.

---

## 1. The DP state-space bug: optimal-in-theory, worse-in-practice

**What happened:** The first version of `solve_optimal_deployment` used
`(segment_index, soc_bucket)` as the DP state. Entry speed into each segment
was treated as an external, fixed reference profile — computed once from a
baseline policy — rather than as part of the state itself. This was a
deliberate simplification to keep the state space small (avoiding a
3-dimensional search), with the intention of iterating the reference profile
via fixed-point iteration (solve → re-derive entry speeds from the chosen
policy → re-solve → repeat) to converge toward self-consistency.

**How it was caught:** `test_dp_optimal_is_at_least_as_fast_as_baseline`
asserted that the DP-chosen policy, once forward-simulated through the real
sequential physics, should never be slower than a simple fixed-fraction
baseline policy — a basic sanity bound on what "optimal" should mean. The
assertion failed: **69.02s for the "optimal" policy vs. 68.48s for the naive
baseline**, even after 4 rounds of fixed-point iteration.

**Root cause:** The fixed-point iteration converges the *reference* entry
speed profile to match what the *final chosen policy* produces — but it does
nothing to fix the DP's internal reasoning *during* the search. At every
stage of the DP, all SoC-bucket paths reaching that stage were scored against
the *same* fixed entry speed, regardless of which sequence of actions
actually got them there. Two different paths to the same SoC bucket can
legitimately arrive at different real speeds (one may have deployed
aggressively on the previous straight, another conservatively) — but the DP
had no way to tell them apart, because speed wasn't part of the state. This
let some candidate actions look artificially cheap during the search, and
the resulting "optimum" wasn't actually optimal under the true dynamics —
it was optimal under a self-contradictory internal model.

**Fix:** Expanded the DP state to `(segment_index, soc_bucket, speed_bucket)`
— a genuine 2D state per stage, discretized at 26 speed buckets (0–100 m/s)
× 41 SoC buckets by default. With speed in the state, every transition uses
the actual entry speed that action sequence produces, so different paths to
"the same SoC" but different speeds are correctly treated as different
states, and optimal substructure holds by construction. This removed the
fixed-point iteration entirely — it's no longer needed, since the DP is
self-consistent by design rather than by external patching.

**Result after fix:** DP-optimal beats baseline by ~0.68s on the test track,
and the regression test now passes without needing to be loosened. The
Monte Carlo layer also confirms the fixed policy is not just faster on
average but comparably robust to noise (see `demo.py` output in the README).

**Lesson:** A fixed-point outer loop around a structurally incomplete DP
state can *look* like progress (the reference profile does stabilize) without
fixing the actual defect, because the outer loop only ever affects what's
fed *into* the next solve — it can't retroactively make the DP's internal
per-stage comparisons apples-to-apples. When a search algorithm needs to
compare paths that could have taken genuinely different physical
trajectories, the discriminating variable belongs in the state, not in an
external reference recomputed between solves.

---

## 2. Why battery over/under-charge clamps instead of raising

**Decision:** `apply_energy_delta` clamps SoC to `[soc_min, soc_max]` by
default rather than raising an exception, with a `strict=True` flag
available for tests that want to assert bound violations explicitly.

**Reasoning:** Real battery management systems behave this way physically —
harvested energy beyond a full battery is dissipated as brake heat rather
than "rejected," and deploy power tapers off as the store empties rather
than the car being able to physically overdraw a battery that isn't there.
Raising an exception on every boundary-adjacent policy made even reasonable
baseline policies fail outright (e.g., harvesting immediately after starting
a lap at 100% SoC), which doesn't reflect how these systems actually behave
and made testing unnecessarily brittle. The DP solver itself still explicitly
excludes any transition that would require going out of bounds (see
`dp_solver.py`) — clamping in the physics layer is a safety net for the
forward simulator, not a substitute for the optimizer respecting real
constraints.

---

## 3. Why battery capacity is deliberately smaller than the per-lap deploy cap

**Decision:** `battery_capacity_mj` (4.0 MJ) is set smaller than
`max_deploy_energy_per_lap_mj` (8.5 MJ) in `config.py`.

**Reasoning:** This isn't a mistake — it mirrors the real 2026 constraint.
You cannot deploy your full per-lap energy allowance without harvesting
partway through the lap to replenish the store; the battery and the deploy
cap operate on different timescales (instantaneous store vs. cumulative
lap budget). A baseline or optimizer that assumes it can deploy at 100% power
continuously for an entire lap without ever harvesting is not just
suboptimal, it's physically infeasible — which is exactly the kind of
constraint that makes this problem non-trivial in the first place. See
`_baseline_policy` in `dp_solver.py`, which deploys at a fixed moderate
fraction rather than a saturating one, specifically to stay feasible under
this constraint.
