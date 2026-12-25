"use client";

import type { EChartsOption } from "echarts";

import { EChart } from "./EChart";
import { buildCategoryOption } from "./category.options";
import { useChartTokens } from "./chartTheme";
import type { EdaCategorySeries } from "./types";

const INTERVAL_BIN = /^[([][^,]+,[^,]+[)\]]$/;

export interface HistogramChartProps {
  series: readonly EdaCategorySeries[];
  barMode: "overlay" | "stack";
  valueLabel: string;
  height: number;
  testId: string;
  ariaLabel?: string;
}

export function HistogramChart(props: HistogramChartProps) {
  const model = buildCategoryOption({
    series: props.series,
    stacked: props.barMode === "stack",
    valueLabel: props.valueLabel,
    tokens: useChartTokens(),
  });
  const overlay = props.barMode === "overlay" && model.series.length > 1;
  const isContinuousBins =
    model.categories.length > 0 &&
    model.categories.every((label) => INTERVAL_BIN.test(label.trim()));
  const maxLabelLength = model.categories.reduce(
    (max, label) => Math.max(max, label.length),
    0,
  );
  const denseCategories =
    !isContinuousBins && (model.categories.length > 5 || maxLabelLength > 14);

  const option: EChartsOption = {
    animation: false,
    grid: denseCategories
      ? {
          left: 54,
          right: 20,
          top: 32,
          bottom: 24,
          outerBoundsMode: "same",
          outerBoundsContain: "axisLabel",
        }
      : { left: 54, right: 20, top: 32, bottom: 44 },
    xAxis: {
      type: "category",
      data: model.categories,
      axisTick: { show: false },
      ...(denseCategories
        ? {
            axisLabel: {
              interval: 0,
              rotate: 30,
              width: 120,
              overflow: "truncate",
            },
          }
        : {}),
    },
    yAxis: {
      type: "value",
      name: model.valueLabel,
      nameLocation: "middle",
      nameGap: 40,
    },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
    ...(model.series.length > 1
      ? { legend: { top: 0, right: 0, icon: "circle" } }
      : {}),
    series: model.series.map((s) => ({
      type: "bar" as const,
      name: s.name,
      data: s.values,
      barCategoryGap: isContinuousBins ? "0%" : "28%",
      itemStyle: {
        color: s.color,
        opacity: overlay ? 0.7 : 1,
        borderRadius: [3, 3, 0, 0],
      },
      ...(overlay ? { barGap: "-100%" } : {}),
      ...(s.stack !== null ? { stack: s.stack } : {}),
    })),
  };

  return (
    <EChart
      option={option}
      height={props.height}
      ariaLabel={
        props.ariaLabel ?? `Distribution over ${String(model.categories.length)} bins`
      }
      testId={props.testId}
    />
  );
}
