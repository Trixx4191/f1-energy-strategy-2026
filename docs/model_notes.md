# Model Notes

## Problem framing

2026-spec F1 cars split power roughly 50/50 between ICE and MGU-K electrical
deployment, and pair that with active aero (X-Mode / Z-Mode). One hard rule
couples the two systems: **activating lift-off regen (harvesting) disables
active aero** for that portion of the lap. Given a battery with limited
capacity and a per-lap deploy energy cap, the strategic question is: at every
point on the lap, should the car deploy, harvest, or coast — and in which
aero mode? This repo formulates that as a constrained sequential optimization
problem and solves it with dynamic programming, then stress-tests the result
under uncertainty with Monte Carlo.

## Physics model

Deliberately a **point-mass, power-balance model** — not a full multibody
vehicle dynamics simulator (that's a separate, complementary project). Two
segment types:

- **Straights**: Euler-integrated longitudinal dynamics. Net force = tractive
  force (from ICE + chosen electrical deploy) minus drag (mode-dependent, ∝
  v²) minus rolling resistance. Integrated forward until segment length is
  covered.
- **Corners**: speed is capped at a physically-derived corner-speed limit —
  solved as a fixed point between downforce (which itself depends on speed)
  and available grip (tyre friction + downforce). If entry speed exceeds the
  limit, the car must brake; that braking event is where harvesting happens,
  capped by both the kinetic energy actually available to shed and the
  MGU-K's max harvest rate.

## DP state design — and a lesson learned

The first version of the DP solver used **(segment index, SoC bucket)** as
the state, treating entry speed into each segment as an external fixed
reference (computed once from a baseline policy) rather than part of the
state. This was meant to keep the state space small, but it broke a basic
correctness property: the "optimal" policy the DP found, once truly
forward-simulated through the actual sequential physics, came out **slower**
than a naive fixed-fraction baseline (69.02s vs 68.48s on the test track).

Root cause: different candidate action sequences produce different actual
exit speeds, but the DP was scoring all of them against the same fixed
reference speed for the next segment — so it couldn't see the downstream
cost of a locally-cheap-looking choice.

Fix: the state was expanded to **(segment index, SoC bucket, speed bucket)**.
With speed genuinely part of the state, every DP transition uses the actual
entry speed that action sequence would produce, so optimal substructure holds
and the search is self-consistent by construction. After the fix, the
DP-optimal policy beats the baseline by ~0.68s on the test track (see
`demo.py` output) — a meaningfully sized gain given F1 lap times, and in the
right direction, with a positive win margin rather than none.

This is left in the docs deliberately: it's a real bug that was caught by a
regression test (`test_dp_optimal_is_at_least_as_fast_as_baseline`) rather
than by inspection, which is the kind of thing worth being able to talk
through in an interview.

## Known simplifications (v1)

- **Real track, modelled energy layer.** Track geometry (straight lengths,
  corner positions, real apex speeds) comes from real 2026 telemetry (see
  "Data pipeline" in the README). Battery SoC and active-aero mode do not
  — those aren't in any public F1 data source, full stop, so the
  deployment/aero *decisions* remain a physics-grounded model on top of
  real geometry, not a reproduction of what a real car did.
- **Single-parameter drag calibration.** Vehicle drag coefficients are
  scaled by one multiplier (x1.68) so a baseline policy's lap time matches
  the real VER Q11 lap within ~0.1s. This is a blunt calibration against
  one lap, not a proper multi-parameter fit against a full session or
  multiple circuits — a real next step, not a claim this generalizes to
  every track out of the box.
- **Extraction coarsens closely-spaced corners.** The corner-apex detector
  (local minima in the speed trace) can merge tightly-spaced corners —
  Suzuka's esses (Turns 3-7) show up as one effective corner rather than
  five — into fewer effective corners than the real circuit has. Documented
  in the extracted track asset's own `extraction_method` field.
- **Discretized action space.** Deploy power is quantized to 5 levels (0,
  25, 50, 75, 100% of max); a continuous solver (e.g. Pontryagin/quadratic
  programming) would find a marginally better optimum at the cost of much
  more complexity. Documented tradeoff, not an oversight.
- **Regulatory constants are estimates.** Several 2026 numbers (exact
  deploy/harvest caps, battery capacity) are not all publicly confirmed at
  full precision — see `src/config.py` for which values are marked ESTIMATE
  and why.
- **Deployed power is not gated by real-time battery availability inside a
  single segment's physics integration** — a segment's speed trajectory
  assumes the full requested deploy power is delivered, and the resulting
  energy cost is then checked/clamped against the battery ledger afterward.
  In practice the DP's SoC-bucket constraints prevent it from ever choosing
  an action sequence that would need more energy than available, so this
  doesn't produce wrong DP results — but a future version could couple power
  delivery to instantaneous SoC directly for full physical rigor.
- **Single lap, not multi-lap SoC carryover.** The optimizer solves one lap
  in isolation; a race-length version would need to also decide a target
  end-of-lap SoC to hand off to the next lap's strategy.

## Roadmap

- Extend to a full race distance with lap-to-lap SoC carryover
- Add an "Overtake Mode vs Boost Mode" head-to-head EV scan against a
  configurable rival (mirrors the undercut/overcut engine in the companion
  pit-strategy repo)
- Calibrate corner speed limits against real circuit geometry
- Continuous (non-discretized) deploy optimization via a QP/Pontryagin
  solver, benchmarked against this DP for both solution quality and runtime
