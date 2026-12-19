import type { EdaViz } from "@strategist/shared";

import { keptSides, type VolcanoSideKey } from "@/lib/eda/comparison";
import type {
  VolcanoDirection,
  VolcanoPointInput,
  VolcanoThresholds,
} from "@/lib/components/charts/types";

export type VolcanoGenes = Record<VolcanoSideKey, string[]>;

export interface SelectedGenes extends VolcanoGenes {
  selected: string[];
}

function finite(raw: number | null | undefined): number | null {
  if (raw === null || raw === undefined) return null;
  return Number.isFinite(raw) ? raw : null;
}

/** The genes WDK's step returns on each side: |effect| >= the effect cut,
 * thresholded p <= the p cut. Matches web-monorepo's getThresholdedPValue. */
export function selectVolcanoGenes(
  points: readonly VolcanoPointInput[],
  thresholds: VolcanoThresholds,
): VolcanoGenes {
  const up: string[] = [];
  const down: string[] = [];
  const useAdjusted = thresholds.useAdjustedPValue === true;

  for (const point of points) {
    const effect = finite(point.effectSize);
    const significance = finite(useAdjusted ? point.adjustedPValue : point.pValue);
    if (effect === null || significance === null) continue;
    if (Math.abs(effect) < thresholds.effectSizeThreshold) continue;
    if (significance > thresholds.significanceThreshold) continue;
    if (effect >= 0) up.push(point.pointId);
    if (effect <= 0) down.push(point.pointId);
  }
  return { up, down };
}

export function keptGenes(
  genes: VolcanoGenes,
  direction: VolcanoDirection,
): SelectedGenes {
  const kept: VolcanoGenes = { up: [], down: [] };
  for (const side of keptSides(direction)) kept[side.key] = [...genes[side.key]];
  const seen = new Set<string>();
  const selected: string[] = [];
  for (const id of [...kept.up, ...kept.down]) {
    if (seen.has(id)) continue;
    seen.add(id);
    selected.push(id);
  }
  return { ...kept, selected };
}

/** The genes a plot keeps at these thresholds, on each side. At the plot's own
 * cut the part's uncapped id lists answer; another cut reads the plotted points. */
export function selectedGenes(
  part: EdaViz,
  thresholds: VolcanoThresholds,
): SelectedGenes {
  const ownCut =
    part.effectSizeThreshold === thresholds.effectSizeThreshold &&
    part.significanceThreshold === thresholds.significanceThreshold &&
    part.effectDirection === thresholds.direction &&
    Boolean(part.useAdjustedPValue) === Boolean(thresholds.useAdjustedPValue);
  const genes = ownCut
    ? { up: part.retainedUpIds, down: part.retainedDownIds }
    : selectVolcanoGenes(part.points, thresholds);
  return keptGenes(genes, thresholds.direction);
}
