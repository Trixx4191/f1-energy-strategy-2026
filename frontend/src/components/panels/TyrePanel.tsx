import { useEffect, useState } from 'react';
import { api } from '../../lib/api';
import type { TyreStintReportDTO } from '../../types';
import { EmptyState, Metric, Panel } from '../primitives';

export function TyrePanel({ sessionId }: { sessionId: string }) {
  const [report, setReport] = useState<TyreStintReportDTO | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setReport(null);
    setError(null);
    api.getTyreReport(sessionId).then(setReport).catch((e) => setError(String(e)));
  }, [sessionId]);

  if (error) return <Panel title="Tyre Intelligence"><EmptyState message={error} /></Panel>;
  if (!report) return <Panel title="Tyre Intelligence"><EmptyState message="Loading…" /></Panel>;

  return (
    <Panel
      title="Tyre Intelligence"
      right={
        report.is_significant ? (
          <span style={{ fontSize: 11, color: 'var(--understeer)', fontWeight: 600 }}>DEGRADATION DETECTED</span>
        ) : (
          <span style={{ fontSize: 11, color: 'var(--text-faint)' }}>no significant trend</span>
        )
      }
    >
      <Metric
        label="Degradation over stint"
        value={report.degradation_pct_over_stint !== null ? `${report.degradation_pct_over_stint.toFixed(1)}%` : '—'}
        confidence={report.confidence}
      />
      <Metric
        label="Slope"
        value={report.degradation_slope_per_lap !== null ? report.degradation_slope_per_lap.toFixed(4) : '—'}
        unit="grip-index/lap"
      />
      <Metric label="Samples" value={String(report.samples.length)} unit="laps" />
      {report.notes.map((n, i) => (
        <div key={i} style={{ fontSize: 12, color: 'var(--text-faint)', marginTop: 8 }}>
          {n}
        </div>
      ))}
    </Panel>
  );
}
