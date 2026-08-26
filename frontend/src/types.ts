export interface SessionInfo {
  session_id: string;
  n_laps: number;
}

export interface CornerSegmentDTO {
  corner_index: number;
  braking_start_idx: number | null;
  turn_in_idx: number;
  apex_idx: number;
  exit_idx: number;
  full_throttle_idx: number | null;
  min_speed_kmh: number | null;
}

export interface TraceData {
  t: number[];
  distance: (number | null)[];
  speed: (number | null)[];
  throttle: (number | null)[];
  brake: (number | null)[];
  steering_angle: (number | null)[];
}

export interface CornerDriverMetricsDTO {
  corner_index: number;
  confidence: number;
  braking_point_distance: number | null;
  peak_deceleration_g: number | null;
  brake_release_rate: number | null;
  trail_braking_duration_s: number | null;
  steering_smoothness: number | null;
  steering_peak_velocity_deg_s: number | null;
  steering_corrections: number | null;
  throttle_pickup_distance: number | null;
  throttle_hesitation: boolean | null;
  throttle_aggression: number | null;
  apex_distance: number | null;
  min_speed_kmh: number | null;
  notes: string[];
}

export interface PhaseBalanceDTO {
  label: 'neutral' | 'understeer' | 'oversteer';
  residual_norm: number;
  confidence: number;
}

export interface CornerBalanceDTO {
  corner_index: number;
  entry: PhaseBalanceDTO;
  mid: PhaseBalanceDTO;
  exit: PhaseBalanceDTO;
  calibration_k: number | null;
  confidence: number;
}

export interface TyreStintReportDTO {
  samples: { lap_number: number; grip_index: number; n_corners_sampled: number }[];
  degradation_slope_per_lap: number | null;
  degradation_pct_over_stint: number | null;
  is_significant: boolean;
  confidence: number;
  measured_temps_available: boolean;
  notes: string[];
}

export interface BrakeFadeDTO {
  corner_index: number;
  baseline_decel_g: number;
  laps_decel_g: number[];
  max_drop_pct: number;
  fade_detected: boolean;
}

export interface BrakeStintReportDTO {
  fade_by_corner: BrakeFadeDTO[];
  confidence: number;
  notes: string[];
}

export interface PowertrainReportDTO {
  lap_number: number;
  confidence: number;
  n_shifts: number;
  early_upshifts: number;
  total_coast_distance_m: number;
  gear_usage_distance_m: Record<string, number>;
  notes: string[];
}

export interface SegmentDeltaDTO {
  segment_label: string;
  start_distance: number;
  end_distance: number;
  delta_time_s: number;
  associated_factors: string[];
}

export interface CompareLapsDTO {
  lap_a_time: number | null;
  lap_b_time: number | null;
  total_delta_s: number | null;
  reconciliation_error_s: number;
  segments: SegmentDeltaDTO[];
}

export interface RecommendationDTO {
  title: string;
  category: 'setup' | 'tyre_strategy' | 'brake_system' | 'driver_coaching';
  confidence: number;
  evidence: string[];
  suggested_action: string;
}

export interface RecommendationsResponseDTO {
  recommendations: RecommendationDTO[];
  notes: string[];
}

export interface AskResponseDTO {
  answer: string;
  cached: boolean;
  tool_calls_made: { tool: string; input: unknown; result_had_error: boolean }[];
  hit_turn_limit: boolean;
}

export interface CsvPreviewDTO {
  columns: string[];
  suggested_mapping: Record<string, string>;
}

export interface CsvSessionResponseDTO {
  session_id: string;
  n_laps: number;
  lap_numbers: number[];
  data_quality_per_lap: Record<
    string,
    { available_channels: string[]; missing_channels: string[]; notes: string[] }
  >;
}
