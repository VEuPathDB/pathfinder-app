import type { EdaComparison } from "@strategist/shared/generated/types/EdaComparison";

import type { VolcanoThresholds } from "@/lib/components/charts/types";

/** The two groups one compute compares, in words. */
export function comparisonLine(comparison: EdaComparison): string {
  return `Group A: ${comparison.groupA.join(", ")} - Group B: ${comparison.groupB.join(", ")}`;
}

/** The side of the volcano one group's genes sit on, named by its labels. A
 * positive effect size is higher in group B. */
export function higherIn(
  comparison: EdaComparison | null | undefined,
  group: "A" | "B",
): string {
  if (comparison == null) return `Higher in group ${group}`;
  const labels = group === "A" ? comparison.groupA : comparison.groupB;
  return `Higher in ${labels.join(", ")}`;
}

function sideOf(
  thresholds: VolcanoThresholds,
  comparison: EdaComparison | null | undefined,
): string {
  switch (thresholds.direction) {
    case "upAndDown":
      return "Higher in either group";
    case "upOnly":
      return higherIn(comparison, "B");
    case "downOnly":
      return higherIn(comparison, "A");
  }
}

/** The cut the analysis stores, in words. The site's volcano cell edits it. */
export function volcanoCutSentence(
  thresholds: VolcanoThresholds,
  comparison: EdaComparison | null | undefined,
): string {
  return `${sideOf(thresholds, comparison)}, |effect size| >= ${String(thresholds.effectSizeThreshold)}, p <= ${String(thresholds.significanceThreshold)}`;
}
