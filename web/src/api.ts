export interface Site {
  id: string;
  name: string;
  region: string;
  lat: number;
  lon: number;
  timezone: string;
  role: string;
}

export interface Link {
  id: string;
  source: string;
  target: string;
  capacity_gbps: number;
  cost: number;
  kind: string;
  physical_id: string;
  srlgs: string[];
  enabled: boolean;
  latency_ms: number;
}

export interface Topology {
  version: string;
  sites: Site[];
  links: Link[];
  srlgs: { id: string; links: string[] }[];
}

export interface Configuration {
  growth_cases: { id: string; label: string; description?: string; forecast_percentile?: 'P50' | 'P90' }[];
  failure_sets: { id: string; label: string }[];
  services: string[];
  start_month: string;
  background_jobs?: boolean;
  policy?: { util_limit: { normal: number; failure: number }; lead_months: Record<string, number>; upgrade_steps: Record<string, number> };
}

export interface LinkEdit {
  id: string;
  capacity_gbps?: number;
  cost?: number;
  enabled?: boolean;
}

export interface Edits {
  links?: LinkEdit[];
  add_sites?: Site[];
  add_links?: Link[];
}

export interface Scenario {
  id: string;
  name: string;
  base_version: string;
  edits: Edits;
  created_at: string;
}

export interface Options {
  growth_case: string;
  failure_sets: string[];
  horizon_months: number;
  start_month?: string;
  service_growth?: Record<string, number>;
}

export interface CapacityPlan {
  link_id: string;
  capacity_gbps: number;
  required_gbps: number;
  add_gbps: number;
  driving_failure_id?: string | null;
  driving_month?: string | null;
  driving_service?: string | null;
  exhaustion_month?: string | null;
  order_by?: string | null;
  traffic_at_risk_gbps: number;
  peak_utilization: number;
  normal_peak_utilization: number;
  failure_peak_utilization: number;
}

export interface PairResult {
  source: string;
  target: string;
  service: string;
  demand_gbps: number;
  delivered_gbps: number;
  stranded_gbps: number;
  latency_ms: number | null;
  normal_latency_ms: number | null;
  latency_stretch: number | null;
  failure_id: string;
}

export interface Summary {
  demand_gbps: number;
  delivered_gbps: number;
  stranded_gbps: number;
  overloaded_links: number;
  recommended_links: number;
  total_upgrade_gbps: number;
  driving_failure_id?: string | null;
  failure_count: number;
}

export interface LaunchEpisode {
  id: string;
  label: string;
  service: string;
  multiplier: number;
  start_at: string;
  end_at: string;
  duration_hours: number;
  fits: boolean;
  capacity_fits: boolean;
  reachability_fits: boolean;
  additional_stranded_gbps: number;
  stranded_gbps: number;
  overloaded_links: number;
  peak_added_gbps: number;
  worst_failure_id: string | null;
  links: (Pick<CapacityPlan, 'link_id' | 'traffic_at_risk_gbps' | 'required_gbps' | 'add_gbps' | 'order_by' | 'driving_failure_id'> & {
    peak_load_gbps: number;
    peak_utilization: number;
    utilization_limit: number | null;
    additional_risk_gbps: number;
  })[];
}

export interface RunJob {
  id: string;
  scenario_id: string;
  state: 'queued' | 'running' | 'succeeded' | 'failed';
  progress: number;
  attempts: number;
  run_id: string | null;
  error: string | null;
}

export interface Run extends Options {
  id: string;
  scenario_id: string;
  status: string;
  start_month: string;
  created_at: string;
  provenance: Record<string, string>;
  summary: Summary;
  links: CapacityPlan[];
  pairs: PairResult[];
  failures: { id: string; label: string }[];
  inputs?: Partial<Options> & {
    additional_demand?: Pick<RequestInput, 'source' | 'target' | 'service' | 'extra_gbps' | 'start_month'>;
  };
  episodes?: LaunchEpisode[];
  demand_forecast?: {
    source: string;
    model: string;
    percentile: 'P50' | 'P90';
    archive_through: string;
    grouping: string;
    assumption: string;
    fallback_groups: { service: string; region: string; reason: string }[];
  };
}

export interface Diff {
  run_id: string;
  against_id: string;
  summary: Pick<Summary, 'stranded_gbps' | 'overloaded_links' | 'recommended_links' | 'total_upgrade_gbps'>;
  links: (Partial<CapacityPlan> & { link_id: string; change: string; exhaustion_month_delta?: number | null; order_by_month_delta?: number | null })[];
}

export interface RequestInput extends Options {
  scenario_id: string;
  source: string;
  target: string;
  service: string;
  extra_gbps: number;
  start_month: string;
  run_start_month?: string;
}

export interface ParseRequest extends Omit<Options, 'start_month'> {
  text: string;
  scenario_id?: string;
  run_start_month?: string;
}

export interface RequestProposal {
  parser: string;
  status: 'ready' | 'clarification_needed';
  proposal: RequestInput | null;
  issues: { field: string; message: string }[];
}

export interface RequestResult {
  fits: boolean;
  run: Run;
  baseline_run_id: string;
  affected_links: CapacityPlan[];
  additional_stranded_gbps: number;
  explanation: string;
}

