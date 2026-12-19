import type { EdaComparison } from "@strategist/shared/generated/types/EdaComparison";

import type {
  VolcanoDirection,
  VolcanoThresholds,
} from "@/lib/components/charts/types";

/** The two groups one compute compares, in words. */
export function comparisonLine(comparison: EdaComparison): string {
  return `Group A: ${comparison.groupA.join(", ")} - Group B: ${comparison.groupB.join(", ")}`;
}

export type VolcanoGroup = "A" | "B";
export type VolcanoSideKey = "up" | "down";

export const VOLCANO_SIDES = [
  { key: "up", group: "B", only: "upOnly" },
  { key: "down", group: "A", only: "downOnly" },
] as const satisfies readonly {
  key: VolcanoSideKey;
  group: VolcanoGroup;
  only: VolcanoDirection;
}[];

export type VolcanoSide = (typeof VOLCANO_SIDES)[number];

export function keptSides(direction: VolcanoDirection): VolcanoSide[] {
  return VOLCANO_SIDES.filter(
    (side) => direction === "upAndDown" || direction === side.only,
  );
}

export function groupName(
  comparison: EdaComparison | null | undefined,
  group: VolcanoGroup,
): string {
  if (comparison == null) return `group ${group}`;
  return (group === "A" ? comparison.groupA : comparison.groupB).join(", ");
}

/** The side of the volcano one group's genes sit on, named by its labels. A
 * positive effect size is higher in group B. */
export function higherIn(
  comparison: EdaComparison | null | undefined,
  group: VolcanoGroup,
): string {
  return `Higher in ${groupName(comparison, group)}`;
}

export function sideCounts(
  comparison: EdaComparison | null | undefined,
  direction: VolcanoDirection,
  counts: Record<VolcanoSideKey, number>,
): string {
  return keptSides(direction)
    .map(
      (side) =>
        `${counts[side.key].toLocaleString()} higher in ${groupName(comparison, side.group)}`,
    )
    .join("; ");
}

function sideOf(
  thresholds: VolcanoThresholds,
  comparison: EdaComparison | null | undefined,
): string {
  const kept = keptSides(thresholds.direction);
  return kept.length === VOLCANO_SIDES.length
    ? "Higher in either group"
    : kept.map((side) => higherIn(comparison, side.group)).join("");
}

/** The cut the analysis stores, in words. The site's volcano cell edits it. */
export function volcanoCutSentence(
  thresholds: VolcanoThresholds,
  comparison: EdaComparison | null | undefined,
): string {
  const pLabel =
    thresholds.useAdjustedPValue === true ? "Adjusted p-value" : "Unadjusted p-value";
  return `${sideOf(thresholds, comparison)}, |effect size| >= ${String(thresholds.effectSizeThreshold)}, ${pLabel} <= ${String(thresholds.significanceThreshold)}`;
}
