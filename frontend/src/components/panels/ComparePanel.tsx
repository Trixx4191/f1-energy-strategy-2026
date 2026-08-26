import { useState } from 'react';
import { api } from '../../lib/api';
import type { CompareLapsDTO } from '../../types';
import { EmptyState, Panel } from '../primitives';

export function ComparePanel({ sessionId, lapNumbers }: { sessionId: string; lapNumbers: number[] }) {
  const [lapA, setLapA] = useState(lapNumbers[0] ?? 1);
  const [lapB, setLapB] = useState(lapNumbers[Math.min(1, lapNumbers.length - 1)] ?? 1);
  const [report, setReport] = useState<CompareLapsDTO | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function run() {
    setLoading(true);
    setError(null);
    try {
      const r = await api.compareLaps(sessionId, lapA, lapB);
      setReport(r);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }

  return (
    <Panel title="Lap-Time Sensitivity">
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 12 }}>
        <select value={lapA} onChange={(e) => setLapA(Number(e.target.value))} style={selectStyle}>
          {lapNumbers.map((l) => (
            <option key={l} value={l}>
              Lap {l} (ref)
            </option>
          ))}
        </select>
        <span style={{ color: 'var(--text-faint)' }}>vs</span>
        <select value={lapB} onChange={(e) => setLapB(Number(e.target.value))} style={selectStyle}>
          {lapNumbers.map((l) => (
            <option key={l} value={l}>
              Lap {l}
            </option>
          ))}
        </select>
        <button
          onClick={run}
          disabled={loading}
          style={{ background: 'var(--accent-red)', color: '#ffffff', border: 'none', borderRadius: 4, padding: '6px 12px', fontSize: 12, fontWeight: 600 }}
        >
          {loading ? 'Comparing…' : 'Compare'}
        </button>
      </div>

      {error && <EmptyState message={error} />}
      {!report && !error && <EmptyState message="Pick two laps and compare." />}

      {report && (
        <>
          <div style={{ display: 'flex', gap: 24, marginBottom: 12 }} className="mono">
            <div>
              <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>Total delta</div>
              <div style={{ fontSize: 18, color: (report.total_delta_s ?? 0) > 0 ? 'var(--ch-brake)' : 'var(--ch-throttle)' }}>
                {report.total_delta_s !== null ? `${report.total_delta_s > 0 ? '+' : ''}${report.total_delta_s.toFixed(3)}s` : '—'}
              </div>
            </div>
          </div>
          {report.segments.map((s, i) => (
            <div
              key={i}
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                padding: '6px 0',
                borderTop: '1px solid var(--line-hairline)',
                fontSize: 13,
              }}
            >
              <div>
                <div>{s.segment_label}</div>
                {s.associated_factors.length > 0 && (
                  <div style={{ fontSize: 11, color: 'var(--text-faint)' }}>{s.associated_factors.join(', ')}</div>
                )}
              </div>
              <span className="mono" style={{ color: s.delta_time_s > 0.01 ? 'var(--ch-brake)' : s.delta_time_s < -0.01 ? 'var(--ch-throttle)' : 'var(--text-faint)' }}>
                {s.delta_time_s > 0 ? '+' : ''}
                {s.delta_time_s.toFixed(3)}s
              </span>
            </div>
          ))}
        </>
      )}
    </Panel>
  );
}

const selectStyle: React.CSSProperties = {
  background: 'var(--bg-panel-raised)',
  border: '1px solid var(--line-hairline)',
  color: 'var(--text-primary)',
  borderRadius: 4,
  padding: '6px 8px',
  fontSize: 12,
};
