"use client";

import { useContext } from "react";
import { QueryClientContext } from "@tanstack/react-query";
import type { EdaViz, SiteResponse } from "@strategist/shared";

import { sitesOptions } from "@/lib/api/sites";
import { ScatterChart } from "@/lib/components/charts/ScatterChart";
import type { EdaScatterSeries } from "@/lib/components/charts/types";
import { resolveSite } from "@/lib/sites/currentSite";
import { geneRecordUrl } from "@/lib/sites/siteAppUrl";
import { useEdaStore } from "@/state/eda";
import { useSessionStore } from "@/state/useSessionStore";

import { formatEffectSize, READOUT_LIMIT } from "./vizReadout";

const CHART_HEIGHT = 320;
const Y_AXIS = "-log10(p-value)";

interface PlottedPoint {
  pointId: string;
  x: number;
  y: number;
}

function plottedPoints(payload: EdaViz): PlottedPoint[] {
  const rows: PlottedPoint[] = [];
  for (const point of payload.points) {
    if (point.pValue == null || point.pValue <= 0) continue;
    rows.push({
      pointId: point.pointId,
      x: point.effectSize,
      y: -Math.log10(point.pValue),
    });
  }
  return rows;
}

export function ScatterPanel({ payload }: { payload: EdaViz }) {
  const analysisUrl = useEdaStore((s) => s.analysis?.analysisUrl ?? null);
  const siteId = useEdaStore((s) => s.analysis?.siteId ?? null);
  const selectedSite = useSessionStore((s) => s.selectedSite);
  const queryClient = useContext(QueryClientContext);
  const sites =
    queryClient?.getQueryData<SiteResponse[]>(sitesOptions().queryKey) ?? [];
  const origin = typeof window === "undefined" ? "" : window.location.origin;
  const activeSite =
    sites.length > 0 ? resolveSite(sites, origin, siteId ?? selectedSite) : null;

  const rows = plottedPoints(payload);
  const droppedCount = payload.points.length - rows.length;
  const series: EdaScatterSeries = {
    name: "Genes",
    x: rows.map((row) => row.x),
    y: rows.map((row) => row.y),
    pointIds: rows.map((row) => row.pointId),
  };

  return (
    <div className="flex flex-col gap-4 lg:flex-row">
      <div className="min-w-0 flex-1 rounded-md border border-border/60 bg-background p-3">
        <ScatterChart
          series={[series]}
          xAxis={{
            variableId: "effectSize",
            displayName: payload.effectSizeLabel,
          }}
          yAxis={{ variableId: "significance", displayName: Y_AXIS }}
          height={CHART_HEIGHT}
          testId="eda-viz-scatter"
        />
        {droppedCount > 0 ? (
          <p
            data-testid="eda-viz-scatter-no-pvalue"
            className="mt-1.5 text-xs text-foreground/75"
          >
            {droppedCount === 1
              ? "1 point without a p-value was not plotted"
              : `${String(droppedCount)} points without a p-value were not plotted`}
          </p>
        ) : null}
      </div>
      <div className="w-full shrink-0 space-y-2 lg:w-96">
        <div className="overflow-hidden rounded-md border border-border/60 bg-background">
          <table
            data-testid="eda-viz-scatter-table"
            className="w-full border-collapse text-left text-[13px]"
          >
            <thead className="border-b border-border/50 bg-muted/40 text-xs text-foreground/75">
              <tr>
                <th className="px-2.5 py-1.5 font-medium">Gene</th>
                <th className="px-2.5 py-1.5 text-right font-medium">
                  {payload.effectSizeLabel}
                </th>
                <th className="px-2.5 py-1.5 text-right font-medium">{Y_AXIS}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/50 tabular-nums">
              {rows.slice(0, READOUT_LIMIT).map((row) => {
                const href = geneRecordUrl(row.pointId, {
                  site: activeSite,
                  analysisUrl,
                });
                return (
                  <tr
                    key={row.pointId}
                    data-testid={`eda-viz-scatter-row-${row.pointId}`}
                  >
                    <td className="px-2.5 py-1.5 font-mono">
                      {href !== null ? (
                        <a
                          href={href}
                          target="_blank"
                          rel="noreferrer"
                          className="text-primary underline-offset-2 hover:underline"
                        >
                          {row.pointId}
                        </a>
                      ) : (
                        row.pointId
                      )}
                    </td>
                    <td className="px-2.5 py-1.5 text-right">
                      {formatEffectSize(row.x)}
                    </td>
                    <td className="px-2.5 py-1.5 text-right">
                      {formatEffectSize(row.y)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {rows.length > READOUT_LIMIT ? (
          <p data-testid="eda-viz-scatter-cap" className="text-xs text-foreground/75">
            {`The first ${String(READOUT_LIMIT)} of ${String(rows.length)} plotted points are listed.`}
          </p>
        ) : null}
      </div>
    </div>
  );
}
