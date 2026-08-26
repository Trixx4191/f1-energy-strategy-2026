import { Link } from 'react-router-dom';
import { SpeedLinesHero } from '../components/graphics/SpeedLinesHero';
import { TrackCurveGraphic } from '../components/graphics/TrackCurveGraphic';
import { BalanceMockup } from '../components/graphics/BalanceMockup';
import { SkewTag } from '../components/primitives';

const HIGHLIGHTS = [
  { id: 'segmentation', label: 'Corner Segmentation' },
  { id: 'balance', label: 'Vehicle Balance' },
  { id: 'tyre', label: 'Tyre Intelligence' },
  { id: 'brake', label: 'Brake Performance' },
  { id: 'ai', label: 'AI Engineer' },
];

const STATS = [
  { value: '86', unit: '', label: 'automated tests, all passing' },
  { value: '95', unit: '%', label: 'backend code coverage' },
  { value: '1.2', unit: 's', label: 'full 30-lap stint analysis' },
  { value: '3', unit: '', label: 'telemetry sources supported' },
];

export default function Landing() {
  return (
    <div style={{ background: 'var(--bg-void)', minHeight: '100vh' }}>
      <Nav />
      <Hero />
      <HighlightsStrip />
      <SectionSegmentation />
      <SectionBalance />
      <SectionRest />
      <StatsSection />
      <FinalCta />
      <Footer />
    </div>
  );
}

function Nav() {
  return (
    <div
      style={{
        position: 'sticky',
        top: 0,
        zIndex: 10,
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        padding: '16px 32px',
        background: 'rgba(21, 21, 30, 0.85)',
        backdropFilter: 'blur(8px)',
        borderBottom: '1px solid var(--line-hairline)',
      }}
    >
      <span style={{ fontFamily: 'var(--font-display)', fontStyle: 'italic', fontWeight: 700, fontSize: 18, color: 'var(--accent-red)' }}>
        TAE
      </span>
      <div style={{ display: 'flex', gap: 24, alignItems: 'center' }}>
        {HIGHLIGHTS.map((h) => (
          <a
            key={h.id}
            href={`#${h.id}`}
            style={{ fontSize: 13, color: 'var(--text-muted)', textDecoration: 'none' }}
            className="nav-link"
          >
            {h.label}
          </a>
        ))}
        <Link
          to="/app"
          style={{
            background: 'var(--accent-red)',
            color: '#fff',
            padding: '8px 18px',
            fontSize: 12,
            fontFamily: 'var(--font-display)',
            fontStyle: 'italic',
            fontWeight: 700,
            textTransform: 'uppercase',
            textDecoration: 'none',
            transform: 'skewX(-10deg)',
            display: 'inline-block',
          }}
        >
          <span style={{ display: 'inline-block', transform: 'skewX(10deg)' }}>Launch</span>
        </Link>
      </div>
    </div>
  );
}

