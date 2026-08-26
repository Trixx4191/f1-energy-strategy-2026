import { Suspense, lazy, useEffect, useState } from 'react';
import { AIChatDrawer } from '../components/AIChatDrawer';
import { SessionRail } from '../components/SessionRail';
import { EmptyState, Panel } from '../components/primitives';
import { BalancePanel } from '../components/panels/BalancePanel';
import { BrakePanel } from '../components/panels/BrakePanel';
import { ComparePanel } from '../components/panels/ComparePanel';
import { DriverPanel } from '../components/panels/DriverPanel';
import { PowertrainPanel } from '../components/panels/PowertrainPanel';
import { RecommendationsPanel } from '../components/panels/RecommendationsPanel';
import { TyrePanel } from '../components/panels/TyrePanel';
import { api } from '../lib/api';
import type { CornerSegmentDTO, TraceData } from '../types';

// Plotly is a genuinely large dependency (~1.4MB gzipped) — code-split it
// out of the main bundle so the app shell loads fast and the chart loads
// lazily only when a session is actually active.
const TraceChart = lazy(() => import('../components/TraceChart').then((m) => ({ default: m.TraceChart })));

type TabKey = 'driver' | 'balance' | 'tyre' | 'brake' | 'powertrain' | 'compare' | 'recommendations';

const TABS: { key: TabKey; label: string }[] = [
  { key: 'driver', label: 'Driver' },
  { key: 'balance', label: 'Balance' },
  { key: 'tyre', label: 'Tyre' },
  { key: 'brake', label: 'Brake' },
  { key: 'powertrain', label: 'Powertrain' },
  { key: 'compare', label: 'Compare' },
  { key: 'recommendations', label: 'Recommendations' },
];

export default function Dashboard() {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [lapNumbers, setLapNumbers] = useState<number[]>([]);
  const [activeLap, setActiveLap] = useState<number | null>(null);
  const [trace, setTrace] = useState<TraceData | null>(null);
  const [corners, setCorners] = useState<CornerSegmentDTO[]>([]);
  const [activeTab, setActiveTab] = useState<TabKey>('driver');
  const [chatOpen, setChatOpen] = useState(false);
  const [traceError, setTraceError] = useState<string | null>(null);

  function handleSessionReady(id: string, laps: number[]) {
    setSessionId(id);
    setLapNumbers(laps);
    setActiveLap(laps[0] ?? null);
  }

  useEffect(() => {
    if (!sessionId || activeLap === null) return;
    setTrace(null);
    setTraceError(null);
    Promise.all([api.getTrace(sessionId, activeLap), api.getCorners(sessionId, activeLap)])
      .then(([traceRes, cornersRes]) => {
        setTrace(traceRes);
        setCorners(cornersRes.corners);
      })
      .catch((e) => setTraceError(String(e)));
  }, [sessionId, activeLap]);

  return (
    <div style={{ display: 'flex', height: '100vh' }}>
      <SessionRail
        onSessionReady={handleSessionReady}
        activeSessionId={sessionId}
        lapNumbers={lapNumbers}
        activeLap={activeLap}
        onLapChange={setActiveLap}
      />

      <div style={{ flex: 1, overflowY: 'auto', padding: 20, minWidth: 0 }}>
        {!sessionId ? (
          <div style={{ maxWidth: 480, margin: '80px auto', textAlign: 'center' }}>
            <h1 style={{ fontSize: 20, marginBottom: 8 }}>No session loaded</h1>
            <p style={{ color: 'var(--text-muted)', fontSize: 13 }}>
              Generate a synthetic session or upload a CSV export from the left panel to begin analysis.
            </p>
          </div>
        ) : (
          <>
            <Panel title={`Trace — Lap ${activeLap}`}>
              {traceError ? (
                <EmptyState message={traceError} />
              ) : trace ? (
                <Suspense fallback={<EmptyState message="Loading chart…" />}>
                  <TraceChart trace={trace} corners={corners} />
                </Suspense>
              ) : (
                <EmptyState message="Loading…" />
              )}
            </Panel>

            <div style={{ display: 'flex', gap: 4, marginBottom: 12, borderBottom: '1px solid var(--line-hairline)' }}>
              {TABS.map((t) => (
                <button
                  key={t.key}
                  onClick={() => setActiveTab(t.key)}
                  style={{
                    background: activeTab === t.key ? 'var(--accent-red)' : 'transparent',
                    border: 'none',
                    color: activeTab === t.key ? '#fff' : 'var(--text-muted)',
                    padding: '7px 16px',
                    fontSize: 12,
                    fontFamily: 'var(--font-display)',
                    fontStyle: 'italic',
                    fontWeight: 700,
                    letterSpacing: '0.02em',
                    textTransform: 'uppercase',
                    transform: 'skewX(-10deg)',
                    marginRight: 4,
                  }}
                >
                  <span style={{ display: 'inline-block', transform: 'skewX(10deg)' }}>{t.label}</span>
                </button>
              ))}
            </div>

            {activeLap !== null && (
              <>
                {activeTab === 'driver' && <DriverPanel sessionId={sessionId} lapNumber={activeLap} />}
                {activeTab === 'balance' && <BalancePanel sessionId={sessionId} lapNumber={activeLap} />}
                {activeTab === 'tyre' && <TyrePanel sessionId={sessionId} />}
                {activeTab === 'brake' && <BrakePanel sessionId={sessionId} />}
                {activeTab === 'powertrain' && <PowertrainPanel sessionId={sessionId} lapNumber={activeLap} />}
                {activeTab === 'compare' && <ComparePanel sessionId={sessionId} lapNumbers={lapNumbers} />}
                {activeTab === 'recommendations' && <RecommendationsPanel sessionId={sessionId} />}
              </>
            )}
          </>
        )}
      </div>

      <AIChatDrawer sessionId={sessionId} open={chatOpen} onToggle={() => setChatOpen((o) => !o)} />
    </div>
  );
}
