import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../lib/api';

interface SessionRailProps {
  onSessionReady: (sessionId: string, lapNumbers: number[]) => void;
  activeSessionId: string | null;
  lapNumbers: number[];
  activeLap: number | null;
  onLapChange: (lap: number) => void;
}

export function SessionRail({ onSessionReady, activeSessionId, lapNumbers, activeLap, onLapChange }: SessionRailProps) {
  const [nCorners, setNCorners] = useState(3);
  const [nLaps, setNLaps] = useState(6);
  const [gripDecay, setGripDecay] = useState(0.02);
  const [brakeFadeLap, setBrakeFadeLap] = useState<number | ''>('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadSynthetic() {
    setLoading(true);
    setError(null);
    try {
      const result = await api.createSyntheticSession({
        n_corners: nCorners,
        n_laps: nLaps,
        grip_decay_per_lap: gripDecay,
        brake_fade_from_lap: brakeFadeLap === '' ? undefined : brakeFadeLap,
      });
      onSessionReady(result.session_id, Array.from({ length: result.n_laps }, (_, i) => i + 1));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'failed to create session');
    } finally {
      setLoading(false);
    }
  }

  async function uploadCsv(file: File) {
    setLoading(true);
    setError(null);
    try {
      const result = await api.createCsvSession(file, { sourceType: 'sim_racing' });
      onSessionReady(result.session_id, result.lap_numbers);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'failed to load CSV');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={{ width: 220, flexShrink: 0, borderRight: '1px solid var(--line-hairline)', padding: 16, overflowY: 'auto' }}>
      <Link to="/" style={{ textDecoration: 'none' }}>
        <h2 style={{ fontSize: 17, marginBottom: 16, color: 'var(--accent-red)' }}>
          TAE
        </h2>
      </Link>

      <div style={{ fontSize: 12, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 8 }}>
        Synthetic session
      </div>
      <Field label="Corners">
        <input type="number" value={nCorners} min={1} max={10} onChange={(e) => setNCorners(Number(e.target.value))} style={inputStyle} />
      </Field>
      <Field label="Laps">
        <input type="number" value={nLaps} min={1} max={20} onChange={(e) => setNLaps(Number(e.target.value))} style={inputStyle} />
      </Field>
      <Field label="Grip decay/lap">
        <input
          type="number"
          value={gripDecay}
          step={0.01}
          min={0}
          max={0.2}
          onChange={(e) => setGripDecay(Number(e.target.value))}
          style={inputStyle}
        />
      </Field>
      <Field label="Brake fade from lap">
        <input
          type="number"
          value={brakeFadeLap}
          min={1}
          placeholder="off"
          onChange={(e) => setBrakeFadeLap(e.target.value === '' ? '' : Number(e.target.value))}
          style={inputStyle}
        />
      </Field>
      <button onClick={loadSynthetic} disabled={loading} style={buttonStyle}>
        {loading ? 'Loading…' : 'Generate session'}
      </button>

      <div style={{ height: 1, background: 'var(--line-hairline)', margin: '20px 0' }} />

      <div style={{ fontSize: 12, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 8 }}>
        Upload CSV
      </div>
      <label style={{ ...buttonStyle, display: 'block', textAlign: 'center' }}>
        Choose file…
        <input
          type="file"
          accept=".csv"
          style={{ display: 'none' }}
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) void uploadCsv(file);
          }}
        />
      </label>
      <div style={{ fontSize: 11, color: 'var(--text-faint)', marginTop: 6 }}>
        iRacing/ACC-style or generic CSV. Column mapping auto-detected.
      </div>

      {error && (
        <div style={{ marginTop: 12, fontSize: 12, color: 'var(--ch-brake)' }}>{error}</div>
      )}

      {activeSessionId && (
        <>
          <div style={{ height: 1, background: 'var(--line-hairline)', margin: '20px 0' }} />
          <div style={{ fontSize: 12, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 8 }}>
            Lap
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
            {lapNumbers.map((lap) => (
              <button
                key={lap}
                onClick={() => onLapChange(lap)}
                style={{
                  ...lapButtonStyle,
                  background: activeLap === lap ? 'var(--accent-red)' : 'var(--bg-panel-raised)',
                  color: activeLap === lap ? '#ffffff' : 'var(--text-primary)',
                }}
              >
                {lap}
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div style={{ marginBottom: 10 }}>
      <label style={{ display: 'block', fontSize: 12, color: 'var(--text-muted)', marginBottom: 4 }}>{label}</label>
      {children}
    </div>
  );
}

const inputStyle: React.CSSProperties = {
  width: '100%',
  background: 'var(--bg-panel-raised)',
  border: '1px solid var(--line-hairline)',
  borderRadius: 'var(--radius-sm)',
  color: 'var(--text-primary)',
  padding: '6px 8px',
  fontSize: 13,
  fontFamily: 'var(--font-mono)',
};

const buttonStyle: React.CSSProperties = {
  width: '100%',
  background: 'var(--accent-red)',
  color: '#ffffff',
  border: 'none',
  borderRadius: 'var(--radius-sm)',
  padding: '9px 12px',
  fontSize: 13,
  fontFamily: 'var(--font-display)',
  fontStyle: 'italic',
  fontWeight: 700,
  letterSpacing: '0.02em',
  textTransform: 'uppercase',
  marginTop: 4,
};

const lapButtonStyle: React.CSSProperties = {
  border: '1px solid var(--line-hairline)',
  borderRadius: 'var(--radius-sm)',
  padding: '4px 8px',
  fontSize: 12,
  fontFamily: 'var(--font-mono)',
  transform: 'skewX(-10deg)',
};
