import type {
  AskResponseDTO,
  BrakeStintReportDTO,
  CompareLapsDTO,
  CornerDriverMetricsDTO,
  CornerSegmentDTO,
  CsvPreviewDTO,
  CsvSessionResponseDTO,
  CornerBalanceDTO,
  PowertrainReportDTO,
  RecommendationsResponseDTO,
  SessionInfo,
  TraceData,
  TyreStintReportDTO,
} from '../types';

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8123';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, init);
  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new Error(`${res.status} ${res.statusText}: ${body}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string }>('/health'),

  createSyntheticSession: (params: {
    n_corners?: number;
    n_laps?: number;
    noise_std?: number;
    grip_decay_per_lap?: number;
    brake_fade_from_lap?: number;
  }) => {
    const qs = new URLSearchParams(
      Object.entries(params)
        .filter(([, v]) => v !== undefined)
        .map(([k, v]) => [k, String(v)]),
    );
    return request<SessionInfo>(`/sessions/synthetic?${qs.toString()}`, { method: 'POST' });
  },

  previewCsvColumns: (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return request<CsvPreviewDTO>('/sessions/csv/preview-columns', { method: 'POST', body: form });
  },

  createCsvSession: (
    file: File,
    opts: { sourceType: 'generic' | 'sim_racing'; columnMapping?: Record<string, string>; lapColumn?: string },
  ) => {
    const form = new FormData();
    form.append('file', file);
    form.append('source_type', opts.sourceType);
    if (opts.columnMapping) form.append('column_mapping_json', JSON.stringify(opts.columnMapping));
    if (opts.lapColumn) form.append('lap_column', opts.lapColumn);
    return request<CsvSessionResponseDTO>('/sessions/csv', { method: 'POST', body: form });
  },

  getCorners: (sessionId: string, lapNumber: number) =>
    request<{ lap_number: number; lap_time: number | null; corners: CornerSegmentDTO[] }>(
      `/sessions/${sessionId}/laps/${lapNumber}/corners`,
    ),

  getTrace: (sessionId: string, lapNumber: number) =>
    request<TraceData>(`/sessions/${sessionId}/laps/${lapNumber}/trace`),

  getDriverReport: (sessionId: string, lapNumber: number) =>
    request<{ lap_number: number; corners: CornerDriverMetricsDTO[] }>(
      `/sessions/${sessionId}/laps/${lapNumber}/driver-report`,
    ),

  getBalanceReport: (sessionId: string, lapNumber: number) =>
    request<{ lap_number: number; corners: CornerBalanceDTO[] }>(
      `/sessions/${sessionId}/balance-report?lap_number=${lapNumber}`,
    ),

  getTyreReport: (sessionId: string) => request<TyreStintReportDTO>(`/sessions/${sessionId}/tyre-stint-report`),

  getBrakeReport: (sessionId: string) => request<BrakeStintReportDTO>(`/sessions/${sessionId}/brake-stint-report`),

  getPowertrainReport: (sessionId: string, lapNumber: number) =>
    request<PowertrainReportDTO>(`/sessions/${sessionId}/laps/${lapNumber}/powertrain-report`),

  compareLaps: (sessionId: string, lapA: number, lapB: number) =>
    request<CompareLapsDTO>(`/sessions/${sessionId}/compare-laps?lap_a=${lapA}&lap_b=${lapB}`),

  getRecommendations: (sessionId: string) =>
    request<RecommendationsResponseDTO>(`/sessions/${sessionId}/recommendations`),

  ask: (sessionId: string, question: string) =>
    request<AskResponseDTO>(`/sessions/${sessionId}/ask?question=${encodeURIComponent(question)}`, {
      method: 'POST',
    }),
};
