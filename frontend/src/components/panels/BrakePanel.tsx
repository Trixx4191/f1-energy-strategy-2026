import { useEffect, useState } from 'react';
import { api } from '../../lib/api';
import type { BrakeStintReportDTO } from '../../types';
import { ConfidenceTick } from '../ConfidenceTick';
import { EmptyState, Panel } from '../primitives';

export function BrakePanel({ sessionId }: { sessionId: string }) {
  const [report, setReport] = useState<BrakeStintReportDTO | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setReport(null);
    setError(null);
    api.getBrakeReport(sessionId).then(setReport).catch((e) => setError(String(e)));
  }, [sessionId]);

  if (error) return <Panel title="Brake Performance"><EmptyState message={error} /></Panel>;
  if (!report) return <Panel title="Brake Performance"><EmptyState message="Loading…" /></Panel>;

  return (
    <Panel title="Brake Performance">
      {report.fade_by_corner.length === 0 ? (
        <EmptyState message="Not enough laps to assess fade yet." />
      ) : (
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
          <thead>
            <tr style={{ textAlign: 'left', color: 'var(--text-muted)', fontSize: 11, textTransform: 'uppercase' }}>
              <th style={{ padding: '4px 8px' }}>Corner</th>
              <th style={{ padding: '4px 8px' }}>Baseline (g)</th>
              <th style={{ padding: '4px 8px' }}>Max drop</th>
              <th style={{ padding: '4px 8px' }}>Status</th>
            </tr>
          </thead>
          <tbody className="mono">
            {report.fade_by_corner.map((f) => (
              <tr key={f.corner_index} style={{ borderTop: '1px solid var(--line-hairline)' }}>
                <td style={{ padding: '6px 8px' }}>C{f.corner_index}</td>
                <td style={{ padding: '6px 8px' }}>{f.baseline_decel_g.toFixed(2)}</td>
                <td style={{ padding: '6px 8px' }}>{f.max_drop_pct.toFixed(1)}%</td>
                <td style={{ padding: '6px 8px', color: f.fade_detected ? 'var(--ch-brake)' : 'var(--text-faint)' }}>
                  {f.fade_detected ? 'FADE' : 'ok'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginTop: 10 }}>
        <ConfidenceTick value={report.confidence} />
        <span style={{ fontSize: 11, color: 'var(--text-faint)' }}>{report.notes[0]}</span>
      </div>
    </Panel>
  );
}
