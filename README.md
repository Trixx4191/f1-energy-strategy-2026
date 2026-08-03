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
- Enforces the actual regulatory constraint that makes this a genuinely
  coupled problem: **activating lift-off regen (harvesting) disables active
  aero**
- Solves for the lap-time-optimal per-segment deployment/aero policy via
  dynamic programming over a **(segment, battery SoC, speed)** state space
- Compares the optimal policy against a naive fixed-fraction baseline
- Stress-tests both policies under Monte Carlo wind/grip uncertainty — the
  same reason real teams don't trust a single deterministic answer
- 15 tests covering the physics, the battery model, the regulatory coupling
  rule, and the optimizer's correctness (including a real bug the tests
  caught — see [`docs/model_notes.md`](docs/model_notes.md))

## Relationship to my other F1 project

This is deliberately a **separate, standalone project** from
[F1-Strategy-AI](https://github.com/Trixx4191/F1-Strategy-AI) (my Monte
Carlo pit-stop/rival strategy engine), not merged into it — different
problem class (constrained optimization vs. probabilistic decision
comparison), different data era (2026-spec regs vs. 2018–2024 historical
races). Conceptually they compose: an energy/aero deployment plan → pace →
tyre degradation → pit strategy → race outcome. See each repo's README for
the cross-link.

## Architecture

```
src/
├── config.py                  # Vehicle constants & 2026-spec assumptions (documented, some ESTIMATEs)
├── track/
│   └── segments.py            # Segment model + synthetic Spa-like track
├── energy/
│   ├── physics.py             # Drag, downforce, corner-speed-limit, tractive power
│   └── battery.py             # SoC model + the harvest-disables-aero rule
├── simulator/
│   ├── segment_eval.py        # Shared (time, exit_speed, energy_delta) evaluators
│   └── lap_sim.py             # Full forward lap simulation given a policy
└── optimizer/
    ├── dp_solver.py           # DP over (segment, SoC bucket, speed bucket)
    └── monte_carlo.py         # Wind/grip uncertainty layer

tests/                         # 15 tests: battery, lap sim, DP, Monte Carlo
docs/model_notes.md            # Full model writeup, including a documented bug/fix
demo.py                        # Runnable end-to-end example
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

Example output:

```
Optimal lap time:    67.80s
Baseline lap time:   68.48s
Gain over baseline: +0.682s
Energy deployed:    4.26 MJ (cap: 8.50 MJ)
Energy harvested:   0.54 MJ

=== Monte Carlo robustness (wind + grip noise, 1000 trials) ===
  DP-optimal:  mean= 67.85s  std=0.667s  P10-P90=[66.99, 68.70]s
  Baseline:    mean= 68.50s  std=0.594s  P10-P90=[67.74, 69.22]s
```

## Data honesty

FastF1's public telemetry does not expose raw battery SoC or active-aero
mode channels — those are proprietary team data, and 2026-season support in
FastF1 is still preliminary. Rather than overclaim data access this project
doesn't have, v1 runs on a physically-grounded **synthetic track model**
(segment lengths and corner radii loosely modelled on Spa-Francorchamps).
See [`docs/model_notes.md`](docs/model_notes.md) for the full list of
documented assumptions, simplifications, and the roadmap for calibrating
against real telemetry as more of the season is archived.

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
