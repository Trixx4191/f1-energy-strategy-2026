# F1 Energy Deployment & Active Aero Strategy Optimizer (2026-spec)

> **18SEP2026 update:** this repo has been reorganized around a
> correlation-first plan (validate a physics model against a real driven
> lap, point by point) rather than the original DP-optimizer-first
> structure. The DP solver, Monte Carlo layer, and dashboard are real,
> tested, and still run — but they've moved to `archive/`, since they're a
> different problem class from the new v0 critical path. Start with
> `correlate_demo.py` and `docs/plan_reconciliation.md`, which records
> exactly what moved, what changed, and why.

> **The problem every 2026 F1 team is currently unsolved on, formulated as a
> constrained dynamic program.**
> A per-lap energy deployment optimizer for 2026-spec F1 cars — deciding, for
> every segment of a lap, whether to deploy or harvest electrical energy, and
> which active aero mode to run, subject to the real regulatory coupling
> between the two systems.

## Why this project exists

The 2026 regulations replaced ground-effect aero with active aero (X-Mode /
Z-Mode) and pushed the power unit to a roughly 50/50 split between ICE and
electrical power — up from ~20% electrical before, with the MGU-H removed
entirely and the MGU-K carrying far more of the load.

That's not a solved problem in the paddock right now. At the Belgian Grand
Prix a few weeks into the season, Red Bull was reportedly still undecided
over which deployment strategy would work best, and Williams ran five
different presets because their own simulations hadn't converged on a clear
answer. The scale of the regression is visible in lap time itself: 2025's
Spa pole lap was 1:40.562; 2026's was 1:44.361 — roughly four seconds
slower, largely attributable to unresolved energy/aero deployment. Sources:
[Autosport — Spa data under 2026 rules](https://www.autosport.com/f1/news/the-data-that-reveals-how-different-spa-is-under-f1s-2026-rules/10840075/),
[2026 rules explained](https://f1chronicle.com/2026-f1-rules-explained/).

This project doesn't claim to out-engineer a real F1 strategy department. It
does formulate the actual problem they're wrestling with — deploy-vs-harvest
and aero-mode choice under a battery constraint and a hard regulatory
coupling rule — as a well-posed optimization problem, and solves it
end-to-end with a tested, documented codebase.

## What this does

- Models 2026-spec longitudinal vehicle dynamics: ICE + MGU-K tractive power,
  mode-dependent drag/downforce, physically-derived corner speed limits
- Runs on a **real track extracted from real 2026 telemetry** (VER's Suzuka
  qualifying lap), not an invented layout — see the data pipeline section
  below
- Enforces the actual regulatory constraint that makes this a genuinely
  coupled problem: **activating lift-off regen (harvesting) disables active
  aero**
- Solves for the lap-time-optimal per-segment deployment/aero policy via
  dynamic programming over a **(segment, battery SoC, speed)** state space
- Compares the optimal policy against a naive fixed-fraction baseline —
  calibrated so that baseline lands within ~0.1s of the real lap time
- Stress-tests both policies under Monte Carlo wind/grip uncertainty — the
  same reason real teams don't trust a single deterministic answer
- 15 tests covering the physics, the battery model, the regulatory coupling
  rule, and the optimizer's correctness (including a real bug the tests
  caught — full writeup in [`docs/decisions.md`](docs/decisions.md))

## Relationship to my other F1 project

This is deliberately a **separate, standalone project** from
[F1-Strategy-AI](https://github.com/Trixx4191/F1-Strategy-AI) (my Monte
Carlo pit-stop/rival strategy engine), not merged into it — different
problem class (constrained optimization vs. probabilistic decision
comparison), different data era (2026-spec regs vs. 2018–2024 historical
races). Conceptually they compose: an energy/aero deployment plan → pace →
tyre degradation → pit strategy → race outcome. See each repo's README for
the cross-link.

## Dashboard (archived, not on the v0 path)

A static dashboard, generated from a real run of the optimizer and Monte
Carlo layer — not mock data. Dark, editorial theme in place of a generic
data-dashboard look: serif italic headings, warm bronze accent, monospace
telemetry numerals, an animated speed-trace hero.

Moved to `archive/dashboard/` — the correlation-first plan this repo now
follows is explicit that the v0 interface is a printed residual sentence,
not a website (see `docs/plan_reconciliation.md`). Still real, tested code;
still runs:

```bash
PYTHONPATH=$(pwd) python archive/dashboard/build_dashboard.py
open archive/dashboard/index.html   # or just double-click it
```

## Architecture

```
regs_2026.yaml                 # Hard regulatory clamps, separate from tunable params (NEW)
correlate_demo.py               # v0 interface: plant + audit + correlate, prints ONE residual sentence (NEW)
pytest.ini                      # Scopes default `pytest` to tests/ (archive/ excluded by default)

src/
├── config.py                  # Tunable vehicle params (some ESTIMATEs; drag calibrated against real lap)
├── plant.py                   # NEW: distance-based integrator, Fx_tire/Fx_PU force convention, wing slew, per-lap ERS budget reset
├── driver.py                  # NEW: point-follower braking model + v0 deploy heuristic
├── regs_auditor.py            # NEW: fail-closed IllegalLapError, checks every clamp in regs_2026.yaml
├── correlate.py                # NEW: point-by-point residuals + gates A-F, resampled onto a shared 1m grid
├── track_distance.py           # NEW: bridges segment/radius track model to a continuous s-grid, kappa(s)
├── track/
│   └── segments.py            # Segment model + real-telemetry track loader (+ synthetic fallback for tests)
├── energy/
│   ├── physics.py             # Drag, downforce, corner-speed-limit, tractive power
│   └── battery.py             # SoC model + the harvest-disables-aero rule (used by the archived optimizer layer)
└── simulator/
    ├── segment_eval.py        # Shared (time, exit_speed, energy_delta) evaluators
    ├── lap_sim.py              # Full forward lap simulation given a policy
    └── baseline_policy.py      # NEW: naive reference policy, extracted so the calibration test doesn't need the archived DP layer

data/tracks/                   # Real-telemetry-derived track assets (JSON)
scripts/
└── extract_track_from_telemetry.py  # Reproducible extraction from TracingInsights/2026 telemetry
tests/                          # 34 tests: battery, lap sim, plant, driver, regs auditor, correlation, real-lap-time calibration
docs/
├── model_notes.md             # Original model writeup: physics, DP design, assumptions
├── decisions.md                # Real engineering decisions and the bug found & fixed
└── plan_reconciliation.md      # NEW: what moved, what changed, and why (read this first)

archive/                        # Out of the v0 critical path, not deleted -- still real, tested, runnable
├── optimizer_strategy_layer/   # DP solver + Monte Carlo + demo.py: a different problem class (strategy optimization, not correlation)
└── dashboard/                  # Static HTML dashboard: the plan's v0 interface is a residual sentence, not a website
```

## Quickstart

```bash
git clone <this-repo>
cd f1-energy-strategy-2026
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt

PYTHONPATH=$(pwd) python correlate_demo.py
PYTHONPATH=$(pwd) pytest -v          # core v0 suite (tests/), archive/ excluded by pytest.ini
```

Example output (real Suzuka track):

```
Track: 15 segments, 5771 m (real Suzuka lap, VER Q11)

Regulation auditor: ILLEGAL LAP -- delta-SoC 8.504 MJ exceeds 4.000 MJ cap (Art. 5.x (ERS))
```

This is the expected v0 outcome, not a bug: the open-loop driver model
doesn't wire in braking/harvest yet, so it deploys everywhere and trips the
fail-closed ΔSoC clamp on the first run — exactly the "run open-loop lap,
expect garbage" milestone the plan describes. See
`docs/plan_reconciliation.md` for the next steps that get this to a legal,
correlated lap.

The original DP-optimizer demo (still fully working, archived) prints the
old-style output:

```bash
PYTHONPATH=$(pwd) python archive/optimizer_strategy_layer/demo.py
```
```
Optimal lap time:    89.71s
Baseline lap time:   90.19s
Gain over baseline: +0.477s
Energy deployed:    5.04 MJ (cap: 8.50 MJ)
Energy harvested:   1.24 MJ

=== Monte Carlo robustness (wind + grip noise, 1000 trials) ===
  DP-optimal:  mean= 89.71s  std=0.579s  P10-P90=[88.98, 90.46]s
  Baseline:    mean= 90.22s  std=0.602s  P10-P90=[89.42, 90.96]s
```

## Data pipeline — what's real and what's modelled

This is the honest breakdown, not a marketing gloss:

**Real** — sourced from actual 2026 F1 telemetry (via the free, public
[TracingInsights/2026](https://github.com/TracingInsights/2026) archive,
itself built on FastF1 + official timing):
- Track geometry: straight lengths and corner positions, extracted from
  VER's real 90.262s Suzuka qualifying lap (`scripts/extract_track_from_telemetry.py`)
- Real observed apex speeds at every corner
- The real lap time itself, used as a calibration target

**Derived, self-consistently** — not in the telemetry directly, but computed
from it using this repo's own physics model rather than guessed:
- Corner radius: inferred by inverting the model's corner-speed-limit
  formula against the real observed apex speed
- Vehicle drag: calibrated (one parameter) so a baseline policy's lap time
  on the real track lands within ~0.1s of the real 90.262s lap

**Modelled overlay, not observed** — and there's a hard reason for that:
FastF1 and every public F1 data source do not expose battery
state-of-charge or active-aero mode telemetry. That's proprietary team
data — nobody outside the team has it, not "not yet available to this
project" but genuinely not public anywhere. So the energy deployment and
aero-mode *decisions* this repo optimizes are a physics-grounded model
running on top of real track geometry, not a reproduction of what any real
car actually did lap to lap.

Full breakdown, including the exact extraction method and its limitations
(closely-spaced corners like Suzuka's esses can merge into fewer effective
corners), in [`docs/model_notes.md`](docs/model_notes.md).

To regenerate the track asset from scratch or build one for a different
circuit/driver/lap, see
[`scripts/extract_track_from_telemetry.py`](scripts/extract_track_from_telemetry.py).

## Key references

- [Autosport — Spa data reveals how different 2026 rules are](https://www.autosport.com/f1/news/the-data-that-reveals-how-different-spa-is-under-f1s-2026-rules/10840075/)
- [F1Chronicle — 2026 rules explained](https://f1chronicle.com/2026-f1-rules-explained/)
- [The Overcut — reverse-engineering 2026 battery strategy from testing](https://theovercut.substack.com/p/inside-f1s-2026-energy-war-reverse)
- [Motorsport.com — are drivers really being beaten by AI in 2026 power units?](https://www.motorsport.com/f1/news/explained-are-drivers-really-being-beaten-by-ai-elements-in-f1s-2026-power-units/10840877/)

## License

MIT

## Author

Built by a computer engineering student and F1 enthusiast, as a companion
piece to [F1-Strategy-AI](https://github.com/Trixx4191/F1-Strategy-AI). If
you work in motorsport data, simulation, or performance engineering — let's
talk.
