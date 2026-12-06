// TypeScript mirror of dashboard/schema/*.schema.json (CONTRACT.md).
// The schemas are authoritative; tests/contract.test.ts validates the fixture
// against them, and these types are what the app code compiles against.

export type ISODate = string; // YYYY-MM-DD
export type FactId = string;
export type SeriesId = "brent_usd" | "brent_inr" | "usdinr" | "n50" | "n500";
export type FactorId = "brent_usd" | "brent_inr" | "usdinr";
export type IndexId = "n50" | "n500";
export type PairId = `${SeriesId}__${SeriesId}`;
export type Freq = "daily" | "weekly" | "monthly" | "annual_fy" | "annual_cy";
export type Action = "ACT" | "REVIEW" | "MONITOR" | "NO-ACTION" | "PENDING";
export type Nullable<T> = T | null;

export interface MetaBlock {
  schema: string;
  source_tables: string[];
  placeholder: boolean;
  fixture: boolean;
  notes: string | null;
}

export interface Estimate {
  value: number | null;
  ci_lo: number | null;
  ci_hi: number | null;
  n: number | null;
  fact_id: FactId | null;
}

export type FactKind =
  | "correlation"
  | "beta"
  | "pvalue"
  | "probability"
  | "pp_difference"
  | "ratio"
  | "level"
  | "pct_change"
  | "count"
  | "date"
  | "r2"
  | "aic"
  | "statistic";

export interface Fact {
  id: FactId;
  value: number | string;
  unit: string;
  display: string;
  kind: FactKind;
  method: string;
  source_table: string;
  pass_id: string;
  ci_low: number | null;
  ci_high: number | null;
  n: number | null;
  sample: string | null;
  notes: string | null;
}

export interface FactsFile {
  facts: Record<FactId, Fact>;
}

export interface FactsLock {
  sha256: string;
  n_facts: number;
  created_at: string;
  config_hash: string;
  git_commit: string | null;
}

export interface Meta {
  _meta: MetaBlock;
  title: string;
  data_source: "real" | "fixture";
  watermark: string | null;
  frozen: boolean;
  facts_sha256: string;
  facts_lock: FactsLock | null;
  n_facts: number;
  build_time_ist: string;
  git_commit: string | null;
  git_dirty: boolean;
  analysis_start: ISODate;
  analytical_cutoff: ISODate;
  cutoff_fact_id: FactId | null;
  dev_end: ISODate;
  holdout_start: ISODate;
  native_latest: { series: string; label: string; date: ISODate; fact_id: FactId | null }[];
  sources: {
    series: string;
    label: string;
    publisher: string;
    source_id: string;
    url: string;
    timestamp_note: string;
    unit: string;
    licence_note: string;
    r_ids: string[];
  }[];
  licence_notes: string[];
  placeholders: string[];
  fx_sign_phrase: string;
  annual_caveat: string;
}

export const RETURN_COLUMNS = ["r_brent_usd", "r_brent_inr", "r_usdinr", "r_n50", "r_n500"] as const;
export type ReturnColumn = (typeof RETURN_COLUMNS)[number];
export const COMPONENT_COLUMNS = [
  "r_n50_overnight",
  "r_n50_intraday",
  "r_n500_overnight",
  "r_n500_intraday",
] as const;
export type ComponentColumn = (typeof COMPONENT_COLUMNS)[number];
export const REGIME_COLUMNS = [
  "regime_oil_trend",
  "regime_fx_trend",
  "regime_vol",
  "regime_shock_type",
] as const;
export type RegimeColumn = (typeof REGIME_COLUMNS)[number];

export interface ReturnsDaily {
  _meta: MetaBlock;
  unit: "log return x 100";
  dates: ISODate[];
  columns: Record<ReturnColumn, number[]> &
    Record<ComponentColumn, (number | null)[]> &
    Record<RegimeColumn, (number | null)[]>;
}

export const LEVEL_COLUMNS = [
  "brent_usd",
  "brent_inr",
  "usdinr",
  "n50_tri",
  "n500_tri",
  "n50_pri",
  "n500_pri",
] as const;
export type LevelColumn = (typeof LEVEL_COLUMNS)[number];

