"use client";

import type { EChartsOption, TooltipComponentFormatterCallbackParams } from "echarts";
import { format } from "echarts/core";
import type { EdaComparison } from "@strategist/shared/generated/types/EdaComparison";

import { EChart } from "./EChart";
import { useChartTokens } from "./chartTheme";
import { buildVolcanoOption, P_VALUE_FLOOR } from "./volcano.options";
import type { VolcanoPointInput, VolcanoThresholds } from "./types";

function formatTooltipP(value: unknown, capped: boolean): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return "n/a";
  if (capped) return `<= ${P_VALUE_FLOOR.toExponential(0)}`;
  return value < 1e-3 ? value.toExponential(2) : value.toFixed(4);
}

/** Read the [effect, -log10(p), gene, rawP, adjP, capped] tuple the volcano carries. */
function volcanoTooltip(params: TooltipComponentFormatterCallbackParams): string {
  const entry = Array.isArray(params) ? params[0] : params;
  const value = entry?.value;
  if (!Array.isArray(value)) return "";
  const [effect, significance, pointId, rawP, adjP, capped] = value;
  if (typeof effect !== "number" || typeof significance !== "number") return "";
  if (typeof pointId !== "string") return "";
  const lines = [
    format.encodeHTML(pointId),
    `effect ${effect.toFixed(3)}`,
    `-log10(p) ${significance.toFixed(2)}`,
  ];
  if (rawP !== undefined) {
    lines.push(`p ${formatTooltipP(rawP, capped === 1)}`);
  }
  if (typeof adjP === "number" && Number.isFinite(adjP)) {
    lines.push(`adj. p ${formatTooltipP(adjP, false)}`);
  }
  return lines.join("<br/>");
}

export interface VolcanoChartProps {
  points: readonly VolcanoPointInput[];
  thresholds: VolcanoThresholds;
  effectSizeLabel: string;
  height: number;
  testId: string;
  comparison?: EdaComparison | null | undefined;
}

export function VolcanoChart(props: VolcanoChartProps) {
  const tokens = useChartTokens();
  const model = buildVolcanoOption({
    points: props.points,
    thresholds: props.thresholds,
    effectSizeLabel: props.effectSizeLabel,
    tokens,
    comparison: props.comparison,
  });

  const markLineData: Array<
    | { xAxis: number }
    | {
        yAxis: number;
        label?: { show: boolean; formatter: string; position: "insideEndTop" };
      }
  > = model.thresholdLines.map((line) =>
    line.axis === "x" ? { xAxis: line.value } : { yAxis: line.value },
  );
  if (model.cappedRowCount > 0) {
    markLineData.push({
      yAxis: model.capY,
      label: {
        show: true,
        formatter: "Values above this line are capped",
        position: "insideEndTop",
      },
    });
  }

  const option: EChartsOption = {
    animation: false,
    grid: { left: 58, right: 20, top: 36, bottom: 58 },
    xAxis: {
      type: "value",
      name: model.xAxis.name,
      nameLocation: "middle",
      nameGap: 28,
    },
    yAxis: {
      type: "value",
      name: model.yAxis.name,
      nameLocation: "middle",
      nameGap: 42,
    },
    legend: { top: 0, right: 0, icon: "circle", itemWidth: 8, itemHeight: 8 },
    tooltip: { trigger: "item", formatter: volcanoTooltip },
    graphic: [
      {
        type: "text",
        left: 58,
        bottom: 6,
        style: {
          text: model.extremeLabels.left,
          fill: tokens.mutedForeground,
          fontSize: 11,
        },
      },
      {
        type: "text",
        right: 20,
        bottom: 6,
        style: {
          text: model.extremeLabels.right,
          fill: tokens.mutedForeground,
          fontSize: 11,
        },
      },
    ],
    dataZoom: [
      { type: "inside", xAxisIndex: 0 },
      { type: "inside", yAxisIndex: 0 },
    ],
    series: [
      ...model.series.map((s) => ({
        type: "scatter" as const,
        name: s.name,
        data: s.data,
        symbolSize: 5,
        large: true,
        largeThreshold: 2000,
        itemStyle: s.itemStyle,
      })),
      {
        type: "line" as const,
        name: "Thresholds",
        data: [],
        silent: true,
        markLine: {
          symbol: "none",
          label: { show: false },
          lineStyle: { color: tokens.border, type: "dashed" },
          data: markLineData,
        },
      },
    ],
  };

  return (
    <div className="w-full">
      <EChart
        option={option}
        height={props.height}
        ariaLabel={model.ariaLabel}
        testId={props.testId}
      />
      {props.thresholds.useAdjustedPValue === true ? (
        <p
          data-testid={`${props.testId}-adjusted-note`}
          className="mt-1.5 text-xs text-foreground/75"
        >
          Significance threshold uses adjusted p-values; y-axis displays raw
          -log10(p-value), so no horizontal line is drawn.
        </p>
      ) : null}
      {model.cappedRowCount > 0 ? (
        <p
          data-testid={`${props.testId}-capped`}
          className="mt-1 text-xs text-foreground/75"
        >
          {model.cappedRowCount === 1
            ? `1 point with p <= ${P_VALUE_FLOOR.toExponential(0)} is capped at the top line`
            : `${model.cappedRowCount} points with p <= ${P_VALUE_FLOOR.toExponential(0)} are capped at the top line`}
        </p>
      ) : null}
      {model.droppedRowCount > 0 && (
        <p
          data-testid={`${props.testId}-dropped`}
          className="mt-1 text-xs text-foreground/75"
        >
          {model.droppedRowCount === 1
            ? "1 point without a p-value was not plotted"
            : `${model.droppedRowCount} points without a p-value were not plotted`}
        </p>
      )}
    </div>
  );
}
