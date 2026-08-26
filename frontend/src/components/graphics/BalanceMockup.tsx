/**
 * A stylized, static representation of the real dashboard's balance panel
 * — honest marketing (this is what the actual UI looks like, simplified),
 * not a fabricated screenshot claiming functionality that doesn't exist.
 */
export function BalanceMockup() {
  const rows: { label: string; result: 'understeer' | 'neutral' | 'oversteer'; confidence: number }[] = [
    { label: 'Entry', result: 'understeer', confidence: 0.8 },
    { label: 'Mid', result: 'neutral', confidence: 0.6 },
    { label: 'Exit', result: 'neutral', confidence: 0.9 },
  ];

  const color = (r: string) => (r === 'understeer' ? '#e10600' : r === 'oversteer' ? '#b486ff' : '#9a9aa5');

  return (
    <div
      style={{
        background: '#1e1e27',
        border: '1px solid #38383f',
        borderRadius: 8,
        padding: '18px 20px',
        maxWidth: 280,
      }}
    >
      <div style={{ fontSize: 11, color: '#9a9aa5', marginBottom: 12 }}>CORNER 2 — BALANCE</div>
      {rows.map((r) => (
        <div key={r.label} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '6px 0' }}>
          <span style={{ fontSize: 13, color: '#9a9aa5' }}>{r.label}</span>
          <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{ color: color(r.result), fontWeight: 700, fontSize: 12, textTransform: 'uppercase', fontFamily: 'Titillium Web, sans-serif', fontStyle: 'italic' }}>
              {r.result}
            </span>
            <span style={{ display: 'inline-flex', gap: 2 }}>
              {Array.from({ length: 5 }, (_, i) => (
                <span
                  key={i}
                  style={{
                    width: 2,
                    height: 6 + i * 1.5,
                    background: i < Math.round(r.confidence * 5) ? '#e10600' : '#3a3a42',
                    display: 'inline-block',
                  }}
                />
              ))}
            </span>
          </span>
        </div>
      ))}
    </div>
  );
}