function Hero() {
  return (
    <div style={{ position: 'relative', minHeight: '88vh', display: 'flex', alignItems: 'center', overflow: 'hidden' }}>
      <div style={{ position: 'absolute', inset: 0, opacity: 0.9 }}>
        <SpeedLinesHero />
      </div>
      <div style={{ position: 'relative', maxWidth: 640, padding: '0 32px' }}>
        <SkewTag>Telemetry Analysis Engine</SkewTag>
        <h1
          style={{
            fontSize: 'clamp(40px, 7vw, 76px)',
            lineHeight: 1.02,
            marginTop: 20,
            marginBottom: 20,
          }}
        >
          Reasons.
          <br />
          Not reports.
        </h1>
        <p style={{ fontSize: 17, color: 'var(--text-muted)', maxWidth: 480, lineHeight: 1.6, fontStyle: 'normal', textTransform: 'none' }}>
          Every corner, every lap, every tenth — decomposed into the specific,
          confidence-scored reason it happened. Built for engineers who want
          to know <em>why</em>, not just what.
        </p>
        <div style={{ display: 'flex', gap: 12, marginTop: 32 }}>
          <Link
            to="/app"
            style={{
              background: 'var(--accent-red)',
              color: '#fff',
              padding: '13px 28px',
              fontSize: 14,
              fontFamily: 'var(--font-display)',
              fontStyle: 'italic',
              fontWeight: 700,
              textTransform: 'uppercase',
              textDecoration: 'none',
              transform: 'skewX(-10deg)',
              display: 'inline-block',
            }}
          >
            <span style={{ display: 'inline-block', transform: 'skewX(10deg)' }}>Launch Dashboard</span>
          </Link>
          <a
            href="#segmentation"
            style={{
              border: '1px solid var(--line-hairline)',
              color: 'var(--text-primary)',
              padding: '13px 28px',
              fontSize: 14,
              fontFamily: 'var(--font-display)',
              fontStyle: 'italic',
              fontWeight: 700,
              textTransform: 'uppercase',
              textDecoration: 'none',
            }}
          >
            See how it works
          </a>
        </div>
      </div>
    </div>
  );
}

function HighlightsStrip() {
  return (
    <div
      style={{
        display: 'flex',
        gap: 32,
        justifyContent: 'center',
        flexWrap: 'wrap',
        padding: '20px 32px',
        borderTop: '1px solid var(--line-hairline)',
        borderBottom: '1px solid var(--line-hairline)',
      }}
    >
      {HIGHLIGHTS.map((h) => (
        <a
          key={h.id}
          href={`#${h.id}`}
          style={{ fontSize: 12, color: 'var(--text-muted)', textDecoration: 'none', letterSpacing: '0.04em', textTransform: 'uppercase' }}
        >
          {h.label}
        </a>
      ))}
    </div>
  );
}

function FeatureSection({
  id,
  eyebrow,
  title,
  copy,
  visual,
  reverse,
}: {
  id: string;
  eyebrow: string;
  title: string;
  copy: string;
  visual: React.ReactNode;
  reverse?: boolean;
}) {
  return (
    <div
      id={id}
      style={{
        display: 'flex',
        flexDirection: reverse ? 'row-reverse' : 'row',
        alignItems: 'center',
        gap: 48,
        maxWidth: 1100,
        margin: '0 auto',
        padding: '100px 32px',
        flexWrap: 'wrap',
      }}
    >
      <div style={{ flex: '1 1 380px' }}>
        <div style={{ fontSize: 12, color: 'var(--accent-red)', letterSpacing: '0.06em', marginBottom: 12 }}>{eyebrow}</div>
        <h2 style={{ fontSize: 'clamp(28px, 4vw, 42px)', marginBottom: 16, lineHeight: 1.1 }}>{title}</h2>
        <p style={{ fontSize: 15, color: 'var(--text-muted)', lineHeight: 1.7, maxWidth: 440, textTransform: 'none', fontStyle: 'normal' }}>
          {copy}
        </p>
      </div>
      <div style={{ flex: '1 1 320px', display: 'flex', justifyContent: 'center' }}>{visual}</div>
    </div>
  );
}

function SectionSegmentation() {
  return (
    <FeatureSection
      id="segmentation"
      eyebrow="TRACK-INDEPENDENT"
      title="Corner segmentation that doesn't need to know the track."
      copy="Braking zone, turn-in, apex, exit, full throttle — detected from the shape of the telemetry itself: speed, steering, lateral G. No hardcoded track positions, so it works on any circuit, any layout, any source."
      visual={
        <div style={{ width: '100%', maxWidth: 420 }}>
          <TrackCurveGraphic />
        </div>
      }
    />
  );
}

function SectionBalance() {
  return (
    <FeatureSection
      id="balance"
      eyebrow="ENTRY / MID / EXIT"
      title="Understeer and oversteer, with the math shown."
      copy="A self-calibrating steering-gain model per lap, not a fixed constant. Every classification carries a confidence score — because a borderline read on lap 3 shouldn't be treated the same as a clean, repeated pattern across a stint."
      visual={<BalanceMockup />}
      reverse
    />
  );
}

