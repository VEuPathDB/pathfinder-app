import { WorkGroup } from "../thread/Trace";
import { DataCodeExecution } from "./parts/DataCodeExecution";
import { DataColumnTally } from "./parts/DataColumnTally";
import { DataControlTestResults } from "./parts/DataControlTestResults";
import { DataExecutionPlan } from "./parts/DataExecutionPlan";
import { DataFactsNotices } from "./parts/DataFactsNotices";
import { DataGeneSet } from "./parts/DataGeneSet";
import { DataGeneSetList } from "./parts/DataGeneSetList";
import { DataGraphCleared } from "./parts/DataGraphCleared";
import { DataScoredComparison } from "./parts/DataScoredComparison";
import { DataSeparationResult } from "./parts/DataSeparationResult";
import { DataVariantComparison } from "./parts/DataVariantComparison";
import { noRender } from "./coreDataParts";
import type { DataPartComponentMap } from "./dataPartComponentMap";

/** Parts of the strategy product: graph, strategy, gene sets, controls,
 * comparisons, separations, the facts a turn shows beside its reply, its
 * follow-up rows, the strategy change it made and the first genes of its result. */
export type StrategyDataPartKind =
  | "data-facts"
  | "data-control-test-results"
  | "data-separation-result"
  | "data-graph-snapshot"
  | "data-graph-cleared"
  | "data-draft-snapshot"
  | "data-variant-comparison"
  | "data-column-tally"
  | "data-scored-comparison"
  | "data-gene-set"
  | "data-gene-set-list"
  | "data-strategy-change"
  | "data-focused-steps"
  | "data-follow-ups"
  | "data-work-lines"
  | "data-result-line"
  | "data-code-execution"
  | "data-execution-plan";

export const strategyDataPartComponents: DataPartComponentMap<StrategyDataPartKind> = {
  "data-facts": DataFactsNotices,
  "data-control-test-results": DataControlTestResults,
  "data-separation-result": DataSeparationResult,
  "data-graph-snapshot": noRender,
  "data-graph-cleared": DataGraphCleared,
  "data-draft-snapshot": noRender,
  "data-variant-comparison": DataVariantComparison,
  "data-column-tally": DataColumnTally,
  "data-scored-comparison": DataScoredComparison,
  "data-gene-set": DataGeneSet,
  "data-gene-set-list": DataGeneSetList,
  "data-strategy-change": noRender,
  "data-focused-steps": noRender,
  "data-follow-ups": noRender,
  "data-work-lines": WorkGroup,
  "data-result-line": noRender,
  "data-code-execution": DataCodeExecution,
  "data-execution-plan": DataExecutionPlan,
};
