import Plot from 'react-plotly.js';
import type { CornerSegmentDTO, TraceData } from '../types';

interface TraceChartProps {
  trace: TraceData;
  corners: CornerSegmentDTO[];
}

export function TraceChart({ trace, corners }: TraceChartProps) {
  const distance = trace.distance.map((d) => d ?? 0);

  const cornerShapes = corners.flatMap((c) => {
    const apexDist = distance[c.apex_idx];
    const brakeDist = c.braking_start_idx !== null ? distance[c.braking_start_idx] : null;
    const shapes = [
      {
        type: 'line' as const,
        x0: apexDist,
        x1: apexDist,
        y0: 0,
        y1: 1,
        yref: 'paper' as const,
        line: { color: '#62626c', width: 1, dash: 'dot' as const },
      },
    ];
    if (brakeDist !== null) {
      shapes.push({
        type: 'line' as const,
        x0: brakeDist,
        x1: brakeDist,
        y0: 0,
        y1: 1,
        yref: 'paper' as const,
        line: { color: '#e10600', width: 1, dash: 'dot' as const },
      });
    }
    return shapes;
  });

  const cornerAnnotations = corners.map((c) => ({
    x: distance[c.apex_idx],
    y: 1,
    yref: 'paper' as const,
    text: `C${c.corner_index}`,
    showarrow: false,
    font: { family: 'JetBrains Mono', size: 10, color: '#9a9aa5' },
    yshift: 12,
  }));

  return (
    <Plot
      data={[
        {
          x: distance,
          y: trace.speed,
          type: 'scatter',
          mode: 'lines',
          name: 'Speed (km/h)',
          line: { color: '#00d2ff', width: 1.5 },
          yaxis: 'y',
        },
        {
          x: distance,
          y: trace.throttle,
          type: 'scatter',
          mode: 'lines',
          name: 'Throttle (%)',
          line: { color: '#00da6a', width: 1 },
          yaxis: 'y2',
        },
        {
          x: distance,
          y: trace.brake,
          type: 'scatter',
          mode: 'lines',
          name: 'Brake (%)',
          line: { color: '#e10600', width: 1 },
          yaxis: 'y2',
        },
      ]}
      layout={{
        autosize: true,
        height: 340,
        margin: { l: 50, r: 12, t: 24, b: 40 },
        paper_bgcolor: 'transparent',
        plot_bgcolor: 'transparent',
        font: { family: 'Inter, sans-serif', color: '#9a9aa5', size: 11 },
        xaxis: {
          title: { text: 'Distance (m)' },
          gridcolor: '#38383f',
          zeroline: false,
        },
        yaxis: {
          title: { text: 'Speed (km/h)' },
          gridcolor: '#38383f',
          zeroline: false,
        },
        yaxis2: {
          title: { text: '%' },
          overlaying: 'y',
          side: 'right',
          range: [0, 100],
          gridcolor: 'transparent',
          zeroline: false,
        },
        legend: { orientation: 'h', y: -0.25, font: { size: 10 } },
        shapes: cornerShapes,
        annotations: cornerAnnotations,
        hovermode: 'x unified',
      }}
      config={{ displayModeBar: false, responsive: true }}
      style={{ width: '100%' }}
    />
  );
}
