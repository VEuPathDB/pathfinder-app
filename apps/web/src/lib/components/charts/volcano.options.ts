import type { EdaComparison } from "@strategist/shared/generated/types/EdaComparison";

import type { ChartTokens } from "./chartTheme";
import { higherIn, VOLCANO_SIDES, type VolcanoSideKey } from "@/lib/eda/comparison";
import { selectVolcanoGenes } from "@/lib/eda/volcanoSelection";
import type { VolcanoPointInput, VolcanoThresholds } from "./types";

export type VolcanoPoint = [number, number, string];

interface VolcanoSeries {
  name: string;
  data: VolcanoPoint[];
  itemStyle: { color: string; opacity: number };
}

interface VolcanoThresholdLine {
  axis: "x" | "y";
  value: number;
}

export interface VolcanoOptionModel {
  series: VolcanoSeries[];
  thresholdLines: VolcanoThresholdLine[];
  xAxis: { name: string };
  yAxis: { name: string };
  droppedRowCount: number;
  ariaLabel: string;
}

export interface BuildVolcanoOptionArgs {
  points: readonly VolcanoPointInput[];
  thresholds: VolcanoThresholds;
  effectSizeLabel: string;
  tokens: ChartTokens;
  comparison?: EdaComparison | null | undefined;
}

export function volcanoPointY(pValue: number | null | undefined): number | null {
  if (pValue === null || pValue === undefined) return null;
  if (!Number.isFinite(pValue) || pValue <= 0) return null;
  return -Math.log10(pValue);
}

export function buildVolcanoOption(args: BuildVolcanoOptionArgs): VolcanoOptionModel {
  const genes = selectVolcanoGenes(args.points, args.thresholds);
  const sideOf = new Map<string, VolcanoSideKey>(
    VOLCANO_SIDES.flatMap((side) =>
      genes[side.key].map((id) => [id, side.key] as const),
    ),
  );

  const neutral: VolcanoPoint[] = [];
  const plottedOn: Record<VolcanoSideKey, VolcanoPoint[]> = { up: [], down: [] };
  let droppedRowCount = 0;

  for (const point of args.points) {
    const y = volcanoPointY(point.pValue);
    if (!Number.isFinite(point.effectSize) || y === null) {
      droppedRowCount += 1;
      continue;
    }
    const plotted: VolcanoPoint = [point.effectSize, y, point.pointId];
    const key = sideOf.get(point.pointId);
    if (key === undefined) neutral.push(plotted);
    else plottedOn[key].push(plotted);
  }

  const color: Record<VolcanoSideKey, string> = {
    up: args.tokens.positive,
    down: args.tokens.negative,
  };
  const sides = VOLCANO_SIDES.map((side) => ({
    name: higherIn(args.comparison, side.group),
    data: plottedOn[side.key],
    itemStyle: { color: color[side.key], opacity: 0.85 },
  }));
  return {
    series: [
      {
        name: "Not notable",
        data: neutral,
        itemStyle: { color: args.tokens.mutedForeground, opacity: 0.35 },
      },
      ...sides,
    ],
    thresholdLines: [
      { axis: "x", value: -args.thresholds.effectSizeThreshold },
      { axis: "x", value: args.thresholds.effectSizeThreshold },
      { axis: "y", value: -Math.log10(args.thresholds.significanceThreshold) },
    ],
    xAxis: { name: args.effectSizeLabel },
    yAxis: { name: "-log10(p-value)" },
    droppedRowCount,
    ariaLabel: `Volcano plot, ${sides.map((side) => `${side.name} (${String(side.data.length)})`).join(" and ")}`,
  };
}
