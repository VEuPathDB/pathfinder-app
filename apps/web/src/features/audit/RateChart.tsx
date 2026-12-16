"use client";

import type { CheckWords } from "@strategist/shared/generated/types/CheckWords";
import type { GenomeRate } from "@strategist/shared/generated/types/GenomeRate";

import { EChart } from "@/lib/components/charts/EChart";
import { useChartTokens } from "@/lib/components/charts/chartTheme";

import { buildRateOption, rateRows, rateRowText } from "./rateChart.options";

export function RateChart({
  rates,
  checks,
}: {
  rates: readonly GenomeRate[];
  checks: CheckWords;
}) {
  const tokens = useChartTokens();
  const rows = rateRows(rates, checks);
  if (rows.length === 0) return null;
  const stated = rows.map((row) => `${row.label} ${rateRowText(row)}`).join("; ");
  return (
    <EChart
      option={buildRateOption(rows, tokens)}
      height={56 + rows.length * 36}
      ariaLabel={`Error rate with its 95% interval: ${stated}`}
      testId="audit-rate-chart"
    />
  );
}