export interface Forecast {
  source: string;
  service: string;
  unit: string;
  selected_model: string;
  history: { date: string; gbps: number }[];
  forecast: { date: string; p50_gbps: number; p90_gbps: number }[];
  backtests: {
    model: string;
    horizon_weeks: number;
    wape: number;
    bias: number;
    peak_wape: number;
    coverage_p90: number | null;
    samples: number;
  }[];
}

export interface LongForecast {
  source: string;
  service: string;
  region: string;
  unit: string;
  target: string;
  model: string;
  annual_growth_rate: number;
  annual_growth_interval: [number, number] | null;
  interval_assumption: string;
  history: { date: string; gbps: number }[];
  forecast: { date: string; p10_gbps: number | null; p50_gbps: number; p90_gbps: number | null }[];
  backtests: { horizon_months: number; observations: number; wape: number | null; p90_coverage: number | null }[];
}

export interface TelemetrySeries {
  id: string;
  label: string;
  region: string;
  cluster: string;
  values: number[];
  scaled: number[];
  anomaly_indices: number[];
}

export interface Telemetry {
  source: string;
  timestamps: string[];
  series: TelemetrySeries[];
  alerts: { id: string; series_id: string; label: string; severity: string; start_index: number; end_index: number; start: string; detected_at: string }[];
  scoring: { precision: number | null; recall: number | null; median_detection_minutes: number | null; true_positives: number; false_positives: number; false_negatives: number };
  health: Record<string, number>;
  applications: {
    service: string;
    region: string;
    series_id: string;
    values: { timestamp: string; utilization: number; requests_per_second: number; p95_ms: number; p99_ms: number; error_rate: number }[];
  }[];
}

export interface CalibrationRow {
  link_id: string;
  modeled_gbps: number;
  measured_gbps: number;
  calibrated_gbps: number;
  error: number;
  calibrated_error: number;
}

export interface Calibration {
  source: string;
  rows: CalibrationRow[];
  median_error: number;
  calibrated_median_error: number;
  outage_replay: { link_id: string; modeled_gbps: number; measured_gbps: number }[];
}

async function json<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    const detail = payload.detail;
    const message = Array.isArray(detail)
      ? detail.map(item => `${item.loc.slice(1).join(' → ')}: ${item.msg}`).join('. ')
      : detail;
    throw new Error(typeof message === 'string' ? message : `The planner returned HTTP ${response.status}.`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  config: () => json<Configuration>('/config'),
  baselineTopology: () => json<Topology>('/topologies/baseline'),
  baselineRun: (options?: Options) => {
    if (!options) return json<Run>('/baseline/run');
    const params = new URLSearchParams({ growth_case: options.growth_case, horizon_months: String(options.horizon_months) });
    if (options.start_month) params.set('start_month', options.start_month);
    if (options.service_growth && Object.keys(options.service_growth).length) params.set('service_growth', JSON.stringify(options.service_growth));
    (options.failure_sets.length ? options.failure_sets : ['none']).forEach(value => params.append('failure_sets', value));
    return json<Run>(`/baseline/run?${params}`);
  },
  scenario: (id: string) => json<Scenario>(`/scenarios/${id}`),
  createScenario: (name: string) => json<Scenario>('/scenarios', 'POST', { name, base_version: 'baseline' }),
  topology: (id: string) => json<Topology>(`/scenarios/${id}/topology`),
  editScenario: (id: string, edits: Edits) => json<Scenario>(`/scenarios/${id}/edits`, 'PATCH', edits),
  startRun: (id: string, options: Options) => json<Run>(`/scenarios/${id}/runs`, 'POST', options),
  queueRun: (id: string, options: Options) => json<RunJob>(`/scenarios/${id}/jobs`, 'POST', options),
  job: (id: string) => json<RunJob>(`/jobs/${id}`),
  run: (id: string) => json<Run>(`/runs/${id}`),
  runMemo: (id: string) => json<{ text: string }>(`/runs/${id}/memo`),
  runTopology: (id: string) => json<Topology>(`/runs/${id}/topology`),
  diff: (id: string, against: string) => json<Diff>(`/runs/${id}/diff?against=${encodeURIComponent(against)}`),
  parseRequest: (request: ParseRequest) => json<RequestProposal>('/requests/parse', 'POST', request),
  request: (request: RequestInput) => json<RequestResult>('/requests', 'POST', request),
  forecast: (service: string, horizon: number, from: string, to: string, advanced: boolean) => {
    const params = new URLSearchParams({ service, horizon_weeks: String(horizon) });
    if (advanced) params.set('advanced', 'true');
    if (from) params.set('source', from);
    if (to) params.set('target', to);
    return json<Forecast>(`/forecasts?${params}`);
  },
  longForecast: (service: string, region: string, horizon: number) => json<LongForecast>(`/forecasts/long-horizon?${new URLSearchParams({ service, region, horizon_months: String(horizon) })}`),
  telemetry: () => json<Telemetry>('/telemetry/series?rows=100&periods=96'),
  calibration: () => json<Calibration>('/calibration'),
};
