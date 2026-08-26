# F1 Energy Deployment & Active Aero Strategy Optimizer (2026-spec)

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

## Dashboard

A static dashboard, generated from a real run of the optimizer and Monte
Carlo layer — not mock data. Dark, editorial theme in place of a generic
data-dashboard look: serif italic headings, warm bronze accent, monospace
telemetry numerals, an animated speed-trace hero.

```bash
PYTHONPATH=$(pwd) python dashboard/build_dashboard.py
open dashboard/index.html   # or just double-click it
```

Regenerate it any time the model, track, or config changes — it always
reflects a real simulation run, never placeholder numbers.

## Architecture

```
src/
├── config.py                  # Vehicle constants & 2026-spec assumptions (documented, some ESTIMATEs; drag calibrated against real lap)
├── track/
│   └── segments.py            # Segment model + real-telemetry track loader (+ synthetic fallback for tests)
├── energy/
│   ├── physics.py             # Drag, downforce, corner-speed-limit, tractive power
│   └── battery.py             # SoC model + the harvest-disables-aero rule
├── simulator/
│   ├── segment_eval.py        # Shared (time, exit_speed, energy_delta) evaluators; power tapers with real battery headroom
│   └── lap_sim.py             # Full forward lap simulation given a policy
└── optimizer/
    ├── dp_solver.py           # DP over (segment, SoC bucket, speed bucket)
    └── monte_carlo.py         # Wind/grip uncertainty layer

data/tracks/                   # Real-telemetry-derived track assets (JSON)
scripts/
└── extract_track_from_telemetry.py  # Reproducible extraction from TracingInsights/2026 telemetry
tests/                          # 15 tests: battery, lap sim, DP, Monte Carlo, real-lap-time calibration
docs/
├── model_notes.md             # Full model writeup: physics, DP design, assumptions
└── decisions.md                # Real engineering decisions and the bug found & fixed
dashboard/
├── template.html              # Dashboard shell (HTML/CSS/Chart.js, no data baked in)
├── build_dashboard.py         # Runs the optimizer + Monte Carlo, injects real data
└── index.html                 # Generated — always reflects the latest simulation run
demo.py                        # Runnable end-to-end CLI example
```

## Quickstart

```bash
git clone <this-repo>
cd f1-energy-strategy-2026
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt

PYTHONPATH=$(pwd) python demo.py
PYTHONPATH=$(pwd) pytest tests/ -v
```

Example output (real Suzuka track, calibrated against VER's 90.262s qualifying lap):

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
