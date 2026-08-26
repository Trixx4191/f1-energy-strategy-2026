/**
 * Original abstract track-curve graphic — a generic S-curve with corner
 * markers, in the same visual language as the app's real corner
 * segmentation (small dotted markers + labels), not a copy of any real
 * circuit layout.
 */
export function TrackCurveGraphic() {
  return (
    <svg viewBox="0 0 500 300" width="100%" height="100%" style={{ display: 'block' }}>
      <path
        d="M 20 250 C 120 250, 140 80, 260 80 S 420 220, 480 60"
        fill="none"
        stroke="#38383f"
        strokeWidth="14"
        strokeLinecap="round"
      />
      <path
        d="M 20 250 C 120 250, 140 80, 260 80 S 420 220, 480 60"
        fill="none"
        stroke="#e10600"
        strokeWidth="2"
        strokeDasharray="6 10"
        strokeLinecap="round"
        opacity="0.7"
      />
      {[
        { x: 20, y: 250, label: 'C1' },
        { x: 260, y: 80, label: 'C2' },
        { x: 480, y: 60, label: 'C3' },
      ].map((p) => (
        <g key={p.label}>
          <circle cx={p.x} cy={p.y} r="5" fill="#e10600" />
          <text x={p.x} y={p.y - 14} fill="#9a9aa5" fontSize="12" fontFamily="JetBrains Mono, monospace" textAnchor="middle">
            {p.label}
          </text>
        </g>
      ))}
    </svg>
  );
}
