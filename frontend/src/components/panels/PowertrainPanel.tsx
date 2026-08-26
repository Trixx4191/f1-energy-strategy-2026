import { useEffect, useState } from 'react';
import { api } from '../../lib/api';
import type { PowertrainReportDTO } from '../../types';
import { ConfidenceTick } from '../ConfidenceTick';
import { EmptyState, Metric, Panel } from '../primitives';

export function PowertrainPanel({ sessionId, lapNumber }: { sessionId: string; lapNumber: number }) {
  const [report, setReport] = useState<PowertrainReportDTO | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setReport(null);
    setError(null);
    api.getPowertrainReport(sessionId, lapNumber).then(setReport).catch((e) => setError(String(e)));
  }, [sessionId, lapNumber]);

  if (error) return <Panel title="Powertrain"><EmptyState message={error} /></Panel>;
  if (!report) return <Panel title="Powertrain"><EmptyState message="Loading…" /></Panel>;

  return (
    <Panel title="Powertrain" right={<ConfidenceTick value={report.confidence} />}>
      <Metric label="Shifts this lap" value={String(report.n_shifts)} />
      <Metric label="Early upshifts" value={String(report.early_upshifts)} />
      <Metric label="Coast distance" value={report.total_coast_distance_m.toFixed(0)} unit="m" />
      <div style={{ marginTop: 10, fontSize: 12, color: 'var(--text-muted)' }}>Gear usage (distance)</div>
      {Object.entries(report.gear_usage_distance_m)
        .sort(([a], [b]) => Number(a) - Number(b))
        .map(([gear, dist]) => (
          <div key={gear} style={{ display: 'flex', alignItems: 'center', gap: 8, marginTop: 4 }}>
            <span className="mono" style={{ width: 20, fontSize: 12, color: 'var(--text-muted)' }}>
              G{gear}
            </span>
            <div style={{ flex: 1, height: 6, background: 'var(--bg-panel-raised)', borderRadius: 3 }}>
              <div
                style={{
                  width: `${Math.min(100, (dist / Math.max(...Object.values(report.gear_usage_distance_m))) * 100)}%`,
                  height: '100%',
                  background: 'var(--ch-speed)',
                  borderRadius: 3,
                }}
              />
            </div>
            <span className="mono" style={{ fontSize: 11, color: 'var(--text-faint)', width: 50, textAlign: 'right' }}>
              {dist.toFixed(0)}m
            </span>
          </div>
        ))}
    </Panel>
  );
}
