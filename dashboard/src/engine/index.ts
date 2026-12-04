// Public API of the explore-mode engine. Components call ONLY these functions;
// they never compute statistics themselves (DESIGN_SPEC.md §7, TASKS_FOR_SOL.md).
export { MIN_N, finite, insufficient, isOk, type Insufficient, type Stat } from "./result";
export {
  Z_975,
  crossCorr,
  fisherCI,
  mean,
  olsBeta1,
  olsBeta2,
  pairwiseComplete,
  pearson,
  rankAverage,
  rollingCorr,
  spearman,
  type Beta1,
  type Beta2,
  type CorrValue,
  type CrossCorr,
  type FisherCI,
  type LagPoint,
  type Rolling,
} from "./stats";
export {
  LEVEL_OF,
  completeBy,
  isoWeekLabel,
  periods,
  resampleReturns,
  selectReturns,
  sliceDaily,
  type ExploreFreq,
  type Frame,
  type Period,
} from "./series";
export { runParityCase, type ParityOutcome } from "./parity";
