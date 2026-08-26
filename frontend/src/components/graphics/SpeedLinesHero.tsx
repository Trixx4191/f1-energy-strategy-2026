/**
 * Original abstract graphic: converging speed lines fading into a red glow,
 * evoking motion/velocity without depicting any real car, driver, or team
 * livery. Built as code, not sourced imagery — avoids any copyright/likeness
 * issue entirely while still delivering the visual energy a hero section needs.
 */
export function SpeedLinesHero() {
  const lines = Array.from({ length: 24 }, (_, i) => {
    const y = 40 + i * 26;
    const lengthVariance = 200 + ((i * 37) % 260);
    const opacity = 0.08 + (i % 5) * 0.03;
    return { y, length: lengthVariance, opacity };
  });

  return (
    <svg viewBox="0 0 1200 700" width="100%" height="100%" preserveAspectRatio="xMidYMid slice" style={{ display: 'block' }}>
      <defs>
        <radialGradient id="glow" cx="85%" cy="50%" r="65%">
          <stop offset="0%" stopColor="#e10600" stopOpacity="0.35" />
          <stop offset="45%" stopColor="#e10600" stopOpacity="0.08" />
          <stop offset="100%" stopColor="#e10600" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="lineFade" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0" />
          <stop offset="70%" stopColor="#ffffff" stopOpacity="1" />
          <stop offset="100%" stopColor="#e10600" stopOpacity="1" />
        </linearGradient>
      </defs>

      <rect x="0" y="0" width="1200" height="700" fill="url(#glow)" />

      {lines.map((l, i) => (
        <line
          key={i}
          x1={1200 - l.length}
          y1={l.y}
          x2={1200}
          y2={l.y - 15}
          stroke="url(#lineFade)"
          strokeWidth={i % 4 === 0 ? 2 : 1}
          opacity={l.opacity}
        />
      ))}

      {/* a few bolder accent lines for depth */}
      <line x1="500" y1="340" x2="1200" y2="300" stroke="#e10600" strokeWidth="2" opacity="0.5" />
      <line x1="600" y1="380" x2="1200" y2="360" stroke="#ffffff" strokeWidth="1.5" opacity="0.3" />
      <line x1="450" y1="420" x2="1200" y2="440" stroke="#e10600" strokeWidth="1" opacity="0.4" />
    </svg>
  );
}