export interface LevelsDaily {
  _meta: MetaBlock;
  units: Record<LevelColumn, string>;
  dates: ISODate[];
  columns: Record<LevelColumn, number[]>;
}

export interface EventsFile {
  _meta: MetaBlock;
  selection_rule: string;
  events: {
    event_id: string;
    date: ISODate;
    label: string;
    category: string;
    source_url: string;
    source_grade: "A" | "B" | "C";
    window_id: string | null;
    status: "accepted" | "modified";
  }[];
}

export interface ParityCase {
  case_id: string;
  x: string;
  y: string;
  freq: "daily" | "weekly" | "monthly";
  start: ISODate;
  end: ISODate;
  n: number;
  pearson: number | null;
  spearman: number | null;
  fisher_lo: number | null;
  fisher_hi: number | null;
  ols_beta: number | null;
  ols_beta2: { x2: string; b1: number; b2: number } | null;
  rho_k: { "-1": number | null; "0": number | null; "1": number | null };
  rolling60_last: number | null;
  expect_insufficient: ("pearson" | "spearman" | "ols_beta" | "rolling60" | "leadlag")[];
}

export interface ParityFile {
  _meta: MetaBlock;
  tolerance: number;
  cases: ParityCase[];
}

export type Block =
  | { type: "h"; level: 2 | 3; text: string }
  | { type: "p"; text: string }
  | { type: "ul"; items: string[] }
  | { type: "ol"; items: string[] }
  | { type: "table"; header: string[]; rows: string[][] };

export interface Narrative {
  _meta: MetaBlock;
  headline: {
    branch: string | null;
    sentence: string;
    key_fact_id: FactId | null;
    ci_fact_ids: FactId[];
    action: Action;
    action_sentence: string;
    confidence_line: string;
  };
  commentary: Block[];
  playbook: { header: string[]; rows: string[][] };
  limitations: Block[];
  methodology_summary: Block[];
  ai_usage: Block[];
  event_log: { header: string[]; rows: string[][] };
}

export interface CorrCell {
  x: SeriesId;
  y: SeriesId;
  r: number;
  ci_lo: number;
  ci_hi: number;
  ci_method: "fisher" | "bootstrap";
  boot_lo: number | null;
  boot_hi: number | null;
  spearman: number | null;
  n: number;
  sig: boolean;
  fact_id: FactId | null;
}

export interface Q1Corr {
  _meta: MetaBlock;
  series: SeriesId[];
  frequencies: Record<
    Freq,
    { n_periods: number; low_power: boolean; r_crit: number | null; caveat: string | null; cells: CorrCell[] }
  >;
}

export interface BandArrays {
  rho: (number | null)[];
  lo: (number | null)[];
  hi: (number | null)[];
}

export interface Q2Rolling {
  _meta: MetaBlock;
  dates: ISODate[];
  series: ({ pair: PairId; window: 60 | 180 } & BandArrays)[];
}

export interface Q2Kpi {
  _meta: MetaBlock;
  pairs: {
    pair: PairId;
    window: 60;
    latest_date: ISODate;
    latest: Estimate;
    hist_mean: Estimate;
    hist_median: Estimate;
    hist_p10: Estimate;
    hist_p90: Estimate;
    hist_min: Estimate;
    hist_max: Estimate;
    pctile: Estimate;
    share_positive: Estimate;
    n_sign_regimes_ge60: Estimate;
  }[];
}

export interface Q2Anomalies {
  _meta: MetaBlock;
  threshold: number | null;
  false_alarm_rate: number | null;
  anomalies: {
    anomaly_id: string;
    pair: PairId;
    window: number;
    start: ISODate;
    end: ISODate;
    peak_date: ISODate;
    peak_value: number;
    reference_mean: number;
    z_score: number;
  }[];
}

export interface Q3LeadLag {
  _meta: MetaBlock;
  curves: {
    x: FactorId;
    y: IndexId;
    freq: "daily" | "weekly";
    y_return: "close_to_close" | "open_to_close";
    k: number[];
    rho: (number | null)[];
    pw_lo: (number | null)[];
    pw_hi: (number | null)[];
    n: number[];
    maxstat_band: number;
    fact_ids: Record<string, FactId>;
  }[];
}

