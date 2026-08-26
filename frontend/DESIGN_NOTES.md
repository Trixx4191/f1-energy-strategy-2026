# TAE Frontend — Design Plan

## Subject & audience
A race engineer's telemetry analysis dashboard. Audience: engineers/drivers
reviewing session data trackside or post-session — people who live in dark
telemetry software (MoTeC i2, Cosworth Pi Toolbox, ATLAS) all day. This is
NOT a marketing page; the "hero" is the live trace chart itself, since
that's the most characteristic object in this world.

## Why dark, grounded (not a cliché)
Real trackside telemetry displays are dark for a concrete reason: glare
on garage/pit-wall monitors and long screen-time legibility, and every
tool in this genre (MoTeC i2 especially) uses layered colored channel
traces on a dark background as its actual working convention, not a
stylistic choice. Following that convention here is domain-authentic,
not the generic "near-black + one neon accent" AI default — the tell
here is MULTIPLE consistent per-channel colors used as a coding system
throughout, not one accent.

## Color (named, hex)
- `--bg-void`: #0C0F13 (page background)
- `--bg-panel`: #151A20 (card/panel surface)
- `--bg-panel-raised`: #1C222A (hover/active panel state)
- `--line-hairline`: #262E38 (grid lines, dividers)
- `--text-primary`: #E8ECF1
- `--text-muted`: #8B95A3
- Channel colors (consistent everywhere a channel appears, exactly like a
  real telemetry tool's per-channel legend):
  - `--ch-speed`: #4FD1E8 (cyan)
  - `--ch-throttle`: #7ED957 (green — "go")
  - `--ch-brake`: #F0554C (red — "stop")
  - `--ch-steering`: #B48EF0 (violet)
- `--accent-amber`: #F0A93B (pit-board amber — interactive/warning/CTA color)
- Balance semantic colors: understeer `--ch-brake`-family (#F0554C, tinted),
  oversteer violet-family (#B48EF0, tinted), neutral `--text-muted`.

## Type
- Display/headers: **Space Grotesk** (condensed-technical, numbers-forward
  — reads like a dashboard readout, not a blog headline)
- Body: **Inter** (neutral, high legibility at small sizes)
- Data/numeric: **JetBrains Mono**, tabular-nums, used for EVERY number in
  the UI (lap times, deltas, confidences, speeds) — consistent monospace
  numerals is what makes tables of telemetry scannable at a glance, this
  is a real convention from the domain, not decoration.

## Layout concept (ASCII)
```
┌─────────────┬──────────────────────────────────────────┬──────────┐
│ SESSION      │  TRACE CHART (speed/throttle/brake)      │ AI CHAT  │
│ - synthetic  │  with corner markers overlaid            │ drawer   │
│   controls   │                                          │ (collap- │
│ - CSV upload │                                          │  sible)  │
│ - lap list   ├──────────────────────────────────────────┤          │
│              │  [Overview][Driver][Balance][Tyre]        │          │
│              │  [Brake][Powertrain][Compare][Recs]       │          │
│              │  ── active panel content ──               │          │
└─────────────┴──────────────────────────────────────────┴──────────┘
```
Left rail = session/data source control (narrow, persistent). Center =
the actual analysis (trace + tabbed panels, this is where 90% of
attention goes). Right = AI chat, collapsible so it doesn't compete with
the trace for space by default.

## Signature element
**The confidence indicator.** Every metric in this whole engine carries a
confidence score — that's the product's actual core differentiator (see
project plan: "confidence-scored everything" was called out as the
single most important trust-building feature). So instead of a decorative
signature flourish, the signature IS a small consistent confidence
indicator (a short horizontal tick-bar, not a percentage badge — reads
faster) that appears next to every single derived number in the UI, using
the same visual language everywhere: full amber bar = high confidence,
partial + muted = lower. This is restrained (small, consistent, not
loud) but it's the one thing a user will start recognizing as "this app's
thing" after five minutes of use, and it directly embodies what makes
this product different from a generic dashboard.

## Self-critique
- Considered numbered step markers (01/02/03) for the phase panels —
  rejected, tabs aren't a sequence the user reads in order, they jump
  around. Numbering would be decoration, not information.
- Considered a bigger hero/marketing-style landing view — rejected, this
  tool has no "landing" state that matters; a race engineer opens it and
  wants data immediately. Empty state = clear call to load a session, not
  a hero graphic.
- One risk taken: the confidence-tick as a recurring atomic UI element
  rather than a one-off chart. Justified because it's the product's real
  differentiator, not an arbitrary flourish.

---

## Revision: F1 broadcast theme

Pivoting from generic dark-telemetry-tool styling to the official Formula 1
broadcast/brand aesthetic — the look used in F1TV graphics, timing towers,
and driver lower-thirds. This is a legitimate, recognizable "F1 theme" a
user would expect from that phrase, distinct from the MoTeC-style look
this started as.

### What changes
- **Color**: F1's actual brand navy-black (#15151E, not pure black) +
  F1 red (#E10600) as the single dominant accent, replacing amber.
  Channel colors keep their differentiation but shift to sit next to red
  without clashing (brake reuses red intentionally — brake=red is already
  the correct semantic mapping, and it's literally F1's own accent color).
- **Type**: swap Space Grotesk for **Titillium Web** (bold italic) —
  this is the open-source font most F1 fan/broadcast-style projects use
  as a stand-in for F1's licensed "Formula1 Display" font, and it has
  the right bold-condensed-italic character. Data stays in JetBrains
  Mono — that convention was right regardless of theme.
- **Shape**: F1 broadcast graphics are built from skewed
  parallelograms — driver name plates, position tags, tab bars are all
  cut at an angle, not rectangles. Panels get a angled red accent bar;
  tabs become skewed pill shapes with bold italic labels, matching the
  actual F1 UI language rather than a generic dashboard tab strip.
- **Signature element unchanged in concept, restyled**: the confidence
  tick stays (still the product's real differentiator), just recolored
  to red so it belongs to this palette instead of amber.

### Self-critique
- Red-on-black at this saturation risks looking like a "warning" state
  if overused — kept red to accents/headers/active-states only, body
  text and most surfaces stay white/gray so red still reads as "this is
  the brand," not "something is wrong."
- Didn't add a literal checkered-flag pattern — considered it, but at
  UI-chrome scale it reads as clutter/cliché rather than motorsport
  authenticity; the skewed-parallelogram shape language does more of
  that work more usefully.