function SectionRest() {
  const items = [
    { title: 'Tyre Intelligence', copy: 'Per-lap grip index, trended across a stint — flagged as significant only when the slope clears the noise floor.' },
    { title: 'Brake Performance', copy: 'Real physics: ΔKE = ½m(v₁²−v₂²) per braking zone, plus fade detection against each corner\u2019s own first-lap baseline.' },
    { title: 'Powertrain', copy: 'Shift timing, early-upshift detection, coast segments — gracefully degraded confidence when gear/RPM data isn\u2019t available.' },
    { title: 'AI Engineer', copy: 'Tool-calling over verified computed metrics, never raw telemetry — grounded reasoning, not a chatbot guessing at CSV rows.' },
  ];
  return (
    <div style={{ maxWidth: 1100, margin: '0 auto', padding: '40px 32px 100px', display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 32 }}>
      {items.map((it) => (
        <div key={it.title} id={it.title === 'Tyre Intelligence' ? 'tyre' : it.title === 'Brake Performance' ? 'brake' : it.title === 'AI Engineer' ? 'ai' : undefined}>
          <h3 style={{ fontSize: 18, marginBottom: 10 }}>{it.title}</h3>
          <p style={{ fontSize: 14, color: 'var(--text-muted)', lineHeight: 1.65, textTransform: 'none', fontStyle: 'normal' }}>{it.copy}</p>
        </div>
      ))}
    </div>
  );
}

function StatsSection() {
  return (
    <div style={{ background: 'var(--bg-panel)', borderTop: '1px solid var(--line-hairline)', borderBottom: '1px solid var(--line-hairline)', padding: '80px 32px' }}>
      <div style={{ maxWidth: 1000, margin: '0 auto', display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 40, textAlign: 'center' }}>
        {STATS.map((s) => (
          <div key={s.label}>
            <div style={{ fontFamily: 'var(--font-display)', fontStyle: 'italic', fontWeight: 700, fontSize: 'clamp(36px, 5vw, 56px)', color: 'var(--accent-red)', lineHeight: 1 }}>
              {s.value}
              <span style={{ fontSize: '0.5em' }}>{s.unit}</span>
            </div>
            <div style={{ fontSize: 13, color: 'var(--text-muted)', marginTop: 10 }}>{s.label}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

function FinalCta() {
  return (
    <div style={{ textAlign: 'center', padding: '100px 32px' }}>
      <h2 style={{ fontSize: 'clamp(28px, 4vw, 44px)', marginBottom: 20 }}>Load a session. See why.</h2>
      <p style={{ color: 'var(--text-muted)', marginBottom: 32, textTransform: 'none', fontStyle: 'normal' }}>
        Synthetic data, real F1 sessions via FastF1, or your own sim racing / generic CSV export.
      </p>
      <Link
        to="/app"
        style={{
          background: 'var(--accent-red)',
          color: '#fff',
          padding: '14px 36px',
          fontSize: 15,
          fontFamily: 'var(--font-display)',
          fontStyle: 'italic',
          fontWeight: 700,
          textTransform: 'uppercase',
          textDecoration: 'none',
          transform: 'skewX(-10deg)',
          display: 'inline-block',
        }}
      >
        <span style={{ display: 'inline-block', transform: 'skewX(10deg)' }}>Launch Dashboard</span>
      </Link>
    </div>
  );
}

function Footer() {
  return (
    <div style={{ borderTop: '1px solid var(--line-hairline)', padding: '32px', textAlign: 'center' }}>
      <p style={{ fontSize: 12, color: 'var(--text-faint)', textTransform: 'none', fontStyle: 'normal' }}>
        Telemetry Analysis Engine — an independent engineering project. Not affiliated with or endorsed by Formula 1,
        FIA, or any team.
      </p>
    </div>
  );
}