export interface CoefRow {
  beta: number;
  se: number;
  ci_lo: number;
  ci_hi: number;
  n: number;
  r2: number | null;
  fact_id: FactId | null;
}

export interface Q3TzSplit {
  _meta: MetaBlock;
  rows: ({
    test: "tz_split" | "fx_lag_minus1";
    y: IndexId;
    component: "overnight" | "intraday" | "close_to_close";
    x: FactorId;
    timing: string;
  } & CoefRow)[];
}

export type Spec = "brent_usd_only" | "brent_inr_only" | "usdinr_only" | "two_factor";

export interface Q5Models {
  _meta: MetaBlock;
  models: {
    y: IndexId;
    freq: "daily" | "weekly" | "monthly";
    spec: Spec;
    coefs: {
      term: FactorId;
      beta: number;
      se: number;
      ci_lo: number;
      ci_hi: number;
      fact_id: FactId | null;
    }[];
    r2: Estimate;
    adj_r2: Estimate;
    aic: Estimate;
    bic: Estimate;
    oos_r2: Estimate;
    n: number;
  }[];
  tests: {
    y: IndexId;
    freq: "daily" | "weekly" | "monthly";
    test: "wald_equal_betas" | "f_nested" | "lr_nested";
    stat: Estimate;
    p: Estimate;
    df: number | null;
  }[];
}

export interface Q5Variance {
  _meta: MetaBlock;
  freq: "daily" | "weekly" | "monthly";
  var_brent_usd: Estimate;
  var_usdinr: Estimate;
  cov_oil_fx: Estimate;
  var_brent_inr: Estimate;
  var_ratio: Estimate;
  share_fx: Estimate;
  share_oil: Estimate;
  corr_inr_usd: Estimate;
}

export interface Q5RollingBetas {
  _meta: MetaBlock;
  window: 252;
  dates: ISODate[];
  series: {
    y: IndexId;
    factor: "brent_usd" | "usdinr";
    beta: (number | null)[];
    lo: (number | null)[];
    hi: (number | null)[];
  }[];
}

export interface Q4Spread {
  _meta: MetaBlock;
  betas: ({
    y: IndexId | "spread";
    freq: "daily" | "weekly" | "monthly";
    factor: "brent_usd" | "usdinr";
  } & CoefRow)[];
  diff_boot: { freq: "daily" | "weekly" | "monthly"; factor: "brent_usd" | "usdinr"; diff: Estimate }[];
  spread_corr: { freq: Freq; factor: FactorId; r: Estimate }[];
  rolling: {
    window: 180;
    dates: ISODate[];
    series: {
      factor: "brent_usd" | "usdinr";
      beta: (number | null)[];
      lo: (number | null)[];
      hi: (number | null)[];
    }[];
  };
  sector_weights: {
    as_of: ISODate;
    source: string;
    rows: { sector: string; n50: Estimate; n500: Estimate }[];
  };
}

export type RegimeSplit = "oil_trend" | "fx_trend" | "vol" | "shock_type";

export interface Regimes {
  _meta: MetaBlock;
  splits: {
    split: RegimeSplit;
    label: string;
    states: { code: -1 | 0 | 1; label: string }[];
    rows: { state: -1 | 0 | 1; pair: PairId; n: number; rho: Estimate; rho_fr: Estimate; beta: Estimate }[];
    diff_tests: { pair: PairId; stat: "rho" | "beta"; diff: Estimate; p: Estimate }[];
  }[];
  h3: { pair: PairId; rho_demand: Estimate; rho_supply: Estimate; diff: Estimate };
  h6: {
    y: IndexId;
    window_2022: { start: ISODate; end: ISODate };
    window_2026: { start: ISODate; end: ISODate };
    beta_2022: Estimate;
    beta_2026: Estimate;
    abs_diff: Estimate;
  };
}

