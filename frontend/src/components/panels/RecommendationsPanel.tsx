import { useEffect, useState } from 'react';
import { api } from '../../lib/api';
import type { RecommendationsResponseDTO } from '../../types';
import { ConfidenceTick } from '../ConfidenceTick';
import { EmptyState, Panel, SkewTag } from '../primitives';

const CATEGORY_LABEL: Record<string, string> = {
  setup: 'SETUP',
  tyre_strategy: 'TYRE STRATEGY',
  brake_system: 'BRAKE SYSTEM',
  driver_coaching: 'DRIVER COACHING',
};

export function RecommendationsPanel({ sessionId }: { sessionId: string }) {
  const [data, setData] = useState<RecommendationsResponseDTO | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setData(null);
    setError(null);
    api.getRecommendations(sessionId).then(setData).catch((e) => setError(String(e)));
  }, [sessionId]);

  if (error) return <Panel title="Recommendations"><EmptyState message={error} /></Panel>;
  if (!data) return <Panel title="Recommendations"><EmptyState message="Loading…" /></Panel>;

  if (data.recommendations.length === 0) {
    return (
      <Panel title="Recommendations">
        <EmptyState message={data.notes[0] ?? 'No significant patterns found.'} />
      </Panel>
    );
  }

  return (
    <Panel title="Recommendations">
      {data.recommendations.map((r, i) => (
        <div key={i} style={{ padding: '12px 0', borderTop: i > 0 ? '1px solid var(--line-hairline)' : 'none' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
            <div>
              <SkewTag>{CATEGORY_LABEL[r.category] ?? r.category}</SkewTag>
              <div style={{ fontSize: 14, fontWeight: 600, marginTop: 6 }}>{r.title}</div>
            </div>
            <ConfidenceTick value={r.confidence} size="md" />
          </div>
          <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 6 }}>{r.suggested_action}</div>
          {r.evidence.map((e, j) => (
            <div key={j} className="mono" style={{ fontSize: 11, color: 'var(--text-faint)', marginTop: 4 }}>
              → {e}
            </div>
          ))}
        </div>
      ))}
    </Panel>
  );
}
