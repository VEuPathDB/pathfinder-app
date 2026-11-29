import type { EdaViz } from "@strategist/shared";

import type { VolcanoThresholds } from "@/lib/components/charts/types";
import { volcanoCutSentence } from "@/lib/eda/comparison";
import type { EdaAnalysisSnapshot } from "@/state/eda";

const AS_A_STEP = "as a step of my strategy";

export function exportStepMessage(
  analysis: EdaAnalysisSnapshot | null,
  volcano: EdaViz | undefined,
  thresholds: VolcanoThresholds,
): string | null {
  if (volcano !== undefined) {
    const cut = volcanoCutSentence(thresholds, volcano.comparison);
    return `Add the genes the volcano plot selects ${AS_A_STEP}: ${cut}.`;
  }
  if (analysis === null || analysis.numFilters === 0 || analysis.compute != null) {
    return null;
  }
  const subset = `Add the genes of my ${analysis.studyDisplayName} subset ${AS_A_STEP}`;
  return analysis.filterSummaries.length === 0
    ? `${subset}.`
    : `${subset}: ${analysis.filterSummaries.join("; ")}.`;
}
