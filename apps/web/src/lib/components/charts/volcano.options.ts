import type { EdaComparison } from "@strategist/shared/generated/types/EdaComparison";

import type { ChartTokens } from "./chartTheme";
import {
  groupName,
  higherIn,
  keptSides,
  VOLCANO_SIDES,
  type VolcanoSideKey,
} from "@/lib/eda/comparison";
import { selectVolcanoGenes } from "@/lib/eda/volcanoSelection";
import type { VolcanoPointInput, VolcanoThresholds } from "./types";

export const P_VALUE_FLOOR = 1e-200;
const MAX_DIRECTION_LABEL = 30;

/** [effect, -log10(p), geneId, rawPValue, adjustedPValue, capped (1 or 0)] */
export type VolcanoPoint = [
  number,
  number,
  string,
  number | null,
  number | null,
  0 | 1,
];

interface VolcanoSeries {
  name: string;
  data: VolcanoPoint[];
  itemStyle: { color: string; opacity: number };
}

interface VolcanoThresholdLine {
  axis: "x" | "y";
  value: number;
  label?: string;
}

export interface VolcanoOptionModel {
  series: VolcanoSeries[];
  thresholdLines: VolcanoThresholdLine[];
  xAxis: { name: string };
  yAxis: { name: string };
  extremeLabels: { left: string; right: string };
  droppedRowCount: number;
  cappedRowCount: number;
  capY: number;
  ariaLabel: string;
}

export interface BuildVolcanoOptionArgs {
  points: readonly VolcanoPointInput[];
  thresholds: VolcanoThresholds;
  effectSizeLabel: string;
  tokens: ChartTokens;
  comparison?: EdaComparison | null | undefined;
}

function truncateGroup(label: string): string {
  return label.length > MAX_DIRECTION_LABEL
    ? `${label.slice(0, MAX_DIRECTION_LABEL - 3)}...`
    : label;
}

export function volcanoPointY(
  pValue: number | null | undefined,
  floor: number = P_VALUE_FLOOR,
): number | null {
  if (pValue === null || pValue === undefined) return null;
  if (!Number.isFinite(pValue) || pValue < 0) return null;
  return pValue <= floor ? -Math.log10(floor) : -Math.log10(pValue);
}

export function buildVolcanoOption(args: BuildVolcanoOptionArgs): VolcanoOptionModel {
  const direction = args.thresholds.direction;
  const activeSides = keptSides(direction);
  const genes = selectVolcanoGenes(args.points, args.thresholds);
  const sideOf = new Map<string, VolcanoSideKey>();
  for (const side of activeSides) {
    for (const id of genes[side.key]) {
      if (!sideOf.has(id)) sideOf.set(id, side.key);
    }
  }

  const neutral: VolcanoPoint[] = [];
  const plottedOn: Record<VolcanoSideKey, VolcanoPoint[]> = { up: [], down: [] };
  let droppedRowCount = 0;
  let cappedRowCount = 0;

  for (const point of args.points) {
    const rawP = point.pValue ?? null;
    const adjP = point.adjustedPValue ?? null;
    const y = volcanoPointY(rawP);
    if (!Number.isFinite(point.effectSize) || y === null) {
      droppedRowCount += 1;
      continue;
    }
    const capped: 0 | 1 = rawP !== null && rawP <= P_VALUE_FLOOR ? 1 : 0;
    if (capped === 1) cappedRowCount += 1;
    const plotted: VolcanoPoint = [
      point.effectSize,
      y,
      point.pointId,
      rawP,
      adjP,
      capped,
    ];
    const key = sideOf.get(point.pointId);
    if (key === undefined) neutral.push(plotted);
    else plottedOn[key].push(plotted);
  }

  const color: Record<VolcanoSideKey, string> = {
    up: args.tokens.positive,
    down: args.tokens.negative,
  };
  const sides = activeSides.map((side) => ({
    name: higherIn(args.comparison, side.group),
    data: plottedOn[side.key],
    itemStyle: { color: color[side.key], opacity: 0.85 },
  }));

  const thresholdLines: VolcanoThresholdLine[] = [];
  if (direction !== "upOnly") {
    thresholdLines.push({ axis: "x", value: -args.thresholds.effectSizeThreshold });
  }
  if (direction !== "downOnly") {
    thresholdLines.push({ axis: "x", value: args.thresholds.effectSizeThreshold });
  }
  if (args.thresholds.useAdjustedPValue !== true) {
    thresholdLines.push({
      axis: "y",
      value: -Math.log10(args.thresholds.significanceThreshold),
    });
  }

  const ariaSides = (
    activeSides.length > 0
      ? sides
      : VOLCANO_SIDES.map((s) => ({ name: s.key, data: [] }))
  )
    .map((side) => `${side.name} (${String(side.data.length)})`)
    .join(" and ");

  return {
    series: [
      {
        name: "Not notable",
        data: neutral,
        itemStyle: { color: args.tokens.mutedForeground, opacity: 0.35 },
      },
      ...sides,
    ],
    thresholdLines,
    xAxis: { name: args.effectSizeLabel },
    yAxis: { name: "-log10(p-value)" },
    extremeLabels: {
      left: `Up in ${truncateGroup(groupName(args.comparison, "A"))}`,
      right: `Up in ${truncateGroup(groupName(args.comparison, "B"))}`,
    },
    droppedRowCount,
    cappedRowCount,
    capY: -Math.log10(P_VALUE_FLOOR),
    ariaLabel: `Volcano plot, ${ariaSides}`,
  };
}
