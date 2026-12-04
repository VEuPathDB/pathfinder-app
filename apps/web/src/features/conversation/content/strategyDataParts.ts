import { DataBuildOffer } from "./parts/DataBuildOffer";
import { DataColumnTally } from "./parts/DataColumnTally";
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
 * follow-up rows and the first genes of its result. */
export type StrategyDataPartKind =
  | "data-facts"
  | "data-control-test-results"
  | "data-separation-result"
  | "data-strategy-link"
  | "data-strategy-meta"
  | "data-graph-snapshot"
  | "data-graph-cleared"
  | "data-variant-comparison"
  | "data-column-tally"
  | "data-scored-comparison"
  | "data-gene-set"
  | "data-gene-set-list"
  | "data-strategy-revision"
  | "data-build-offer"
  | "data-follow-ups"
  | "data-gene-preview";

export const strategyDataPartComponents: DataPartComponentMap<StrategyDataPartKind> = {
  "data-facts": DataFactsNotices,
  "data-control-test-results": noRender,
  "data-separation-result": DataSeparationResult,
  "data-strategy-link": noRender,
  "data-strategy-meta": noRender,
  "data-graph-snapshot": noRender,
  "data-graph-cleared": DataGraphCleared,
  "data-variant-comparison": DataVariantComparison,
  "data-column-tally": DataColumnTally,
  "data-scored-comparison": DataScoredComparison,
  "data-gene-set": DataGeneSet,
  "data-gene-set-list": DataGeneSetList,
  // SupersededBadge reads the revision off the parts array.
  "data-strategy-revision": noRender,
  "data-build-offer": DataBuildOffer,
  "data-follow-ups": noRender,
  "data-gene-preview": noRender,
};
