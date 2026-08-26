import { useEffect, useState } from 'react';
import { api } from '../../lib/api';
import type { CornerBalanceDTO, PhaseBalanceDTO } from '../../types';
import { ConfidenceTick } from '../ConfidenceTick';
import { EmptyState, Panel } from '../primitives';

export function BalancePanel({ sessionId, lapNumber }: { sessionId: string; lapNumber: number }) {
  const [corners, setCorners] = useState<CornerBalanceDTO[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setCorners(null);
    setError(null);
    api
      .getBalanceReport(sessionId, lapNumber)
      .then((r) => setCorners(r.corners))
      .catch((e) => setError(String(e)));
  }, [sessionId, lapNumber]);

  if (error) return <Panel title="Vehicle Balance"><EmptyState message={error} /></Panel>;
  if (!corners) return <Panel title="Vehicle Balance"><EmptyState message="Loading…" /></Panel>;

  return (
    <Panel title="Vehicle Balance">
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(160px, 1fr))', gap: 8 }}>
        {corners.map((c) => (
          <div key={c.corner_index} style={{ background: 'var(--bg-panel-raised)', borderRadius: 'var(--radius-sm)', padding: 10 }}>
            <div style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 6 }}>Corner {c.corner_index}</div>
            <PhaseRow label="Entry" phase={c.entry} />
            <PhaseRow label="Mid" phase={c.mid} />
            <PhaseRow label="Exit" phase={c.exit} />
          </div>
        ))}
      </div>
    </Panel>
  );
}

function PhaseRow({ label, phase }: { label: string; phase: PhaseBalanceDTO }) {
  const color =
    phase.label === 'understeer' ? 'var(--understeer)' : phase.label === 'oversteer' ? 'var(--oversteer)' : 'var(--neutral-balance)';
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '3px 0', fontSize: 12 }}>
      <span style={{ color: 'var(--text-muted)' }}>{label}</span>
      <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
        <span style={{ color, fontWeight: 600, textTransform: 'capitalize' }}>{phase.label}</span>
        <ConfidenceTick value={phase.confidence} />
      </span>
    </div>
  );
}
