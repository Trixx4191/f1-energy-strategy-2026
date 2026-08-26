import { useEffect, useState } from 'react';
import { api } from '../../lib/api';
import type { CornerDriverMetricsDTO } from '../../types';
import { ConfidenceTick } from '../ConfidenceTick';
import { EmptyState, Panel } from '../primitives';

export function DriverPanel({ sessionId, lapNumber }: { sessionId: string; lapNumber: number }) {
  const [corners, setCorners] = useState<CornerDriverMetricsDTO[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setCorners(null);
    setError(null);
    api
      .getDriverReport(sessionId, lapNumber)
      .then((r) => setCorners(r.corners))
      .catch((e) => setError(String(e)));
  }, [sessionId, lapNumber]);

  if (error) return <Panel title="Driver Performance"><EmptyState message={error} /></Panel>;
  if (!corners) return <Panel title="Driver Performance"><EmptyState message="Loading…" /></Panel>;

  return (
    <Panel title="Driver Performance">
      <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
        <thead>
          <tr style={{ textAlign: 'left', color: 'var(--text-muted)', fontSize: 11, textTransform: 'uppercase' }}>
            <th style={th}>Corner</th>
            <th style={th}>Brake pt (m)</th>
            <th style={th}>Peak decel (g)</th>
            <th style={th}>Apex spd (km/h)</th>
            <th style={th}>Steering smooth.</th>
            <th style={th}>Corrections</th>
            <th style={th}>Conf.</th>
          </tr>
        </thead>
        <tbody className="mono">
          {corners.map((c) => (
            <tr key={c.corner_index} style={{ borderTop: '1px solid var(--line-hairline)' }}>
              <td style={td}>C{c.corner_index}</td>
              <td style={td}>{fmt(c.braking_point_distance)}</td>
              <td style={td}>{fmt(c.peak_deceleration_g, 2)}</td>
              <td style={td}>{fmt(c.min_speed_kmh, 1)}</td>
              <td style={td}>{fmt(c.steering_smoothness, 2)}</td>
              <td style={td}>{c.steering_corrections ?? '—'}</td>
              <td style={td}><ConfidenceTick value={c.confidence} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  );
}

function fmt(v: number | null, decimals = 1): string {
  return v === null ? '—' : v.toFixed(decimals);
}

const th: React.CSSProperties = { padding: '4px 8px' };
const td: React.CSSProperties = { padding: '6px 8px' };
