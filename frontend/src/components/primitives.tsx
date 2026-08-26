import type { ReactNode } from 'react';
import { ConfidenceTick } from './ConfidenceTick';

export function Panel({ title, children, right }: { title: string; children: ReactNode; right?: ReactNode }) {
  return (
    <div
      style={{
        background: 'var(--bg-panel)',
        border: '1px solid var(--line-hairline)',
        borderRadius: 'var(--radius-md)',
        padding: '16px 16px 16px 20px',
        marginBottom: 12,
      }}
      className="angled-accent"
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
        <h3
          style={{
            fontSize: 13,
            color: 'var(--text-primary)',
            letterSpacing: '0.04em',
          }}
        >
          {title}
        </h3>
        {right}
      </div>
      {children}
    </div>
  );
}

export function EmptyState({ message }: { message: string }) {
  return (
    <div
      style={{
        color: 'var(--text-faint)',
        fontSize: 13,
        padding: '24px 0',
        textAlign: 'center',
      }}
    >
      {message}
    </div>
  );
}

export function Metric({ label, value, unit, confidence }: { label: string; value: string; unit?: string; confidence?: number }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '6px 0', borderBottom: '1px solid var(--line-hairline)' }}>
      <span style={{ color: 'var(--text-muted)', fontSize: 13 }}>{label}</span>
      <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <span className="mono" style={{ fontSize: 13 }}>
          {value}
          {unit && <span style={{ color: 'var(--text-faint)' }}> {unit}</span>}
        </span>
        {confidence !== undefined && <ConfidenceTick value={confidence} />}
      </span>
    </div>
  );
}

/** F1 broadcast-style skewed tag — the parallelogram shape used for driver
 * name plates / category labels in real F1 graphics. */
export function SkewTag({ children, color = 'var(--accent-red)', filled = true }: { children: ReactNode; color?: string; filled?: boolean }) {
  return (
    <span
      style={{
        display: 'inline-block',
        transform: 'skewX(-10deg)',
        background: filled ? color : 'transparent',
        border: filled ? 'none' : `1px solid ${color}`,
        padding: '2px 10px',
      }}
    >
      <span
        style={{
          display: 'inline-block',
          transform: 'skewX(10deg)',
          fontFamily: 'var(--font-display)',
          fontStyle: 'italic',
          fontWeight: 700,
          fontSize: 11,
          letterSpacing: '0.02em',
          color: filled ? '#fff' : color,
          textTransform: 'uppercase',
        }}
      >
        {children}
      </span>
    </span>
  );
}