export interface Controls {
  _meta: MetaBlock;
  rows: {
    pair: PairId;
    controls: string[];
    raw: Estimate;
    partial: Estimate;
    beta_raw: Estimate;
    beta_controlled: Estimate;
    survival_ratio: Estimate;
  }[];
}

export interface Robustness {
  _meta: MetaBlock;
  rows: {
    stat_id: string;
    label: string;
    variant: string;
    base: number;
    value: number | null;
    delta: number | null;
    same_sign: boolean | null;
    within_ci: boolean | null;
  }[];
  summary: { stat_id: string; label: string; n_variants: Estimate; n_same_sign: Estimate }[];
}

export interface Hypotheses {
  _meta: MetaBlock;
  rows: {
    id: string;
    claim: string;
    status: "supported" | "not_supported" | "inconclusive" | "pending_P07";
    label: "confirmatory" | "descriptive";
    fact_ids: FactId[];
  }[];
}

export type DecisionStatus = "complete" | "pending";

export interface DecisionShock {
  _meta: MetaBlock;
  status: DecisionStatus;
  holdout: { start: ISODate; end: ISODate };
  summary: {
    trigger: "primary" | "brent_usd" | "usdinr" | "joint";
    index: "n50" | "n500" | "n500_minus_n50";
    headline_eligible: boolean;
    n_trigger_days: Estimate;
    n_episodes: Estimate;
    p_loss_trigger: Estimate;
    p_loss_baseline: Estimate;
    rd_pp: Estimate;
    rr: Estimate;
  }[];
  gate: {
    condition_id: string;
    label: string;
    threshold_text: string;
    value: Estimate;
    detail_values?: { label: string; value: Estimate }[];
    passed: boolean | null;
  }[];
  gate_status: { value: Action; fact_id: FactId | null };
  events: {
    trigger_date: ISODate;
    episode_id: string;
    magnitude: number;
    outcome_n50: number | null;
    outcome_n500: number | null;
    loss_n50: boolean | null;
    loss_n500: boolean | null;
  }[];
  per_year: { year: number; n_episodes: number; rd_pp: number | null }[];
  robustness: { quantile: number; rd_pp: Estimate }[];
}

export type Strategy = "U" | "S" | "B" | "C";

export interface DecisionHedge {
  _meta: MetaBlock;
  status: DecisionStatus;
  portfolio: string;
  metrics: {
    strategy: Strategy;
    ann_vol: Estimate;
    cvar5: Estimate;
    max_dd: Estimate;
    cost_drag: Estimate;
    turnover: Estimate;
    avg_notional: Estimate;
  }[];
  diffs: { comparison: "C-S" | "C-U"; metric: "ann_vol" | "cvar5" | "max_dd"; diff: Estimate }[];
  confirmatory: { answer: "yes" | "no" | "inconclusive" | "pending"; fact_id: FactId | null };
  paths: { dates: ISODate[] } & Record<Strategy, (number | null)[]>;
  hedge_ratio: {
    months: ISODate[];
    S: (number | null)[];
    B: (number | null)[];
    C: (number | null)[];
    stress_on: (boolean | null)[];
  };
  cost_sensitivity: { scenario: "low" | "base" | "high"; cvar5_diff_c_s: Estimate }[];
}

export interface DecisionModel {
  _meta: MetaBlock;
  status: DecisionStatus;
  index: IndexId;
  metrics: {
    model: "logit" | "vol_only" | "climatology";
    brier: Estimate;
    log_loss: Estimate;
    auc: Estimate;
  }[];
  bss: { vs: "vol_only" | "climatology"; value: Estimate }[];
  verdict: { value: "skill" | "no_incremental_skill" | "pending"; fact_id: FactId | null };
  calibration: { bin: number; p_mean: number; obs_rate: number; n: number }[];
  path: { dates: ISODate[]; p: (number | null)[]; outcome: (0 | 1 | null)[] };
  coefficients: { feature: string; coef: number; ci_lo: number | null; ci_hi: number | null }[];
}

