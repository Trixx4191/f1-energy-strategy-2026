interface ConfidenceTickProps {
  value: number; // 0-1
  size?: 'sm' | 'md';
}

/**
 * The signature element for this whole UI. Every derived metric in TAE
 * carries a confidence score — that's the product's real differentiator
 * (see project plan: "confidence-scored everything"). Rather than a
 * decorative flourish, this small tick-bar is the one recurring visual
 * device: five ticks, filled proportionally to confidence, amber when
 * lit. It reads faster than a percentage at a glance and appears next
 * to every number this app derives, everywhere.
 */
export function ConfidenceTick({ value, size = 'sm' }: ConfidenceTickProps) {
  const filled = Math.round(Math.max(0, Math.min(1, value)) * 5);
  const tickHeight = size === 'sm' ? 8 : 12;
  const tickWidth = size === 'sm' ? 2 : 3;
  const gap = size === 'sm' ? 2 : 3;

  return (
    <span
      title={`confidence ${(value * 100).toFixed(0)}%`}
      style={{
        display: 'inline-flex',
        alignItems: 'flex-end',
        gap,
        verticalAlign: 'middle',
      }}
    >
      {Array.from({ length: 5 }, (_, i) => (
        <span
          key={i}
          style={{
            width: tickWidth,
            height: tickHeight * (0.5 + i * 0.125),
            background: i < filled ? 'var(--confidence-high)' : 'var(--confidence-low)',
            borderRadius: 1,
            transition: 'background 0.15s',
          }}
        />
      ))}
    </span>
  );
}