export interface DecisionReplay {
  _meta: MetaBlock;
  status: DecisionStatus;
  episode: {
    trigger_date: ISODate | null;
    episode_id: string | null;
    magnitude: Estimate;
    selection_rule: string;
  };
  timeline: {
    step: number;
    clock: "brent_close" | "fbil_fix" | "nse_open" | "session";
    label: string;
    ts_ist: string;
    known: string;
    value: Estimate;
  }[];
  path: {
    sessions: number[];
    realised_n50: (number | null)[];
    realised_n500: (number | null)[];
    baseline_p05: (number | null)[];
    baseline_p25: (number | null)[];
    baseline_p50: (number | null)[];
    baseline_p75: (number | null)[];
    baseline_p95: (number | null)[];
  };
}

export interface DecisionCosts {
  _meta: MetaBlock;
  rows: {
    instrument: string;
    cost_round_trip_bps: Estimate;
    constraint: string;
    domestic: string;
    fpi: string;
    source: string;
  }[];
}

export interface DataAudit {
  _meta: MetaBlock;
  calendar: { year: string; union_rows: number; aligned_rows: number; excluded_rows: number }[];
  exclusion_reasons: { code: string; count: Estimate }[];
  outliers: { n_rows: Estimate; n_excluded: Estimate; by_status: { status: string; count: number }[] };
  source_gaps: { n_explained: Estimate; n_candidate: number };
  identity_max_abs: Estimate;
  dictionary: {
    file: string;
    column: string;
    unit: string | null;
    source: string | null;
    derivation: string | null;
    timestamp: string | null;
  }[];
}

export interface CommitteeSample {
  first: string;
  last: string;
  n: number;
  pairs: Record<string, { r: number; lo: number; hi: number }>;
}

export interface CommitteeEvidence {
  cutoff: string;
  headline: string;
  period_note: string;
  timing_note: string;
  action: string;
  volatility_note: string;
  volatility_method: string;
  daily: Record<"full" | "recent" | "2024_25" | "2026", CommitteeSample>;
  volatility: Record<"full" | "recent" | "ex_2020", CommitteeSample>;
}

interface BrentEstimate {
  rd_pp: number;
  ci_low: number;
  ci_high: number;
  a_losses: number;
  b_losses: number;
}

export interface BrentIncrement {
  cutoff: { common_cutoff: string };
  thresholds: { frozen: { r_brent_usd: number; r_usdinr: number } };
  primary_dual_vs_fx_only: {
    a_days: number;
    a_episodes: number;
    b_days: number;
    b_episodes: number;
    reps: number;
    n500: BrentEstimate;
    n50: BrentEstimate;
  };
}

/** The object "virtual:crn-data" exports: every file keyed by its contract path. */
export interface DataBundle {
  brentIncrement?: BrentIncrement;
  "committee.json"?: CommitteeEvidence | null;
  "facts.json": FactsFile;
  "facts.lock.json": FactsLock | null;
  "meta.json": Meta;
  "returns_daily.json": ReturnsDaily;
  "levels_daily.json": LevelsDaily;
  "events.json": EventsFile;
  "parity_cases.json": ParityFile;
  "narrative.json": Narrative;
  "results/q1_corr.json": Q1Corr;
  "results/q2_rolling.json": Q2Rolling;
  "results/q2_kpi.json": Q2Kpi;
  "results/q2_anomalies.json": Q2Anomalies;
  "results/q3_leadlag.json": Q3LeadLag;
  "results/q3_tz_split.json": Q3TzSplit;
  "results/q4_spread.json": Q4Spread;
  "results/q5_models.json": Q5Models;
  "results/q5_variance.json": Q5Variance;
  "results/q5_rolling_betas.json": Q5RollingBetas;
  "results/regimes.json": Regimes;
  "results/controls.json": Controls;
  "results/robustness.json": Robustness;
  "results/hypotheses.json": Hypotheses;
  "results/decision_shock.json": DecisionShock;
  "results/decision_hedge.json": DecisionHedge;
  "results/decision_model.json": DecisionModel;
  "results/decision_replay.json": DecisionReplay;
  "results/decision_costs.json": DecisionCosts;
  "results/data_audit.json": DataAudit;
}
